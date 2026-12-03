"""The read-only cache snapshot, on an in-memory fake of the cache service. Nothing here reaches the
real cache or watcher/state."""
import base64
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import urllib.error

import pytest

WATCHER = Path(__file__).resolve().parent
sys.path.insert(0, str(WATCHER))
import cache_snapshot as cs
import gan_memory_mcp as reader
import lookup_cache
import solution_memory
import staging_mcp
import sync_overseer_harness as writer
from test_lookup_cache import Clock, MemoryStore

DAY = lookup_cache.DAY
ROUTES = {"values": ("value", "value"), "hashes": ("hash", "fields"), "lists": ("list", "items")}


class FakeCache:
    """cache_helper's surface over the HTTP routes. Every call is recorded."""

    def __init__(self):
        self.data = {}  # namespace -> key -> (kind, value, ttl)
        self.calls = []
        self.down = False

    def set(self, namespace, key, value, kind="value", ttl=-1.0):
        self.data.setdefault(namespace, {})[key] = (kind, value, ttl)

    @staticmethod
    def b64(text):
        return base64.urlsafe_b64encode(text.encode()).rstrip(b"=").decode()

    def request(self, method, namespace, suffix, body=None):
        self.calls.append((method, namespace, suffix))
        if self.down:
            raise urllib.error.URLError(ConnectionRefusedError("cache down"))
        assert method == "GET", f"the snapshot sent {method} {namespace}/{suffix}"
        held = self.data.get(namespace, {})
        if suffix == "keys":
            return {"keys": sorted(held)}
        route, encoded, *rest = suffix.split("/")
        key = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)).decode()
        if route == "keys":
            assert rest == ["ttl"]
            return {"ttl": held[key][2] if key in held else -2.0}
        kind, field = ROUTES[route]
        if key not in held:
            return None
        if held[key][0] != kind:
            raise urllib.error.HTTPError("http://fake", 400, "Wrong key type", None, None)
        return {field: held[key][1]}

    def forbidden(self, *args, **kwargs):
        raise AssertionError("the snapshot called a write")

    put = delete = sweep = get = forbidden


def cold_value(payload):
    return base64.b64encode(gzip.compress(json.dumps(payload).encode(), mtime=0)).decode()


@pytest.fixture
def fake():
    cache = FakeCache()
    cache.set("overseer-harness", "harness", {"v": {"version": 7, "files": {}}, "cost": {}})
    cache.set("gan-lookup", "skills:{}", {"v": {"payload": "skills", "last_used": 1_800_000_000.0}, "cost": {}},
              ttl=1000.0)
    cache.set("gan-lookup", "stats/2027-01-15", {"p1": {"l1_hits": 2}}, kind="hash")
    cache.set("gan-lookup-cold", "sha/abc", {"v": {"kind": "value", "value": cold_value({"text": "old"}),
                                                   "last_used": 1_700_000_000.0}, "cost": {}})
    cache.set("gan-pins", "spec", {"v": {"files": {}}, "cost": {}}, ttl=60.0)
    cache.set("gan-pins", "queue", ["a", "b"], kind="list")
    return cache


@pytest.fixture
def run(tmp_path, fake, monkeypatch):
    monkeypatch.delenv("GAN_LOOKUP_WINDOW_DAYS", raising=False)
    out, trash = tmp_path / "snapshot", tmp_path / "trash"

    def go():
        return cs.snapshot(fake, out, trash)
    go.out, go.trash = out, trash
    return go


def lines(out, namespace):
    return [json.loads(line) for line in
            gzip.decompress((out / f"{namespace}.jsonl.gz").read_bytes()).decode().splitlines()]


def mtimes(out):
    return {p.name: p.stat().st_mtime_ns for p in out.iterdir() if p.name != "index.json"}


def test_a_fake_cache_gives_an_index_and_files(run, fake):
    index = run()
    assert index == json.loads((run.out / "index.json").read_text())
    assert index["cache"] == "up" and index["version"] == {"snapshot_format": 1, "overseer_harness": 7}
    assert index["snapshot_time"] and index["key_columns"] == ["key", "sha256", "size", "last_used", "expires"]
    assert set(index["namespaces"]) == {"overseer-harness", "gan-lookup", "gan-lookup-cold", "gan-solutions",
                                        "gan-pins", "gan-symbols"}  # overseer-skills only if present
    assert index["namespaces"]["gan-solutions"]["count"] == 0 and lines(run.out, "gan-solutions") == []
    pins = lines(run.out, "gan-pins")
    assert [(e["key"], e["kind"]) for e in pins] == [("queue", "list"), ("spec", "value")]
    assert pins[1]["value"] == fake.data["gan-pins"]["spec"][1]  # as stored
    assert lines(run.out, "gan-lookup-cold")[0]["value"] == fake.data["gan-lookup-cold"]["sha/abc"][1]
    rows = {row[0]: row for row in index["namespaces"]["gan-lookup"]["keys"]}
    used = rows["skills:{}"]
    assert used[3] == cs.iso(1_800_000_000.0) and used[4] == cs.iso(1_800_000_000.0 + 7 * DAY)
    assert used[1] == hashlib.sha256(cs.canonical(fake.data["gan-lookup"]["skills:{}"][1])).hexdigest()
    assert used[2] == len(cs.canonical(fake.data["gan-lookup"]["skills:{}"][1]))
    assert rows["stats/2027-01-15"][4] == "2027-01-23T00:00:00+00:00"
    pin_rows = {row[0]: row for row in index["namespaces"]["gan-pins"]["keys"]}
    assert pin_rows["queue"][4] == "none" and pin_rows["spec"][4].endswith("+00:00")
    assert index["namespaces"]["gan-lookup-cold"]["keys"][0][4] == "none"
    readme = (run.out / "README.txt").read_text()
    assert len(readme.splitlines()) == 2 and "stale" in readme


def test_a_second_run_with_no_changes_rewrites_no_snapshot_file(run):
    first = run()
    for path in run.out.iterdir():
        os.utime(path, (1_000_000, 1_000_000))
    before = mtimes(run.out)
    second = run()
    assert mtimes(run.out) == before
    assert not list(run.out.glob("*.prev*")) and not run.trash.exists()
    assert {n: s["content_sha256"] for n, s in first["namespaces"].items()} == \
           {n: s["content_sha256"] for n, s in second["namespaces"].items()}


def test_a_changed_namespace_rotates_and_old_ones_move_aside(run, fake):
    run()
    path = run.out / "gan-pins.jsonl.gz"
    versions = [path.read_bytes()]
    others = {p.name: p.stat().st_mtime_ns for p in run.out.glob("*.jsonl.gz") if p != path}
    for n in range(1, 6):
        fake.set("gan-pins", "spec", {"v": {"n": n}, "cost": {}})
        run()
        versions.append(path.read_bytes())
        assert path.with_name(path.name + ".prev1").read_bytes() == versions[-2]
    assert [path.with_name(f"{path.name}.prev{i}").read_bytes() for i in (1, 2, 3)] == versions[-2:-5:-1]
    moved = sorted(p.read_bytes() for p in run.trash.iterdir())
    assert moved == sorted(versions[:2])  # nothing deleted: 6 versions = current + 3 prev + 2 moved
    assert {p.name: p.stat().st_mtime_ns for p in run.out.glob("*.jsonl.gz") if p != path} == others
    assert not list(run.out.glob(".*.tmp"))


def test_cache_down_keeps_the_old_files_and_marks_the_index(run, fake):
    run()
    before = {p.name: p.read_bytes() for p in run.out.glob("*.jsonl.gz*")}
    stamps = mtimes(run.out)
    fake.down = True
    index = run()
    assert index["cache"] == "down" and "cache down" in index["error"]
    assert json.loads((run.out / "index.json").read_text())["cache"] == "down"
    assert {p.name: p.read_bytes() for p in run.out.glob("*.jsonl.gz*")} == before
    assert {k: v for k, v in mtimes(run.out).items() if k != "error.log"} == stamps
    assert "cache down" in (run.out / "error.log").read_text()


def test_a_failure_partway_through_writes_no_namespace_file(run, fake, monkeypatch):
    real = fake.request

    def breaks(method, namespace, suffix, body=None):
        if namespace == "gan-pins":
            raise TimeoutError("timed out")
        return real(method, namespace, suffix, body)
    monkeypatch.setattr(fake, "request", breaks)
    assert run()["cache"] == "down"
    assert not list(run.out.glob("*.jsonl.gz"))


def test_the_snapshot_only_reads(run, fake, monkeypatch):
    import cache_helper
    for name in ("put", "get"):
        monkeypatch.setattr(cache_helper, name, fake.forbidden)
    for name in ("sweep", "offload"):
        monkeypatch.setattr(lookup_cache.Cascade, name, fake.forbidden)
    for name in ("put", "delete", "hset", "native_sweep"):
        monkeypatch.setattr(lookup_cache.HttpStore, name, fake.forbidden)
    assert run()["cache"] == "up"
    fake.set("gan-pins", "spec", {"v": {}, "cost": {}})  # a second run that has to rotate
    before = json.dumps(fake.data, sort_keys=True)
    assert run()["cache"] == "up"
    assert fake.calls and {method for method, _, _ in fake.calls} == {"GET"}
    assert not any("sweep" in suffix for _, _, suffix in fake.calls)
    assert json.dumps(fake.data, sort_keys=True) == before


@pytest.mark.parametrize("key", ["auth-TOKEN", "client_secret", "Password", "apikey", "api_key", "API-KEY"])
def test_a_secret_looking_key_is_skipped(run, fake, key):
    fake.set("gan-pins", key, {"v": "hunter2-value", "cost": {}})
    fake.set("gan-lookup", "stats/2027-01-16", {"api_key": "hunter2-field", "p": 1}, kind="hash")
    index = run()
    assert index["namespaces"]["gan-pins"]["refused_keys"] == 1
    assert index["namespaces"]["gan-lookup"]["refused_keys"] == 1
    assert not any(suffix.endswith("/" + fake.b64(key)) for _, _, suffix in fake.calls)  # never read
    everything = "".join(gzip.decompress(p.read_bytes()).decode() for p in run.out.glob("*.jsonl.gz"))
    everything += (run.out / "index.json").read_text()
    assert "hunter2" not in everything and key not in [e["key"] for e in lines(run.out, "gan-pins")]


@pytest.mark.parametrize("text", [
    "key sk-ant-" + "a1B2" * 10, "ghp_" + "a1B2" * 9, "AKIA" + "ABCD1234" * 2,
    "-----BEGIN RSA PRIVATE KEY-----\nMII", "postgres://admin:s3cretpw@db.example.com/x",
    "line\nsk-" + "a1B2" * 10])
def test_a_credential_inside_a_value_is_withheld_even_from_cold(run, fake, text):
    fake.set("gan-pins", "spec", {"v": {"note": text}, "cost": {}})
    fake.set("gan-lookup-cold", "sha/abc", {"v": {"value": cold_value({"note": text})}, "cost": {}})
    index = run()
    for namespace in ("gan-pins", "gan-lookup-cold"):
        assert index["namespaces"][namespace]["withheld"] == 1
        entry = next(e for e in lines(run.out, namespace) if "withheld" in e)
        assert "value" not in entry and entry["sha256"]


def test_ordinary_text_is_not_withheld(run, fake):
    fake.set("gan-pins", "spec", {"v": "a task-manager-with-a-very-long-hyphenated-name-here; "
                                       "see https://docs.python.org/3/ and user@example.com; "
                                       "input_tokens: 12, password reset, sk-short", "cost": {}})
    assert "withheld" not in run()["namespaces"]["gan-pins"]


def test_a_large_symbols_body_keeps_a_pointer_only(run, fake):
    fake.set("gan-symbols", "big", {"v": {"root": "C:/repo", "files": "x" * cs.SYMBOL_MAX}, "cost": {}})
    fake.set("gan-symbols", "small", {"v": {"root": "C:/other"}, "cost": {}})
    index = run()
    big, small = lines(run.out, "gan-symbols")
    assert "value" not in big and big["pointer"]["root"] == "C:/repo" and big["size"] > cs.SYMBOL_MAX
    assert small["value"]["v"]["root"] == "C:/other"
    assert index["namespaces"]["gan-symbols"]["pointers"] == 1


def test_symbol_chunks_are_pointers_even_when_small(run, fake):
    digest = "a" * 64
    key = "fixture/chunks/" + digest
    chunk = {"v": lookup_cache.encode_json_value('{"a.py":{}}'), "cost": {}}
    record = {"format": 2, "chunk_manifest": {"format": 1, "chunks": [digest]}}
    fake.set("gan-symbols", "fixture", {"v": record, "cost": {}})
    fake.set("gan-symbols", key, chunk)
    index = run()
    manifest, pointer = lines(run.out, "gan-symbols")
    assert manifest["value"]["v"] == record, "Keep the owner manifest available in the snapshot"
    assert "value" not in pointer and pointer["pointer"]["key"] == key, "Even a tiny chunk is pointer-only"
    assert pointer["size"] == len(cs.canonical(chunk)) and pointer["size"] < cs.SYMBOL_MAX, (
        "The pointer reports the stored body's size"
    )
    assert index["namespaces"]["gan-symbols"]["pointers"] == 1, "Count the chunk pointer in the namespace"


def test_the_size_guard_drops_the_largest_namespace_first(run, fake, monkeypatch):
    fake.set("gan-pins", "spec", {"v": "y" * 5000, "cost": {}})
    monkeypatch.setattr(cs, "TOTAL_MAX", 2000)
    index = run()
    assert index["values_skipped"]["namespaces"] == ["gan-pins"]
    assert all("value" not in e and e["skipped"] == "size guard" for e in lines(run.out, "gan-pins"))
    assert all("value" in e for e in lines(run.out, "gan-lookup"))


def test_a_long_index_falls_back_to_counts(run, fake):
    for n in range(300):
        fake.set("gan-solutions", f"save_solution:{n:04d}", {"v": {"last_used": 1.0}, "cost": {}})
    index = run()
    assert len((run.out / "index.json").read_text()) <= cs.INDEX_MAX
    assert index["keys_omitted"] and index["namespaces"]["gan-solutions"]["count"] == 300
    assert all("keys" not in summary for summary in index["namespaces"].values())
    assert len(lines(run.out, "gan-solutions")) == 300


def test_overseer_skills_appears_when_present(run, fake):
    fake.set("overseer-skills", "list", {"v": [], "cost": {}})
    assert run()["namespaces"]["overseer-skills"]["count"] == 1


def test_a_failure_is_logged_and_never_raised(run, monkeypatch):
    def full(*args):
        raise OSError("disk full")
    monkeypatch.setattr(cs, "write_namespace", full)
    assert run() is None
    assert "disk full" in (run.out / "error.log").read_text()


def test_a_second_snapshot_waits_for_the_lock(run, monkeypatch):
    monkeypatch.setattr(cs, "LOCK_WAIT", 0.5)
    with cs.locked(run.out):
        assert run() is None
    assert "lock" in (run.out / "error.log").read_text()
    assert run()["cache"] == "up"


def test_requests_return_at_once_and_share_one_follow_up(monkeypatch):
    runs, release = [], threading.Event()

    def slow():
        runs.append(1)
        release.wait(5)
    monkeypatch.setattr(cs, "snapshot", slow)
    start = time.monotonic()
    cs.request_snapshot()
    while not runs:
        time.sleep(0.01)
    for _ in range(20):
        cs.request_snapshot()
    assert time.monotonic() - start < 2 and len(runs) == 1
    worker = cs._thread
    release.set()
    worker.join(5)
    assert len(runs) == 2 and cs._thread is None


def test_launch_does_not_hold_the_caller_or_its_pipes(tmp_path):
    marker, child = tmp_path / "ran", tmp_path / "child.py"
    child.write_text(f"import time, pathlib\ntime.sleep(8)\npathlib.Path({str(marker)!r}).write_text('ran')\n")
    parent = (f"import sys; sys.path.insert(0, {str(WATCHER)!r}); import cache_snapshot; "
              f"print(cache_snapshot.launch({str(child)!r}))")
    start = time.monotonic()
    done = subprocess.run([sys.executable, "-B", "-c", parent], capture_output=True, text=True, timeout=30)
    assert done.stdout.strip() == "True" and time.monotonic() - start < 6 and not marker.exists()
    end = time.monotonic() + 30
    while not marker.exists() and time.monotonic() < end:
        time.sleep(0.2)
    assert marker.exists()


@pytest.mark.parametrize("fails", [False, True])
@pytest.mark.parametrize("prefill_launches", [True, False])
def test_sync_launches_the_prefill_then_snapshot_last(monkeypatch, fails, prefill_launches):
    # 2026-12-01 (prefill-and-reopen): the 3-day prefill runs in its own process and snapshots when done;
    # if it cannot be launched, the snapshot is launched directly, as before.
    import cache_prefill
    steps = []

    def sync():
        steps.append("sync")
        if fails:
            raise ConnectionRefusedError("cache down")

    def prefill():
        if not prefill_launches:
            raise OSError("no process")
        steps.append("prefill+snapshot")
    monkeypatch.setattr(writer, "sync", sync)
    monkeypatch.setattr(writer, "sweep", lambda: steps.append("sweep"))
    monkeypatch.setattr(cache_prefill, "launch", prefill)
    monkeypatch.setattr(writer.cache_snapshot, "launch", lambda: steps.append("snapshot"))
    monkeypatch.setattr(writer, "launch_sweep", writer.after_sync)   # the detached step, run inline
    assert writer.main([]) == (1 if fails else 0)
    last = "prefill+snapshot" if prefill_launches else "snapshot"
    # 2026-12-01: the sweep now always follows (in its own process), also after a failed sync.
    assert steps == ["sync", "sweep", last]


def test_sync_calls_get_the_raised_timeout_and_sweep_runs_detached(monkeypatch):
    seen, launched = [], []
    monkeypatch.delenv("CACHE_TIMEOUT", raising=False)
    if not hasattr(writer.cache_helper, "CALL_TIMEOUT"):
        import contextvars
        monkeypatch.setattr(writer.cache_helper, "CALL_TIMEOUT", contextvars.ContextVar("t", default=5.0), raising=False)
    monkeypatch.setattr(writer, "sync", lambda: seen.append(writer.cache_helper.CALL_TIMEOUT.get()))
    monkeypatch.setattr(writer, "launch_sweep", lambda: launched.append(True))
    assert writer.main([]) == 0
    assert seen == [writer.SYNC_TIMEOUT] and writer.SYNC_TIMEOUT >= 20 and launched == [True]
    assert writer.cache_helper.CALL_TIMEOUT.get() != writer.SYNC_TIMEOUT or writer.SYNC_TIMEOUT == 5.0


def test_failed_sweep_launch_runs_it_inline(monkeypatch):
    steps = []
    monkeypatch.setattr(writer, "sync", lambda: steps.append("sync"))
    def boom():
        raise OSError("no process")
    monkeypatch.setattr(writer, "launch_sweep", boom)
    monkeypatch.setattr(writer, "after_sync", lambda: steps.append("inline"))
    assert writer.main([]) == 0 and steps == ["sync", "inline"]


def rpc(module, monkeypatch, name, arguments, times=1):
    calls = [{"jsonrpc": "2.0", "id": n, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
             for n in range(times)]
    monkeypatch.setattr(sys, "stdin", io.StringIO("".join(json.dumps(c) + "\n" for c in calls)))
    out = io.StringIO()
    monkeypatch.setattr(sys, "stdout", out)
    module.main()
    return [json.loads(line)["result"] for line in out.getvalue().splitlines()]


def test_save_solution_asks_for_a_snapshot_only_when_it_saved(monkeypatch):
    asked = []

    class Saves:
        def save(self, job, *rest):
            if job == "bad":
                raise ValueError("no DONE marker")
            return {"saved": job}
    monkeypatch.setattr(solution_memory, "live", Saves)
    monkeypatch.setattr(staging_mcp, "CHANGED", lambda: asked.append(1))
    assert rpc(staging_mcp, monkeypatch, "save_solution", {"job": "bad"})[0]["isError"]
    assert asked == []
    assert "isError" not in rpc(staging_mcp, monkeypatch, "save_solution", {"job": "good"})[0]
    assert asked == [1]


def test_a_memory_read_asks_for_a_snapshot_only_after_a_fresh_build(monkeypatch):
    asked, clock = [], Clock()
    monkeypatch.setattr(reader, "CACHE", lookup_cache.Cascade(MemoryStore(clock), clock))
    monkeypatch.setattr(reader, "CHANGED", lambda: asked.append(1))
    first, second = rpc(reader, monkeypatch, "skills", {}, times=2)
    assert json.loads(first["content"][0]["text"])["tier"] == "L3"
    assert json.loads(second["content"][0]["text"])["tier"] == "L1"
    assert asked == [1]


def test_the_servers_do_not_snapshot_when_imported():
    assert reader.CHANGED is None and staging_mcp.CHANGED is None
