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
    except (OSError, ValueError, KeyError) as error:
        print(f"gan-lookup sweep skipped: {error}", file=sys.stderr)
        return None
    print(json.dumps(result))
    return result


def main():
    try:
        sync()
        sweep()
    except (OSError, ValueError, KeyError) as error:
        print(f"sync failed: {error}", file=sys.stderr)
        return 1
    finally:
        # Last, after the sweep, and also after a failure: the 3-day prefill (cache_prefill.py), then the
        # snapshot (a down cache is then marked down). Their own process: callers time this script out,
        # and neither changes its result. If the prefill cannot be launched, the snapshot still runs.
        try:
            import cache_prefill
            cache_prefill.launch()
        except Exception as error:
            print(f"prefill not launched: {error}", file=sys.stderr)
            cache_snapshot.launch()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
