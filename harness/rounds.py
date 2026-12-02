#!/usr/bin/env python3
"""rounds.py — v1: the GAN_ecc round loop on LangGraph's Functional API.

    harness/rounds.sh specs/<name>          (the wrapper sets the agent commands)

Round 1 is exactly a v0 run (same prompts as run.sh); its result is recorded
before any feedback flows. After that (BUILD-V1.md, harness/AGENTS.md § v1):

  - a test that has passed is frozen: never regenerated, deleted or edited;
  - a behaviour failure regenerates the CODE, never the test;
  - the builder sees failing test names, exception types and hand-written
    assertion messages, never a test;
  - a tester-fault contract failure regenerates only that one test, from the
    spec, told only which name it invented;
  - a spec-fault contract failure halts;
  - at a sign-off Andrew may answer `test <names>` instead of `y`: he has read
    those failing behaviour tests and judged them wrong. Only those tests are
    rewritten, from the spec alone, told only that they were judged wrong, and
    the builder is not fed their failures. Logged as his decision (the rule-2
    exception signed with Overseer's DoD, harness/AGENTS.md).

Between rounds the run pauses for Andrew's sign-off (LangGraph `interrupt()`),
and blocks until he answers. It stops at PASS, HALT, STALL or CAP (5 rounds).

Each agent call is a LangGraph `@task` that runs the agent's CLI as a
subprocess, in an empty directory, with the prompt on stdin. A finished task
is not run again when the loop resumes from a sign-off. The checkpointer is
in memory: nothing the tester wrote is persisted while a round is open.
On disk, a round's tests exist only while it is being graded, when no agent
is running. They are removed before the next agent starts.

At the end of each round the state is saved to custom_Database
(state_store.py), sealed (sealed.py): the tests and code are encrypted with a
key kept in the OS credential store. `--resume` reads it back and restarts
the round that was in progress, from that round's sign-off.

    harness/rounds.sh specs/<name> --resume   (after a crash)

Exit: 0 PASS · 2 usage/spec refused/cannot resume · 3 agent failure ·
      5 HALT · 6 STALL · 7 CAP · 8 stopped at a sign-off.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.func import entrypoint, task
from langgraph.types import Command, interrupt

HERE = Path(__file__).resolve().parent
# LangGraph ships with LangSmith tracing, which uploads every task's inputs and
# outputs (the tests among them) to LangSmith's servers when LANGSMITH_TRACING
# is set. Never, here: force it off whatever the user's environment says.
os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGCHAIN_TRACING_V2"] = "false"
sys.path.insert(0, str(HERE))
import agent_run  # noqa: E402
import adapter_grade  # noqa: E402
import ifc_check  # noqa: E402
import ledger  # noqa: E402
import ratchet  # noqa: E402
import dart_grade  # noqa: E402
import reviewer  # noqa: E402
import sealed  # noqa: E402
import state_store as STORE  # noqa: E402
import tandem  # noqa: E402
import target  # noqa: E402
import edit_spec  # noqa: E402
import edit_rounds  # noqa: E402
import edit_slice  # noqa: E402
import scanners  # noqa: E402
import tools_affirm  # noqa: E402

EXIT = {"PASS": 0, "AGENT": 3, "HALT": 5, "STALL": 6, "CAP": 7, "STOPPED": 8}

SAY_PREFIX = "   "


def say(text: str = "") -> None:
    for line in text.splitlines() or [""]:
        print(SAY_PREFIX + line, flush=True)


def banner(text: str) -> None:
    print(f"\n\033[1m== {text} ==\033[0m", flush=True)


def strip_fences(code: str) -> str:
    # Agents wrap code in ```python fences even when told not to (run.sh does the same).
    return "\n".join(l for l in code.splitlines() if not l.lstrip().startswith("```")) + "\n"


# --- prompts ------------------------------------------------------------------------
# Round 1's two prompts are run.sh's, word for word: round 1 is a v0 run.

# The spec's language and optional feature adapter, selected before any agent runs.
# Set once per spec in run_spec(); every prompt, file name and grading step follows it.
LANG = "python"
FEATURE = None
EDIT_MODE = False
# GAN_SCANNERS=1: each role's tools note from skills-scanner and mcp-scanner (and the
# codebase-chunker's relevant symbols for the builder), set once per spec in run_spec().
# Off by default, so a run without it is exactly the Goblin-Flip baseline's loop.
PREFLIGHT = {"builder": "", "tester": ""}
DART_HOUSE = ("House rules: pure Dart only. Use no infrastructure: no files, network, databases, "
              "timers that outlive a call, or platform channels.")
# Python wording -> Dart wording. Applied to every prompt in call_agent(), so each prompt
# function stays one text and the information budget is the same in both languages.
_DART_WORDS = [
    ("Write pytest tests for the specification below.\nPrint ONLY Python code.",
     "Write Dart tests with package:test for the specification below: one `void main()` holding only "
     "top-level `test('<name>', () { ... });` calls, every name unique and a plain string literal, no group().\n"
     "Print ONLY Dart code."),
    ("Import exactly the module path and names given in the Contract section.",
     "Import the library exactly as the Contract gives it (package:feature/feature.dart) and package:test/test.dart."),
    ("Implement the specification below.\nPrint ONLY Python code.",
     "Implement the specification below in pure Dart: no Flutter, dart:io, network or file access.\n"
     "Print ONLY Dart code."),
    ("one pytest function with exactly that name", "one top-level `test(...)` call with exactly that name"),
    ("Put any imports and any helper it needs inside the function body.",
     "Use only the file's imports (package:feature/feature.dart, package:test/test.dart); put any helper it "
     "needs inside the test's closure."),
    ("Put any imports inside the function body.",
     "Use only the file's imports (package:feature/feature.dart, package:test/test.dart)."),
    ("Print ONLY that one function.", "Print ONLY that one test call."),
    ("Print the whole corrected module.", "Print the whole corrected library file."),
]


def in_language(prompt: str) -> str:
    if FEATURE:
        for template, role in (("Write pytest tests for the specification below.", "tester"),
                               ("Implement the specification below.", "builder")):
            if prompt.startswith(template):
                prompt = FEATURE.prompt(role) + prompt[len(template):]
                break
        return prompt.replace("Print ONLY Python code.", f"Print ONLY {FEATURE.name} code.", 1)
    if LANG != "dart":
        return prompt
    for a, b in _DART_WORDS:
        prompt = prompt.replace(a, b)
    if EDIT_MODE:
        prompt = prompt.replace("(package:feature/feature.dart)", "(using the Contract's package URI)")
        prompt = prompt.replace("package:feature/feature.dart, package:test/test.dart", "the Contract's libraries and package:test/test.dart")
    return prompt


def _toml_value(value) -> str:
    """A small TOML literal encoder for table-pinned Codex MCP settings."""
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(x) for x in value) + "]"
    if isinstance(value, dict):
        parts = []
        for key, item in value.items():
            if item is not None:
                parts.append(json.dumps(str(key)) + " = " + _toml_value(item))
        return "{ " + ", ".join(parts) + " }"
    raise ValueError(f"unsupported MCP config value: {type(value).__name__}")


def tfile() -> str:
    if FEATURE:
        return Path(FEATURE.test).name
    return "feature_test.dart" if LANG == "dart" else "test_feature.py"


def ifile() -> str:
    if FEATURE:
        return Path(FEATURE.implementation).name
    return "feature.dart" if LANG == "dart" else "feature.py"


def tests_prompt(house: str, spec: str) -> str:
    return ("Write pytest tests for the specification below.\n"
            "Print ONLY Python code. No prose, no markdown fences, no explanation.\n"
            "Import exactly the module path and names given in the Contract section.\n\n"
            f"{house}\n\n{spec}")


def build_prompt(house: str, spec: str) -> str:
    return ("Implement the specification below.\n"
            "Print ONLY Python code. No prose, no markdown fences, no explanation.\n"
            "Use exactly the module path, names and signatures in the Contract section.\n\n"
            f"{house}\n\n{spec}")


def fix_prompt(house: str, spec: str, rnd: int, prev_impl: str, feedback: list[dict], ifc: str | None) -> str:
    lines = [build_prompt(house, spec), "", f"--- Round {rnd} ---"]
    if ifc:
        lines += ["Your previous implementation was blocked by the infrastructure gate (rule 29):", ifc, ""]
    if feedback:
        lines.append("Your previous implementation failed these checks. You see each check's name, "
                     "its exception type, and the message its author wrote, if any. You never see the tests.")
        for f in feedback:
            msg = f' - "{f["message"]}"' if f["message"] else ""
            lines.append(f"- {f['name']} - {f['type']}{msg}")
        lines.append("")
    lines += ["Your previous implementation:", prev_impl.rstrip(), "",
              "Print the whole corrected module. Keep everything that already works."]
    return "\n".join(lines)


def rewrite_prompt(house: str, spec: str, rnd: int, unit: str, invented: str) -> str:
    return (f"{tests_prompt(house, spec)}\n\n--- Round {rnd} ---\n"
            f"One of your tests, `{unit}`, used the name `{invented}`, which the Contract does not declare.\n"
            f"Write a replacement for `{unit}` only: one pytest function with exactly that name, testing what "
            f"its name says, using only names the Contract declares. Put any imports inside the function body.\n"
            f"Print ONLY that one function.")


def own_code_prompt(house: str, spec: str, rnd: int, unit: str) -> str:
    """The test file's own code raised the error (Wrong-Tests box 1). The tester
    is told only that the test could not run: no cause, no failure text, no
    helper name, so the information budget (AGENTS.md rule 3) is unchanged."""
    return (f"{tests_prompt(house, spec)}\n\n--- Round {rnd} ---\n"
            f"One of your tests, `{unit}`, could not run.\n"
            f"Write a replacement for `{unit}` only: one pytest function with exactly that name, testing what "
            f"its name says, from the spec alone, using only names the Contract declares. Put any imports and "
            f"any helper it needs inside the function body.\n"
            f"Print ONLY that one function.")


def reading_prompt(house: str, spec: str, rnd: int, unit: str) -> str:
    """The second, independent reading (Wrong-Tests box 2): a fresh tester call
    gets the spec and the test's name, as the human path does, and nothing about
    the failure, the first test or the code."""
    return (f"{tests_prompt(house, spec)}\n\n--- Round {rnd} ---\n"
            f"Write the test `{unit}` again, from the spec alone: one pytest function with exactly that name, "
            f"testing what its name says, using only names the Contract declares. Check every expected value "
            f"against the spec. Put any imports and any helper it needs inside the function body.\n"
            f"Print ONLY that one function.")


def reader_cmd() -> str:
    """The second reading's command: GAN_READER_CMD, or the tester's command at
    medium effort or higher. 3 of the 4 hand-computed slips in the lean record
    were at low effort (Lean-Agents.md:373-382), so a low effort is raised."""
    explicit = os.environ.get("GAN_READER_CMD")
    if explicit:
        return explicit
    return re.sub(r"--effort\s+(?:low|minimal)\b", "--effort medium", os.environ["GAN_TESTER_CMD"])


def tester_ticket() -> dict:
    """Which tester wrote the tests (Wrong-Tests box 3): its ticket, as rounds.sh set it
    (lean, baseline, or given: a command passed in, as the drills do), and its effort,
    read from its command. Recorded with every wrong test, for box 4's comparison."""
    m = re.search(r"--effort\s+(\w+)", os.environ.get("GAN_TESTER_CMD", ""))
    return {"ticket": os.environ.get("GAN_TESTER_TICKET", "given"), "effort": m.group(1) if m else "not set"}


def caught(s: dict, rnd: int, names: list[str], how: str) -> None:
    """Record wrong tests: the name, the round, how it was caught, and the tester's
    ticket and effort. Names only, never a test's source (the information budget)."""
    have = {(w["name"], w["round"]) for w in s.setdefault("wrong_tests", [])}
    for name in names:
        if (name, rnd) not in have:
            s["wrong_tests"].append({"name": name, "round": rnd, "how": how, **tester_ticket()})


def judged_prompt(house: str, spec: str, rnd: int, unit: str) -> str:
    """Andrew read this test and judged it wrong. The tester gets that fact and the
    spec, nothing about how the test failed or what the code did."""
    return (f"{tests_prompt(house, spec)}\n\n--- Round {rnd} ---\n"
            f"One of your tests, `{unit}`, was read by Andrew against the spec and judged wrong.\n"
            f"Write a replacement for `{unit}` only: one pytest function with exactly that name, testing what "
            f"its name says, from the spec alone, using only names the Contract declares. Check every expected "
            f"value against the spec. Put any imports inside the function body.\n"
            f"Print ONLY that one function.")


def judged_units(answer: str, results: list[ratchet.Outcome]) -> tuple[list[str], str]:
    """`test <names>` at a sign-off -> (units, problem). Each name must be a failing
    behaviour test the loop can rewrite: a top-level function, not frozen (it failed)."""
    names = [n for n in re.split(r"[\s,]+", answer.strip()[len("test"):]) if n]
    if not names:
        return [], "`test` needs the names of the tests judged wrong"
    failing = {ratchet.check_name(o): o for o in results if o.kind == "behaviour"}
    bad = [n for n in names if n not in failing]
    if bad:
        return [], f"not failing behaviour tests in this round: {', '.join(bad)}"
    inside = [n for n in names if "." in failing[n].unit or not failing[n].unit]
    if inside:
        return [], f"tests the loop cannot rewrite on their own (in a class, or the whole file): {', '.join(inside)}"
    return sorted(set(names)), ""


def whole_file_prompt(house: str, spec: str, rnd: int, invented: str) -> str:
    return (f"{tests_prompt(house, spec)}\n\n--- Round {rnd} ---\n"
            f"Your test file used the name `{invented}`, which the Contract does not declare, so none of it ran.\n"
            f"Write the whole test file again, using only names the Contract declares.")


def own_code_file_prompt(house: str, spec: str, rnd: int) -> str:
    return (f"{tests_prompt(house, spec)}\n\n--- Round {rnd} ---\n"
            f"Your test file could not run.\n"
            f"Write the whole test file again, from the spec alone, using only names the Contract declares.")


def invented_name(o: ratchet.Outcome) -> str:
    m = re.search(r"`([^`]+)`", o.why)
    return m.group(1) if m else "?"


# --- the tasks: the only places with side effects ------------------------------------------

@task
def call_agent(role: str, prompt: str, rnd: int, call: str, house: str, spec: str, prev_code: str = "",
               reader: bool = False) -> dict:
    """Run one agent's CLI in an empty directory. Prompt on stdin, code on stdout.
    Its environment has none of the loop's variables (sealed.agent_env).
    Returns, beside the output, one ledger row: the prompt's size by part, and
    the CLI's own token report when it gives one (ledger.py). Numbers only."""
    if EDIT_MODE and role == "tester":
        def permitted(names):
            choices = [tests_prompt(house, spec), own_code_file_prompt(house, spec, rnd)]
            for name in names:
                choices += [own_code_prompt(house, spec, rnd, name), reading_prompt(house, spec, rnd, name),
                            judged_prompt(house, spec, rnd, name), whole_file_prompt(house, spec, rnd, name)]
                for invented in names:
                    choices.append(rewrite_prompt(house, spec, rnd, name, invented))
            return choices
        edit_rounds.check_tester(prompt, spec, house, rnd, permitted, language=LANG)
    # The scanners' note goes in after every prompt check, beside the house rules: it names skills
    # and MCP servers (and, for the builder, codebase symbols), never a test or code from this run.
    note = PREFLIGHT.get("tester" if role == "tester" else "builder" if role == "builder" else "", "")
    if note and house and house in prompt:
        table_backed = bool(os.environ.get("GAN_TOOLS_TABLE") and Path(os.environ["GAN_TOOLS_TABLE"]).is_file())
        policy = ("Approved tools table policy: use only the skills and MCP servers listed here. "
                  "Do not search for or install tools.\n\n" if table_backed else "")
        prompt = prompt.replace(house, house + "\n\n" + policy + note, 1)
    prompt = in_language(prompt)
    cmd = reader_cmd() if reader else os.environ["GAN_TESTER_CMD" if role == "tester" else "GAN_BUILDER_CMD"]
    shell = os.environ.get("GAN_BASH", "bash")
    box = tempfile.mkdtemp(prefix=f"gan-{role}-")
    try:
        argv_cmd, env = cmd, sealed.agent_env()
        table_path = Path(os.environ.get("GAN_TOOLS_TABLE", "")) if os.environ.get("GAN_TOOLS_TABLE") else None
        if table_path and table_path.is_file() and role in ("builder", "tester"):
            table = json.loads(table_path.read_text(encoding="utf-8"))
            role_data = table["roles"][role]
            cfg_path = Path(box) / f"{role}-mcp.json"
            cfg_path.write_text(json.dumps({"mcpServers": {m["name"]: m["config"]
                                             for m in role_data["mcp_servers"]}}, indent=2), encoding="utf-8")
            env["GAN_ROLE_MCP_CONFIG"] = str(cfg_path)
            env["GAN_ROLE_SKILLS"] = json.dumps(role_data["skills"])
            if role == "tester":
                args = shlex.split(argv_cmd)
                if "--safe-mode" not in args:
                    argv_cmd += " --safe-mode"
                configs = [args[i + 1] for i, arg in enumerate(args[:-1]) if arg == "--mcp-config"]
                if not configs:
                    argv_cmd += " --mcp-config " + shlex.quote(str(cfg_path))
                if "--strict-mcp-config" not in args:
                    argv_cmd += " --strict-mcp-config"
            else:
                # Keep the account's credentials available through CODEX_HOME while masking its
                # home-level skill directories and config; this call runs with only table skills.
                env["CODEX_HOME"] = env.get("CODEX_HOME") or str(Path.home() / ".codex")
                env["HOME"] = box
                env["USERPROFILE"] = box
                if "--ignore-user-config" not in shlex.split(argv_cmd):
                    argv_cmd += " --ignore-user-config"
                for server in role_data["mcp_servers"]:
                    key = "mcp_servers." + json.dumps(server["name"])
                    cfg = server["config"]
                    for field, value in cfg.items():
                        if value is not None:
                            argv_cmd += " -c " + shlex.quote(key + "." + field + "=" + _toml_value(value))
        rc, stdout, stderr, timed_out = agent_run.run_limited([shell, "-c", argv_cmd], prompt, box, env)
    finally:
        shutil.rmtree(box, ignore_errors=True)
    p = subprocess.CompletedProcess([shell, "-c", cmd], rc, stdout, stderr)
    if timed_out:
        say(f"{role} TIMED OUT after {agent_run.limit()}s (GAN_AGENT_TIMEOUT): its processes were killed; "
            f"this call counts as failed")
    out, usage = ledger.unwrap(p.stdout)
    row = ledger.row(rnd, role, call, prompt, house, spec, prev_code, usage)
    tk = row["tokens"]["total"] if isinstance(row["tokens"], dict) else "?"
    say(f"{role} exit {p.returncode}; output held in memory, not on disk; prompt {row['chars']['total']} chars, "
        f"{tk} tokens; " + ("reported " + ", ".join(f"{k} {v}" for k, v in usage.items()) if usage else "no usage reported"))
    actions = []
    if role == "builder":
        for a in ratchet.codex_actions(p.stderr) + ledger.codex_json_actions(p.stdout):
            if a not in actions:
                actions.append(a)
    for a in actions:
        say(f"WARNING: the builder did more than print code: {a}")
    return {"out": out, "err": p.stderr, "rc": p.returncode, "actions": actions, "ledger": row}


@task
def review(ctx: dict, rnd: int, verdict: str, reason: str, history: list[dict]) -> dict:
    """The reviewer, once per round, after the round's verdict (reviewer.py). It runs like the
    other agents: its CLI in an empty directory, the prompt on stdin, none of the loop's
    variables. It is shown the rounds as counts, names and kinds, never a test or the code.
    Its one output is review/<spec>/models.proposed.sh inside that directory; anything else it
    leaves there, or a proposal that is not in form, is refused. Nothing it writes is applied:
    a proposal in form is kept for Andrew, who applies it with models-apply.sh, or not.
    Whatever happens here, the round goes on. -> the record, its CLI log, and a ledger row."""
    cmd = os.environ["GAN_REVIEWER_CMD"]
    shell = os.environ.get("GAN_BASH", "bash")
    spec_name = Path(ctx["spec"]).parent.name
    prompt = reviewer.prompt(spec_name, rnd, verdict, reason, history, reviewer.pins(), reviewer.used())
    rec: dict = {"ran": True}
    stderr, usage = "", None
    t0 = time.time()
    try:
        pinned_before = reviewer.models_hash()
        box = tempfile.mkdtemp(prefix="gan-reviewer-")
        try:
            rc, stdout, stderr, timed_out = agent_run.run_limited([shell, "-c", cmd], prompt, box, sealed.agent_env())
            rec.update(seconds=round(time.time() - t0, 1), exit=rc)
            _, usage = ledger.unwrap(stdout)
            if timed_out:
                text, problem = None, f"it timed out after {agent_run.limit()}s (GAN_AGENT_TIMEOUT)"
            elif rc != 0:
                text, problem = None, f"its command failed (exit {rc})"
            else:
                text, problem = reviewer.collect(Path(box), spec_name)
        finally:
            shutil.rmtree(box, ignore_errors=True)
        if not problem and reviewer.models_hash() != pinned_before:
            problem = "harness/models.sh changed while the reviewer ran; it may only propose. Look at `git diff harness/models.sh`"
        lines: list[dict] = []
        if not problem and text is not None:
            lines, problem = reviewer.parse(text)
        if problem:
            rec["refused"] = problem
        else:
            rec["proposal"] = [{"key": l["key"], "value": l["value"]} for l in lines]   # keys and values only
            if lines:
                rec["file"] = str(reviewer.keep(lines, spec_name, rnd, ctx["run_id"]))
    except Exception as exc:               # the reviewer is advice: its failure never stops a round
        rec.setdefault("seconds", round(time.time() - t0, 1))
        rec["refused"] = f"the loop could not handle the reviewer's output ({type(exc).__name__})"
    say(reviewer.line(rec) + f" [{rec.get('seconds', 0)}s]")
    row = ledger.row(rnd, "reviewer", "review", prompt, "", "", "", usage)
    return {"record": rec, "err": stderr, "ledger": row}


def clear_round(rdir: Path) -> list[str]:
    """Remove everything grading left in a round's folder except the code.
    Returns whatever could not be removed (the caller halts on any)."""
    for _ in range(5):
        for child in list(rdir.iterdir()) if rdir.is_dir() else []:
            if child.name == "impl":
                for cache in child.rglob("__pycache__"):
                    shutil.rmtree(cache, ignore_errors=True)
                continue
            shutil.rmtree(child, ignore_errors=True) if child.is_dir() else child.unlink(missing_ok=True)
        left = [str(c) for c in rdir.iterdir() if c.name != "impl"] if rdir.is_dir() else []
        left += [str(c) for c in (rdir / "impl").rglob("*") if c.is_file() and c.name != ifile()]
        if not left:
            return []
        time.sleep(1)                     # Windows: a file can stay locked for a moment after a process exits
    return left


@task
def grade(ctx: dict, rnd: int, tests: str, impl: str, what: str = "grading") -> dict:
    """Write the round to disk, gate it, grade it, read the report, then take
    everything but the code off the disk again. No agent runs meanwhile."""
    if ctx.get("edit"):
        return edit_rounds.grade(ctx["edit"], ctx["edit_built"], tests, ctx["spec"], Path(ctx["run_dir"]))
    banner(f"round {rnd}: IFC gate and {what} (tooling only)")
    run = Path(ctx["run_dir"]); rdir = run / f"round-{rnd}"
    (rdir / "tests").mkdir(parents=True, exist_ok=True); (rdir / "impl").mkdir(parents=True, exist_ok=True)
    (rdir / "tests" / tfile()).write_text(tests, encoding="utf-8")
    (rdir / "impl" / ifile()).write_text(impl, encoding="utf-8")
    py = sys.executable                    # the harness's own tools: the gate, the classifier
    gpy = ctx.get("python") or py          # the spec's code and tests: the target's venv for a ## Target spec
    out = {"ifc_blocked": False, "ifc": "", "ifc_exceptions": [], "results": None, "report": "", "classify": "",
           "leftover": []}
    try:
        # ctx["project"] is ['--project', DIR] when the spec's ## Target names its project, else []
        # (then the gate is as strict as ever). The project's AGENTS.md may hold an exception block.
        ifc = subprocess.run([py, str(HERE / "dart_grade.py"), "ifc", "--spec", ctx["spec"]] if LANG == "dart" else
                             [py, str(HERE / "ifc_check.py"), "--spec", ctx["spec"], "--run-dir", str(rdir)]
                             + ctx.get("project", []),
                             capture_output=True, text=True, encoding="utf-8", errors="replace")
        say(ifc.stdout.strip())
        # which of the project's exceptions this build used, as the gate's own line names them
        out["ifc_exceptions"] = ifc_check.exceptions_named(ifc.stdout)
        if ifc.returncode != 0:
            out.update(ifc_blocked=True, ifc=ifc.stdout.strip(), results=[])
            return out
        if FEATURE:
            try:
                report, diagnostics = adapter_grade.grade(FEATURE, rdir, tests, impl)
                results = ratchet.outcomes(str(report), ctx["spec"])
                if diagnostics:
                    for outcome, row in zip(results, diagnostics, strict=True):
                        outcome.kind = f"contract-{row['blame']}"
                        outcome.exc_type = "CompileError"
                # Contract v1 reports test identities but has no test source
                # spans. Treat the native test file as the smallest edit unit.
                for outcome in results:
                    outcome.unit = ""
                    outcome.why = ""
                    outcome.raw = ""
                if len({o.test_id for o in results}) != len(results):
                    raise ValueError("adapter JUnit contains duplicate test identities")
                out.update(results=[o.__dict__ for o in results],
                           adapter_tested=not diagnostics, report=report.read_text(encoding="utf-8"),
                           classify=classify_report(py, report, ctx["spec"]))
            except adapter_grade.TOOL_ERRORS as exc:
                out["classify"] = str(exc)
            return out
        # no --project: how the tests run depends on the spec alone, never on an exception
        runner = "dart" if LANG == "dart" else subprocess.run(
            [py, str(HERE / "ifc_check.py"), "--spec", ctx["spec"], "--runner"],
            capture_output=True, text=True).stdout.strip()
        if runner == "dart":
            # pure Dart: dart test, converted to the same JUnit report (dart_grade.py)
            p = subprocess.run([py, str(HERE / "dart_grade.py"), "grade", "--run-dir", str(rdir)], cwd=rdir,
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
        elif runner == "nitric":
            # the runner itself stays on the harness; --python makes pytest inside it the target's
            p = subprocess.run([py, str(HERE / "nitric_pytest.py"), "--run-dir", "."]
                               + (["--python", gpy] if ctx.get("own_python") else []), cwd=rdir,
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
        else:
            env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(rdir / "impl"), str(HERE / "ifc")]))
            p = subprocess.run([gpy, "-m", "pytest", "tests/", "--junit-xml=report.xml", "-q", "-p", "no:cacheprovider",
                                "--basetemp", str(rdir / ".pytest-tmp")],
                               cwd=rdir, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
        say("\n".join(p.stdout.strip().splitlines()[-3:]))
        report = rdir / "report.xml"
        if not report.is_file():
            out["classify"] = (p.stdout + p.stderr)[-2000:]
            return out
        out["results"] = [o.__dict__ for o in ratchet.outcomes(str(report), ctx["spec"])]
        out["classify"] = classify_report(py, report, ctx["spec"])
        out["report"] = report.read_text(encoding="utf-8")
        return out
    finally:
        # The tests, the report, pytest's scratch and Nitric's project folder all
        # leave the disk before any agent runs again. Fail closed if any stays.
        out["leftover"] = clear_round(rdir)


def classify_report(py, report, spec):
    return subprocess.run([py, str(HERE / "classify.py"), str(report), spec],
                          capture_output=True, text=True, encoding="utf-8", errors="replace").stdout


@task
def save(ctx: dict, rnd: int, state: dict) -> None:
    """The end of a round: one record into custom_Database, the state sealed."""
    record = {"round": rnd, "summary": state["history"], "sealed": sealed.seal(state)}
    STORE.put(ctx["run_id"], rnd, record)
    say(f"round {rnd} saved to custom_Database (namespace gan-run-{ctx['run_id']}); tests sealed")


@task
def record(ctx: dict, name: str, payload: dict) -> str:
    """Write a record that holds no test text: counts, names and kinds only."""
    path = Path(ctx["run_dir"]) / name
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return str(path)


@task
def finish(ctx: dict, final: dict) -> str:
    """The run is over and no agent will run again, so the full artefacts may land."""
    run = Path(ctx["run_dir"])
    (run / "tests").mkdir(exist_ok=True); (run / "impl").mkdir(exist_ok=True)
    (run / "tests" / tfile()).write_text(final["tests"] or "", encoding="utf-8")
    (run / "impl" / ifile()).write_text(final["impl"] or "", encoding="utf-8")
    if final.get("report"):
        (run / "report.xml").write_text(final["report"], encoding="utf-8")
    # Each agent's own CLI log (stderr). The builder's lists every command it ran;
    # neither holds the other side's work, and no agent runs after this.
    logs = run / "logs"
    for entry in final.get("logs", []):
        logs.mkdir(exist_ok=True)
        (logs / f"round-{entry['round']}-{entry['role']}-{entry['n']}.err").write_text(entry["err"], encoding="utf-8")
    if final.get("round1_classify"):
        (run / "round-1.classify.txt").write_text(final["round1_classify"], encoding="utf-8")
    (run / "rounds.json").write_text(json.dumps(final["summary"], indent=2) + "\n", encoding="utf-8")
    # Token-Ledger: the same rows as rounds.json's "ledger", as a table. Numbers only.
    (run / "ledger.txt").write_text(ledger.table(final["summary"].get("ledger", [])) + "\n", encoding="utf-8")
    banner(f"{final['summary']['verdict']}  {final['summary']['reason']}")
    say(f"tests    {run / 'tests' / tfile()}")
    say(f"impl     {run / 'impl' / ifile()}")
    say(f"summary  {run / 'rounds.json'}")
    say(f"ledger   {run / 'ledger.txt'}")
    return final["summary"]["verdict"]


@task
def note(text: str) -> None:
    """Printing inside a task: the loop body re-runs from the top after each
    sign-off, and a print outside a task would repeat."""
    say(text)


# --- the loop ---------------------------------------------------------------------------------

def summarise(rnd: int, g: dict, builder_actions: list[str]) -> dict:
    res = [ratchet.Outcome(**o) for o in (g["results"] or [])]
    by_kind: dict[str, list[str]] = {}
    for o in res:
        if o.kind != "pass":   # names without the parametrize id: this lands on disk
            names = by_kind.setdefault(o.kind, [])
            if ratchet.check_name(o) not in names:
                names.append(ratchet.check_name(o))
    out = {"round": rnd, "ifc_blocked": g["ifc_blocked"],
           "passed": sum(o.kind == "pass" for o in res), "total": len(res), "failing": by_kind,
           "builder_actions": builder_actions}
    if g.get("ifc_exceptions"):
        # rule 29 exceptions this round's build used (from the project's AGENTS.md). The key is
        # only present when one was used, so a round with none is recorded exactly as before.
        out["ifc_exceptions"] = list(g["ifc_exceptions"])
    if g.get("outside"):
        out["outside_slice"] = g["outside"]
    return out


@task
def edit_build(ctx: dict, rnd: int, impl: str) -> dict:
    return edit_rounds.build(ctx["edit"], impl, Path(ctx["run_dir"]), rnd)


@task
def edit_finish(ctx: dict, s: dict) -> dict:
    return edit_rounds.cleanup_commit(ctx["edit"], s["edit_built"], s["tests"],
                                     ctx["spec"], Path(ctx["run_dir"]), s["history"])


@task
def widen_edit(config: dict) -> dict:
    config = copy.deepcopy(config)
    config["rings"] += 1
    config["spans"] = edit_slice.slice(config["baseline"], config["edits"], config["rings"],
                                      language=config.get("language", "dart"))
    return config


@entrypoint(checkpointer=InMemorySaver())
def loop(ctx: dict) -> dict:
    """One run. `ctx["resume"]` is the state saved at the end of a round, or
    None for a new run. A resumed run starts at that round's sign-off."""
    # LangGraph replays from the input after a sign-off. Widening belongs to
    # that replay's state, not to a mutable input reused by the next replay.
    if ctx.get("edit"):
        ctx = copy.deepcopy(ctx)
    house, spec = ctx["house"], ctx["spec_text"]

    def stop(verdict: str, reason: str, s: dict, g: dict | None) -> dict:
        summary = {"verdict": verdict, "reason": reason, "rounds": s.get("history", []),
                   "frozen": sorted(s.get("frozen", {})), "ledger": s.get("ledger", []),
                   "decisions": s.get("decisions", []), "wrong_tests": s.get("wrong_tests", [])}
        if FEATURE:
            summary.update(FEATURE.evidence)
        if ctx.get("edit"):
            summary["edit"] = {"passed_before": ctx["edit"]["passed_before"],
                               "rings": ctx["edit"]["rings"], "build": s.get("edit_built")}
            if verdict == "PASS":
                cleaned = edit_finish(ctx, s).result()
                summary["edit"]["cleanup"] = cleaned
                if cleaned["verdict"] != "PASS":
                    summary.update(verdict="HALT", reason=cleaned["reason"])
        finish(ctx, {"tests": s.get("tests", ""), "impl": s.get("impl", ""), "report": (g or {}).get("report", ""),
                     "round1_classify": s.get("round1_classify", ""), "summary": summary,
                     "logs": s.get("logs", [])}).result()
        return summary

    def read_again(rnd: int, results: list, g: dict) -> tuple[list, dict, dict | None, str | None]:
        """Wrong-Tests box 2: before any fix round, every failing behaviour test is
        written again by a fresh tester call that sees only the spec and its name.
        The new test passes on the same code: the original was wrong, and is
        replaced and sent to no builder. It fails too: the code is wrong, and the
        builder gets its round as now. Anything else decides nothing.
        Each test is read once per run. Not read: a frozen test (it passed before,
        so a failure now is the code's), a method in a class (the loop cannot
        splice one), and a round that halts anyway (a spec fault, an IFC block).
        -> (results, grading, the record or None, a halt reason or None)."""
        if FEATURE or g["ifc_blocked"] or any(o.kind == "contract-spec" for o in results):
            return results, g, None, None
        done = s.setdefault("read", [])
        units = sorted({o.unit for o in results if o.kind == "behaviour" and o.unit and "." not in o.unit
                        and o.unit not in s["frozen"] and o.unit not in done})
        if not units:
            return results, g, None, None
        note(f"round {rnd}: second reading of {', '.join(units)}, from the spec alone").result()
        rec: dict = {"replaced": [], "confirmed": [], "undecided": []}
        candidate, new = s["tests"], {}
        for unit in units:
            done.append(unit)
            t = call_agent("tester", reading_prompt(house, spec, rnd, unit), rnd, "second_reading",
                           house, spec, reader=True).result()
            s["logs"].append({"round": rnd, "role": "tester", "n": len(s["logs"]) + 1, "err": t["err"]})
            s.setdefault("ledger", []).append(t["ledger"])
            code = strip_fences(t["out"]) if t["rc"] == 0 else ""
            try:
                if not ratchet.asserts_something(code):
                    raise ValueError("it checks nothing")
                candidate = ratchet.splice(candidate, unit, code)
                new[unit] = code
            except (ValueError, SyntaxError, KeyError):
                rec["undecided"].append(unit)
        if not new:
            return results, g, rec, None
        g2 = grade(ctx, rnd, candidate, s["impl"], "the second reading's grading").result()
        if g2["leftover"]:
            return results, g, rec, f"harness: grading left files it could not remove: {g2['leftover']}"
        res2 = [ratchet.Outcome(**o) for o in (g2["results"] or [])]
        for unit in sorted(new):
            v = ratchet.reading_verdict(unit, res2) if g2["results"] and not g2["ifc_blocked"] else "undecided"
            rec[v].append(unit)
        if not rec["replaced"]:
            return results, g, rec, None
        final = s["tests"]
        for unit in rec["replaced"]:
            final = ratchet.splice(final, unit, new[unit])
        if final != candidate:         # some new tests were kept out: grade exactly what stays
            g2 = grade(ctx, rnd, final, s["impl"], "grading with the replaced tests").result()
            if g2["leftover"]:
                return results, g, rec, f"harness: grading left files it could not remove: {g2['leftover']}"
            if g2["results"] is None:
                return results, g, rec, f"round {rnd} could not be graded after the second reading"
        s["tests"] = final
        note(f"round {rnd}: the second reading passed on the code, so these tests were wrong and are "
             f"replaced: {', '.join(rec['replaced'])}").result()
        return [ratchet.Outcome(**o) for o in g2["results"]], g2, rec, None

    if ctx.get("resume"):
        s = copy.deepcopy(ctx["resume"])
        if s.get("edit"):
            ctx["edit"], ctx["edit_built"] = s["edit"], s["edit_built"]
        note(f"resumed: round {s['rnd']} was the last one saved; its sign-off is asked again").result()
        graded = True
    else:
        # Round 1: a v0 run. Tester, then builder; neither sees the other.
        t = call_agent("tester", tests_prompt(house, spec), 1, "tests", house, spec).result()
        prompt = edit_rounds.build_prompt(ctx["edit"], spec, 1) if ctx.get("edit") else build_prompt(house, spec)
        b = call_agent("builder", prompt, 1, "build", house, spec).result()
        logs = [{"round": 1, "role": "tester", "n": 1, "err": t["err"]},
                {"round": 1, "role": "builder", "n": 1, "err": b["err"]}]
        rows = [t["ledger"], b["ledger"]]
        if t["rc"] != 0 or b["rc"] != 0:
            return stop("AGENT", f"tester exit {t['rc']}, builder exit {b['rc']}", {"logs": logs, "ledger": rows}, None)
        s = {"logs": logs, "ledger": rows, "rnd": 1, "tests": strip_fences(t["out"]), "impl": strip_fences(b["out"]), "frozen": {},
             "streak": {}, "history": [], "round1_classify": "", "g": None, "actions": b.get("actions", [])}
        graded = False

    while True:
        if not graded:
            if ctx.get("edit") and not s.get("edit_built"):
                s["edit_built"] = edit_build(ctx, s["rnd"], s["impl"]).result()
                ctx["edit_built"] = s["edit_built"]
                if not s["edit_built"]["refusal"]:
                    t = call_agent("tester", edit_rounds.seam_prompt(spec, s["rnd"], s["edit_built"]["map"], language=LANG),
                                   s["rnd"], "seams", house, spec).result()
                    s["logs"].append({"round": s["rnd"], "role": "tester", "n": len(s["logs"]) + 1, "err": t["err"]})
                    s["ledger"].append(t["ledger"])
                    if t["rc"]:
                        return stop("AGENT", "seam tester failed", s, None)
                    try:
                        s["tests"] = edit_rounds.merge_tests(s["tests"], strip_fences(t["out"]), language=LANG)
                    except ValueError as exc:
                        return stop("HALT", str(exc), s, None)
            g = grade(ctx, s["rnd"], s["tests"], s["impl"]).result()
            if g["leftover"]:
                return stop("HALT", f"harness: grading left files it could not remove: {g['leftover']}", s, g)
            if g["results"] is None:
                return stop("AGENT", f"round {s['rnd']} could not be graded:\n{g['classify']}", s, g)
            results = [ratchet.Outcome(**o) for o in g["results"]]
            first = summarise(s["rnd"], g, s.get("actions", []))
            if s["rnd"] == 1:
                # Recorded before any feedback flows: the spec-quality number (BUILD-V1.md).
                s["round1_classify"] = g["classify"]
                record(ctx, "round-1.v0.json", first).result()
            results, g, reading, halt = read_again(s["rnd"], results, g)
            if halt:
                return stop("HALT", halt, s, g)
            caught(s, s["rnd"], sorted({ratchet.check_name(o) for o in results if ratchet.own_code(o)}),
                   "test-file error")
            caught(s, s["rnd"], sorted({ratchet.check_name(o) for o in results
                                        if o.kind == "contract-tester" and not ratchet.own_code(o)}), "invented name")
            if reading:
                caught(s, s["rnd"], reading["replaced"], "second reading")
            entry = summarise(s["rnd"], g, s.get("actions", [])) if reading else first
            if reading:
                entry.update(first_grading=first, second_reading=reading)
            s["history"].append(entry)
            s["actions"] = []
            if FEATURE:
                suite_hash = adapter_grade.suite_digest(s["tests"])
                broken = [name for name, sha in s["frozen"].items() if sha != suite_hash]
                if g.get("adapter_tested"):
                    broken += sorted(set(s["frozen"]) - {o.test_id for o in results})
            else:
                broken = ratchet.check_freeze(s["frozen"], s["tests"])
            if broken:   # the loop's own bug, never an agent's: stop loudly
                return stop("HALT", f"harness bug: frozen tests changed: {broken}", s, g)
            units_now = ({o.test_id: suite_hash for o in results} if FEATURE
                         else ratchet.unit_hashes(s["tests"]))
            for o in results:
                unit = o.test_id if FEATURE else o.unit
                if o.kind == "pass" and unit and unit not in s["frozen"]:
                    s["frozen"][unit] = units_now[unit]
            verdict, reason = ratchet.decide(s["rnd"], results, g["ifc_blocked"], set(s["frozen"]), s["streak"])
            if os.environ.get("GAN_REVIEWER_CMD"):
                # The reviewer: once per round, after the verdict, before the sign-off. With no
                # command there is no call and the round's record is exactly as it was before.
                rv = review(ctx, s["rnd"], verdict, reason, s["history"]).result()
                s["history"][-1]["reviewer"] = rv["record"]
                s["logs"].append({"round": s["rnd"], "role": "reviewer", "n": 1, "err": rv["err"]})
                s.setdefault("ledger", []).append(rv["ledger"])
            if verdict != "CONTINUE":
                return stop(verdict, reason, s, g)
            s["g"] = g
            if ctx.get("edit"):
                s["edit"] = ctx["edit"]
            save(ctx, s["rnd"], s).result()
        graded = False
        g = s["g"]
        results = [ratchet.Outcome(**o) for o in g["results"]]

        # Sign-off: blocks until Andrew answers. The payload is shown, then dropped.
        answer = interrupt({"round": s["rnd"], "summary": s["history"][-1],
                            "tests": s["tests"] if s["rnd"] == 1 else None})
        reply = str(answer).strip()
        judged: list[str] = []
        if reply.lower().startswith("test"):
            if FEATURE:
                return stop("HALT", "the adapter has no individual test source spans", s, g)
            judged, problem = judged_units(reply, results)
            if problem:
                return stop("HALT", f"Andrew's answer `{reply}` after round {s['rnd']}: {problem}", s, g)
        elif reply.lower() not in ("y", "yes"):
            return stop("STOPPED", f"Andrew stopped the run after round {s['rnd']}", s, g)

        s["rnd"] += 1
        rnd = s["rnd"]
        if judged:
            # Andrew's decision (rule-2 exception): these tests are rewritten from the spec alone.
            s.setdefault("decisions", []).append({"round": rnd, "rewrite": judged, "by": "Andrew"})
            caught(s, rnd - 1, judged, "Andrew")             # wrong in the round he read
            note(f"round {rnd}: Andrew judged {', '.join(judged)} wrong; rewritten from the spec alone").result()
            for unit in judged:
                t = call_agent("tester", judged_prompt(house, spec, rnd, unit), rnd, "rewrite", house, spec).result()
                s["logs"].append({"round": rnd, "role": "tester", "n": len(s["logs"]) + 1, "err": t["err"]})
                s.setdefault("ledger", []).append(t["ledger"])
                if t["rc"] != 0:
                    return stop("AGENT", f"tester exit {t['rc']} in round {rnd}", s, g)
                try:
                    s["tests"] = ratchet.splice(s["tests"], unit, strip_fences(t["out"]))
                except (ValueError, SyntaxError) as exc:
                    return stop("HALT", f"the tester's replacement for {unit} was unusable: {exc}", s, g)
            results = [o for o in results if ratchet.check_name(o) not in judged]
        # Tester-fault contract failures: only those tests, from the spec alone.
        tester_faults = [o for o in results if o.kind == "contract-tester"]
        whole = [o for o in tester_faults if o.unit == ""]
        if whole:
            prompt = (tests_prompt(house, spec) if FEATURE else
                      own_code_file_prompt(house, spec, rnd) if ratchet.own_code(whole[0])
                      else whole_file_prompt(house, spec, rnd, invented_name(whole[0])))
            t = call_agent("tester", prompt, rnd, "whole_file", house, spec).result()
            s["logs"].append({"round": rnd, "role": "tester", "n": 1, "err": t["err"]})
            s.setdefault("ledger", []).append(t["ledger"])
            if t["rc"] != 0:
                return stop("AGENT", f"tester exit {t['rc']} in round {rnd}", s, g)
            s["tests"] = strip_fences(t["out"])
        else:
            for unit in sorted({o.unit for o in tester_faults}):
                o = next(x for x in tester_faults if x.unit == unit)
                prompt = (own_code_prompt(house, spec, rnd, unit) if ratchet.own_code(o)
                          else rewrite_prompt(house, spec, rnd, unit, invented_name(o)))
                t = call_agent("tester", prompt, rnd, "rewrite", house, spec).result()
                s["logs"].append({"round": rnd, "role": "tester", "n": len(s["logs"]) + 1, "err": t["err"]})
                s.setdefault("ledger", []).append(t["ledger"])
                if t["rc"] != 0:
                    return stop("AGENT", f"tester exit {t['rc']} in round {rnd}", s, g)
                try:
                    s["tests"] = ratchet.splice(s["tests"], unit, strip_fences(t["out"]))
                except (ValueError, SyntaxError) as exc:
                    return stop("HALT", f"the tester's replacement for {unit} was unusable: {exc}", s, g)

        # Behaviour failures, builder-fault contract failures and an IFC block: the code regenerates.
        feedback = ratchet.builder_feedback(results, "" if FEATURE else s["tests"])
        reran = bool(feedback) or g["ifc_blocked"]
        s["streak"] = ratchet.next_streak(s["streak"], results, reran)
        if reran:
            note(f"round {rnd}: builder gets {len(feedback)} check name(s)"
                 + (" and the IFC block" if g["ifc_blocked"] else "")).result()
            if ctx.get("edit"):
                if g.get("outside"):
                    ctx["edit"] = widen_edit(ctx["edit"]).result()
                    s["history"][-1]["widening"] = {"files": g["outside"], "rings": ctx["edit"]["rings"]}
                prompt = edit_rounds.build_prompt(ctx["edit"], spec, rnd, feedback, g["ifc"])
                s.pop("edit_built", None)
            else:
                prompt = fix_prompt(house, spec, rnd, s["impl"], feedback, g["ifc"] if g["ifc_blocked"] else None)
            b = call_agent("builder", prompt, rnd,
                           "fix", house, spec, s["impl"].rstrip()).result()
            s["logs"].append({"round": rnd, "role": "builder", "n": 1, "err": b["err"]})
            s.setdefault("ledger", []).append(b["ledger"])
            if b["rc"] != 0:
                return stop("AGENT", f"builder exit {b['rc']} in round {rnd}", s, g)
            s["impl"] = strip_fences(b["out"])
            s["actions"] = b.get("actions", [])


# --- the driver -------------------------------------------------------------------------------

def ask(payload: dict, run_dir: Path, answer_stream) -> str:
    s = payload["summary"]
    banner(f"SIGN-OFF after round {payload['round']}")
    say(f"passed {s['passed']} of {s['total']}" + ("; IFC blocked the build" if s["ifc_blocked"] else ""))
    for kind, ids in s["failing"].items():
        say(f"{kind}: {', '.join(ids)}")
    for a in s.get("builder_actions", []):
        say(f"the builder ran: {a}")
    if s.get("reviewer"):
        say(reviewer.line(s["reviewer"]))
    review = None
    if payload.get("tests"):
        # BUILD-V1.md § Open: review round 1's tests before round 2. No agent
        # is running now; the file is removed before one runs again.
        review = run_dir / "review" / tfile()
        review.parent.mkdir(exist_ok=True)
        review.write_text(payload["tests"], encoding="utf-8")
        say(f"round 1's tests, for review: {review}")
    try:
        print("   Continue to the next round? [y/N, or: test <names> judged wrong] ", end="", flush=True)
        line = answer_stream.readline()
        if not answer_stream.isatty():
            print(line.strip())           # echo a piped answer so the log reads in order
    finally:
        if review:
            shutil.rmtree(review.parent, ignore_errors=True)
    if not line:                       # no answer at all (stdin closed): never continue
        print()
        return "n"
    return line.strip()


def tidy_for_resume(run_dir: Path, last: int) -> None:
    """A crash can leave a round half-written. Before resuming, drop the round
    that was in progress and anything but code in the saved rounds."""
    shutil.rmtree(run_dir / "review", ignore_errors=True)
    for rdir in run_dir.glob("round-*"):
        if not rdir.is_dir():
            continue
        n = rdir.name.split("-", 1)[1]
        if n.isdigit() and int(n) > last:
            shutil.rmtree(rdir, ignore_errors=True)
        elif n.isdigit():
            left = clear_round(rdir)
            if left:
                raise SystemExit(f"cannot resume: could not remove {left}")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec_dir")
    ap.add_argument("--resume", action="store_true", help="continue the last run of this spec from its last saved round")
    ap.add_argument("--allow-prior-tests", action="store_true",
                    help="run even though earlier runs' tests for this spec are on disk (they are listed, and recorded)")
    a = ap.parse_args(argv)
    spec_dir = Path(a.spec_dir).resolve()
    spec = spec_dir / "spec.md"
    if not spec.is_file():
        print(f"no spec.md in {spec_dir}", file=sys.stderr); return 2
    for var in ("GAN_TESTER_CMD", "GAN_BUILDER_CMD"):
        if not os.environ.get(var):
            print(f"{var} is not set; run harness/rounds.sh, which sets it", file=sys.stderr); return 2
    # The guard (tandem.py): one run per spec at a time. A second run on this spec would wipe
    # or overwrite the first one's run folder, so it stops here, before any agent is called.
    try:
        guard = tandem.claim("spec", spec_dir, f"rounds.py on {spec_dir}")
    except tandem.Busy as busy:
        print(f"REFUSED: another run is already working on this spec ({busy}). Two runs on one spec would "
              f"share its run folder ({spec_dir / 'run'}). Wait for it to finish.", file=sys.stderr)
        return 2
    try:
        return run_spec(a, spec_dir, spec)
    finally:
        guard.release()


def preflight(spec_text: str, project: list, ctx: dict, run_dir: Path) -> None:
    """skills-scanner + mcp-scanner (+ codebase-chunker for a target project), once per spec.
    preflight.json on disk holds names, scores and sizes only; the notes stay in memory."""
    root = Path(project[1]) if len(project) > 1 else (Path(ctx["edit"]["baseline"]) if ctx.get("edit") else None)
    spec_dir = Path(ctx["spec"]).parent
    table_path = spec_dir / "tools.json"
    if table_path.is_file():
        import hashlib
        # 2026-12-01: a non-empty table must be the Overseer's affirmed subset of the current
        # tools.candidates.json (tools_affirm.check); raises tools_affirm.Refused otherwise.
        affirmed = tools_affirm.check(spec_dir)
        table = json.loads(table_path.read_text(encoding="utf-8"))
        notes = {role: table["roles"][role]["note"] for role in ("builder", "tester")}
        roles = {role: [x["name"] for x in table["roles"][role]["skills"] + table["roles"][role]["mcp_servers"]]
                 for role in ("builder", "tester")}
        role_sizes = {role: {"skills": len(table["roles"][role]["skills"]),
                             "mcp_servers": len(table["roles"][role]["mcp_servers"]),
                             "note_chars": len(notes[role])} for role in notes}
        record = {"roles": roles,
                  "skills": {role: [x["name"] for x in table["roles"][role]["skills"]] for role in notes},
                  "mcp": {role: [x["name"] for x in table["roles"][role]["mcp_servers"]] for role in notes},
                  "sizes": role_sizes,
                  "note_chars": {role: len(notes[role]) for role in notes}, "source": "tools.json",
                  "tools_json_sha256": hashlib.sha256(table_path.read_bytes()).hexdigest(), **affirmed}
        PREFLIGHT.update(notes)
        os.environ["GAN_TOOLS_TABLE"] = str(table_path)
        (run_dir / "preflight.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        say(f"preflight: tools.json {record['tools_json_sha256']}; builder {roles['builder'] or 'nothing'}, tester {roles['tester'] or 'nothing'}")
        return
    r = scanners.scan(spec_text, root, use_online=os.environ.get("GAN_SCANNERS_ONLINE") == "1")
    record, notes = r["record"], r["notes"]
    if root and root.is_dir():
        import chunker
        chunks = chunker.index(root)
        hits = chunker.search(chunks, scanners.clean_query(scanners.spec_query(spec_text)), k=5)
        record["codebase"] = {"chunks": len(chunks), "files": len({c["file"] for c in chunks}),
                              "relevant": [f"{c['file']}:{c['start']}-{c['end']} {c['symbol']}" for c in hits]}
        if hits:
            lines = ["The parts of the target codebase that look most relevant (file:lines symbol):"]
            lines += [f"- {x}" for x in record["codebase"]["relevant"]]
            notes["builder"] = (notes["builder"] + "\n\n" if notes["builder"] else "") + "\n".join(lines)
            record["note_chars"]["builder"] = len(notes["builder"])
    PREFLIGHT.update(notes)
    (run_dir / "preflight.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    say(f"preflight: builder {record['roles']['builder'] or 'nothing'}, tester {record['roles']['tester'] or 'nothing'}"
        + (f"; codebase {record['codebase']['chunks']} chunks" if record.get("codebase") else ""))


def table_config_conflict(table_path: Path) -> str | None:
    """Reject a preconfigured tester MCP file before either agent can start."""
    del table_path  # the table file is generated separately inside each call's private box
    args = shlex.split(os.environ["GAN_TESTER_CMD"])
    if "--mcp-config" in args or any(arg.startswith("--mcp-config=") for arg in args):
        return "REFUSED: tester command already names an MCP config; tools.json supplies the role config."
    return None


def run_spec(a: argparse.Namespace, spec_dir: Path, spec: Path) -> int:
    """One spec's run, from its checks to its verdict. main() holds the spec's guard meanwhile."""
    py = sys.executable
    global LANG, EDIT_MODE, FEATURE
    try:
        FEATURE = adapter_grade.open_feature(spec)
        edit = edit_spec.read(spec)
        if (spec_dir / "tools.json").is_file():
            tools_affirm.check(spec_dir)   # before anything in the run folder changes
    except adapter_grade.TOOL_ERRORS as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    tchk = subprocess.run([py, str(HERE / "target.py"), "--spec", str(spec)], capture_output=True, text=True)
    if tchk.returncode != 0:           # a ## Target spec needs a current steward plan (Steward-Installed box 3)
        print(tchk.stderr.strip(), file=sys.stderr); return 2
    # The project is the codebase the spec's ## Target names (target.py); a spec without one
    # builds inside GAN_ecc and the gate stays strict. A project's unusable exception block is
    # refused here, before any agent runs.
    project = target.project_args(spec)
    chk = subprocess.run([py, str(HERE / "ifc_check.py"), "--spec", str(spec)] + project, capture_output=True, text=True)
    if chk.returncode != 0:
        print(chk.stdout + chk.stderr, file=sys.stderr); return 2
    house = subprocess.run([py, str(HERE / "ifc_check.py"), "--spec", str(spec), "--house-rules"] + project,
                           capture_output=True, text=True, encoding="utf-8").stdout.strip()
    # The one interpreter that runs this spec's code (target.grader): the target's own venv for
    # a ## Target spec, this one otherwise. A target with no venv, or a venv that cannot grade,
    # is refused here, before any agent runs.
    how = subprocess.run([py, str(HERE / "ifc_check.py"), "--spec", str(spec), "--runner"],
                         capture_output=True, text=True).stdout.strip()
    graded_by = target.grader(spec, nitric=(how == "nitric"))
    if graded_by["problem"]:
        print(f"REFUSED: {graded_by['problem']}", file=sys.stderr); return 2
    spec_text = spec.read_text(encoding="utf-8")
    LANG = FEATURE.evidence["adapter_language"] if FEATURE else dart_grade.language(spec)
    EDIT_MODE = edit is not None
    if LANG == "dart":
        house = DART_HOUSE                 # rule 29 for Dart: Resources must be none (dart_grade.py ifc)
    if target.target_of(spec_text):
        # Both agents are told which packages the code may import, from the spec's own words
        # only: nothing about the environment (a path, a version, what is installed) is added.
        house = (house + "\n\n" + target.packages_note(spec_text)).strip()
    run_dir = spec_dir / "run"
    if FEATURE:
        banner(adapter_grade.header(FEATURE))
        if run_dir.exists() and (not a.resume or (run_dir / "tests").exists()):
            print("REFUSED: existing adapter run may contain tests visible to the builder", file=sys.stderr)
            return 2
    priors = ratchet.prior_tests(spec_dir, HERE)
    if FEATURE:
        priors += adapter_grade.prior_tests(FEATURE, spec_dir)
    if priors:
        print("Earlier tests for this spec are on disk, where the builder's sandbox can read them:", file=sys.stderr)
        for f in priors:
            print(f"   {f}", file=sys.stderr)
        if FEATURE or not a.allow_prior_tests:
            if FEATURE:
                print("REFUSED: move earlier adapter tests out of the builder's reach.", file=sys.stderr)
                return 2
            print("Move them off this machine, or pass --allow-prior-tests to run anyway (recorded in run.json,\n"
                  "and every command the builder runs is listed at each sign-off).", file=sys.stderr)
            return 2
    ctx = {"spec": str(spec), "spec_text": spec_text, "house": house,
           "run_dir": str(run_dir), "resume": None, "project": project,
           "python": graded_by["python"], "own_python": graded_by["own"]}
    grading = {"python": graded_by["python"], "python_version": graded_by["version"]}
    if FEATURE:
        grading.update(FEATURE.evidence)
    # Keep machine authorship in the run's evidence without changing unflagged runs.
    if re.search(r"^## Autonomous[ \t]*$", spec_text, re.M):
        grading.update(autonomous=True, spec_author="machine")

    if a.resume:
        meta = run_dir / "run.json"
        if not meta.is_file():
            print(f"nothing to resume: {meta} is missing", file=sys.stderr); return 2
        saved = json.loads(meta.read_text())
        if FEATURE and any(saved.get(k) != v for k, v in FEATURE.evidence.items()):
            print("REFUSED: adapter admission or hash changed since the saved run", file=sys.stderr)
            return 2
        if not FEATURE and saved.get("adapter_language"):
            print("REFUSED: cannot resume an adapter run as a built-in language", file=sys.stderr)
            return 2
        ctx["run_id"] = saved["run_id"]
        if {k: saved.get(k) for k in grading} != grading:      # run.json names the interpreter grading now
            meta.write_text(json.dumps({**saved, **grading}, indent=2) + "\n")
        STORE.for_run(ctx["run_id"], resume=True)      # this run's own state folder (or the old shared one)
        try:
            last, rec = STORE.get(ctx["run_id"])
        except STORE.StoreError as exc:
            print(f"cannot resume: {exc}", file=sys.stderr); return 2
        if not rec:
            print(f"nothing saved for run {ctx['run_id']}: it stopped before round 1 finished. Start again.",
                  file=sys.stderr); return 2
        try:
            state = sealed.unseal(rec["sealed"])
        except sealed.SealError as exc:
            print(f"cannot resume: {exc}", file=sys.stderr); return 2
        if state["rnd"] != last or rec["round"] != last:
            print(f"cannot resume: the saved record disagrees with itself (round {last})", file=sys.stderr); return 2
        tidy_for_resume(run_dir, last)
        ctx["resume"] = state
    else:
        if edit and run_dir.exists():
            archive = HERE.parent / "_to_delete" / "gan-edit-mode" / uuid.uuid4().hex
            archive.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(run_dir), str(archive))
        elif not edit and not FEATURE:
            shutil.rmtree(run_dir, ignore_errors=True)
        run_dir.mkdir(parents=True)
        ctx["run_id"] = uuid.uuid4().hex[:12]
        STORE.for_run(ctx["run_id"])                   # a state folder of its own, so two runs share nothing
        (run_dir / "run.json").write_text(json.dumps({"run_id": ctx["run_id"], "spec": str(spec),
                                                      "prior_tests_on_disk": priors, **grading}, indent=2) + "\n")
    if edit:
        try:
            ctx["edit"] = ctx["resume"]["edit"] if a.resume else edit_rounds.prepare(edit, run_dir)
        except (ValueError, OSError, RuntimeError) as exc:
            print(f"REFUSED: {exc}", file=sys.stderr)
            return 2
    if (spec_dir / "tools.json").is_file() or os.environ.get("GAN_SCANNERS") == "1":
        try:
            preflight(spec_text, project, ctx, run_dir)
        except tools_affirm.Refused as exc:
            print(f"REFUSED: {exc}", file=sys.stderr)
            return 2
    if FEATURE:
        path = run_dir / "preflight.json"
        other = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        adapter_grade.write_json(path, {**other, **FEATURE.evidence})
        adapter_grade.write_json(run_dir / "rounds.json", {**FEATURE.evidence, "verdict": "PENDING"})
    if (spec_dir / "tools.json").is_file():
        conflict = table_config_conflict(spec_dir / "tools.json")
        if conflict:
            print(conflict, file=sys.stderr)
            return 2
    if not FEATURE:
        say(f"this spec's code and tests run on {grading['python']} (Python {grading['python_version']})"
            + (f": {graded_by['target']}'s own environment" if graded_by["own"] else ""))

    config = {"configurable": {"thread_id": str(uuid.uuid4())}}
    result = loop.invoke(ctx, config)
    while isinstance(result, dict) and "__interrupt__" in result:
        payload = result["__interrupt__"][0].value
        result = loop.invoke(Command(resume=ask(payload, run_dir, sys.stdin)), config)
    return EXIT.get(result["verdict"], 1)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
