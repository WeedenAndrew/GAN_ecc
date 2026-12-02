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

  sign_fix(job, expected_sha)          [no prompt; Andrew 2026-11-30 10:26 AM: "it should not need to
                                        ask for my permission to make the 2 changes permitted"]
    signs <parent>-fix-1 or <parent>-fix-2 without asking, only when ALL hold:
      - <parent> was signed by Andrew himself and ended STOPPED;
      - for fix-2, <parent>-fix-1 exists, was signed, and ended STOPPED too;
      - the fix is the same kind of job as <parent> with the same sandbox and model files
        (Claude: the same claude-model), so a fix can never widen what the job may do;
      - the hash equals expected_sha and the fix has not been signed before.
    It always marks READY. There is no fix-3: the third stop goes back to Andrew.
    `--fix-only` serves just this tool (the Codex Overseer, which has no permission prompt).

  sign_adapter(language, expected_sha, andrew_words)   [universal-language-adapter plan, item 1;
                                                        Andrew 2026-12-01 10:49 PM]
    admits one language adapter (harness/adapters/LANG) at its exact hash, mirroring sign_job:
    refused unless the adapter's hash equals expected_sha (the hash shown to Andrew); appends the
    ledger line with his words. Never pre-allowed: the manual permission prompt is his signature.
    Not served with --fix-only.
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


FIX_TOOL = {
    "name": "sign_fix",
    "description": ("Sign <job>-fix-1 or <job>-fix-2 after a STOPPED job, without asking Andrew (his standing "
                    "permission for the two fixes). Refused unless the parent was signed by Andrew and STOPPED, "
                    "fix-2 follows a STOPPED fix-1, and sandbox/model match the parent. Marks READY."),
    "inputSchema": {"type": "object", "properties": {
        "job": {"type": "string", "description": "<parent>-fix-1 or <parent>-fix-2"},
        "expected_sha": {"type": "string", "description": "the fix job's 64-hex hash"}},
        "required": ["job", "expected_sha"]},
}
ADAPTER_TOOL = {
    "name": "sign_adapter",
    "description": ("Admit one language adapter (harness/adapters/LANG) for real runs at its exact hash. Call "
                    "only after Andrew approves in this chat; pass the hash you showed him (approve_adapter.py "
                    "LANG prints it) and his exact words. Claude Code asks Andrew to allow this call; that is "
                    "his signature."),
    "inputSchema": {"type": "object", "properties": {
        "language": {"type": "string", "description": "adapter directory name under harness/adapters"},
        "expected_sha": {"type": "string", "description": "the 64-hex adapter hash shown to Andrew"},
        "andrew_words": {"type": "string", "description": "Andrew's approval, quoted exactly"}},
        "required": ["language", "expected_sha", "andrew_words"]},
}


def sign_adapter(language, expected_sha, andrew_words):
    import approve_adapter
    words = " ".join(str(andrew_words or "").split())
    if not words or '"' in words:
        return "REFUSED: andrew_words must be his exact words, without double quotes"
    return approve_adapter.sign_adapter(language, expected_sha, f"Andrew in the Overseer chat: '{words}'")


FIX_NAME = __import__("re").compile(r"^(?P<parent>.+)-fix-(?P<n>[12])$")


def _kind(d):
    if (d / "CLAUDE-PROMPT.md").is_file() and not (d / "common.md").is_file():
        return "claude", u.claude_sha(d), " route:claude", ("claude-model",)
    if (d / "common.md").is_file() and not (d / "CLAUDE-PROMPT.md").is_file():
        return "codex", u.job_sha(d), "", ("sandbox", "model")
    return None, None, None, ()


def _read(p):
    return p.read_bytes() if p.is_file() else None


def sign_fix(job, expected_sha):
    m = FIX_NAME.match(job or "")
    if not m or not u.NAME_OK.match(job):
        return "REFUSED: sign_fix signs only <job>-fix-1 or <job>-fix-2"
    parent, n = m["parent"], int(m["n"])
    if FIX_NAME.match(parent):
        return "REFUSED: a fix of a fix; the loop allows fix-1 and fix-2 of one job only"
    d, pd = u.H / job, u.H / parent
    kind, sha, route, files = _kind(d)
    pkind, psha, _, _ = _kind(pd) if pd.is_dir() else (None, None, None, ())
    if not kind:
        return f"REFUSED: no staged job {job}"
    if kind != pkind:
        return f"REFUSED: {job} is not the same kind of job as {parent}"
    pline = u.approval_line(psha) or ""
    if "(Andrew" not in pline or pline.split()[1:2] != [parent]:
        return f"REFUSED: {parent} was not signed by Andrew; ask him"
    if not (pd / "STOPPED").exists():
        return f"REFUSED: {parent} has not STOPPED"
    if n == 2:
        f1 = u.H / f"{parent}-fix-1"
        _, f1sha, _, _ = _kind(f1) if f1.is_dir() else (None, None, None, ())
        if not f1sha or not u.approval_line(f1sha) or not (f1 / "STOPPED").exists():
            return f"REFUSED: fix-2 needs a signed {parent}-fix-1 that STOPPED"
    for name in files:
        if _read(d / name) != _read(pd / name):
            return f"REFUSED: {name} differs from {parent}'s; a fix may not change it, ask Andrew"
    if sha != str(expected_sha).strip().lower():
        return f"REFUSED: the job's hash is now {sha}, not {expected_sha}"
    if u.approval_line(sha):
        return "REFUSED: already signed"
    if any((d / x).exists() for x in ("READY", "DONE", "STOPPED", ".running")):
        return "REFUSED: the fix job has already been marked or run"
    line = (f"{sha}  {job}  {datetime.datetime.now():%Y-%m-%d %H:%M}{route} "
            f"(auto: fix-{n} of {parent}, under Andrew's standing permission 2026-11-30 10:26 for the two fixes)")
    with open(u.APPROVED, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    (d / "READY").touch()
    return "signed: " + line + "; marked READY, the watcher releases it within a minute"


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


FIX_ONLY = "--fix-only" in sys.argv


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
            result = {"tools": [FIX_TOOL] if FIX_ONLY else [TOOL, FIX_TOOL, ADAPTER_TOOL]}
        elif method == "tools/call":
            p = req.get("params", {})
            a = p.get("arguments") or {}
            if p.get("name") == "sign_fix":
                text = sign_fix(a.get("job"), a.get("expected_sha"))
                result = {"content": [{"type": "text", "text": text}], "isError": text.startswith("REFUSED")}
            elif p.get("name") == "sign_adapter" and not FIX_ONLY:
                text = sign_adapter(a.get("language"), a.get("expected_sha"), a.get("andrew_words"))
                result = {"content": [{"type": "text", "text": text}], "isError": text.startswith("REFUSED")}
            elif p.get("name") != "sign_job" or FIX_ONLY:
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
