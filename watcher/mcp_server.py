"""mcp_server.py — the universal watcher as MCP tools, for Claude Code, Codex or any MCP client.

    claude mcp add --scope user gan-watcher -- <python> <GAN_ecc>/watcher/mcp_server.py
    codex mcp add gan-watcher -- <python> <GAN_ecc>/watcher/mcp_server.py

A thin stdio JSON-RPC bridge to the running watcher's HTTP API on 127.0.0.1 (no extra packages).
The tools submit and inspect work; none can approve a job: signing stays in approved-jobs.txt.
Use --read-only for a dashboard that can inspect status and schedules.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request

BASE = f"http://127.0.0.1:{os.environ.get('UNIVERSAL_PORT', '8765')}"
TOOLS = {
    "watcher_status": ("What each lane is doing, what's queued, and the latest observed usage-limit waits.",
                       {}, "GET", "/status"),
    "submit_research": ("Queue a research question file (markdown) for research/run.sh.",
                        {"name": "string", "text": "string"}, "POST", "/research"),
    "submit_check": ("Queue one of checks/watch.sh's fixed jobs, with an optional pytest -k filter.",
                     {"name": "string", "job": "string", "filter": "string"}, "POST", "/check"),
    "ready_handoff": ("Mark an existing handoff job folder READY. It still runs only if Andrew signed it.",
                      {"job": "string"}, "POST", "/handoff/{job}/ready"),
    "set_wait": ("Hold a lane: minutes from now (0 clears), or an ISO time. E.g. Codex until Sunday 10 PM.",
                 {"lane": "string", "minutes": "number", "until": "string"}, "POST", "/wait"),
    "list_schedules": ("List shared Codex and Claude Code handoff schedules and their release status.",
                       {}, "GET", "/schedule"),
    "save_schedule": ("Create or update a one-time schedule for a staged handoff or Overseer card. The job files select the "
                      "runner. Give run_at as ISO 8601 with a UTC offset. Set paused=true to hold it. "
                      "Prompt or model edits require a saved schedule with the new hash and signed approval.",
                      {"job": "string", "run_at": "string", "description": "string", "paused": "boolean"},
                      "POST", "/schedule"),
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


def tool_list(available):
    out = []
    for name, (desc, params, _, _) in available.items():
        props = {k: {"type": t} for k, t in params.items()}
        required = [k for k in params if k not in ("filter", "minutes", "until", "paused")]
        out.append({"name": name, "description": desc,
                    "inputSchema": {"type": "object", "properties": props, "required": required}})
    return out


def main():
    parser = argparse.ArgumentParser(description="Serve GAN_ecc watcher MCP tools over stdio")
    parser.add_argument("--read-only", action="store_true", help="Expose only status and schedule reads")
    options = parser.parse_args()
    available = {name: tool for name, tool in TOOLS.items() if not options.read_only or tool[2] == "GET"}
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
            result = {"tools": tool_list(available)}
        elif method == "tools/call":
            p = req.get("params", {})
            name = p.get("name")
            if name not in available:
                result = {"isError": True, "content": [{"type": "text", "text": f"Tool unavailable: {name}"}]}
            else:
                text = call(name, p.get("arguments") or {})
                result = {"content": [{"type": "text", "text": text}]}
        elif rid is None:
            continue                       # a notification
        else:
            result = {}
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": rid, "result": result}) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
