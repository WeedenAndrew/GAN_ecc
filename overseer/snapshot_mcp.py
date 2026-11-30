"""Read-only MCP tools over the temporary Overseer source snapshot."""

import fnmatch
from itertools import islice
import json
import os
from pathlib import Path
import sys

TOOLS = [
    {"name": "list_files", "description": "List snapshot paths matching a glob, 100 results per page.",
     "annotations": {"readOnlyHint": True, "openWorldHint": False},
     "inputSchema": {"type": "object", "properties": {
         "glob": {"type": "string"}, "offset": {"type": "integer", "minimum": 0}}}},
    {"name": "read_lines", "description": "Read numbered source lines from a snapshot file. Start at line 1.",
     "annotations": {"readOnlyHint": True, "openWorldHint": False},
     "inputSchema": {"type": "object", "properties": {
         "path": {"type": "string"}, "start": {"type": "integer", "minimum": 1},
         "count": {"type": "integer", "minimum": 1, "maximum": 150}}, "required": ["path"]}},
]


def call(root: Path, name: str, args: dict) -> str:
    if name == "list_files":
        pattern, offset = args.get("glob", "*"), args.get("offset", 0)
        paths = sorted(p.relative_to(root).as_posix() for p in root.rglob("*")
                       if p.is_file() and not p.is_symlink()
                       and p.resolve().is_relative_to(root)
                       and fnmatch.fnmatchcase(p.relative_to(root).as_posix(), pattern))
        if not isinstance(offset, int) or offset < 0:
            raise ValueError("offset must be nonnegative")
        page = paths[offset:offset + 100]
        if offset + len(page) < len(paths):
            page.append(f"More: offset {offset + len(page)}")
        return "\n".join(page)
    if name != "read_lines":
        raise ValueError("unknown tool")
    path = (root / args["path"]).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("path is outside the snapshot or missing")
    start, count = args.get("start", 1), args.get("count", 80)
    if not isinstance(start, int) or not isinstance(count, int) or start < 1 or not 1 <= count <= 150:
        raise ValueError("invalid line range")
    with path.open(encoding="utf-8") as source:
        rows = islice(source, start - 1, start - 1 + count)
        return "".join(f"{n}: {line}" for n, line in enumerate(rows, start))[:16000]


def main() -> None:
    root = Path(os.environ["GAN_OVERSEER_SNAPSHOT"]).resolve(strict=True)
    if root != Path.cwd().resolve():
        raise SystemExit("snapshot tool must run inside the Overseer temporary directory")
    for line in sys.stdin:
        request = json.loads(line)
        if "id" not in request:
            continue
        method, params = request["method"], request.get("params", {})
        if method == "initialize":
            result = {"protocolVersion": params.get("protocolVersion", "2024-11-05"),
                      "serverInfo": {"name": "overseer-snapshot", "version": "1"}, "capabilities": {"tools": {}}}
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            try:
                text = call(root, params["name"], params.get("arguments", {}))
                result = {"content": [{"type": "text", "text": text}]}
            except (OSError, ValueError, KeyError, TypeError):
                result = {"isError": True, "content": [{"type": "text", "text": "Invalid or unreadable snapshot request"}]}
        else:
            result = {}
        print(json.dumps({"jsonrpc": "2.0", "id": request["id"], "result": result}), flush=True)


if __name__ == "__main__":
    main()
