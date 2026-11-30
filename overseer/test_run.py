"""Overseer drills, boxes 1 and 2: run.py takes Inbox cards to branches and handles every way
a run ends. Stubs only: no model, no gan.sh, no network, no real ping. Everything is
written inside a temporary folder.

    box 1  a card goes Inbox -> Doing -> plan -> spec -> checks -> gan.sh -> Done     test_card_to_branch ...
    box 2  every row of overseer/TABLE.md, the tries limit, Needs you with the
           question and the ping, each answer, the pruned split, and --all             test_row_* test_answer_* ...
"""
from __future__ import annotations

import ast
import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import board as B  # noqa: E402
import run as R  # noqa: E402

STUBS = HERE / "stubs"
PLAN_REL = "harness/plans/GAN_ecc/20261027-000000/plan.json"
GOOD = "add a helper that counts words"

BOARD = """# Features

## Inbox

- network_Basilisk: a refused card at the top
- GAN_ecc: add a helper that counts words
  only plain ASCII
- GAN_ecc: a second card that must stay in Inbox

## Doing

## Needs you

## Done

## Parked
"""


@pytest.fixture
def world(tmp_path: Path) -> dict:
    base = tmp_path / "gan"
    (base / "harness").mkdir(parents=True)
    (base / "harness" / "ratchet.py").write_text("# an existing file\n", encoding="utf-8")
    plan = base / PLAN_REL
    plan.parent.mkdir(parents=True)
    plan.write_text(json.dumps({"target": "GAN_ecc", "head": "abc"}), encoding="utf-8")
    (tmp_path / "coverage.toml").write_text('[[codebase]]\nname = "GAN_ecc"\nroot = "."\n', encoding="utf-8")
    (tmp_path / "board.md").write_text(BOARD, encoding="utf-8")
    (tmp_path / "skill.md").write_text("GRILL-ME RULES MARKER\n", encoding="utf-8")
    (tmp_path / "example.md").write_text("REFERENCE SPEC MARKER\n", encoding="utf-8")
    rec = tmp_path / "rec"
    rec.mkdir()
    py = sys.executable
    stub = lambda name, *a: json.dumps([py, str(STUBS / name), *a])  # noqa: E731
    env = dict(os.environ,
               GAN_BOARD=str(tmp_path / "board.md"), OVERSEER_COVERAGE=str(tmp_path / "coverage.toml"),
               OVERSEER_BASE=str(base), OVERSEER_SPECS=str(base / "harness" / "specs"),
               OVERSEER_LOGS=str(tmp_path / "logs"), OVERSEER_SKILL=str(tmp_path / "skill.md"),
               OVERSEER_EXAMPLE=str(tmp_path / "example.md"),
               OVERSEER_WRITER=stub("writer_stub.py"), OVERSEER_GAN=stub("gan_stub.py"),
               OVERSEER_SPEC_CHECK=stub("check_stub.py", "spec_check"),
               OVERSEER_TARGET_CHECK=stub("check_stub.py", "target_check"),
               OVERSEER_FEEDBACK=stub("feedback_stub.py"), OVERSEER_PING=stub("ping_stub.py"),
               STUB_RECORD=str(rec), STUB_PLAN=str(plan))
    for k in list(env):
        if k.startswith("STUB_") and k not in ("STUB_RECORD", "STUB_PLAN"):
            env.pop(k)
    env.pop("OVERSEER_TRIES", None)
    env.pop("OVERSEER_PRUNER", None)
    return {"tmp": tmp_path, "base": base, "rec": rec, "env": env, "board": tmp_path / "board.md"}


def run(world: dict, *args: str, **stub) -> subprocess.CompletedProcess:
    env = dict(world["env"], **stub)
    return subprocess.run([sys.executable, str(HERE / "run.py"), *args], env=env, capture_output=True,
                          text=True, encoding="utf-8")


def cards(world: dict) -> dict[str, tuple[str, list[str]]]:
    cov = B.load_coverage(world["tmp"] / "coverage.toml")
    b, _ = B.read_board(world["board"], cov, world["base"])
    return {c.text: (c.column, [n.strip() for n in c.notes]) for c in b.cards}


def line_of(world: dict, text: str) -> int:
    cov = B.load_coverage(world["tmp"] / "coverage.toml")
    b, _ = B.read_board(world["board"], cov, world["base"])
    return next(c.line for c in b.cards if c.text == text)


def test_cli_selects_only_the_fingerprinted_card(world):
    listed = run(world, "--list-cards")
    assert listed.returncode == 0, listed.stderr
    card = next(card for card in json.loads(listed.stdout) if card["text"] == GOOD)
    board = world["board"]
    original = board.read_text(encoding="utf-8")
    board.write_text(original.replace("only plain ASCII", "ASCII and Unicode"), encoding="utf-8")
    rejected = run(world, "--card", card["fingerprint"])
    assert rejected.returncode == 2 and "card changed" in rejected.stderr
    assert not gan_calls(world)

    board.write_text(original, encoding="utf-8")
    completed = run(world, "--card", card["fingerprint"])
    assert completed.returncode == 0, completed.stdout + completed.stderr
    snapshot = cards(world)
    assert snapshot[GOOD][0] == "Done"
    assert snapshot["a refused card at the top"][0] == "Inbox"
    assert snapshot["a second card that must stay in Inbox"][0] == "Inbox"


def test_writer_limit_leaves_card_resumable_without_spending_a_try(world):
    listed = json.loads(run(world, "--list-cards").stdout)
    key = next(card["fingerprint"] for card in listed if card["text"] == GOOD)
    stub = world["tmp"] / "limit.py"
    stub.write_text('print("Claude AI usage limit reached|4102444800")\nraise SystemExit(1)\n', encoding="utf-8")
    limited = run(world, "--card", key, OVERSEER_WRITER=json.dumps([sys.executable, str(stub)]))
    assert limited.returncode == 75 and "OVERSEER_WRITER_LIMIT 4102444800" in limited.stdout
    assert cards(world)[GOOD][0] == "Doing"
    state = json.loads((the_log(world) / "state.json").read_text(encoding="utf-8"))
    assert state["tries"] == 0 and state["step"] == "respec"
    resumed = run(world, "--card", key)
    assert resumed.returncode == 0, resumed.stdout + resumed.stderr
    assert cards(world)[GOOD][0] == "Done"


def gan_calls(world: dict) -> list[dict]:
    p = world["rec"] / "gan-calls.jsonl"
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []


def writer_prompts(world: dict) -> list[str]:
    files = sorted(world["rec"].glob("writer-prompt-*.md"), key=lambda p: int(p.stem.rsplit("-", 1)[1]))
    return [p.read_text(encoding="utf-8") for p in files]


def the_log(world: dict, card: str = GOOD) -> Path:
    for d in (world["tmp"] / "logs").iterdir():
        if d.is_dir() and json.loads((d / "state.json").read_text())["text"] == card:
            return d
    raise AssertionError(f"no log for {card}")


def log_text(world: dict, card: str = GOOD) -> str:
    return (the_log(world, card) / "log.md").read_text(encoding="utf-8")


def status_words(notes: list[str]) -> list[str]:
    return [n.split(": ", 1)[1] for n in notes if B.STATUS_RE.match("  " + n)]


SPEC_DIR = lambda w, name="word-count-helper": (w["base"] / "harness" / "specs" / name).as_posix()  # noqa: E731


# --- box 1: the whole way ------------------------------------------------------------------

def test_card_to_branch(world):
    r = run(world)
    assert r.returncode == 0, r.stdout + r.stderr
    c = cards(world)
    col, notes = c["a refused card at the top"]
    assert col == "Parked" and "refused before any work" in notes[-1], \
        "a refused top card goes to Parked with its reason"
    col, notes = c[GOOD]
    assert col == "Done", "the good card ends in Done"
    assert notes[0] == "only plain ASCII", "Andrew's note is kept, first"
    said = status_words(notes)
    starts = ["taken by the overseer; log ", "spec written: ", "branch gan/GAN_ecc-20261027-000002 ready, not merged"]
    assert len(said) == 3 and all(x.startswith(w) for x, w in zip(said, starts)), \
        f"status lines: taken, spec written, branch ready; got {said}"
    assert c["a second card that must stay in Inbox"] == ("Inbox", []), "without --all, one card per run"

    calls = gan_calls(world)
    assert [x["argv"] for x in calls] == [["GAN_ecc", "--scan"], ["GAN_ecc", SPEC_DIR(world)]], \
        "gan.sh runs twice: the plan with a scan, then the spec"
    assert all(x["stdin"] == "" for x in calls), \
        "both yes/no prompts (install, sign-off) read an empty stdin: answered no"

    prompt = writer_prompts(world)[0]
    for must in ("GAN_ecc: add a helper that counts words", "only plain ASCII", f"- plan `{PLAN_REL}`",
                 "GRILL-ME RULES MARKER", "REFERENCE SPEC MARKER", "Nobody answers questions",
                 "approved by the overseer on its stated assumptions"):
        assert must in prompt, f"the writer's prompt carries: {must}"

    spec = (Path(SPEC_DIR(world)) / "spec.md").read_text(encoding="utf-8")
    intake = (Path(SPEC_DIR(world)) / "intake.md").read_text(encoding="utf-8")
    assert "- path `harness/wordcount_helper.py`" in spec and f"- plan `{PLAN_REL}`" in spec
    assert intake.startswith("<!-- Written by the overseer with no one to ask") and \
        "approved by the overseer on assumption" in intake, "the intake says no one was asked"

    checks = (world["rec"] / "check-calls.txt").read_text(encoding="utf-8").splitlines()
    sp = Path(SPEC_DIR(world)) / "spec.md"
    assert checks == [f"spec_check --spec {sp}", f"target_check --spec {sp}"], "both checks run on the spec"

    log = the_log(world)
    text = (log / "log.md").read_text(encoding="utf-8")
    assert "answered no (nothing on stdin)" in text, "the install step's no is logged"
    for f in ("card.md", "state.json", "01-plan.out.txt", "02-writer.prompt.md", "02-writer.out.txt",
              "05-gan.out.txt"):
        assert (log / f).is_file(), f"the log keeps {f}"


def test_a_retried_card_gives_the_writer_only_andrews_notes(world):
    """A card parked and put back carries the overseer's status lines; they are not Andrew's notes."""
    world["board"].write_text(BOARD.replace("  only plain ASCII\n", "  only plain ASCII\n"
                              "  - status 2026-10-27 09:03: overseer parked it: used 3 of 3 tries\n"), encoding="utf-8")
    assert run(world).returncode == 0
    prompt = writer_prompts(world)[0]
    assert "only plain ASCII" in prompt and "overseer parked it" not in prompt


def test_board_lines_outside_the_cards_never_change(world):
    before = world["board"].read_text(encoding="utf-8")
    assert run(world).returncode == 0
    after = world["board"].read_text(encoding="utf-8")
    moved = {"- network_Basilisk: a refused card at the top", f"- GAN_ecc: {GOOD}", "  only plain ASCII"}
    keep = lambda t: [x for x in t.splitlines() if x not in moved and not B.STATUS_RE.match(x)]  # noqa: E731
    assert keep(after) == keep(before), "every other line of the board is unchanged, in order"


def test_never_pushes(world):
    assert run(world, STUB_GAN_SEQ="stopped,passed").returncode == 0
    for x in gan_calls(world):
        assert not {"push", "checkout", "main", "merge"} & set(x["argv"]), "no push, checkout or merge is asked for"
    src = (HERE / "run.py").read_text(encoding="utf-8")
    for word in ('"push"', "'push'", '"checkout"', '"merge"'):
        assert word not in src, f"run.py never builds a git {word} command"


def test_an_empty_inbox_does_nothing(world):
    world["board"].write_text(BOARD.replace(f"- GAN_ecc: {GOOD}\n  only plain ASCII\n", "")
                              .replace("- GAN_ecc: a second card that must stay in Inbox\n", ""), encoding="utf-8")
    r = run(world)
    assert r.returncode == 0 and "nothing to do" in r.stdout
    logs = world["tmp"] / "logs"
    assert gan_calls(world) == [] and not [d for d in logs.iterdir() if d.is_dir()], "no card was taken, so no log"


def test_a_used_spec_name_gets_a_suffix(world):
    (world["base"] / "harness" / "specs" / "word-count-helper").mkdir(parents=True)
    assert run(world).returncode == 0
    assert (world["base"] / "harness" / "specs" / "word-count-helper-2" / "spec.md").is_file()


# --- box 2: the table itself ---------------------------------------------------------------

def test_the_written_table_and_the_code_have_the_same_rows():
    written = set(re.findall(r"^\|[^|]+\| `([A-Za-z-]+)` \|", (HERE / "TABLE.md").read_text(encoding="utf-8"), re.M))
    assert written == set(R.TABLE), f"TABLE.md and run.py differ: {written ^ set(R.TABLE)}"


ROWS_SEEN: set[str] = set()


def rows_in_log(world: dict, card: str = GOOD) -> list[str]:
    rows = re.findall(r"try \d+: ([A-Za-z-]+) ->", log_text(world, card))
    ROWS_SEEN.update(rows)
    return rows


# --- box 2: rows it handles on its own -----------------------------------------------------

def test_row_agent_runs_again_on_a_new_branch(world):
    assert run(world, STUB_GAN_SEQ="agent,passed").returncode == 0
    assert rows_in_log(world) == ["AGENT", "PASSED"]
    runs = [x["argv"] for x in gan_calls(world)]
    assert runs == [["GAN_ecc", "--scan"], ["GAN_ecc", SPEC_DIR(world)], ["GAN_ecc", SPEC_DIR(world)]], \
        "the spec runs again, fresh; the plan is not remade"
    assert cards(world)[GOOD][0] == "Done"


# --- Quest-Checks box 4: the two verdicts gan.py gives when it keeps a module off the branch ---

@pytest.mark.parametrize("mode, row, says", [
    ("anchor", "ANCHOR", 'line 41: `count("a b")` -> its expected value'),
    ("weak", "WEAK-TESTS", "mutation score 0.40: 4 of 10 planted bugs caught (bar 0.60)"),
])
def test_row_quest_checks_run_the_spec_again(world, mode, row, says):
    """The round passed, but gan.py's anchors or mutation score kept the module off the
    branch: the spec runs again, fresh, on a new branch (not a GATE-FAILED park)."""
    assert run(world, STUB_GAN_SEQ=f"{mode},passed").returncode == 0
    assert rows_in_log(world) == [row, "PASSED"]
    runs = [x["argv"] for x in gan_calls(world)]
    assert runs == [["GAN_ecc", "--scan"], ["GAN_ecc", SPEC_DIR(world)], ["GAN_ecc", SPEC_DIR(world)]], \
        "the spec runs again, fresh; the plan is not remade"
    notes = cards(world)[GOOD][1]
    assert any(f"try 1: {row}: {says}" in n for n in notes), notes
    assert cards(world)[GOOD][0] == "Done"


@pytest.mark.parametrize("mode, row", [("anchor", "ANCHOR"), ("weak", "WEAK-TESTS")])
def test_quest_checks_park_when_the_tries_run_out(world, mode, row):
    assert run(world, STUB_GAN_SEQ=f"{mode},{mode},{mode}").returncode == 1
    assert rows_in_log(world) == [row, row, row]
    col, notes = cards(world)[GOOD]
    assert col == "Parked" and f"used 3 of 3 tries; last: {row}" in notes[-1]


def test_the_overseer_never_reads_the_surviving_bugs(world):
    """run/mutation.json lists the bugs the tests missed: pieces of the builder's code.
    The overseer reads only the score line from run/quest.json (box 3's budget)."""
    assert run(world, STUB_GAN_SEQ="weak,passed").returncode == 0
    seen = world["board"].read_text(encoding="utf-8")
    for f in the_log(world).rglob("*"):
        if f.is_file():
            seen += f.read_text(encoding="utf-8", errors="replace")
    assert "STUB_SURVIVOR" not in seen, "a surviving bug reached the board or the overseer's log"
    assert "mutation score 0.40" in seen


def test_the_overseer_reads_the_wrong_tests_the_loop_caught(world):
    """Wrong-Tests box 3: rounds.json's wrong_tests reach the overseer's log as names and
    labels; any other field (here a planted test line) does not."""
    assert run(world, STUB_GAN_SEQ="caught", STUB_MARK_TESTS="STUB_WRONG_TEST_SOURCE").returncode == 0
    assert rows_in_log(world) == ["PASSED"]
    log = log_text(world)
    assert ("wrong tests the loop caught: test_two_words (second reading, round 1; tester lean, effort low)"
            in log), log
    seen = world["board"].read_text(encoding="utf-8")
    for f in the_log(world).rglob("*"):
        if f.is_file():
            seen += f.read_text(encoding="utf-8", errors="replace")
    assert "STUB_WRONG_TEST_SOURCE" not in seen, "a test line reached the board or the overseer's log"


def test_row_stopped_continues_the_run_with_y(world):
    assert run(world, STUB_GAN_SEQ="stopped,passed").returncode == 0
    assert rows_in_log(world) == ["STOPPED", "PASSED"]
    last = gan_calls(world)[-1]
    assert last["argv"] == ["GAN_ecc", SPEC_DIR(world), "--resume", "gan/GAN_ecc-20261027-000002"] and \
        last["stdin"] == "y\n", "the stopped run is resumed on its own branch, answered y"


def test_round_1_failures_a_second_reading_confirmed_get_a_fix_round_without_andrew(world):
    """Wrong-Tests box 5 (DoD default): a round-1 failure its second reading confirmed is the
    code's, so the run is continued with y, as at any sign-off; no question for Andrew."""
    assert run(world, STUB_GAN_SEQ="confirmed,passed").returncode == 0
    assert rows_in_log(world) == ["STOPPED", "PASSED"]
    last = gan_calls(world)[-1]
    assert last["argv"][-2] == "--resume" and last["stdin"] == "y\n"
    assert not (world["rec"] / "pings.txt").exists(), "no ping: nothing was asked"
    notes = cards(world)[GOOD][1]
    assert any("try 1: STOPPED:" in n and "a second reading confirmed every failure as the code's" in n
               for n in notes), notes


def test_andrew_is_asked_only_about_failures_the_reading_could_not_decide(world):
    r = run(world, STUB_GAN_SEQ="halfread")
    assert r.returncode == 3, r.stdout + r.stderr
    assert rows_in_log(world) == ["STOPPED-wrong-test"]
    col, notes = cards(world)[GOOD]
    assert col == "Needs you" and notes[-1].count("maybe a wrong test: test_two_words;") == 1, notes[-1]
    assert "test_x" not in notes[-1], "a confirmed failure is not asked about"
    assert "second reading could not decide" in r.stdout


def test_row_stopped_after_round_1_with_more_than_behaviour_is_not_a_wrong_test(world):
    assert run(world, STUB_GAN_SEQ="stopped1,passed").returncode == 0
    assert rows_in_log(world) == ["STOPPED", "PASSED"], "a builder contract failure is the code's to fix"


def test_row_spec_refused_writes_the_spec_again_with_the_reason(world):
    r = run(world, STUB_CHECK_FAIL="spec_check", STUB_CHECK_FAIL_TIMES="1")
    assert r.returncode == 0, r.stdout + r.stderr
    assert rows_in_log(world) == ["SPEC-REFUSED", "PASSED"]
    second = writer_prompts(world)[1]
    assert "THIS IS A SECOND GO" in second and "## Errors section is missing" in second, \
        "the writer is told why the spec was refused"
    assert "Written again by the overseer" in (Path(SPEC_DIR(world)) / "intake.md").read_text(encoding="utf-8")


def test_row_spec_refused_for_an_existing_target_path(world):
    assert run(world, STUB_WRITER_SEQ="existing,good").returncode == 0
    assert rows_in_log(world) == ["SPEC-REFUSED", "PASSED"]
    assert "already exists in GAN_ecc" in writer_prompts(world)[1], "the second go is told to use a new file"


def test_row_spec_refused_for_a_module_that_is_not_feature(world):
    """Found on the first real run (2026-10-27): the writer named the module after the file, the
    tests imported a module the loop never makes, and the run halted as a spec-fault."""
    assert run(world, STUB_WRITER_SEQ="module,good").returncode == 0
    assert rows_in_log(world) == ["SPEC-REFUSED", "PASSED"]
    assert "the Contract's Module is `wordcount_helper`, but the loop always grades the code as feature.py" in \
        writer_prompts(world)[1]
    assert "The Contract's Module is always `feature`" in writer_prompts(world)[0], "the writer is told up front"


def test_the_writer_reads_a_copy_without_anything_that_tests_a_spec(world, monkeypatch):
    """First real run: `claude -p`, started in the repo, tried to open the run folder. Andrew,
    2026-10-27 11:05: give the writer tools, and refuse guessing. So the writer (and the proposal
    and split calls) start in a read-only copy of the codebase without tests of earlier runs,
    evidence, drills, stubs, runs, specs, plans or logs; the prune check still sees no files."""
    base = world["base"]
    for rel in ("evidence/word-count-helper-1/test_a.py", "harness/drills/x/test_b.py",
                "harness/specs/old/stub/test_c.py", "harness/specs/old/run/tests/test_d.py",
                "overseer/logs/x/log.md", ".claude/settings.json", "harness/.venv-rounds/lib/x.py",
                "overseer/stubs/stopped-run/run/tests/test_feature.py"):
        (base / rel).parent.mkdir(parents=True, exist_ok=True)
        (base / rel).write_text("FORBIDDEN\n", encoding="utf-8")
    (base / "harness" / "rounds.py").write_text("x = 1\n", encoding="utf-8")
    assert run(world, STUB_GAN_SEQ="specfault,passed").returncode == 3      # writer, then proposal
    calls = (world["rec"] / "writer-cwd.txt").read_text(encoding="utf-8").splitlines()
    assert len(calls) == 2
    for c in calls:
        where, listing = c.split("|")
        files = ast.literal_eval(listing)
        assert "harness/ratchet.py" in files and "harness/rounds.py" in files, "the writer can read the code"
        for f in files:
            assert not any(part in f for part in ("evidence/", "drills/", "stub", "specs/", "run/", "logs/",
                                                   ".claude", ".venv", "plans/")), f"the copy holds {f}"
        assert Path(where).resolve() != base.resolve() and base.resolve() not in Path(where).resolve().parents
    assert "a copy of" in log_text(world) and "file(s) of the codebase to read" in log_text(world)
    monkeypatch.delenv("OVERSEER_WRITER", raising=False)
    monkeypatch.delenv("OVERSEER_PRUNER", raising=False)
    monkeypatch.delenv("OVERSEER_MODEL", raising=False)
    monkeypatch.delenv("OVERSEER_EFFORT", raising=False)
    s = R.Settings.from_env()
    lead = ["claude", "--model", "opus", "--effort", "high"]
    assert s.writer == lead + ["-p", "--restricted", "--tools", "Read,Grep,Glob", "--permission-prompts", "none"], \
        "the default writer may only read, inside its folder"
    assert s.pruner == lead + ["-p", "--tools", ""], "the prune check runs with every tool off"


def test_grill_uses_the_same_configured_lead(monkeypatch):
    monkeypatch.setenv("OVERSEER_MODEL", "sonnet")
    monkeypatch.setenv("OVERSEER_EFFORT", "medium")
    monkeypatch.delenv("OVERSEER_WRITER", raising=False)
    calls = []
    monkeypatch.setattr(R.subprocess, "call", lambda argv, **kw: calls.append(argv) or 0)
    assert R.main(["--grill", "A parser"]) == 0
    assert calls[0][:5] == R.Settings.from_env().writer[:5] == [
        "claude", "--model", "sonnet", "--effort", "medium",
    ]
    assert "A parser" in calls[0][-1]


def test_sol_lead_uses_read_only_snapshot_for_writer_and_no_tools_for_pruner(monkeypatch):
    monkeypatch.setenv("OVERSEER_CODEX_BIN", "codex-from-test")
    monkeypatch.delenv("OVERSEER_WRITER", raising=False)
    monkeypatch.delenv("OVERSEER_PRUNER", raising=False)
    s = R.Settings.from_env("gpt-6.2-sol")
    for cmd in (s.writer, s.pruner):
        assert cmd[:4] == ["codex-from-test", "exec", "--model", "gpt-6.2-sol"]
        assert cmd[cmd.index("--sandbox") + 1] == "read-only"
        assert "shell_tool" in cmd and "unified_exec" in cmd and cmd[-1] == "-"
    assert any(arg.startswith("mcp_servers.snapshot.command=") for arg in s.writer)
    assert not any(arg.startswith("mcp_servers.") for arg in s.pruner)


def test_the_writer_is_told_never_to_guess(world):
    assert run(world).returncode == 0
    prompt = writer_prompts(world)[0]
    for must in ("NEVER GUESS A FACT", "===SOURCES===", "===CANNOT===", "<path in the copy>:<line number>: "
                 "<the exact text of that line>", "under `## Examples`, one per line",
                 "- `<call>` → `<value>`", "- `<call>` raises `<Error>`"):
        assert must in prompt
    intake = (Path(SPEC_DIR(world)) / "intake.md").read_text(encoding="utf-8")
    assert "## Sources (each line checked against the file by the overseer)" in intake and \
        "harness/ratchet.py:1: # an existing file" in intake, "the checked sources are kept with the spec"


def test_a_source_that_misquotes_its_file_refuses_the_spec(world):
    assert run(world, STUB_WRITER_SEQ="badsource,good").returncode == 0
    assert rows_in_log(world) == ["SPEC-REFUSED", "PASSED"]
    assert "the source `harness/ratchet.py:1` does not match its file: it reads `# an existing file`" in \
        writer_prompts(world)[1], "the second go is told which citation was wrong"


def test_a_file_named_without_a_source_refuses_the_spec(world):
    """Box 5's branch: the writer guessed what rounds.json holds. Naming it now needs a source."""
    assert run(world, STUB_WRITER_SEQ="uncited,good").returncode == 0
    assert rows_in_log(world) == ["SPEC-REFUSED", "PASSED"]
    assert "the spec names `rounds.json` with no source line for it" in writer_prompts(world)[1]


def test_a_made_up_path_listed_as_a_fixture_needs_no_source(world):
    """Wrong-Tests box 5's real run: the spec's own edge case named `evidence/a/b/run.txt`, a path
    no file has, and the check wanted a source line for it on two tries of three."""
    assert run(world, STUB_WRITER_SEQ="nofixture,fixture").returncode == 0
    assert rows_in_log(world) == ["SPEC-REFUSED", "PASSED"]
    assert "the spec names `evidence/a/b/run.txt` with no source line for it" in writer_prompts(world)[1]
    # the third real run (13:25, 13:27): a pattern path `F/run.txt` was refused twice; the refusal now says how
    assert "list it as `fixture: evidence/a/b/run.txt`" in writer_prompts(world)[1]
    assert "fixture: <the path>" in writer_prompts(world)[0], "the writer is told how to list one"


VAULT_NOTE = "  only plain ASCII\n  from Vault-Note.md:12 (known gaps); the check is harness/ratchet.py:1"


def test_a_note_only_andrew_names_is_cited_with_his_exact_words(world):
    """Wrong-Tests box 5's real run, try 2: the card's note named Lean-Agents.md, a vault note the
    writer cannot read, and the check wanted a source line for it."""
    world["board"].write_text(BOARD.replace("  only plain ASCII", VAULT_NOTE), encoding="utf-8")
    assert run(world, STUB_WRITER_SEQ="noandrew,fakeandrew,andrew").returncode == 0
    assert rows_in_log(world) == ["SPEC-REFUSED", "SPEC-REFUSED", "PASSED"]
    p = writer_prompts(world)
    assert "the spec names `Vault-Note.md` with no source line for it" in p[1]
    assert "`from Vault-Note.md:99` is not in Andrew's words" in p[2]
    assert "andrew: <his exact words>" in p[0]


def test_andrews_words_cover_a_file_the_writer_was_never_given(world):
    """Wrong-Tests box 5's fifth real run: run.txt exists in the codebase only under evidence/,
    which the writer's copy leaves out, so Andrew's words are its only source."""
    ev = world["base"] / "harness" / "evidence" / "lean-x"
    ev.mkdir(parents=True)
    (ev / "run.txt").write_text("tests specs/x/run/tests\n", encoding="utf-8")
    note = "  only plain ASCII\n  each folder names its spec in run.txt"
    world["board"].write_text(BOARD.replace("  only plain ASCII", note), encoding="utf-8")
    assert run(world, STUB_WRITER_SEQ="andrewrun").returncode == 0
    assert rows_in_log(world) == ["PASSED"]


def test_andrews_words_never_stand_in_for_a_file_of_the_copy(world):
    world["board"].write_text(BOARD.replace("  only plain ASCII", VAULT_NOTE), encoding="utf-8")
    assert run(world, STUB_WRITER_SEQ="andrewcode,good").returncode == 0
    assert rows_in_log(world) == ["SPEC-REFUSED", "PASSED"]
    assert "the spec names `harness/ratchet.py` with no source line for it" in writer_prompts(world)[1]


def test_a_real_file_called_a_fixture_refuses_the_spec(world):
    assert run(world, STUB_WRITER_SEQ="realfixture,good").returncode == 0
    assert rows_in_log(world) == ["SPEC-REFUSED", "PASSED"]
    assert "the fixture `harness/ratchet.py` is a real file in the copy: cite the line you mean" in \
        writer_prompts(world)[1]


def test_every_citation_problem_is_reported_at_once(world):
    """Wrong-Tests box 5's fourth real run: each refusal named only the next file, one per go,
    and the card used all three tries. Now one refusal lists every problem."""
    assert run(world, STUB_WRITER_SEQ="twouncited,good").returncode == 0
    assert rows_in_log(world) == ["SPEC-REFUSED", "PASSED"]
    second = writer_prompts(world)[1]
    assert "3 problems, fix them all: (1) the source `harness/ratchet.py:1` does not match its file" in second
    assert "(2) the spec names `quest.json` with no source line" in second
    assert "(3) the spec names `rounds.json` with no source line" in second


def test_a_file_the_overseers_own_rules_name_needs_no_source(world):
    """Quest-Checks box 5's real run: the writer remarked "spec_check.py was not run here", a
    file the overseer's own prompt names; the spec was refused for it on two tries of three."""
    assert run(world, STUB_WRITER_SEQ="metaremark").returncode == 0
    assert rows_in_log(world) == ["PASSED"]


def test_a_file_named_only_by_the_card_still_needs_a_source(world):
    """The exemption covers the overseer's instructions only: a file the card itself asks
    about, or that a refusal names on the second go, still needs a source line."""
    world["board"].write_text(BOARD.replace(GOOD, GOOD + " from rounds.json"), encoding="utf-8")
    r = run(world, STUB_WRITER_SEQ="uncited,uncited,uncited")
    assert r.returncode == 1, r.stdout + r.stderr
    assert rows_in_log(world, GOOD + " from rounds.json") == ["SPEC-REFUSED"] * 3
    assert "used 3 of 3 tries; last: SPEC-REFUSED: the spec names `rounds.json` with no source line" in \
        cards(world)[GOOD + " from rounds.json"][1][-1]


def test_a_file_built_from_pieces_counts_as_cited(world):
    """Quest-Checks box 5's run: the spec named `run/rounds.json`, and the writer cited the line
    that writes it, `(run / "rounds.json").write_text(...)`; it was refused on all three tries."""
    f = world["base"] / "harness" / "rounds.py"
    f.write_text('def finish(run):\n    (run / "rounds.json").write_text("{}")\n', encoding="utf-8")
    src = '- harness/rounds.py:2:     (run / "rounds.json").write_text("{}")'
    assert R.source_problem(src, "Reads `run/rounds.json`.", "", world["base"], set()) is None
    assert "no source line" in R.source_problem(src, "Reads `run/rounds.jsonl`.", "", world["base"], set()), \
        "a different file name is not covered"
    assert "no source line" in R.source_problem("none", "Reads `run/rounds.json`.", "", world["base"], set())


def test_given_names_leave_out_the_card_and_the_second_go():
    prompt = ("rules: spec_check.py and harness/rounds.py:232\n===END===\n"
              "\nTHIS IS A SECOND GO. the spec names `secret.json` with no source line\n"
              "\nTHE CARD (Andrew's words; do not change what it asks for):\nGAN_ecc: read rounds.json\n"
              "\nA REFERENCE SPEC for the Contract format (do not copy its content):\nuses target.py\n")
    got = R.given_names(prompt)
    assert {"spec_check.py", "harness/rounds.py", "rounds.py", "target.py"} <= got
    assert "rounds.json" not in got and "secret.json" not in got


def test_no_sources_block_is_refused(world):
    assert run(world, STUB_WRITER_SEQ="nosources,good").returncode == 0
    assert rows_in_log(world) == ["WRITER-FAILED", "PASSED"]


@pytest.mark.parametrize("bad, why", [
    ("harness/ratchet.py:2: # an existing file", "does not match its file"),
    ("harness/nothere.py:1: x", "is not a file in the copy"),
    ("../outside.py:1: x", "is not a file in the copy"),
    ("evidence/word-count-helper-1/test_a.py:1: FORBIDDEN", "is not a file in the copy"),
    ("harness/ratchet.py: # an existing file", "is not `<path>:<line>: <exact text>`"),
])
def test_source_lines_are_checked_exactly(world, bad, why):
    (world["base"] / "evidence" / "word-count-helper-1").mkdir(parents=True)
    (world["base"] / "evidence" / "word-count-helper-1" / "test_a.py").write_text("FORBIDDEN\n")
    (world["tmp"] / "outside.py").write_text("x\n")
    assert why in (R.source_problem(bad, "", "", world["base"], set()) or "")
    assert R.source_problem("- `harness/ratchet.py:1: # an existing file`", "uses `ratchet.py`", "",
                            world["base"], set()) is None


def test_row_writer_cannot_asks_and_an_answer_gives_the_facts(world):
    r = run(world, STUB_WRITER_SEQ="cannot,good")
    assert r.returncode == 3, r.stdout + r.stderr
    assert rows_in_log(world) == ["WRITER-CANNOT"]
    assert "The spec writer would not guess" in r.stdout and \
        "Where is rounds.json written, and which fields does it hold?" in r.stdout
    assert cards(world)[GOOD][0] == "Needs you" and not (Path(SPEC_DIR(world))).exists(), "no spec on a guess"
    r = run(world, "answer", str(line_of(world, GOOD)), "edit", "rounds.py", "writes", "it", STUB_WRITER_SEQ="cannot,good")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Andrew's answer to what the writer could not find: rounds.py writes it" in writer_prompts(world)[-1]
    assert cards(world)[GOOD][0] == "Done"

def test_row_writer_failed_asks_again(world):
    assert run(world, STUB_WRITER_SEQ="fail,good").returncode == 0
    assert rows_in_log(world) == ["WRITER-FAILED", "PASSED"]


def test_row_writer_without_blocks_asks_again(world):
    assert run(world, STUB_WRITER_SEQ="noblocks,good").returncode == 0
    assert rows_in_log(world) == ["WRITER-FAILED", "PASSED"]


def test_row_wrong_plan_in_the_spec_is_refused(world):
    assert run(world, STUB_WRITER_SEQ="wrongplan,good").returncode == 0
    assert rows_in_log(world) == ["SPEC-REFUSED", "PASSED"]


def test_row_no_plan_makes_the_plan_again(world):
    assert run(world, STUB_PLAN_SEQ="fail,ok").returncode == 0
    assert rows_in_log(world) == ["NO-PLAN", "PASSED"]
    assert [x["argv"][1] for x in gan_calls(world)][:2] == ["--scan", "--scan"]


@pytest.mark.parametrize("mode,row", [("halt", "HALT"), ("refused", "GAN-REFUSED"),
                                      ("fixround", "FIX-ROUND-FAILED"), ("gate", "GATE-FAILED")])
def test_rows_that_park_with_the_reason(world, mode, row):
    r = run(world, STUB_GAN_SEQ=mode)
    assert r.returncode == 1, r.stdout + r.stderr
    assert rows_in_log(world) == [row]
    col, notes = cards(world)[GOOD]
    assert col == "Parked" and notes[-1].split(": ", 1)[1].startswith(f"overseer parked it: {row}: ")


def test_three_tries_then_parked(world):
    r = run(world, STUB_GAN_SEQ="agent,agent,agent,passed")
    assert r.returncode == 1
    assert rows_in_log(world) == ["AGENT", "AGENT", "AGENT"], "the fourth try never happens"
    col, notes = cards(world)[GOOD]
    assert col == "Parked" and "used 3 of 3 tries; last: AGENT" in notes[-1]


def test_the_tries_limit_is_a_setting(world):
    assert run(world, STUB_GAN_SEQ="agent,passed", OVERSEER_TRIES="1").returncode == 1
    assert "used 1 of 1 tries" in cards(world)[GOOD][1][-1]


# --- box 2: the split and its light prune --------------------------------------------------

@pytest.mark.parametrize("mode,row", [("cap", "CAP"), ("stall", "STALL")])
def test_too_big_is_parked_with_a_pruned_split(world, mode, row):
    assert run(world, STUB_GAN_SEQ=mode).returncode == 1
    assert rows_in_log(world) == [row]
    col, notes = cards(world)[GOOD]
    assert col == "Parked"
    assert notes[-1].endswith(")") and ("proposed split (pruned; add them yourself): GAN_ecc: count the words in "
                                        "one line | GAN_ecc: read the lines of a file one by one") in notes[-1]
    text = log_text(world)
    assert "prune (code) dropped: a repeat or the card itself: - GAN_ecc: count the words in one line" in text
    assert "prune (code) dropped: not a card the board accepts: - network_Basilisk" in text
    assert "prune (code) dropped: a repeat or the card itself: - GAN_ecc: add a helper that counts words" in text
    prune = writer_prompts(world)[-1]
    assert prune.startswith("PRUNE THE SPLIT") and "you did not write it" in prune and \
        "network_Basilisk" not in prune, "the check sees only what the code kept"
    assert cards(world)["a second card that must stay in Inbox"] == ("Inbox", []), \
        "no card is written: Andrew adds the split himself (Feature-Board box 3)"


def test_a_prune_that_drops_too_much_finds_no_clean_split(world):
    assert run(world, STUB_GAN_SEQ="cap", STUB_PRUNE="KEEP 1\\nDROP 2: not needed\\nCOVERS: yes").returncode == 1
    assert "no clean split found: 1 piece(s) kept by the prune check" in cards(world)[GOOD][1][-1]


def test_a_split_that_does_not_cover_the_card_is_not_proposed(world):
    assert run(world, STUB_GAN_SEQ="cap", STUB_PRUNE="KEEP 1\\nKEEP 2\\nCOVERS: no: nothing reads a file").returncode == 1
    assert "no clean split found: the kept pieces do not cover the card (nothing reads a file)" in \
        cards(world)[GOOD][1][-1]


def test_the_pruner_is_a_separate_command(world):
    pruner = json.dumps([sys.executable, "-c", "print('KEEP 1'); print('KEEP 2'); print('COVERS: yes')"])
    assert run(world, STUB_GAN_SEQ="cap", OVERSEER_PRUNER=pruner).returncode == 1
    assert not any(p.startswith("PRUNE THE SPLIT") for p in writer_prompts(world)), "the writer never pruned"
    assert "proposed split (pruned" in cards(world)[GOOD][1][-1]


# --- box 2: Needs you ----------------------------------------------------------------------

def test_wrong_test_goes_to_needs_you_with_the_question_and_a_ping(world):
    r = run(world, STUB_GAN_SEQ="wrong")
    assert r.returncode == 3, r.stdout + r.stderr
    assert rows_in_log(world) == ["STOPPED-wrong-test"]
    col, notes = cards(world)[GOOD]
    assert col == "Needs you" and "needs you: maybe a wrong test: test_two_words" in notes[-1]
    line = line_of(world, GOOD)
    start = r.stdout.index("=== OVERSEER NEEDS YOU ===")
    q = r.stdout[start:r.stdout.index("=== END ===", start) + len("=== END ===")]
    for must in ("test_two_words — AssertionError — \"each distinct word is counted\"",
                 f"{SPEC_DIR(world)}/run/tests/test_feature.py", "no fix round was started",
                 f"overseer/run.sh answer {line} code", f"overseer/run.sh answer {line} test test_two_words",
                 f"overseer/run.sh answer {line} park"):
        assert must in q, f"the question carries: {must}"
    assert q.strip() == (the_log(world) / "question.md").read_text(encoding="utf-8").strip(), "saved in the log"
    assert (world["rec"] / "pings.txt").read_text(encoding="utf-8") == \
        "GAN_ecc: maybe a wrong test: test_two_words\n", "one Windows ping"
    assert (world["rec"] / "feedback-calls.txt").read_text().strip() == SPEC_DIR(world), \
        "names, types and messages come from feedback.py, not from the tests"
    assert len(gan_calls(world)) == 2, "no fix round was started"


def test_a_failed_ping_does_not_block_the_question(world):
    assert run(world, STUB_GAN_SEQ="wrong", STUB_PING_FAIL="1").returncode == 3
    assert cards(world)[GOOD][0] == "Needs you"
    assert "the Windows ping failed; the question is still on the card and in the log" in log_text(world)


def test_answer_code_runs_the_fix_round(world):
    run(world, STUB_GAN_SEQ="wrong,passed")
    r = run(world, "answer", str(line_of(world, GOOD)), "code", STUB_GAN_SEQ="wrong,passed")
    assert r.returncode == 0, r.stdout + r.stderr
    last = gan_calls(world)[-1]
    assert last["argv"][-2:] == ["--resume", "gan/GAN_ecc-20261027-000002"] and last["stdin"] == "y\n"
    col, notes = cards(world)[GOOD]
    assert col == "Done" and any(n.endswith("Andrew answered: code") for n in notes)
    assert "Andrew answered: code" in log_text(world)


def test_answer_test_names_rewrites_those_tests(world):
    run(world, STUB_GAN_SEQ="wrong,passed")
    assert run(world, "answer", str(line_of(world, GOOD)), "test", "test_two_words",
               STUB_GAN_SEQ="wrong,passed").returncode == 0
    assert gan_calls(world)[-1]["stdin"] == "test test_two_words\n", "the loop gets Andrew's answer as he gave it"
    assert json.loads((the_log(world) / "state.json").read_text())["answers"][-1]["answer"] == "test test_two_words"


def test_answer_reads_the_cards_latest_log(world):
    """Found on the third real run: a card run twice carries two "taken by the overseer" lines;
    the first points at the old, finished run, whose log has no open question."""
    only = BOARD.replace("- network_Basilisk: a refused card at the top\n", "") \
                .replace("- GAN_ecc: a second card that must stay in Inbox\n", "")
    world["board"].write_text(only, encoding="utf-8")
    assert run(world, STUB_GAN_SEQ="halt,wrong,passed").returncode == 1, "the first run parks it"
    cov = B.load_coverage(world["tmp"] / "coverage.toml")
    b, raw = B.read_board(world["board"], cov, world["base"])
    c = next(x for x in b.cards if x.text == GOOD)
    B.write_board(world["board"], raw, B.plan_move(b, c.line, "Inbox", status="put back"))
    assert run(world, STUB_GAN_SEQ="halt,wrong,passed").returncode == 3, "the second run asks"
    notes = cards(world)[GOOD][1]
    assert sum("taken by the overseer; log" in n for n in notes) == 2
    r = run(world, "answer", str(line_of(world, GOOD)), "code", STUB_GAN_SEQ="halt,wrong,passed")
    assert r.returncode == 0, r.stdout + r.stderr
    assert cards(world)[GOOD][0] == "Done"


def test_answer_park(world):
    run(world, STUB_GAN_SEQ="wrong")
    assert run(world, "answer", str(line_of(world, GOOD)), "park").returncode == 1
    col, notes = cards(world)[GOOD]
    assert col == "Parked" and notes[-1].split(": ", 1)[1].startswith("Andrew: park")


@pytest.mark.parametrize("words", [["yes"], ["test", "test_other"], ["test"], ["maybe"]])
def test_a_wrong_answer_changes_nothing(world, words):
    run(world, STUB_GAN_SEQ="wrong")
    before = world["board"].read_bytes()
    r = run(world, "answer", str(line_of(world, GOOD)), *words)
    assert r.returncode == 2 and "nothing changed" in r.stderr
    assert world["board"].read_bytes() == before


def test_answer_only_a_card_in_needs_you(world):
    run(world, STUB_GAN_SEQ="wrong")
    r = run(world, "answer", str(line_of(world, "a second card that must stay in Inbox")), "code")
    assert r.returncode == 2 and "is not a card in Needs you" in r.stderr


def test_row_halt_answer_asks_again(world):
    run(world, STUB_GAN_SEQ="wrong,badanswer")
    r = run(world, "answer", str(line_of(world, GOOD)), "test", "test_two_words", STUB_GAN_SEQ="wrong,badanswer")
    assert r.returncode == 3
    assert rows_in_log(world) == ["STOPPED-wrong-test", "HALT-answer"]
    assert "Your answer named tests that were not failing" in r.stdout
    assert cards(world)[GOOD][0] == "Needs you"


def test_row_spec_fault_asks_with_a_proposed_edit_and_yes_applies_it(world):
    r = run(world, STUB_GAN_SEQ="specfault,passed")
    assert r.returncode == 3
    assert rows_in_log(world) == ["HALT-spec-fault"]
    assert "Proposed edit: Say that an empty string returns an empty dict." in r.stdout
    assert "the spec needs a decision: spec-fault contract failure" in cards(world)[GOOD][1][-1]
    spec_before = (Path(SPEC_DIR(world)) / "spec.md").read_text()
    assert writer_prompts(world)[-1].startswith("PROPOSE A SPEC EDIT")
    r = run(world, "answer", str(line_of(world, GOOD)), "yes", STUB_GAN_SEQ="specfault,passed")
    assert r.returncode == 0, r.stdout + r.stderr
    again = writer_prompts(world)[-1]
    assert "THIS IS A SECOND GO" in again and \
        "Andrew's decision on the spec: Say that an empty string returns an empty dict." in again
    assert spec_before in again, "the writer gets the spec as it stood"
    assert gan_calls(world)[-1]["argv"] == ["GAN_ecc", SPEC_DIR(world)], "a changed spec runs fresh, not resumed"
    assert cards(world)[GOOD][0] == "Done"


def test_answer_edit_gives_andrews_own_decision(world):
    run(world, STUB_GAN_SEQ="specfault,passed")
    assert run(world, "answer", str(line_of(world, GOOD)), "edit", "an", "empty", "string", "raises", "ValueError",
               STUB_GAN_SEQ="specfault,passed").returncode == 0
    assert "Andrew's decision on the spec: an empty string raises ValueError" in writer_prompts(world)[-1]


def test_all_moves_on_while_a_card_waits(world):
    world["board"].write_text(BOARD.replace("- network_Basilisk: a refused card at the top\n", "")
                              + "", encoding="utf-8")
    text = world["board"].read_text().replace("## Doing", "- GAN_ecc: a third card\n\n## Doing")
    world["board"].write_text(text, encoding="utf-8")
    r = run(world, "--all", STUB_GAN_SEQ="wrong,passed,passed")
    assert r.returncode == 0, r.stdout + r.stderr
    c = cards(world)
    assert c[GOOD][0] == "Needs you", "the first card waits for Andrew"
    assert c["a second card that must stay in Inbox"][0] == "Done" and c["a third card"][0] == "Done", \
        "the next cards start meanwhile"


def test_feedback_gives_only_names_types_and_messages():
    """feedback.py on a real stopped round (stubs/stopped-run, kept from the loop): the builder's
    budget and nothing more. The overseer reads only this, never the test file."""
    r = subprocess.run([sys.executable, str(HERE / "feedback.py"), str(STUBS / "stopped-run")],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == [{"name": "test_two_words", "type": "AssertionError",
                                     "message": "each distinct word is counted"}]
    for leak in ('count_words("a b")', '"b": 2', "assert ", "{'a': 1"):
        assert leak not in r.stdout, f"feedback.py let test text through: {leak}"


# --- box 3: the overseer sees no more than the builder may ----------------------------------

MARK_T, MARK_C = "MRKTESTS7f3a", "MRKCODE9b1c"


def given_to_the_overseer(world: dict, outputs: list[str]) -> dict[str, str]:
    """Everything the overseer was given or kept: its own output, every saved file of every
    card's log, the board, every prompt it sent a model, its pings, and the spec files it wrote."""
    seen = {f"run.py output {i}": o for i, o in enumerate(outputs)}
    for f in (world["tmp"] / "logs").rglob("*"):
        if f.is_file():
            seen[str(f)] = f.read_text(encoding="utf-8", errors="replace")
    seen["board"] = world["board"].read_text(encoding="utf-8")
    for f in list(world["rec"].glob("writer-prompt-*.md")) + list(world["rec"].glob("pings.txt")):
        seen[str(f)] = f.read_text(encoding="utf-8")
    for name in ("spec.md", "intake.md"):
        seen[name] = (Path(SPEC_DIR(world)) / name).read_text(encoding="utf-8")
    return seen


@pytest.mark.parametrize("flow", ["wrong-test, then code", "spec-fault, then yes", "too big, split"])
def test_box3_a_planted_marker_never_reaches_the_overseer(world, flow):
    """The harness's output leaks on purpose (STUB_LEAK): test source, pytest's comparison, the
    builder's commands, a traceback, a reason's second line, and a real stopped round on disk with
    the tests' expected value replaced by a marker, and code holding another. Neither marker may
    appear in anything the overseer was given, in any route through the table."""
    env = dict(STUB_LEAK="1", STUB_MARK_TESTS=MARK_T, STUB_MARK_CODE=MARK_C,
               OVERSEER_FEEDBACK=json.dumps([sys.executable, str(HERE / "feedback.py")]))
    seq = {"wrong-test, then code": "wrong,passed", "spec-fault, then yes": "specfault,passed",
           "too big, split": "cap"}[flow]
    outputs = []
    r = run(world, STUB_GAN_SEQ=seq, **env)
    outputs.append(r.stdout + r.stderr)
    if flow != "too big, split":
        assert r.returncode == 3, r.stdout + r.stderr
        r = run(world, "answer", str(line_of(world, GOOD)), "code" if "code" in flow else "yes",
                STUB_GAN_SEQ=seq, **env)
        outputs.append(r.stdout + r.stderr)
        assert r.returncode == 0, r.stdout + r.stderr
    else:
        assert r.returncode == 1 and "proposed split (pruned" in cards(world)[GOOD][1][-1]
    # the leak was really offered: both markers are on disk and in what the harness printed
    raw = (world["rec"] / "gan-raw.txt").read_text(encoding="utf-8")
    assert MARK_T in raw and MARK_C in raw
    if flow.startswith("wrong"):
        assert MARK_T in (Path(SPEC_DIR(world)) / "run" / "tests" / "test_feature.py").read_text()
        assert MARK_C in (Path(SPEC_DIR(world)) / "run" / "impl" / "feature.py").read_text()
    for where, text in given_to_the_overseer(world, outputs).items():
        assert MARK_T not in text, f"the tests' marker reached the overseer: {where}"
        assert MARK_C not in text, f"the code's marker reached the overseer: {where}"
    assert "withheld" in log_text(world), "the log says lines were withheld"
    if flow.startswith("wrong"):
        q = (the_log(world) / "question.md").read_text(encoding="utf-8")
        assert 'test_two_words — AssertionError — "each distinct word is counted"' in q, \
            "what the builder may see still reaches Andrew's question"


# --- box 4: reset at any moment, one run at a time -----------------------------------------

@pytest.fixture
def gitworld(world):
    """The world, with its codebase made a real git repo on main (gan.py's branches live here)."""
    base = world["base"]
    subprocess.run(["git", "-C", str(base), "init", "-q", "-b", "main"], check=True, capture_output=True)
    (base / ".git" / "info" / "exclude").write_text("harness/plans/\n", encoding="utf-8")   # plans are not committed
    for a in (["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base"]):
        subprocess.run(["git", "-C", str(base), *a], check=True, capture_output=True)
    head = subprocess.run(["git", "-C", str(base), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    (base / PLAN_REL).write_text(json.dumps({"target": "GAN_ecc", "head": head}), encoding="utf-8")   # a current plan
    world["env"].update(STUB_GIT="1", STUB_REPO=str(base))
    return world


def commit_something(world) -> None:
    """Somebody commits to the codebase: its HEAD moves, so every plan made before is stale."""
    subprocess.run(["git", "-C", str(world["base"]), "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-q", "--allow-empty", "-m", "moved"], check=True, capture_output=True)


def test_an_answer_after_a_commit_makes_a_new_plan(gitworld):
    """Found on the fourth real run (2026-10-27 09:56): Andrew answered after a commit; the spec was
    written again on the old plan, and target.py refused it as stale on every try until it parked."""
    w = gitworld
    stub = dict(STUB_GAN_SEQ="specfault,passed", STUB_FRESH_PLAN="1", STUB_CHECK_HEAD="1")
    assert run(w, **stub).returncode == 3, "the first run asks about the spec"
    commit_something(w)
    r = run(w, "answer", str(line_of(w, GOOD)), "edit", "an", "empty", "string", "raises", "ValueError", **stub)
    assert r.returncode == 0, r.stdout + r.stderr
    assert rows_in_log(w) == ["HALT-spec-fault", "PASSED"], "no stale-plan refusal"
    assert sum(c["argv"][1:] == ["--scan"] for c in gan_calls(w)) == 2, "a new plan after the commit"
    assert "the plan is out of date" in log_text(w)
    last = writer_prompts(w)[-1]
    assert "- plan `harness/plans/GAN_ecc/fresh-2/plan.json`" in last, "the spec names the new plan"
    assert "Andrew's decision on the spec: an empty string raises ValueError" in last
    assert cards(w)[GOOD][0] == "Done"


def test_andrews_decision_holds_after_a_refused_go(world):
    """Fourth real run: the go after a refused respec was told only the refusal, not Andrew's decision."""
    assert run(world, STUB_GAN_SEQ="specfault,passed").returncode == 3
    r = run(world, "answer", str(line_of(world, GOOD)), "edit", "an", "empty", "string", "raises", "ValueError",
            STUB_GAN_SEQ="specfault,passed", STUB_CHECK_FAIL="spec_check", STUB_CHECK_FAIL_TIMES="1")
    assert r.returncode == 0, r.stdout + r.stderr
    assert rows_in_log(world) == ["HALT-spec-fault", "SPEC-REFUSED", "PASSED"]
    last = writer_prompts(world)[-1]
    assert "## Errors section is missing" in last, "the last go is told why the one before was refused"
    assert "ANDREW'S DECISIONS ON THIS CARD" in last and "- an empty string raises ValueError" in last, \
        "and still carries Andrew's decision"


def gitout(world, *a) -> list[str]:
    r = subprocess.run(["git", "-C", str(world["base"]), *a], capture_output=True, text=True, check=True)
    return [x.strip() for x in r.stdout.splitlines() if x.strip()]


def branches(world) -> list[str]:
    return gitout(world, "branch", "--list", "--format=%(refname:short)")


def worktrees(world) -> list[str]:
    return [x for x in gitout(world, "worktree", "list", "--porcelain") if x.startswith("worktree ")]


def start(world, *args, **stub) -> subprocess.Popen:
    env = dict(world["env"], **stub)
    kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    return subprocess.Popen([sys.executable, str(HERE / "run.py"), *args], env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, encoding="utf-8", **kw)


def hang_then_kill(world, proc) -> None:
    """Wait until a stub hangs on purpose, then kill the overseer and everything it started,
    with no chance to clean up."""
    flag, t0 = world["rec"] / "hanging.txt", time.time()
    while not flag.exists():
        if proc.poll() is not None:
            raise AssertionError("the overseer ended before the hang: " + "".join(proc.communicate()))
        if time.time() - t0 > 60:
            raise AssertionError("never reached the hang")
        time.sleep(0.1)
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    else:
        os.killpg(proc.pid, signal.SIGKILL)
    proc.wait(30)
    flag.unlink()


def spec_folders(world) -> list[str]:
    d = world["base"] / "harness" / "specs"
    return sorted(p.name for p in d.iterdir()) if d.exists() else []


def test_box4_killed_during_a_run_a_fresh_one_finishes_the_card(gitworld):
    w = gitworld
    hang_then_kill(w, start(w, STUB_HANG="gan:2"))
    assert cards(w)[GOOD][0] == "Doing", "killed mid-run, the card is left in Doing"
    assert "gan/GAN_ecc-20261027-000002" in branches(w) and len(worktrees(w)) == 2, \
        "the killed run left a branch and a worktree, as a killed gan.py would"
    r = run(w)
    assert r.returncode == 0, r.stdout + r.stderr
    col, notes = cards(w)[GOOD]
    assert col == "Done" and "branch gan/GAN_ecc-20261027-000004 ready" in notes[-1]
    assert any("picked up after a reset" in n for n in notes)
    assert sorted(b for b in branches(w) if b != "main") == \
        ["gan-killed/gan/GAN_ecc-20261027-000002", "gan/GAN_ecc-20261027-000004"], \
        "the killed run's branch is moved aside, never deleted; one live branch"
    assert len(worktrees(w)) == 1, "no leftover worktree"
    assert spec_folders(w) == ["word-count-helper"], "one spec folder: the reset rewrote it, made no second"
    text = log_text(w)
    assert "renamed the killed run's branch gan/GAN_ecc-20261027-000002 to gan-killed/" in text
    assert json.loads((the_log(w) / "state.json").read_text())["tries"] == 2, "the killed try counts"
    assert cards(w)["a second card that must stay in Inbox"] == ("Inbox", []), "the left card first, alone"


def test_box4_killed_during_a_resume_the_run_resumes_on_its_branch(gitworld):
    w = gitworld
    hang_then_kill(w, start(w, STUB_GAN_SEQ="stopped,passed", STUB_HANG="gan:3"))
    assert len(worktrees(w)) == 2, "the killed resume left its worktree on the run's branch"
    r = run(w, STUB_GAN_SEQ="stopped,passed")
    assert r.returncode == 0, r.stdout + r.stderr
    last = gan_calls(w)[-1]
    assert last["argv"][-2:] == ["--resume", "gan/GAN_ecc-20261027-000002"] and last["stdin"] == "y\n", \
        "the stopped run is resumed again, on the same branch"
    assert cards(w)[GOOD][0] == "Done" and len(worktrees(w)) == 1
    assert not [b for b in branches(w) if b.startswith("gan-killed/")], "the run's own branch is kept, not moved"
    assert "removed the leftover worktree of gan/GAN_ecc-20261027-000002" in log_text(w)


def test_box4_killed_while_writing_the_spec(world):
    hang_then_kill(world, start(world, STUB_HANG="writer:1"))
    assert cards(world)[GOOD][0] == "Doing" and spec_folders(world) == []
    assert run(world).returncode == 0
    assert cards(world)[GOOD][0] == "Done" and spec_folders(world) == ["word-count-helper"]


def test_box4_killed_after_asking_the_card_still_waits_and_takes_its_answer(world):
    hang_then_kill(world, start(world, STUB_GAN_SEQ="wrong,passed", STUB_HANG="ping:1"))
    assert cards(world)[GOOD][0] == "Needs you", "the question was asked before the kill"
    assert run(world, STUB_GAN_SEQ="wrong,passed").returncode == 0, "a fresh one takes the next card meanwhile"
    assert cards(world)["a second card that must stay in Inbox"][0] == "Done"
    assert run(world, "answer", str(line_of(world, GOOD)), "code", STUB_GAN_SEQ="wrong,passed").returncode == 0
    assert cards(world)[GOOD][0] == "Done"


def test_box4_a_question_saved_but_not_yet_on_the_board_is_asked_again(world):
    """Simulated: the kill lands between saving the question and moving the card (the card is
    put back in Doing by hand, exactly as that kill would leave it)."""
    assert run(world, STUB_GAN_SEQ="wrong").returncode == 3
    cov = B.load_coverage(world["tmp"] / "coverage.toml")
    b, raw = B.read_board(world["board"], cov, world["base"])
    c = next(x for x in b.cards if x.text == GOOD)
    B.write_board(world["board"], raw, B.plan_move(b, c.line, "Doing"))
    r = run(world, STUB_GAN_SEQ="wrong")
    assert r.returncode == 3 and "=== OVERSEER NEEDS YOU ===" in r.stdout
    col, notes = cards(world)[GOOD]
    assert col == "Needs you" and "asked again after a reset" in notes[-1]
    assert len(gan_calls(world)) == 2, "nothing was run again"


def test_box4_one_overseer_at_a_time(gitworld):
    w = gitworld
    first = start(w, STUB_HANG="gan:2")
    flag, t0 = w["rec"] / "hanging.txt", time.time()
    while not flag.exists() and time.time() - t0 < 60:
        time.sleep(0.1)
    before = w["board"].read_bytes()
    second = run(w)
    assert second.returncode == 2 and "another overseer is running (pid" in second.stderr, second.stderr
    assert w["board"].read_bytes() == before, "the second one changed nothing"
    hang_then_kill(w, first)
    third = run(w)
    assert third.returncode == 0, "the OS released the killed one's lock: " + third.stderr


def test_every_row_was_drilled():
    """Runs last in this file: every row of the table was seen in some drill above."""
    assert ROWS_SEEN == set(R.TABLE), f"rows never drilled: {set(R.TABLE) - ROWS_SEEN}"
