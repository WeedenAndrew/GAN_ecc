"""Read-only MCP server exposing the live Overseer harness and spec pins."""
import json
import os
from pathlib import Path
import sys

WATCHER = Path(__file__).resolve().parent
ROOT = WATCHER.parent
DB_TOOLS = ROOT.parent / "custom_Database" / "tools"
sys.path.insert(0, str(DB_TOOLS))
import cache_helper  # noqa: E402
sys.path.insert(0, str(ROOT / "harness"))
import pins as pin_map  # noqa: E402
from harness_map import snapshot  # noqa: E402
from symbol_map import symbols  # noqa: E402

NAMESPACE = "overseer-harness"
KEY = "harness"
PINS_NAMESPACE = "gan-pins"
SOURCE_DIR = Path(os.environ.get("GAN_HARNESS_DIR", WATCHER / "herdr-overseer"))
SOURCES = {"AGENTS.md": SOURCE_DIR / "AGENTS.md", "PICKUP.md": SOURCE_DIR / "PICKUP.md"}


def disk_harness(reason):
    value = snapshot(SOURCES)
    for entry in [*value["files"].values(), value["component_map"], value["current_jobs"]]:
        entry.update(version=None, sync_time=None)
    return {**value, "version": None, "sync_time": None,
            "fallback": True, "reason": reason}


def harness():
    try:
        response = cache_helper.request("GET", NAMESPACE, "values/" + cache_helper.b64(KEY))
        value = response.get("value", {}).get("v") if response else None
        if (isinstance(value, dict) and value.get("files")
                and value.get("component_map") and value.get("current_jobs")):
            return {**value, "fallback": False}
        return disk_harness("cache entry is missing or predates the architecture map; built all fields from disk")
    except Exception as error:
        return disk_harness(f"cache is unreachable ({type(error).__name__}: {error}); returned the current files from disk")


def disk_pins(spec, reason):
    name, value = pin_map.entry(spec)
    return {"namespace": PINS_NAMESPACE, "spec": name, **value, "fallback": True, "reason": reason}


def pins(spec):
    pin_map.spec_folder(spec)
    try:
        response = cache_helper.request("GET", PINS_NAMESPACE, "values/" + cache_helper.b64(spec))
        value = response.get("value", {}).get("v") if response else None
        if isinstance(value, dict) and isinstance(value.get("files"), dict):
            return {"namespace": PINS_NAMESPACE, "spec": spec, **value, "fallback": False}
        return disk_pins(spec, "cache entry is missing; computed current hashes from disk")
    except Exception as error:
        return disk_pins(spec, f"cache is unreachable ({type(error).__name__}: {error}); computed current hashes from disk")


TOOLS = [
    {"name": "symbols", "description": "Planning symbol definitions, callers/callees, or diff affected symbols; never indexes or writes.",
     "inputSchema": {"type": "object", "properties": {"repo": {"type": "string"},
         "query": {"oneOf": [{"type": "string"}, {"type": "object", "properties": {
             "changes": {"type": "array", "items": {"type": "object", "properties": {
                 "file": {"type": "string"}, "first": {"type": "integer", "minimum": 1},
                 "last": {"type": "integer", "minimum": 1}}, "required": ["file", "first", "last"]}}},
             "required": ["changes"]}]}}, "required": ["repo", "query"]}},
    {"name": "harness", "description": "Read Overseer text, architecture and current job snapshot with hashes, version and sync time.",
     "inputSchema": {"type": "object", "properties": {}, "required": []}},
    {"name": "pins", "description": "Read pinned source hashes for a spec folder.",
     "inputSchema": {"type": "object", "properties": {"spec": {"type": "string"}}, "required": ["spec"]}},
]


def main():
    for line in sys.stdin:
        try:
            req = json.loads(line)
        except ValueError:
            continue
        method, rid = req.get("method"), req.get("id")
        if method == "initialize":
            result = {"protocolVersion": req.get("params", {}).get("protocolVersion", "2024-11-05"),
                      "capabilities": {"tools": {}}, "serverInfo": {"name": "gan-memory", "version": "1"}}
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            params = req.get("params", {})
            if params.get("name") not in ("harness", "pins", "symbols"):
                result = {"isError": True, "content": [{"type": "text", "text": "Tool unavailable"}]}
            else:
                try:
                    args = params.get("arguments") or {}
                    if params["name"] == "harness":
                        value = harness()
                    elif params["name"] == "pins":
                        value = pins(args.get("spec", ""))
                    else:
                        value = symbols(args.get("repo", ""), args.get("query", ""))
                    result = {"content": [{"type": "text", "text": json.dumps(value, ensure_ascii=False)}]}
                except (ValueError, OSError) as error:
                    result = {"isError": True, "content": [{"type": "text", "text": str(error)}]}
        elif rid is None:
            continue
        else:
            result = {}
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": rid, "result": result}, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
