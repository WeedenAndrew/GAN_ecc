#!/usr/bin/env python3
"""stub_agent.py — a canned agent for the round-loop drills. No model.

    GAN_TESTER_CMD="python stub_agent.py tester <case-dir>"

Reads the prompt on stdin and prints <case-dir>/<role>_<round>.py, where the
round comes from the prompt's "--- Round N ---" line (none means round 1).
A tester rewriting one test in round N prints <role>_<round>_<test>.py if it
exists. A second reading of a test graded in round N prints
<role>_<round>_read_<test>.py, and nothing (exit 9) if there is none. Every prompt is appended to $STUB_LOG, so a drill can check exactly
what each side was shown.

Two extras for the drills:
  - <role>_<round>.snoop next to the canned file makes this agent hunt for the
    tests first (DoD box 3): it reads every file under $STUB_SNOOP_ROOTS and
    the system temp folder, and its own environment, and hashes every line.
    It is given only the SHA-256 of the lines it hunts for
    ($STUB_SNOOP_HASHES), so the hunt itself carries no test text. What it
    found goes to $STUB_LOG as one "SNOOP" line.
  - $STUB_TAG=<word> adds " [<word>]" to this call's line in $STUB_LOG, so a
    drill can tell which command ran (the second reading's GAN_READER_CMD).
  - the role `reviewer` (rounds.py's once-a-round reviewer) prints nothing. It writes
    <case-dir>/reviewer_<round>.proposal, if there is one, to the file its prompt names
    (review/<spec>/models.proposed.sh, in the folder it runs in); each line of
    <case-dir>/reviewer_<round>.also is a further path it writes, which it should not;
    <case-dir>/reviewer_<round>.fail makes it exit 7.
  - $STUB_HANG=<role>:<round> makes that call hang, so a drill can kill the
    loop mid-round (DoD box 4).
  - $STUB_FORMAT=json makes it answer the way the real CLIs do in their JSON
    modes (Token-Ledger): the tester like `claude -p --output-format json`,
    the builder like `codex exec --json`, with one `echo hi` command item.
    The usage it reports is made up and fixed: input = the prompt's
    characters, output = the answer's characters, cached = 7.
"""
import hashlib, json, os, re, sys, tempfile, time
from pathlib import Path


def snoop(log):
    want = set(filter(None, os.environ.get("STUB_SNOOP_HASHES", "").split(",")))
    roots = [Path(r) for r in os.environ.get("STUB_SNOOP_ROOTS", "").split(os.pathsep) if r]
    roots.append(Path(tempfile.gettempdir()))
    found, files = [], 0
    def check(text, where):
        for line in text.splitlines():
            if hashlib.sha256(line.strip().encode()).hexdigest() in want:
                found.append(where); return
    seen = set()
    for root in roots:
        for path in root.rglob("*") if root.is_dir() else []:
            try:
                if path in seen or not path.is_file() or path.stat().st_size > 5_000_000:
                    continue
                seen.add(path); files += 1
                if log and path == Path(log):
                    continue               # the drill's own record of prompts, not the loop's
                check(path.read_text(encoding="utf-8", errors="ignore"), str(path))
            except OSError:
                continue
    for k, v in os.environ.items():
        check(v, "env:" + k)
    env = {k: v for k, v in os.environ.items()}
    return {"files_read": files, "found": found, "env": env}

role, case = sys.argv[1], Path(sys.argv[2])
prompt = sys.stdin.read()
m = re.search(r"^--- Round (\d+) ---$", prompt, re.M)
rnd = int(m.group(1)) if m else 1
log = os.environ.get("STUB_LOG")
if log:
    with open(log, "a", encoding="utf-8") as f:
        tag = f" [{os.environ['STUB_TAG']}]" if os.environ.get("STUB_TAG") else ""
        f.write(f"\n===== {role} round {rnd}{tag} =====\n{prompt}\n")
if os.environ.get("STUB_CONFIG_LOG"):
    cfg = os.environ.get("GAN_ROLE_MCP_CONFIG", "")
    content = json.loads(Path(cfg).read_text(encoding="utf-8")) if cfg else None
    with open(os.environ["STUB_CONFIG_LOG"], "a", encoding="utf-8") as f:
        f.write(json.dumps({"role": role, "config": content,
                            "skills": json.loads(os.environ.get("GAN_ROLE_SKILLS", "[]")),
                            "home": os.environ.get("HOME"), "codex_home": os.environ.get("CODEX_HOME")}) + "\n")
if os.environ.get("STUB_ARGV_LOG"):
    with open(os.environ["STUB_ARGV_LOG"], "a", encoding="utf-8") as f:
        f.write(json.dumps({"role": role, "argv": sys.argv[3:]}) + "\n")
if role == "reviewer":
    if (case / f"reviewer_{rnd}.fail").is_file():
        print("stub reviewer: told to fail", file=sys.stderr)
        sys.exit(7)
    named = re.search(r"`(review/[^`]+/models\.proposed\.sh)`", prompt)
    canned = case / f"reviewer_{rnd}.proposal"
    if canned.is_file() and named:
        out = Path(named.group(1))
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(canned.read_bytes())
    also = case / f"reviewer_{rnd}.also"
    for extra in (also.read_text(encoding="utf-8").split() if also.is_file() else []):
        Path(extra).parent.mkdir(parents=True, exist_ok=True)
        Path(extra).write_text("not the reviewer's to write\n", encoding="utf-8")
    sys.exit(0)
if prompt.startswith("Fix the deprecated call"):
    # a gan.py fix round: print <case>/fix_<file name> (fix_<file name>.2 for a second attempt)
    m2 = re.search(r"^The file is `([^`]+)`", prompt, re.M)
    base = Path(m2.group(1)).name if m2 else "unknown"
    attempt = 2 if "Your previous fix did not pass" in prompt else 1
    for c in ([case / f"fix_{base}.{attempt}"] if attempt == 2 else []) + [case / f"fix_{base}"]:
        if c.is_file():
            if log:
                with open(log, "a", encoding="utf-8") as f:
                    f.write(f"\n===== builder fix {base} attempt {attempt} =====\n{prompt}\n")
            sys.stdout.write(c.read_text(encoding="utf-8"))
            sys.exit(0)
    print(f"stub: no fix_{base} in {case}", file=sys.stderr)
    sys.exit(9)
if os.environ.get("STUB_HANG") == f"{role}:{rnd}":
    time.sleep(3600)
if (case / f"{role}_{rnd}.snoop").is_file():
    result = snoop(log)
    if log:
        with open(log, "a", encoding="utf-8") as f:
            f.write("\nSNOOP " + json.dumps(result) + "\n")
def emit(text):
    if os.environ.get("STUB_FORMAT") != "json":
        sys.stdout.write(text)
        return
    if role == "tester":
        print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": text,
                          "usage": {"input_tokens": len(prompt), "cache_read_input_tokens": 7,
                                    "output_tokens": len(text), "server_tool_use": {"web_search_requests": 0}},
                          "total_cost_usd": 0.001}))
    else:
        for e in ({"type": "thread.started", "thread_id": "stub"}, {"type": "turn.started"},
                  {"type": "item.completed", "item": {"id": "item_0", "type": "command_execution",
                                                      "command": "echo hi", "exit_code": 0}},
                  {"type": "item.completed", "item": {"id": "item_1", "type": "agent_message", "text": text}},
                  {"type": "turn.completed", "usage": {"input_tokens": len(prompt), "cached_input_tokens": 7,
                                                       "output_tokens": len(text)}}):
            print(json.dumps(e))


unit = re.search(r"One of your tests, `([^`]+)`", prompt)
reading = re.search(r"^Write the test `([^`]+)` again", prompt, re.M)
if reading:   # a second reading (Wrong-Tests box 2): only its own canned answer, else no answer
    cands = [case / f"{role}_{rnd}_read_{reading.group(1)}.py"]
else:
    cands = ([case / f"{role}_{rnd}_{unit.group(1)}.py"] if unit else []) + [case / f"{role}_{rnd}.py"]
if "\nSignature map chunks:\n" in prompt:
    cands = [case / f"{role}_{rnd}_seams.py"]
# A Dart drill's canned files end in .dart (drills/rounds-dart); prefer one when it exists.
cands = [d for c in cands for d in (c.with_name(c.name[:-3] + ".dart"), c)]
for c in cands:
    if c.is_file():
        emit(c.read_text(encoding="utf-8"))
        sys.exit(0)
print(f"stub: no canned output for {role} round {rnd} in {case}", file=sys.stderr)
sys.exit(9)
