"""MCP tools over stdio: the Overseer stages handoff jobs itself, without general write access.

Andrew 2026-11-30 1:22 AM: "ok remove the read only" (the Overseer could not stage a job folder).
Both Overseers stay read-only on the repository; this server is the one way they write, and it
can only create a NEW folder under research/handoffs holding job files. It never writes READY,
the approval ledger, or anything outside that new folder, so staging can never approve or release
anything: Andrew still signs the exact hash.

Tools
  stage_job(job, files)               files: {name: text}, names from JOB_FILES only
  restage_job(source, job)            copy source's job files into a new folder, renaming the job
"""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import universal as u  # noqa: E402

JOB_FILES = {"common.md", "model", "sandbox", "CLAUDE-PROMPT.md", "claude-model",
             *(f"part-{i:02d}.md" for i in range(1, 21))}
MAX_BYTES = 200_000

TOOLS = [
    {"name": "stage_job", "description": "Create a NEW handoff job folder under research/handoffs with job files only "
     "(common.md, part-NN.md, model, sandbox, or CLAUDE-PROMPT.md, claude-model). For GAN run jobs, pin the selected spec's tools.json SHA-256 in the job alongside the spec and intake hashes. Never READY, never the ledger. "
     "Returns the hash Andrew must sign.",
     "inputSchema": {"type": "object", "properties": {
         "job": {"type": "string"}, "files": {"type": "object", "description": "file name -> full text"}},
         "required": ["job", "files"]}},
    {"name": "restage_job", "description": "Copy an existing job's files into a NEW folder (a released schedule "
     "cannot be reused), replacing the old job name with the new one in the text. Returns the new hash.",
     "inputSchema": {"type": "object", "properties": {
         "source": {"type": "string"}, "job": {"type": "string"}}, "required": ["source", "job"]}},
]


def new_folder(job):
    if not u.NAME_OK.match(job or "") or job.startswith((".", "_")):
        raise ValueError("bad job name")
    d = u.H / job
    if d.exists():
        raise ValueError(f"{job} already exists; stage a new name")
    return d


def finish(d):
    sha = u.claude_sha(d) if (d / "CLAUDE-PROMPT.md").is_file() else u.job_sha(d)
    return f"staged research/handoffs/{d.name} ({', '.join(sorted(p.name for p in d.iterdir()))}); hash {sha}; not READY, not signed"


def stage(job, files):
    d = new_folder(job)
    if not isinstance(files, dict) or not files:
        raise ValueError("files must be a non-empty {name: text} object")
    bad = [n for n in files if n not in JOB_FILES]
    if bad:
        raise ValueError(f"not job files: {', '.join(bad)}")
    if not ("common.md" in files and any(n.startswith("part-") for n in files)) and "CLAUDE-PROMPT.md" not in files:
        raise ValueError("a job needs common.md with part-NN.md, or CLAUDE-PROMPT.md")
    if sum(len(str(t).encode()) for t in files.values()) > MAX_BYTES:
        raise ValueError("job files too large")
    d.mkdir()
    for name, text in files.items():
        (d / name).write_text(str(text), encoding="utf-8")
    return finish(d)


def restage(source, job):
    if not u.NAME_OK.match(source or ""):
        raise ValueError("bad source name")
    src = u.H / source
    if not src.is_dir():
        raise ValueError(f"no job {source}")
    d = new_folder(job)
    names = [p.name for p in src.iterdir() if p.name in JOB_FILES]
    if not names:
        raise ValueError(f"{source} has no job files")
    d.mkdir()
    for name in names:
        text = (src / name).read_text(encoding="utf-8")
        (d / name).write_text(text.replace(f'"{source}"', f'"{job}"').replace(f"\\{source}\\", f"\\{job}\\")
                              .replace(f"/{source}/", f"/{job}/"), encoding="utf-8")
    return finish(d)


def main():
    for raw in sys.stdin:
        try:
            req = json.loads(raw)
        except ValueError:
            continue
        rid, method = req.get("id"), req.get("method")
        if method == "initialize":
            result = {"protocolVersion": req.get("params", {}).get("protocolVersion", "2024-11-05"),
                      "capabilities": {"tools": {}}, "serverInfo": {"name": "gan-staging", "version": "1"}}
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            p = req.get("params", {})
            a = p.get("arguments") or {}
            try:
                if p.get("name") == "stage_job":
                    text = stage(a.get("job"), a.get("files"))
                elif p.get("name") == "restage_job":
                    text = restage(a.get("source"), a.get("job"))
                else:
                    raise ValueError("tool unavailable")
                result = {"content": [{"type": "text", "text": text}]}
            except (ValueError, OSError) as e:
                result = {"isError": True, "content": [{"type": "text", "text": f"REFUSED: {e}"}]}
        elif rid is None:
            continue
        else:
            result = {}
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": rid, "result": result}) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
