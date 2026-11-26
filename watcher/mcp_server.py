"""mcp_server.py — the universal watcher as MCP tools, for Claude Code, Codex or any MCP client.

    claude mcp add --scope user gan-watcher -- <python> <GAN_ecc>/watcher/mcp_server.py
    codex mcp add gan-watcher -- <python> <GAN_ecc>/watcher/mcp_server.py

A thin stdio JSON-RPC bridge to the running watcher's HTTP API on 127.0.0.1 (no extra packages).
The tools submit and inspect work; none can approve a job: signing stays in approved-jobs.txt.
"""
import json
import os
import sys
import urllib.error
import urllib.request

BASE = f"http://127.0.0.1:{os.environ.get('UNIVERSAL_PORT', '8765')}"
TOOLS = {
    "watcher_status": ("What each lane (handoff, research, checks, claude) is doing, waiting on, and what is queued.",
                       {}, "GET", "/status"),
    "submit_research": ("Queue a research question file (markdown) for research/run.sh.",
                        {"name": "string", "text": "string"}, "POST", "/research"),
    "submit_check": ("Queue one of checks/watch.sh's fixed jobs, with an optional pytest -k filter.",
                     {"name": "string", "job": "string", "filter": "string"}, "POST", "/check"),
    "ready_handoff": ("Mark an existing handoff job folder READY. It still runs only if Andrew signed it.",
                      {"job": "string"}, "POST", "/handoff/{job}/ready"),
    "set_wait": ("Hold a lane: minutes from now (0 clears), or an ISO time. E.g. Codex until Sunday 10 PM.",
                 {"lane": "string", "minutes": "number", "until": "string"}, "POST", "/wait"),
    "kick_lane": ("Run one pass of a lane now instead of at its next poll.", {"lane": "string"}, "POST", "/kick/{lane}"),
}


def call(name, args):
    _, _, method, path = TOOLS[name]
    path = path.format(**args) if "{" in path else path
    body = None
    if method == "POST" and "{" not in TOOLS[name][3]:
        body = json.dumps({k: v for k, v in args.items() if v not in (None, "")}).encode()
    req = urllib.request.Request(BASE + path, data=body, method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.read().decode()
    except urllib.error.HTTPError as e:
        return f"refused: {e.read().decode()[:400]}"
    except OSError as e:
        return f"the universal watcher is not running ({e}); start watcher\\start-universal-watcher.cmd"


def tool_list():
    out = []
    for name, (desc, params, _, _) in TOOLS.items():
        props = {k: {"type": t} for k, t in params.items()}
        required = [k for k in params if k not in ("filter", "minutes", "until")]
        out.append({"name": name, "description": desc,
                    "inputSchema": {"type": "object", "properties": props, "required": required}})
    return out


def main():
    for line in sys.stdin:
        try:
            req = json.loads(line)
        except ValueError:
            continue
        rid, method = req.get("id"), req.get("method")
        if method == "initialize":
            result = {"protocolVersion": req.get("params", {}).get("protocolVersion", "2024-11-05"),
                      "capabilities": {"tools": {}}, "serverInfo": {"name": "gan-watcher", "version": "1"}}
        elif method == "tools/list":
            result = {"tools": tool_list()}
        elif method == "tools/call":
            p = req.get("params", {})
            name = p.get("name")
            text = call(name, p.get("arguments") or {}) if name in TOOLS else f"unknown tool {name}"
            result = {"content": [{"type": "text", "text": text}]}
        elif rid is None:
            continue                       # a notification
        else:
            result = {}
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": rid, "result": result}) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
