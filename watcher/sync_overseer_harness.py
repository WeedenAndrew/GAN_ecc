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
from harness_map import snapshot  # noqa: E402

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
    cache_helper.put(NAMESPACE, KEY, value)
    print(json.dumps({"namespace": NAMESPACE, "version": version,
                      "changed": changed, "sync_time": value["sync_time"]}))
    return value


if __name__ == "__main__":
    try:
        sync()
    except (OSError, ValueError, KeyError) as error:
        print(f"sync failed: {error}", file=sys.stderr)
        raise SystemExit(1)
