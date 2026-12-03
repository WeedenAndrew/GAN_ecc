"""A read-only snapshot of the cache in watcher/state/cache-snapshot/, for a reader that can see
that folder but cannot reach the cache service.

Andrew 2026-12-01 2:35 AM: "go with the snapshot".

Read-only toward the cache: only GETs through cache_helper.request. No put, delete or sweep, and
not cache_helper.get (it appends to the read ledger). Nothing here slides the 7-day window.

  index.json            per namespace: each key's sha256, size, last_used and expiry; past
                        INDEX_MAX chars, counts only. Rewritten every run (it holds the snapshot time).
  <namespace>.jsonl.gz  one {key, kind, sha256, size, value} per line, the value as stored.
                        Rewritten only when the content sha changes; the last three older ones stay as
                        .prev1-.prev3 and anything older moves to _to_delete/cache-snapshot/.
  README.txt, error.log

sha256 and size are of the value's canonical JSON (sorted keys, no spaces, ASCII).

Run by hand: py watcher\\cache_snapshot.py   (exit 0 up, 3 cache down, 1 failed)
"""
import base64
from contextlib import contextmanager
from datetime import datetime, timezone
import gzip
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import zlib

WATCHER = Path(__file__).resolve().parent
ROOT = WATCHER.parent
sys.path.insert(0, str(ROOT.parent / "custom_Database" / "tools"))
import cache_helper  # noqa: E402
sys.path.insert(0, str(WATCHER))
import lookup_cache  # noqa: E402
from chunk_store import CHUNK_PATH  # noqa: E402

OUT = WATCHER / "state" / "cache-snapshot"
TRASH = ROOT / "_to_delete" / "cache-snapshot"
HARNESS = "overseer-harness"
SYMBOLS = "gan-symbols"
SLIDING = (lookup_cache.NAMESPACE, "gan-solutions")
NAMESPACES = (HARNESS, lookup_cache.NAMESPACE, lookup_cache.COLD_NAMESPACE, "gan-solutions",
              "gan-pins", SYMBOLS, "overseer-skills")
OPTIONAL = ("overseer-skills",)  # listed only if it holds something (or did before)
FORMAT = 1
INDEX_MAX = 20_000
TOTAL_MAX = 100 * 1024 * 1024
SYMBOL_MAX = 200 * 1024
READ_TIMEOUT = 30.0  # the service has taken over 4 s for one GET; the client's default is 5
LOCK_WAIT = 600.0
COLUMNS = ["key", "sha256", "size", "last_used", "expires"]
README = ("Read-only snapshot of the cache, written by watcher/cache_snapshot.py: index.json lists the keys, "
          "<namespace>.jsonl.gz holds one entry per line.\n"
          "It may be stale: check snapshot_time and cache (up/down) in index.json; the live cache is the "
          "source of truth.\n")
SECRET_KEY = re.compile(r"token|secret|password|api[_-]?key", re.I)
# Credential formats, looked for in every string of a value (cold values are unpacked first).
CREDENTIAL = re.compile("|".join((
    r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----",
    r"(?<![A-Za-z0-9_-])sk-(?:ant-|proj-|svcacct-)?[A-Za-z0-9_-]{24,}",
    r"(?<![A-Za-z0-9])gh[pousr]_[A-Za-z0-9]{30,}",
    r"(?<![A-Za-z0-9])github_pat_[A-Za-z0-9_]{40,}",
    r"(?<![A-Za-z0-9])AKIA[0-9A-Z]{16}(?![0-9A-Z])",
    r"(?<![A-Za-z0-9])AIza[0-9A-Za-z_-]{35}",
    r"(?<![A-Za-z0-9])xox[abprs]-[0-9A-Za-z-]{20,}",
    r"(?<![A-Za-z0-9])eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}",
    r"[Bb]earer [A-Za-z0-9._~+/-]{30,}",
    r"[a-z][a-z0-9+]{1,20}://[^/\s:@\"'<>{}$]{1,64}:[^/\s@\"'<>{}$*]{3,}@[A-Za-z0-9\[]",
)))


def iso(when):
    return datetime.fromtimestamp(when, timezone.utc).isoformat(timespec="seconds")


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode("ascii")


def holds_credential(value):
    stack = [value]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            stack.extend(item.keys())
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)
        elif isinstance(item, str):
            if CREDENTIAL.search(item):
                return True
            if item.startswith("H4sI"):  # base64 of a gzip stream: a cold value
                try:
                    text = gzip.decompress(base64.b64decode(item)).decode("utf-8", "replace")
                except (ValueError, OSError, EOFError, zlib.error):
                    continue
                try:
                    stack.append(json.loads(text))
                except ValueError:
                    stack.append(text)
    return False


# ---- reading (GET only) ----------------------------------------------------------------------

def read_value(helper, namespace, key):
    """(kind, stored value), or None if the key went away since it was listed."""
    for kind, route, field in (("value", "values", "value"), ("hash", "hashes", "fields"),
                               ("list", "lists", "items")):
        try:
            response = helper.request("GET", namespace, route + "/" + helper.b64(key))
        except urllib.error.HTTPError as error:
            if error.code == 400 and kind != "list":
                continue  # the key holds another kind of value
            raise
        return None if response is None else (kind, response[field])


def times(helper, namespace, key, value, now):
    """(last_used, expires) as text. Sliding namespaces: when a sweep may evict it."""
    inner = value.get("v", value) if isinstance(value, dict) else None
    used = inner.get("last_used") if isinstance(inner, dict) else None
    used = used if type(used) in (int, float) else None
    last = None if used is None else iso(used)
    window = lookup_cache.window_days() * lookup_cache.DAY
    if namespace == lookup_cache.NAMESPACE and key.startswith(lookup_cache.STATS_PREFIX):
        try:  # a day's counters leave once the whole day is older than the window
            day = datetime.fromisoformat(key[len(lookup_cache.STATS_PREFIX):]).replace(tzinfo=timezone.utc)
            return last, iso(day.timestamp() + lookup_cache.DAY + window)
        except ValueError:
            pass
    if namespace in SLIDING and used is not None:
        return last, iso(used + window)
    if namespace == lookup_cache.COLD_NAMESPACE:
        return last, "none"  # ColdStore writes with no TTL
    response = helper.request("GET", namespace, "keys/" + helper.b64(key) + "/ttl")
    ttl = response["ttl"]
    return last, "none" if ttl == -1 else "expired" if ttl < 0 else iso(now + ttl)


def read_namespace(helper, namespace, now):
    response = helper.request("GET", namespace, "keys")
    if not isinstance(response, dict) or not isinstance(response.get("keys"), list):
        raise ValueError(f"no key list for {namespace}: is that the cache service?")
    found = {"entries": [], "rows": [], "refused": 0, "harness_version": None}
    for key in sorted(response["keys"]):
        if SECRET_KEY.search(key):
            found["refused"] += 1  # never read, and its name is not written anywhere
            continue
        got = read_value(helper, namespace, key)
        if got is None:
            continue
        kind, value = got
        if kind == "hash":
            kept = {k: v for k, v in value.items() if not SECRET_KEY.search(k)}
            found["refused"] += len(value) - len(kept)
            value = kept
        body = canonical(value)
        entry = {"key": key, "kind": kind, "sha256": hashlib.sha256(body).hexdigest(), "size": len(body)}
        if holds_credential(value):
            entry["withheld"] = "a string in this value looks like a credential"
        # Andrew 2026-12-02 (Grill-Me chunk-manifest): "a"
        # The 4,194,304-byte gateway cap moved symbol bodies to chunk keys.
        elif namespace == SYMBOLS and (CHUNK_PATH in key or len(body) > SYMBOL_MAX):
            inner = value.get("v", value) if isinstance(value, dict) else {}
            reason = "symbol chunk" if CHUNK_PATH in key else "body over 200 KB"
            entry["pointer"] = {"namespace": namespace, "key": key,
                                "root": inner.get("root") if isinstance(inner, dict) else None,
                                "reason": reason + ": read it from the cache"}
        else:
            entry["value"] = value
        last, expires = times(helper, namespace, key, value, now)
        found["entries"].append(entry)
        found["rows"].append([key, entry["sha256"], entry["size"], last, expires])
        if namespace == HARNESS and isinstance(value, dict) and isinstance(value.get("v"), dict):
            found["harness_version"] = value["v"].get("version")
    return found


def collect(helper, now):
    token = None
    if hasattr(helper, "CALL_TIMEOUT") and "CACHE_TIMEOUT" not in os.environ:
        token = helper.CALL_TIMEOUT.set(READ_TIMEOUT)
    try:
        return {namespace: read_namespace(helper, namespace, now) for namespace in NAMESPACES}
    finally:
        if token is not None:
            helper.CALL_TIMEOUT.reset(token)


def size_guard(data):
    """Past TOTAL_MAX of values, drop the values of the largest namespaces (entries stay)."""
    sizes = {ns: sum(e["size"] for e in found["entries"] if "value" in e) for ns, found in data.items()}
    total, skipped = sum(sizes.values()), []
    while total > TOTAL_MAX and sizes:
        largest = max(sizes, key=lambda name: sizes[name])
        total -= sizes.pop(largest)
        for entry in data[largest]["entries"]:
            if entry.pop("value", None) is not None:
                entry["skipped"] = "size guard"
        skipped.append(largest)
    return skipped


# ---- writing ---------------------------------------------------------------------------------

def move(source, target):
    """os.replace, retried: on Windows a reader holding the target open blocks it for a moment."""
    for attempt in range(10):
        try:
            return os.replace(source, target)
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(0.2)


def write_temp(path, data):
    temp = path.with_name("." + path.name + ".tmp")  # one writer at a time (locked), so the name is fixed
    temp.write_bytes(data)
    return temp


def atomic(path, data):
    move(write_temp(path, data), path)


def rotate(path, trash):
    """Current -> .prev1 -> .prev2 -> .prev3 -> _to_delete. Every step moves into an empty slot."""
    prev = [path.with_name(f"{path.name}.prev{n}") for n in (1, 2, 3)]
    if prev[2].exists():
        trash.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        target, n = trash / f"{path.name}.{stamp}", 1
        while target.exists():
            target, n = trash / f"{path.name}.{stamp}-{n}", n + 1
        move(prev[2], target)
    for older, newer in ((prev[2], prev[1]), (prev[1], prev[0])):
        if newer.exists():
            move(newer, older)
    atomic(prev[0], path.read_bytes())  # a copy, so the current file never goes missing


def file_sha(path):
    try:
        return hashlib.sha256(gzip.decompress(path.read_bytes())).hexdigest()
    except (OSError, ValueError, EOFError, zlib.error):
        return None


def write_namespace(path, lines, trash):
    """Rewrite only if the content changed. Returns the content sha256."""
    sha = hashlib.sha256(lines).hexdigest()
    if path.exists() and file_sha(path) == sha:
        return sha
    temp = write_temp(path, gzip.compress(lines, mtime=0))  # a full disk fails here, before any rotation
    if path.exists():
        rotate(path, trash)
    move(temp, path)
    return sha


def write_index(out, index):
    def text():
        return json.dumps(index, ensure_ascii=True, separators=(",", ":")) + "\n"

    if len(text()) > INDEX_MAX:
        for summary in index["namespaces"].values():
            summary.pop("keys", None)
        index.pop("key_columns", None)
        index["keys_omitted"] = f"index over {INDEX_MAX} chars: counts per namespace only"
    atomic(out / "index.json", text().encode("ascii"))
    return index


def lookup_summary(helper, now):
    """The cache backend (postgres / memory / unknown, from config) and today's gan-lookup totals (UTC day),
    for the Overview's Memory line. GETs only."""
    store = lookup_cache.HttpStore(helper)
    out = lookup_cache.backend(store)
    day = datetime.fromtimestamp(now, timezone.utc).date().isoformat()
    try:
        out["lookup_today"] = {"day": day, **lookup_cache.today_totals(store, day)}
    except Exception as error:
        out["lookup_today"] = {"day": day, "error": f"{type(error).__name__}: {error}"[:200]}
    return out


def take(helper, out, trash):
    now = time.time()
    readme = out / "README.txt"
    if not readme.exists() or readme.read_bytes() != README.encode("utf-8"):
        atomic(readme, README.encode("utf-8"))
    try:
        data = collect(helper, now)
    except (OSError, ValueError, KeyError, http.client.HTTPException) as error:
        reason = f"{type(error).__name__}: {error}"[:500]
        log_error(out, "cache down: " + reason)
        return write_index(out, {"snapshot_time": iso(now), "cache": "down", "error": reason,
                                 "version": {"snapshot_format": FORMAT, "overseer_harness": None},
                                 "note": "the namespace files are the last good snapshot, untouched",
                                 "namespaces": {}})
    skipped = size_guard(data)
    index = {"snapshot_time": iso(now), "cache": "up",
             "version": {"snapshot_format": FORMAT, "overseer_harness": data[HARNESS]["harness_version"]},
             **lookup_summary(helper, now), "key_columns": COLUMNS, "namespaces": {}}
    if skipped:
        index["values_skipped"] = {"namespaces": skipped,
                                   "reason": f"values total over {TOTAL_MAX // (1024 * 1024)} MB"}
    for namespace, found in data.items():
        path = out / f"{namespace}.jsonl.gz"
        entries = found["entries"]
        if namespace in OPTIONAL and not entries and not found["refused"] and not path.exists():
            continue
        lines = b"".join(json.dumps(e, sort_keys=True, ensure_ascii=True).encode("ascii") + b"\n" for e in entries)
        summary = {"count": len(entries), "bytes": sum(e["size"] for e in entries), "file": path.name,
                   "content_sha256": write_namespace(path, lines, trash)}
        for name, count in (("refused_keys", found["refused"]),
                            ("withheld", sum("withheld" in e for e in entries)),
                            ("pointers", sum("pointer" in e for e in entries))):
            if count:
                summary[name] = count
        summary["keys"] = found["rows"]
        index["namespaces"][namespace] = summary
    return write_index(out, index)


# ---- running it ------------------------------------------------------------------------------

def log_error(out, text):
    try:
        out.mkdir(parents=True, exist_ok=True)
        with (out / "error.log").open("a", encoding="utf-8", errors="replace") as stream:
            stream.write(f"{iso(time.time())} {text.rstrip()}\n")
    except OSError:
        pass


@contextmanager
def locked(out):
    """One snapshot at a time across processes. The OS frees the lock if its holder dies."""
    out.mkdir(parents=True, exist_ok=True)
    fd = os.open(out / ".lock", os.O_RDWR | os.O_CREAT)
    try:
        def acquire():
            if os.name == "nt":
                import msvcrt

                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        end = time.monotonic() + LOCK_WAIT
        while True:
            try:
                acquire()
                break
            except OSError:
                if time.monotonic() > end:
                    raise TimeoutError("another snapshot has held the lock too long")
                time.sleep(0.2)
        yield  # closing the descriptor releases the lock
    finally:
        os.close(fd)


def snapshot(helper=None, out=None, trash=None):
    """Take one snapshot. Returns the index, or None after logging a failure; never raises."""
    out = Path(out or OUT)
    try:
        with locked(out):
            return take(helper or cache_helper, out, Path(trash or TRASH))
    except Exception:
        log_error(out, traceback.format_exc())
        return None


_guard = threading.Lock()
_wanted = False
_thread = None


def _work():
    global _wanted, _thread
    while True:
        with _guard:
            if not _wanted:
                _thread = None
                return
            _wanted = False
        snapshot()


def request_snapshot():
    """For a long-running server, after a cache write: snapshot on a background thread and return
    at once. Writes that arrive while one runs share a single follow-up run. Never raises."""
    global _wanted, _thread
    try:
        with _guard:
            _wanted = True
            if _thread is None:
                worker = threading.Thread(target=_work, daemon=True, name="cache-snapshot")
                worker.start()
                _thread = worker
    except Exception:
        log_error(OUT, traceback.format_exc())


def launch(script=None):
    """For a short-lived script: snapshot in its own process, which holds none of the caller's pipes,
    so a caller waiting on the script (start_gan_panes allows it 30 s) does not wait for the snapshot."""
    try:
        windows = os.name == "nt"
        subprocess.Popen([sys.executable, str(script or Path(__file__).resolve())], cwd=str(WATCHER),
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=(subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
                         if windows else 0, start_new_session=not windows)
        return True
    except Exception:
        log_error(OUT, traceback.format_exc())
        return False


def main():
    index = snapshot()
    if index is None:
        print(f"snapshot failed; see {OUT / 'error.log'}", file=sys.stderr)
        return 1
    summary = {name: {k: v for k, v in row.items() if k not in ("keys", "content_sha256", "file")}
               for name, row in index["namespaces"].items()}
    print(json.dumps({"cache": index["cache"], "snapshot_time": index["snapshot_time"],
                      "namespaces": summary, "folder": str(OUT),
                      **({"error": index["error"]} if "error" in index else {})}))
    return 0 if index["cache"] == "up" else 3


if __name__ == "__main__":
    raise SystemExit(main())
