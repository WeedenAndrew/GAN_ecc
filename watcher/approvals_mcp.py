"""MCP tool over stdio: Andrew signs a staged handoff job from the Overseer chat.

Andrew 2026-11-30 1:11 AM: "it should be able to push through the overseer chat alone".
Served ONLY to the Claude Code Overseer, which runs in manual permission mode: Claude Code asks
Andrew before every call, showing the job, the hash and his quoted words. Andrew's Allow on that
prompt is the signature; the model cannot sign without it. The Codex Overseer runs with approvals
off, so it never gets this server.

Tool
  sign_job(job, expected_sha, andrew_words, run_now)
    computes the job's hash exactly as the watcher does, refuses unless it equals expected_sha
    (the hash shown to Andrew), appends the approval line with his words, and with run_now
    marks it READY so the watcher releases it at once.
"""
import datetime
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import universal as u  # noqa: E402

TOOL = {
    "name": "sign_job",
    "description": ("Record Andrew's approval of one staged handoff job. Call only after Andrew approves in "
                    "this chat; pass the hash you showed him and his exact words. Claude Code asks Andrew "
                    "to allow this call; that is his signature."),
    "inputSchema": {"type": "object", "properties": {
        "job": {"type": "string", "description": "folder name under research/handoffs"},
        "expected_sha": {"type": "string", "description": "the 64-hex hash shown to Andrew"},
        "andrew_words": {"type": "string", "description": "Andrew's approval, quoted exactly"},
        "run_now": {"type": "boolean", "description": "mark READY now instead of waiting for a schedule"}},
        "required": ["job", "expected_sha", "andrew_words"]},
}


def sign(job, expected_sha, andrew_words, run_now=False):
    if not u.NAME_OK.match(job or ""):
        return "REFUSED: bad job name"
    words = " ".join(str(andrew_words or "").split())
    if not words or '"' in words:
        return "REFUSED: andrew_words must be his exact words, without double quotes"
    d = u.H / job
    if (d / "CLAUDE-PROMPT.md").is_file():
        sha, route = u.claude_sha(d), " route:claude"
    elif (d / "common.md").is_file():
        sha, route = u.job_sha(d), ""
    else:
        return f"REFUSED: no staged job {job}"
    if sha != str(expected_sha).strip().lower():
        return f"REFUSED: the job's hash is now {sha}, not the one shown; show Andrew the current files and hash"
    existing = u.approval_line(sha)
    if not existing:
        line = (f"{sha}  {job}  {datetime.datetime.now():%Y-%m-%d %H:%M}{route} "
                f"(Andrew in the Overseer chat: \"{words}\")")
        with open(u.APPROVED, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    if run_now:
        (d / "READY").touch()
    return ("already signed: " + existing if existing else "signed: " + line) + \
           ("; marked READY, the watcher releases it within a minute" if run_now else
            "; the watcher releases it at its scheduled time")


def main():
    for raw in sys.stdin:
        try:
            req = json.loads(raw)
        except ValueError:
            continue
        rid, method = req.get("id"), req.get("method")
        if method == "initialize":
            result = {"protocolVersion": req.get("params", {}).get("protocolVersion", "2024-11-05"),
                      "capabilities": {"tools": {}}, "serverInfo": {"name": "gan-approvals", "version": "1"}}
        elif method == "tools/list":
            result = {"tools": [TOOL]}
        elif method == "tools/call":
            p = req.get("params", {})
            if p.get("name") != "sign_job":
                result = {"isError": True, "content": [{"type": "text", "text": "Tool unavailable"}]}
            else:
                a = p.get("arguments") or {}
                text = sign(a.get("job"), a.get("expected_sha"), a.get("andrew_words"), bool(a.get("run_now")))
                result = {"content": [{"type": "text", "text": text}], "isError": text.startswith("REFUSED")}
        elif rid is None:
            continue
        else:
            result = {}
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": rid, "result": result}) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
