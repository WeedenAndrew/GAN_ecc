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
# The planning-only Overseer may also save_schedule a staged job (2026-11-30): a schedule releases a
# job only when Andrew has signed its exact hash, so scheduling is not approval.
# Fixed tooling checks, never a model. Pin checks may refresh only gan-pins;
# tools-scan retains its existing tools table output. See checks/README.md.
# Andrew 2026-12-03: "yes stage a3 with the commit". Expose the fixed dependency index check.
# Andrew 2026-12-03 12:03 PM: "implement B2 and B3 as a dry run and gurantee A4 as a finalized check"
PLANNER_CHECKS = {"spec-check", "spec-hashes", "pins-refresh", "symbols-index", "fsdag-index", "fsdag-drift", "tools-scan", "vm-check", "ifc-unit", "git-status", "git-diff-stat", "git-log", "docker",
                  "cache-history-tidy",
                  # Andrew 2026-12-02 3:36 PM: restart the cache / the gan-lab VM through watcher\restart-services.cmd
                  "restart-cache", "restart-vm"}
TOOLS = {
    "watcher_status": ("What each lane is doing, what's queued, and the latest observed usage-limit waits.",
                       {}, "GET", "/status"),
    "submit_research": ("Queue a research question file (markdown) for research/run.sh.",
                        {"name": "string", "text": "string"}, "POST", "/research"),
    # Andrew 2026-12-03: "all 3 will have access"
    "submit_check": ("Queue one of checks/watch.sh's fixed jobs. Filter is for drill-rounds (-k), spec-check/spec-hashes/tools-scan (spec folder), symbols-index and fsdag-index (allowed root ID), or fsdag-drift (root ID for a HEAD comparison, an existing handoff job, or empty for gan_ecc HEAD). Map root IDs are gan_ecc, fantasy_blackjack, goblin_flip and custom_database. fsdag-drift is report-only. symbols-index writes only gan-symbols; fsdag-index writes only gan-fsdag. Spec checks refresh gan-pins; tools-scan writes its existing tools.json output. pins-refresh refreshes all pin entries and takes no filter. restart-cache and restart-vm (no filter) restart the research cache service or the isolated gan-lab distro through watcher\\restart-services.cmd; they refuse while any job or other lane is running and within 10 minutes of the last restart. "
                     "cache-history-tidy (no filter) gzips moved-aside Nitric history, preserves the originals, and exits 3 above 500 MB.",
                     {"name": "string", "job": "string", "filter": "string"}, "POST", "/check"),
    "check_result": ("Read a check request's state: queued, running, or finished with its exit code and output tail.",
                     {"name": "string"}, "GET", "/check/{name}"),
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


PLANNER_RESEARCH = ("Queue a research question about a failed job, named fail-<job>-<n> (n = 1 or 2, at most two per job). "
                    "The job needs a STOPPED marker or a run whose rounds.json verdict is not PASS. The text may hold the spec, "
                    "the failure category, failing test names and exception messages; never a test body or expected values. "
                    "The map lands in research/runs/fail-<job>-<n>-<stamp>/map.md; pass a short note through affirm_tools.")


def planner_refusal(name, args):
    """The planning-only Overseer's limits on submit_check and submit_research; None if allowed."""
    if name == "submit_check" and args.get("job") not in PLANNER_CHECKS:
        return f"The Overseer may queue only {', '.join(sorted(PLANNER_CHECKS))}."
    if name == "submit_research":
        import research_gate
        try:
            research_gate.check(args.get("name", ""), args.get("text", ""))
        except ValueError as error:
            return f"refused: {error}"
    return None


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
    parser.add_argument("--planner", action="store_true",
                        help="Reads plus submit_check for PLANNER_CHECKS only (the planning-only Overseer, 2026-11-30)")
    options = parser.parse_args()
    available = {name: tool for name, tool in TOOLS.items()
                 if not (options.read_only or options.planner) or tool[2] == "GET"
                 or (options.planner and name in ("submit_check", "save_schedule", "submit_research"))}
    if options.planner:  # 2026-12-01: research on failure only (research_gate.py)
        available["submit_research"] = (PLANNER_RESEARCH,) + TOOLS["submit_research"][1:]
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
            refusal = planner_refusal(name, p.get("arguments") or {}) if options.planner else None
            if refusal:
                result = {"isError": True, "content": [{"type": "text", "text": refusal}]}
            elif name not in available:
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
