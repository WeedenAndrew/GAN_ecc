"""Overseer box 1 drills: run.py takes the top Inbox card to a branch. Stubs only:
no model, no gan.sh, no network. Everything is written inside a temporary folder.

    a good card goes Inbox -> Doing -> plan -> spec -> checks -> gan.sh -> Done    test_card_to_branch
    both yes/no prompts read an empty stdin (answered no), and nothing pushes      test_card_to_branch, test_never_pushes
    every place it can stop leaves the card in Doing with the reason               test_stops_*
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import board as B  # noqa: E402

STUBS = HERE / "stubs"
PLAN_REL = "harness/plans/GAN_ecc/20261027-000000/plan.json"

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

GOOD = "add a helper that counts words"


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
    env = dict(os.environ,
               GAN_BOARD=str(tmp_path / "board.md"), OVERSEER_COVERAGE=str(tmp_path / "coverage.toml"),
               OVERSEER_BASE=str(base), OVERSEER_SPECS=str(base / "harness" / "specs"),
               OVERSEER_LOGS=str(tmp_path / "logs"), OVERSEER_SKILL=str(tmp_path / "skill.md"),
               OVERSEER_EXAMPLE=str(tmp_path / "example.md"),
               OVERSEER_WRITER=json.dumps([py, str(STUBS / "writer_stub.py")]),
               OVERSEER_GAN=json.dumps([py, str(STUBS / "gan_stub.py")]),
               OVERSEER_SPEC_CHECK=json.dumps([py, str(STUBS / "check_stub.py"), "spec_check"]),
               OVERSEER_TARGET_CHECK=json.dumps([py, str(STUBS / "check_stub.py"), "target_check"]),
               STUB_RECORD=str(rec), STUB_PLAN=str(plan))
    for k in ("STUB_WRITER", "STUB_GAN_PLAN", "STUB_GAN_RUN", "STUB_CHECK_FAIL"):
        env.pop(k, None)
    return {"tmp": tmp_path, "base": base, "rec": rec, "env": env, "board": tmp_path / "board.md"}


def run(world: dict, **stub) -> subprocess.CompletedProcess:
    env = dict(world["env"], **stub)
    return subprocess.run([sys.executable, str(HERE / "run.py")], env=env, capture_output=True,
                          text=True, encoding="utf-8")


def cards(world: dict) -> dict[str, tuple[str, list[str]]]:
    cov = B.load_coverage(world["tmp"] / "coverage.toml")
    b, _ = B.read_board(world["board"], cov, world["base"])
    return {c.text: (c.column, [n.strip() for n in c.notes]) for c in b.cards}


def gan_calls(world: dict) -> list[dict]:
    p = world["rec"] / "gan-calls.jsonl"
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []


def the_log(world: dict) -> Path:
    logs = list((world["tmp"] / "logs").iterdir())
    assert len(logs) == 1, "one log folder per card"
    return logs[0]


# --- the whole way -------------------------------------------------------------------------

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
    said = [n.split(": ", 1)[1] for n in notes[1:]]
    starts = ["taken by the overseer; log ", "spec written: ", "branch gan/GAN_ecc-20261027-000000 ready, not merged"]
    assert len(said) == 3 and all(x.startswith(w) for x, w in zip(said, starts)), \
        f"status lines: taken, spec written, branch ready; got {said}"
    assert c["a second card that must stay in Inbox"] == ("Inbox", []), "only one card per run"

    calls = gan_calls(world)
    spec_dir = (world["base"] / "harness" / "specs" / "word-count-helper").as_posix()
    assert [x["argv"] for x in calls] == [["GAN_ecc", "--scan"], ["GAN_ecc", spec_dir]], \
        "gan.sh runs twice: the plan with a scan, then the spec"
    assert all(x["stdin"] == "" for x in calls), \
        "both yes/no prompts (install, sign-off) read an empty stdin: answered no"

    prompt = (world["rec"] / "writer-prompt.md").read_text(encoding="utf-8")
    for must in ("GAN_ecc: add a helper that counts words", "only plain ASCII", f"- plan `{PLAN_REL}`",
                 "GRILL-ME RULES MARKER", "REFERENCE SPEC MARKER", "Nobody answers questions",
                 "approved by the overseer on its stated assumptions"):
        assert must in prompt, f"the writer's prompt carries: {must}"

    spec = (Path(spec_dir) / "spec.md").read_text(encoding="utf-8")
    intake = (Path(spec_dir) / "intake.md").read_text(encoding="utf-8")
    assert "- path `harness/wordcount_helper.py`" in spec and f"- plan `{PLAN_REL}`" in spec, \
        "the spec is saved as written, with its Target and this run's plan"
    assert intake.startswith("<!-- Written by the overseer with no one to ask") and \
        "approved by the overseer on assumption" in intake, "the intake says no one was asked"

    checks = (world["rec"] / "check-calls.txt").read_text(encoding="utf-8").splitlines()
    assert checks == [f"spec_check --spec {Path(spec_dir) / 'spec.md'}",
                      f"target_check --spec {Path(spec_dir) / 'spec.md'}"], "both checks run on the spec"

    log = the_log(world)
    text = (log / "log.md").read_text(encoding="utf-8")
    assert "answered no (nothing on stdin)" in text, "the install step's no is logged"
    assert "PASSED: branch gan/GAN_ecc-20261027-000000" in text
    for f in ("card.md", "writer.prompt.md", "plan.out.txt", "writer.out.txt", "gan.out.txt"):
        assert (log / f).is_file(), f"the log keeps {f}"


def test_board_lines_outside_the_cards_never_change(world):
    before = world["board"].read_text(encoding="utf-8")
    assert run(world).returncode == 0
    after = world["board"].read_text(encoding="utf-8")
    moved = {"- network_Basilisk: a refused card at the top", f"- GAN_ecc: {GOOD}", "  only plain ASCII"}
    keep = lambda t: [x for x in t.splitlines() if x not in moved and not B.STATUS_RE.match(x)]  # noqa: E731
    assert keep(after) == keep(before), "every other line of the board is unchanged, in order"


def test_never_pushes(world):
    assert run(world).returncode == 0
    for x in gan_calls(world):
        assert not {"push", "checkout", "main", "merge"} & set(x["argv"]), "no push, checkout or merge is asked for"
    src = (HERE / "run.py").read_text(encoding="utf-8")
    for word in ('"push"', "'push'", '"checkout"', '"merge"'):
        assert word not in src, f"run.py never builds a git {word} command"


# --- nothing to do ---------------------------------------------------------------------------

def test_an_empty_inbox_does_nothing(world):
    world["board"].write_text(BOARD.replace(f"- GAN_ecc: {GOOD}\n  only plain ASCII\n", "")
                              .replace("- GAN_ecc: a second card that must stay in Inbox\n", ""), encoding="utf-8")
    r = run(world)
    assert r.returncode == 0 and "nothing to do" in r.stdout
    assert cards(world)["a refused card at the top"][0] == "Parked", "the refused card is still parked"
    assert gan_calls(world) == [], "gan.sh never runs"
    assert not (world["tmp"] / "logs").exists(), "no card was taken, so no log"


# --- every place it stops -------------------------------------------------------------------

def stopped(world: dict, r: subprocess.CompletedProcess, why: str) -> None:
    assert r.returncode == 1, r.stdout + r.stderr
    col, notes = cards(world)[GOOD]
    assert col == "Doing", "a stopped card stays in Doing"
    assert notes[-1].split(": ", 1)[1].startswith("overseer stopped:") and why in notes[-1], \
        f"its last status line says why: {why}"
    assert why in (the_log(world) / "log.md").read_text(encoding="utf-8"), "the log says why too"


def test_stops_when_no_plan_is_made(world):
    stopped(world, run(world, STUB_GAN_PLAN="fail"), "made no plan")
    assert len(gan_calls(world)) == 1, "no run without a plan"


def test_stops_when_the_writer_fails(world):
    stopped(world, run(world, STUB_WRITER="fail"), "the spec writer failed (exit 3)")


def test_stops_when_the_writer_command_is_missing(world):
    r = run(world, OVERSEER_WRITER=json.dumps(["no-such-model-cli-xyz"]))
    stopped(world, r, "the spec writer failed (exit 127)")


def test_stops_on_writer_output_without_blocks(world):
    stopped(world, run(world, STUB_WRITER="noblocks"), "has no ===SPEC NAME=== block")


def test_stops_when_the_target_path_already_exists(world):
    stopped(world, run(world, STUB_WRITER="existing"), "already exists in GAN_ecc")
    assert not (world["base"] / "harness" / "specs").exists(), "no spec is saved"
    assert len(gan_calls(world)) == 1, "gan.sh never runs the spec"


def test_stops_when_the_spec_names_another_plan(world):
    stopped(world, run(world, STUB_WRITER="wrongplan"), "is not this run's plan")


@pytest.mark.parametrize("which", ["spec_check", "target_check"])
def test_stops_when_a_check_refuses(world, which):
    stopped(world, run(world, STUB_CHECK_FAIL=which), f"{which.replace('_check', '')} check refused the spec")
    assert len(gan_calls(world)) == 1, "gan.sh never runs a refused spec"


def test_stops_when_the_run_stops(world):
    stopped(world, run(world, STUB_GAN_RUN="stopped"), "STOPPED: branch gan/GAN_ecc-20261027-000000")


def test_a_used_spec_name_gets_a_suffix(world):
    (world["base"] / "harness" / "specs" / "word-count-helper").mkdir(parents=True)
    assert run(world).returncode == 0
    assert (world["base"] / "harness" / "specs" / "word-count-helper-2" / "spec.md").is_file(), \
        "an existing spec folder is never overwritten"
