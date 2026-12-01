"""MCP tools over stdio: the Overseer stages handoff jobs itself, without general write access.

Andrew 2026-11-30 1:22 AM: "ok remove the read only" (the Overseer could not stage a job folder).
Both Overseers stay read-only on the repository; this server is the one way they write, and it
can only create a NEW folder under research/handoffs holding job files. It never writes READY,
the approval ledger, or anything outside that new folder, so staging can never approve or release
anything: Andrew still signs the exact hash.

Tools
  stage_job(job, files)               files: {name: text}, names from JOB_FILES only
  restage_job(source, job)            copy source's job files into a new folder, renaming the job
  affirm_tools(spec, builder, tester, builder_note?, tester_note?)
                                      write harness/specs/<spec>/tools.json from the Overseer's
                                      affirmed subset of tools.candidates.json (harness/tools_affirm.py;
                                      Andrew 2026-12-01 12:51 AM).
  save_solution(job, problem, solution, sources)
                                      after a DONE: chunk what worked into gan-solutions
                                      (watcher/solution_memory.py); writes no file.
  write_path_forward(job, text)       research/handoffs/<job>/path-forward.md only (.md, <= 6,000
                                      chars, inside that existing folder, never a job file).
"""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import universal as u  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "harness"))
import tools_affirm  # noqa: E402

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
    {"name": "affirm_tools", "description": "Affirm, per role, which tools from harness/specs/<spec>/tools.candidates.json "
     "(written by the tools-scan check) pass through to the builder and tester; writes tools.json with that subset only. "
     "Each item is {name, why}: why (at most 200 chars) names the part of the spec or task the tool helps with. "
     "Refuses non-candidates, an empty why, tool-finding skills, and any filesystem, shell or git server or config "
     "naming a run, impl or tests path. Empty lists are fine. Optional builder_note / tester_note: "
     "{text (at most 1,500 chars, with source URLs), research_run: research/runs/<folder>} from a fail-<job>-<n> "
     "research map; the tester's note carries spec-level facts only. Then run spec-hashes and pin tools.json.",
     "inputSchema": {"type": "object", "properties": {
         "spec": {"type": "string"},
         "builder": {"type": "array", "items": {"type": "object", "properties": {
             "name": {"type": "string"}, "why": {"type": "string"}}, "required": ["name", "why"]}},
         "tester": {"type": "array", "items": {"type": "object", "properties": {
             "name": {"type": "string"}, "why": {"type": "string"}}, "required": ["name", "why"]}},
         "builder_note": {"type": "object", "properties": {"text": {"type": "string"}, "research_run": {"type": "string"}}},
         "tester_note": {"type": "object", "properties": {"text": {"type": "string"}, "research_run": {"type": "string"}}}},
         "required": ["spec", "builder", "tester"]}},
    {"name": "save_solution", "description": "After a DONE that followed a fix or research: save what worked so find_solution "
     "can retrieve it. problem at most 1,000 chars, solution at most 4,000, sources a list of URLs or repo paths. "
     "Refused unless the job (or a <job>-fix-N) has a DONE marker, and refused for any test body or expected value. "
     "Chunked (~800 chars, sha256 each) into gan-solutions, 7-day sliding window, cold-saved by value on eviction.",
     "inputSchema": {"type": "object", "properties": {
         "job": {"type": "string"}, "problem": {"type": "string"}, "solution": {"type": "string"},
         "sources": {"type": "array", "items": {"type": "string"}}}, "required": ["job", "problem", "solution", "sources"]}},
    {"name": "write_path_forward", "description": "When the fail-<job>-2 map lands: write research/handoffs/<job>/path-forward.md "
     "(job is the stopped fix, e.g. <job>-fix-1): the likely cause with evidence, two or three options ranked, the "
     "recommended one. Markdown only, at most 6,000 chars, inside that existing job folder; never a job file.",
     "inputSchema": {"type": "object", "properties": {
         "job": {"type": "string"}, "text": {"type": "string"}}, "required": ["job", "text"]}},
]
PATH_FORWARD_MAX = 6000


def path_forward(job, text, name="path-forward.md"):
    """The one file the Overseer writes into an existing job folder (2026-12-01, the second-run rule)."""
    if not u.NAME_OK.match(job or "") or job.startswith((".", "_")):
        raise ValueError("bad job name")
    folder = (u.H / job).resolve()
    if folder.parent != u.H.resolve() or not folder.is_dir():
        raise ValueError(f"no job folder research/handoffs/{job}")
    if not isinstance(name, str) or not name.endswith(".md") or name in JOB_FILES:
        raise ValueError("write_path_forward writes a .md file that is not a job file")
    target = (folder / name).resolve()
    if target.parent != folder:
        raise ValueError("the path is outside that job's folder")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text is empty")
    if len(text) > PATH_FORWARD_MAX:
        raise ValueError(f"text is {len(text)} chars; at most {PATH_FORWARD_MAX}")
    leak = tools_affirm.leaks_tests(text)
    if leak:
        raise ValueError(f"refused: {leak}")
    target.write_text(text, encoding="utf-8")
    return f"wrote research/handoffs/{job}/{name} ({len(text)} chars)"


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


CHANGED = None  # called after a write to the cache; set only when run as the server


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
                elif p.get("name") == "affirm_tools":
                    text = json.dumps(tools_affirm.affirm(a.get("spec"), a.get("builder"), a.get("tester"),
                                                          a.get("builder_note"), a.get("tester_note")))
                elif p.get("name") == "save_solution":
                    import solution_memory
                    text = json.dumps(solution_memory.live().save(a.get("job"), a.get("problem"),
                                                                  a.get("solution"), a.get("sources")))
                    if CHANGED:
                        CHANGED()  # returns at once; the cache snapshot runs on its own thread
                elif p.get("name") == "write_path_forward":
                    text = path_forward(a.get("job"), a.get("text"))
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
    try:
        import cache_snapshot
        CHANGED = cache_snapshot.request_snapshot
    except Exception as error:  # staging works without the snapshot
        print(f"cache snapshot unavailable: {error}", file=sys.stderr)
    main()
