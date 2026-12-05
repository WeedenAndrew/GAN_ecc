"""Cascading lookup cache for gan-memory reads. No chat text is ever stored.

Andrew 2026-12-01 12:20 AM: "Don't store main chats only utilize a cascading kv cache
for reduce input lookup, allow it to introduce a sliding window of around ... a wekk".

  L1  this gan-memory process (one Overseer chat), until it exits
  L2  custom_Database namespace gan-lookup, sliding GAN_LOOKUP_WINDOW_DAYS (default 7):
      every hit rewrites last_used and the native TTL; the sweep evicts the rest
  L3  the source on disk (or the existing cache entry it was read from)

Every hit is served only if the stored source fingerprint still matches the
fingerprint taken from disk on this call. Fallback payloads are never stored.

Cold save (Andrew 2026-12-01 12:45 AM: "establishes a cold save of important context upon
offload of the week"): before an L2 entry leaves the window it goes to ColdStore, namespace
gan-lookup-cold, no TTL, one record per content sha256. Important entries keep their value
(gzip+base64); pages disk can rebuild exactly keep only a pointer (path, sha256, git HEAD).
The native TTL is the window plus GAN_COLD_GRACE_DAYS, so the last_used pass, which cold-saves
first, is what evicts; native expiry is only the backstop if no sweep runs for that long.
"""
import base64
from datetime import datetime, timezone
import gzip
import hashlib
import json
import os
from pathlib import Path
import queue
import threading
import time

NAMESPACE = "gan-lookup"
DAY = 86400.0
STATS_PREFIX = "stats/"
COUNTERS = ("l1_hits", "l2_hits", "l3_builds", "unchanged", "bytes_served", "bytes_avoided",
            "evicted_stale", "evicted_window", "fallbacks")
# An L1 hit rewrites the L2 entry at most this often, so a long chat keeps it inside the window.
L1_TOUCH_SECONDS = 3600.0
# Counters go to L2 at most once a minute (and on lookup_stats, sweep and exit), not per read.
# The cache service answers in 0.5-1.7 s, so gan-memory makes every L2 write on one background
# writer thread; reads stay in line. Counters: one hash per day (stats/<day>), one field per
# gan-memory process, so processes never race; no TTL, the sweep deletes days past the window.
FLUSH_SECONDS = 60.0
COLD_NAMESPACE = "gan-lookup-cold"
COLD_INDEX = "index"          # one hash: sha -> {tool, args, evicted_at, size, kind}
COLD_PREFIX = "sha/"
COLD_DIR = Path(os.environ.get("GAN_COLD_DIR", Path(__file__).resolve().parent / "state" / "cold"))
REPO = Path(__file__).resolve().parent.parent
COLD_INDEX_LIMIT = 4000


def window_days():
    return float(os.environ.get("GAN_LOOKUP_WINDOW_DAYS", "7"))


def grace_days():
    return float(os.environ.get("GAN_COLD_GRACE_DAYS", "7"))


def cold_max_bytes():
    return float(os.environ.get("GAN_COLD_MAX_MB", "200")) * 1024 * 1024


def important(tool, args):
    """Kept by value in cold: the harness files and component index, skills(), pins, day counters,
    rotated PICKUP sections, and saved solutions (solution_memory.py: nothing on disk rebuilds them).
    Everything else is a page disk rebuilds exactly: pointer only."""
    if tool in ("harness", "skills", "pins", "lookup_stats", "pickup_rotate", "save_solution"):
        return True
    # gan-retrieval (retrieval_index.py): fetched docs chunks (docs:<language>) need the network to rebuild,
    # so they keep their value; spec and note chunks are rebuilt from disk, so they are pointers.
    if tool == "docs" or tool.startswith("docs:"):
        return True
    return tool == "harness_section" and isinstance(args, dict) and args.get("name") == "files"


def git_head(root=REPO):
    git = Path(root) / ".git"
    try:
        head = (git / "HEAD").read_text(encoding="utf-8").strip()
        if not head.startswith("ref: "):
            return head
        ref = head[5:]
        if (git / ref).is_file():
            return (git / ref).read_text(encoding="utf-8").strip()
        for line in (git / "packed-refs").read_text(encoding="utf-8").splitlines():
            if line.endswith(" " + ref):
                return line.split()[0]
    except OSError:
        pass
    return "unknown"


def pointer_path(tool, args, payload):
    """Where a pointer-only record is rebuilt from."""
    args = args if isinstance(args, dict) else {}
    if tool == "skill" and isinstance(payload, dict) and payload.get("source"):
        return payload["source"]
    if tool == "harness_section":
        return f"watcher/harness_map.py#{args.get('name', '')}"
    if tool == "symbols":
        return f"harness/symbol_map.py#{args.get('repo', '')}"
    if tool == "journal":
        return f"journal:{args.get('path', '')}"
    if tool in ("spec", "note") and isinstance(payload, dict) and payload.get("source"):
        return f"gan-retrieval {tool}:{payload['source']}"   # harness/specs/<source>, or the journal note
    return tool


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


CACHE_SERVICE = REPO.parent / "custom_Database" / "tools" / "cache-service"
_backend = {}


def backend_selector():
    """(CUSTOM_DATABASE_BACKEND, where) as the cache service sees it at start: this process's env, else the
    Windows user then machine env (start-gan.cmd launches the service from a fresh shell)."""
    if "CUSTOM_DATABASE_BACKEND" in os.environ:
        return os.environ["CUSTOM_DATABASE_BACKEND"], "process env"
    if os.name == "nt":
        try:
            import winreg
            for hive, sub, label in ((winreg.HKEY_CURRENT_USER, "Environment", "user env"),
                                     (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment",
                                      "machine env")):
                try:
                    with winreg.OpenKey(hive, sub) as key:
                        return winreg.QueryValueEx(key, "CUSTOM_DATABASE_BACKEND")[0], label
                except OSError:
                    continue
        except ImportError:
            pass
    return None, "unset everywhere"


def backend(store, service=None):
    """{"backend": postgres | memory | unknown, "backend_evidence": why}. From config, not a live probe:
    custom_database picks _pg.py when CUSTOM_DATABASE_BACKEND is unset/empty/postgres, and the service's
    nitric.yaml must enable the sql-databases preview for it. An in-process store (tests) is memory."""
    if not isinstance(store, HttpStore):
        return {"backend": "memory", "backend_evidence": f"in-process store ({type(store).__name__}), no cache service"}
    service = Path(service or CACHE_SERVICE)
    if service in _backend:
        return dict(_backend[service])
    value, where = backend_selector()
    chosen = (value or "").strip().lower() or "postgres"
    try:
        sql = "sql-databases" in (service / "nitric.yaml").read_text(encoding="utf-8")
    except OSError:
        sql = False
    setting = f"CUSTOM_DATABASE_BACKEND={value!r} ({where})" if value is not None else "CUSTOM_DATABASE_BACKEND unset"
    if chosen == "postgres" and sql:
        out = {"backend": "postgres", "backend_evidence": f"{setting} selects _pg.py; nitric.yaml enables sql-databases"}
    else:
        out = {"backend": "unknown", "backend_evidence": f"{setting}; nitric.yaml sql-databases={sql}"}
    _backend[service] = out
    return dict(out)


def today_totals(store, day):
    """Every process's counters in stats/<day>, summed (the prefill's rebuilds included)."""
    totals = dict.fromkeys(COUNTERS, 0)
    for counters in store.hgetall(STATS_PREFIX + day).values():
        if isinstance(counters, dict):
            for name in COUNTERS:
                totals[name] += int(counters.get(name, 0))
    return totals


STATS_FILE_SECONDS = 60.0


def write_stats_file(cascade, path, force=False):
    """state/lookup-stats.json for the Overview: today's (UTC day) totals and the backend. At most once a
    minute (by the file's own mtime). Never raises; the file is replaced atomically."""
    path = Path(path)
    try:
        if not force and path.is_file() and time.time() - path.stat().st_mtime < STATS_FILE_SECONDS:
            return False
        day = cascade.day()
        out = {"day": day, "written_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               **today_totals(cascade.store, day), **backend(cascade.store)}
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_name(path.name + ".tmp")
        temp.write_text(json.dumps(out, sort_keys=True), encoding="utf-8")
        os.replace(temp, path)
        return True
    except Exception:
        return False


JSON_VALUE = "gan.lookup/json+gzip+base64/v1"


def encode_json_value(value):
    raw = json.dumps(value, allow_nan=False).encode("utf-8")
    return {JSON_VALUE: base64.b64encode(gzip.compress(raw, mtime=0)).decode("ascii")}


def decode_json_value(value):
    return json.loads(gzip.decompress(base64.b64decode(value[JSON_VALUE])))


def has_null(value):
    if isinstance(value, dict):
        value = value.values()
    elif not isinstance(value, (list, tuple)):
        return value is None
    return any(has_null(child) for child in value)


class HttpStore:
    """L2 over custom_Database's HTTP API. It has a native TTL (PUT ttl, keys/<k>/ttl, sweep)."""

    def __init__(self, helper, namespace=NAMESPACE):
        self.helper = helper
        self.namespace = namespace

    def get(self, key):
        response = self.helper.request("GET", self.namespace, "values/" + self.helper.b64(key))
        value = response.get("value", {}).get("v") if response else None
        if isinstance(value, dict) and value.keys() == {JSON_VALUE}:
            value = decode_json_value(value)
        return value

    def put(self, key, value, ttl):
        # The service rejects JSON null even inside containers. Use the cold store's
        # gzip+base64 representation for these values and reserve the envelope shape.
        if has_null(value) or (isinstance(value, dict) and value.keys() == {JSON_VALUE}):
            value = encode_json_value(value)
        self.helper.put(self.namespace, key, value, ttl=ttl)

    def delete(self, key):
        self.helper.request("DELETE", self.namespace, "keys/" + self.helper.b64(key))

    def keys(self, prefix=""):
        response = self.helper.request("GET", self.namespace, "keys?prefix=" + self.helper.b64(prefix))
        return list(response.get("keys", [])) if response else []

    def hset(self, key, field, value):
        self.helper.request("PUT", self.namespace, "hashes/" + self.helper.b64(key) + "/fields/" + self.helper.b64(field),
                            {"value": value})

    def hgetall(self, key):
        response = self.helper.request("GET", self.namespace, "hashes/" + self.helper.b64(key))
        return response.get("fields", {}) if response else {}

    def native_sweep(self):
        response = self.helper.request("POST", self.namespace, "sweep")
        return int(response.get("swept", 0)) if response else 0


class ColdStore:
    """gan-lookup-cold: no TTL, one record per content sha256, an index hash for cheap listing.
    Cache down: the same records are appended to COLD_DIR/cold-YYYY-MM.jsonl.gz; upload_spool()
    sends them on the next sweep and lists each sent sha in <file>.uploaded (nothing is deleted)."""

    def __init__(self, store, spool=None, clock=time.time, head=git_head):
        self.store = store
        self.spool = Path(spool) if spool is not None else COLD_DIR
        self.clock = clock
        self.head = head

    def record(self, tool, args, payload, first_seen, last_used, evicted_at):
        text = canonical(payload)
        sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
        rec = {"tool": tool, "args": args, "sha": sha, "first_seen": first_seen, "last_used": last_used,
               "evicted_at": evicted_at, "chars": len(text)}
        if important(tool, args):
            value = base64.b64encode(gzip.compress(text.encode("utf-8"), mtime=0)).decode("ascii")
            rec.update(kind="value", value=value, size=len(value))
        else:
            rec.update(kind="pointer", size=0,
                       pointer={"path": pointer_path(tool, args, payload), "sha256": sha, "git_head": self.head()})
        return rec

    def save(self, tool, args, payload, first_seen=None, last_used=None, evicted_at=None):
        """Write one cold record (or merge into the one with the same sha); spool it if the cache is down."""
        now = self.clock()
        last_used = now if last_used is None else last_used
        rec = self.record(tool, args, payload, last_used if first_seen is None else first_seen, last_used,
                          now if evicted_at is None else evicted_at)
        try:
            return self.put(rec)
        except Exception:
            self.write_spool(rec)
            return {**rec, "spooled": True}

    def put(self, rec):
        key = COLD_PREFIX + rec["sha"]
        held = self.store.get(key)
        if isinstance(held, dict):
            # Same content: one record. Keep the earliest first_seen and the latest use and eviction.
            merged = {**held, "first_seen": min(held.get("first_seen", rec["first_seen"]), rec["first_seen"]),
                      "last_used": max(held.get("last_used", 0), rec["last_used"]),
                      "evicted_at": max(held.get("evicted_at", 0), rec["evicted_at"])}
            if merged == held:
                return held
            rec = merged
        self.store.put(key, rec, None)
        self.store.hset(COLD_INDEX, rec["sha"], self.summary_row(rec))
        return rec

    @staticmethod
    def summary_row(rec):
        row = {"tool": rec["tool"], "args": rec["args"], "evicted_at": rec["evicted_at"],
               "size": rec.get("size", 0), "chars": rec.get("chars", 0), "kind": rec["kind"]}
        if rec.get("dropped"):
            row["dropped"] = True
        return row

    def spool_file(self):
        month = datetime.fromtimestamp(self.clock(), timezone.utc).strftime("%Y-%m")
        return self.spool / f"cold-{month}.jsonl.gz"

    def write_spool(self, rec):
        self.spool.mkdir(parents=True, exist_ok=True)
        with gzip.open(self.spool_file(), "ab") as stream:  # one gzip member per append; read back as one stream
            stream.write((json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8"))

    def spooled(self):
        """[(file, record, uploaded)] for every record in the local spool."""
        out = []
        for path in sorted(self.spool.glob("cold-*.jsonl.gz")) if self.spool.is_dir() else ():
            marks = path.with_name(path.name + ".uploaded")
            done = set(marks.read_text(encoding="utf-8").split()) if marks.is_file() else set()
            with gzip.open(path, "rb") as stream:
                for line in stream.read().decode("utf-8").splitlines():
                    if line.strip():
                        rec = json.loads(line)
                        out.append((path, rec, rec["sha"] in done))
        return out

    def upload_spool(self):
        uploaded = 0
        for path, rec, done in self.spooled():
            if done:
                continue
            self.put(rec)  # raises while the cache is still down; the rest wait for the next sweep
            with path.with_name(path.name + ".uploaded").open("a", encoding="utf-8") as marks:
                marks.write(rec["sha"] + "\n")
            uploaded += 1
        return uploaded

    def rows(self):
        """({sha: summary row}, error): the cache's index plus spooled records not yet uploaded."""
        rows, error = {}, None
        try:
            rows.update(self.store.hgetall(COLD_INDEX))
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
        for _, rec, done in self.spooled():
            if not done or error:
                rows.setdefault(rec["sha"], {**self.summary_row(rec), "spooled": True})
        return rows, error

    def index(self, limit=20):
        if type(limit) is not int or limit < 1:
            raise ValueError("limit must be a positive integer")
        rows, error = self.rows()
        ordered = sorted(rows.items(), key=lambda item: item[1].get("evicted_at", 0), reverse=True)
        result = {"namespace": COLD_NAMESPACE, "count": len(rows),
                  "columns": ["sha", "tool", "args", "evicted_at", "size"], "records": []}
        if error:
            result.update(fallback=True, reason=f"gan-lookup-cold unreachable ({error}); spool only")
        for sha, row in ordered[:limit]:
            when = datetime.fromtimestamp(float(row.get("evicted_at", 0)), timezone.utc).isoformat(timespec="seconds")
            size = row.get("size", 0) if row.get("kind") == "value" and not row.get("dropped") else "pointer"
            result["records"].append([sha, row.get("tool"), row.get("args"), when, size])
            if len(canonical(result)) > COLD_INDEX_LIMIT:
                result["records"].pop()
                result["truncated"] = True
                break
        return result

    def get(self, sha, offset=0, max_chars=8000):
        if not isinstance(sha, str) or len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
            raise ValueError("sha must be a 64-character sha256 from cold_index()")
        if type(offset) is not int or offset < 0:
            raise ValueError("offset must be a nonnegative integer")
        if type(max_chars) is not int or max_chars < 1:
            raise ValueError("max_chars must be a positive integer")
        rec, fallback = None, None
        try:
            rec = self.store.get(COLD_PREFIX + sha)
        except Exception as exc:
            fallback = f"gan-lookup-cold unreachable ({type(exc).__name__}); spool only"
        if not isinstance(rec, dict):
            rec = next((r for _, r, _ in self.spooled() if r["sha"] == sha), None)
        if not isinstance(rec, dict):
            raise ValueError(f"no cold record {sha}")
        out = {k: rec[k] for k in ("sha", "tool", "args", "kind", "first_seen", "last_used", "evicted_at") if k in rec}
        if fallback:
            out.update(fallback=True, reason=fallback)
        if rec["kind"] != "value" or not rec.get("value"):
            out.update(pointer=rec.get("pointer"), content="", total_chars=0, offset=offset,
                       note="pointer only: rebuild from the path at that git HEAD" +
                            (" (value dropped by the GAN_COLD_MAX_MB guard)" if rec.get("dropped") else ""))
            return out
        text = gzip.decompress(base64.b64decode(rec["value"])).decode("utf-8")
        end = offset + max_chars
        out.update(offset=offset, total_chars=len(text), content=text[offset:end])
        if end < len(text):
            out["next_offset"] = end
        return out

    def guard(self):
        """Past GAN_COLD_MAX_MB: drop values oldest first, keeping each record as a pointer."""
        rows, error = self.rows()
        if error:
            return 0
        total = sum(r.get("size", 0) for r in rows.values() if r.get("kind") == "value" and not r.get("dropped"))
        dropped = 0
        for sha, row in sorted(rows.items(), key=lambda item: item[1].get("evicted_at", 0)):
            if total <= cold_max_bytes():
                break
            if row.get("kind") != "value" or row.get("dropped"):
                continue
            rec = self.store.get(COLD_PREFIX + sha)
            if not isinstance(rec, dict):
                continue
            total -= rec.get("size", 0)
            rec = {k: v for k, v in rec.items() if k != "value"}
            rec.update(dropped=True, size=0, pointer={"path": pointer_path(rec["tool"], rec["args"], None),
                                                       "sha256": sha, "git_head": self.head()})
            self.store.put(COLD_PREFIX + sha, rec, None)
            self.store.hset(COLD_INDEX, sha, self.summary_row(rec))
            dropped += 1
        return dropped

    def summary(self):
        rows, error = self.rows()
        values = [r for r in rows.values() if r.get("kind") == "value" and not r.get("dropped")]
        out = {"namespace": COLD_NAMESPACE, "records": len(rows), "values": len(values),
               "pointers": len(rows) - len(values), "value_bytes": sum(r.get("size", 0) for r in values),
               "max_mb": cold_max_bytes() / 1024 / 1024,
               "values_dropped": sum(1 for r in rows.values() if r.get("dropped")),
               "spooled": sum(1 for r in rows.values() if r.get("spooled"))}
        if out["values_dropped"]:
            out["note"] = (f"{out['values_dropped']} oldest values dropped past GAN_COLD_MAX_MB; "
                           "their records stay as pointers")
        if error:
            out.update(fallback=True, reason=f"gan-lookup-cold unreachable ({error}); spool only")
        return out


class Cascade:
    def __init__(self, store, clock=time.time, background=False, cold=None):
        self.store = store
        self.clock = clock
        self.background = background
        self.cold = cold
        self.l1 = {}
        self.pending = dict.fromkeys(COUNTERS, 0)
        self.flushed_at = None
        self.process = f"{os.getpid()}-{int(clock() * 1000)}"
        self.days = {}  # this process's cumulative counters per day
        self.lock = threading.Lock()
        self.writes = None
        self.on_flush = None  # gan-memory: write state/lookup-stats.json after the counters reach L2

    def ttl(self):
        return window_days() * DAY

    def native_ttl(self):
        """The service's own expiry: the window plus a grace, so the cold-saving pass evicts first."""
        return (window_days() + grace_days()) * DAY

    def offload(self, key, entry):
        """Cold-save an entry that is leaving L2 for the window. Never raises."""
        if self.cold is None or not isinstance(entry, dict) or "payload" not in entry:
            return
        tool, _, args = key.partition(":")
        try:
            args = json.loads(args)
        except ValueError:
            pass
        try:
            self.cold.save(tool, args, entry["payload"], entry.get("first_seen"), entry.get("last_used"), self.clock())
        except Exception:
            pass

    def count(self, name, by=1):
        with self.lock:
            self.pending[name] += by

    def later(self, fn, *args):
        """An L2 write. It never changes the reply, so it need not hold the reply up."""
        if not self.background:
            try:
                fn(*args)
            except Exception:
                pass
            return
        if self.writes is None:
            self.writes = queue.Queue()
            threading.Thread(target=self.writer, daemon=True).start()
        self.writes.put((fn, args))

    def writer(self):
        while True:
            fn, args = self.writes.get()
            try:
                fn(*args)
            except Exception:
                pass
            finally:
                self.writes.task_done()

    def drain(self, timeout=10.0):
        end = time.monotonic() + timeout
        while self.writes is not None and self.writes.unfinished_tasks and time.monotonic() < end:
            time.sleep(0.05)

    def lookup(self, tool, args, fingerprint, build, storable=lambda payload: True):
        """Return (payload, sha, tier, l2_error). build() is L3; fingerprint() hashes the source."""
        key = tool + ":" + canonical(args)
        source = fingerprint()
        now = self.clock()
        held = self.l1.get(key)
        if held and held["source_sha"] == source:
            self.count("l1_hits")
            if now - held["touched"] >= L1_TOUCH_SECONDS:
                held["touched"] = now
                self.later(self.store.put, key, {**held["entry"], "last_used": now}, self.native_ttl())
            return held["entry"]["payload"], held["entry"]["sha"], "L1", None
        if held:
            self.l1.pop(key)
            self.count("evicted_stale")

        l2_error = None
        try:
            entry = self.store.get(key)
            if isinstance(entry, dict) and "payload" in entry:
                if now - float(entry.get("last_used", 0)) > self.ttl():
                    self.offload(key, entry)
                    self.later(self.store.delete, key)
                    self.count("evicted_window")
                elif entry.get("source_sha") != source:
                    self.later(self.store.delete, key)
                    self.count("evicted_stale")
                else:
                    entry = {**entry, "last_used": now}
                    self.later(self.store.put, key, entry, self.native_ttl())  # slides the window
                    self.l1[key] = {"source_sha": source, "entry": entry, "touched": now}
                    self.count("l2_hits")
                    return entry["payload"], entry["sha"], "L2", None
        except Exception as error:
            l2_error = f"{type(error).__name__}: {error}"

        payload = build()
        sha = digest(payload)
        self.count("l3_builds")
        if not (isinstance(payload, dict) and payload.get("fallback")) and storable(payload):
            entry = {"source_sha": source, "sha": sha, "payload": payload, "last_used": now,
                     "first_seen": now, "bytes": len(canonical(payload).encode("utf-8"))}
            self.l1[key] = {"source_sha": source, "entry": entry, "touched": now}
            if l2_error is None:
                self.later(self.store.put, key, entry, self.native_ttl())
        if l2_error:
            self.count("fallbacks")
        return payload, sha, "L3", l2_error

    def read(self, tool, args, fingerprint, build, if_sha=None, storable=lambda payload: True,
             shape=lambda payload: payload, held=None, shape_with_metadata=None):
        """One gan-memory read: cascade, then if_sha, then stats. shape() pages a cached text;
        held is the payload an earlier page of the same read already holds in this process (L1).
        shape_with_metadata() can fit a payload against the response metadata before hashing it.
        """
        if held is not None:
            payload, sha, tier, l2_error = held, digest(held), "L1", None
            self.count("l1_hits")
        else:
            payload, sha, tier, l2_error = self.lookup(tool, args, fingerprint, build, storable)
        metadata = {"sha": sha, "tier": tier}
        if l2_error:
            metadata.update(fallback=True,
                            lookup_reason=f"gan-lookup cache unreachable ({l2_error}); served from disk")
        result = shape(payload) if shape_with_metadata is None else shape_with_metadata(payload, metadata)
        if result is not payload:
            sha = digest(result)
            metadata["sha"] = sha
        if if_sha is not None and if_sha == sha:
            self.count("unchanged")
            self.count("bytes_avoided", len(canonical(result).encode("utf-8")))
            response = {"unchanged": True, **metadata}
        else:
            response = {**result, **metadata} if isinstance(result, dict) else {"value": result, **metadata}
        self.count("bytes_served", len(canonical(response).encode("utf-8")))
        if self.flushed_at is None or self.clock() - self.flushed_at >= FLUSH_SECONDS:
            self.flush()
        return response

    def day(self, when=None):
        return datetime.fromtimestamp(self.clock() if when is None else when, timezone.utc).date().isoformat()

    def flush(self):
        """Add pending counters to this process's field in today's stats hash."""
        today = self.day()
        with self.lock:
            totals = self.days.setdefault(today, dict.fromkeys(COUNTERS, 0))
            for name, by in self.pending.items():
                totals[name] += by
            self.pending = dict.fromkeys(COUNTERS, 0)
            self.flushed_at = self.clock()
            snapshot = dict(totals)
        self.later(self.store.hset, STATS_PREFIX + today, self.process, snapshot)
        if self.on_flush is not None:
            self.later(self.on_flush)

    def sweep(self):
        """Upload the cold spool; a last_used pass that cold-saves each entry before evicting it (so a
        backend without TTL still slides); then the native TTL sweep, the backstop (see native_ttl)."""
        swept, evicted, cold_saved, uploaded, dropped = 0, 0, 0, 0, 0
        if self.cold is not None:
            try:
                uploaded = self.cold.upload_spool()
            except Exception:
                pass
        now, ttl = self.clock(), self.ttl()
        oldest = self.day(now - ttl)
        for key in self.store.keys(""):
            if key.startswith(STATS_PREFIX):
                if key[len(STATS_PREFIX):] < oldest:
                    if self.cold is not None:
                        day = key[len(STATS_PREFIX):]
                        when = datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp()
                        self.cold.save("lookup_stats", {"day": day}, self.store.hgetall(key), when, when, now)
                        cold_saved += 1
                    self.store.delete(key)
                    evicted += 1
                continue
            entry = self.store.get(key)
            if not isinstance(entry, dict) or now - float(entry.get("last_used", 0)) > ttl:
                if self.cold is not None and isinstance(entry, dict):
                    self.offload(key, entry)
                    cold_saved += 1
                self.store.delete(key)
                evicted += 1
        try:
            swept = self.store.native_sweep()
        except Exception:
            pass
        if self.cold is not None:
            try:
                dropped = self.cold.guard()
            except Exception:
                pass
        if evicted:
            self.count("evicted_window", evicted)
        self.flush()
        self.drain()
        result = {"namespace": NAMESPACE, "window_days": window_days(), "native_swept": swept,
                  "evicted": evicted}
        if self.cold is not None:
            result.update(cold_saved=cold_saved, spool_uploaded=uploaded, cold_values_dropped=dropped)
        return result

    def stats(self):
        self.flush()
        self.drain()
        oldest = self.day(self.clock() - self.ttl())
        totals = dict.fromkeys(COUNTERS, 0)
        result = {"namespace": NAMESPACE, "window_days": window_days(), "since": oldest,
                  "l1_entries": len(self.l1), "fallback": False}
        try:
            keys = self.store.keys("")
            for key in keys:
                if key.startswith(STATS_PREFIX) and len(key) == len(STATS_PREFIX) + 10 and key[len(STATS_PREFIX):] >= oldest:
                    fields = self.store.hgetall(key)
                    if self.process not in fields and key[len(STATS_PREFIX):] in self.days:
                        fields[self.process] = self.days[key[len(STATS_PREFIX):]]  # write still queued
                    for counters in fields.values():
                        for name in COUNTERS:
                            totals[name] += int(counters.get(name, 0)) if isinstance(counters, dict) else 0
            result["l2_entries"] = sum(1 for key in keys if not key.startswith(STATS_PREFIX))
        except Exception as error:
            totals = dict.fromkeys(COUNTERS, 0)
            for day, counters in self.days.items():
                if day >= oldest:
                    for name in COUNTERS:
                        totals[name] += counters[name]
            result.update(fallback=True, reason=f"gan-lookup cache unreachable ({type(error).__name__}); this process only")
        result.update(totals)
        try:  # cache_prefill.py's last run: when, its keys and bytes (stats/prefill, never an entry)
            meta = self.store.get(STATS_PREFIX + "prefill")
            if isinstance(meta, dict):
                result["prefill"] = {k: meta.get(k) for k in ("when", "keys", "bytes", "days", "max_kb", "rebuilt")}
        except Exception:
            pass
        if self.cold is not None:
            try:
                result["cold"] = self.cold.summary()
            except Exception as error:
                result["cold"] = {"fallback": True, "reason": f"{type(error).__name__}: {error}"}
        return result
