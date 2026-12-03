"""Sync the git-owned Overseer instructions into the existing research cache."""
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import sys

WATCHER = Path(__file__).resolve().parent
ROOT = WATCHER.parent
DB_TOOLS = ROOT.parent / "custom_Database" / "tools"
sys.path.insert(0, str(DB_TOOLS))
import cache_helper  # noqa: E402
from harness_map import harness_index, snapshot  # noqa: E402
import lookup_cache  # noqa: E402
import cache_snapshot  # noqa: E402

NAMESPACE = "overseer-harness"
KEY = "harness"
SOURCE_DIR = Path(os.environ.get("GAN_HARNESS_DIR", WATCHER / "herdr-overseer"))
SOURCES = {"AGENTS.md": SOURCE_DIR / "AGENTS.md", "PICKUP.md": SOURCE_DIR / "PICKUP.md"}
# Andrew 2026-12-01 4:11 AM: "establish it to raise the timeout". The cache service has taken ~6 s per
# call, past cache_helper's 5 s default, so the sync timed out ("sync failed: timed out"). Each call here
# gets GAN_SYNC_TIMEOUT seconds (default 20), unless CACHE_TIMEOUT is set. The sweep, which makes many
# calls, now runs in its own detached process (--sweep) so start-gan's sync limit only covers GET + PUT.
SYNC_TIMEOUT = float(os.environ.get("GAN_SYNC_TIMEOUT", "20"))


def call_timeout():
    """Context: every cache_helper call in it may take SYNC_TIMEOUT seconds."""
    import contextlib

    @contextlib.contextmanager
    def scope():
        token = None
        if hasattr(cache_helper, "CALL_TIMEOUT") and "CACHE_TIMEOUT" not in os.environ:
            token = cache_helper.CALL_TIMEOUT.set(SYNC_TIMEOUT)
        try:
            yield
        finally:
            if token is not None:
                cache_helper.CALL_TIMEOUT.reset(token)
    return scope()


def sync():
    current = cache_helper.request("GET", NAMESPACE, "values/" + cache_helper.b64(KEY))
    previous = current.get("value", {}).get("v") if current else None
    value = snapshot(SOURCES)
    changed = not isinstance(previous, dict) or any(previous.get(key) != value[key]
                                                   for key in ("files", "component_map", "current_jobs"))
    version = int(previous.get("version", 0)) + (1 if changed else 0) if isinstance(previous, dict) else 1
    synced_at = datetime.now(timezone.utc).isoformat()
    value.update(version=version, sync_time=synced_at)
    for entry in [*value["files"].values(), value["component_map"], value["current_jobs"]]:
        entry.update(version=version, sync_time=synced_at)
    value["index"] = harness_index(value)
    cache_helper.put(NAMESPACE, KEY, value)
    print(json.dumps({"namespace": NAMESPACE, "version": version,
                      "changed": changed, "sync_time": value["sync_time"]}))
    return value


def sweep():
    """Evict gan-lookup entries unused for GAN_LOOKUP_WINDOW_DAYS, cold-saving each one first
    (gan-lookup-cold; the spool under state/cold if that is down), then the native TTL sweep."""
    try:
        cold = lookup_cache.ColdStore(lookup_cache.HttpStore(cache_helper, lookup_cache.COLD_NAMESPACE))
        result = lookup_cache.Cascade(lookup_cache.HttpStore(cache_helper), cold=cold).sweep()
        # gan-solutions (solution_memory.py) slides the same window and cold-saves by value on eviction.
        import solution_memory
        result["solutions"] = solution_memory.Memory(
            lookup_cache.HttpStore(cache_helper, solution_memory.NAMESPACE), cold).sweep()
        # gan-retrieval (retrieval_index.py, find_spec/find_note/docs chunks): the same window and cold save.
        import retrieval_index
        result["retrieval"] = retrieval_index.Index(
            lookup_cache.HttpStore(cache_helper, retrieval_index.NAMESPACE), cold).sweep()
    except (OSError, ValueError, KeyError) as error:
        print(f"gan-lookup sweep skipped: {error}", file=sys.stderr)
        return None
    print(json.dumps(result))
    return result


def launch_sweep():
    """The sweep, then the prefill and snapshot, in a detached process: callers time sync out at 30 s."""
    import subprocess
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--sweep"], close_fds=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)


def after_sync():
    """Sweep (cold-saving evictions), then the 3-day prefill (cache_prefill.py), then the snapshot."""
    with call_timeout():
        sweep()
    try:
        import cache_prefill
        cache_prefill.launch()
    except Exception as error:
        print(f"prefill not launched: {error}", file=sys.stderr)
        cache_snapshot.launch()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "--sweep" in argv:
        after_sync()
        return 0
    try:
        with call_timeout():
            sync()
    except (OSError, ValueError, KeyError) as error:
        print(f"sync failed: {error}", file=sys.stderr)
        return 1
    finally:
        # Last, also after a failure: the sweep, prefill and snapshot in their own process (a down cache
        # is then marked down). If that cannot be launched, run them here.
        try:
            launch_sweep()
        except Exception as error:
            print(f"sweep not launched ({error}); running it here", file=sys.stderr)
            after_sync()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
