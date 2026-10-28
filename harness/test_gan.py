"""Steward-Installed boxes 3-4, the drill: the plan before the spec, then ONE run, ONE branch.
Stub agents and recorded PyPI answers: no model, no network."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "steward")]
import gan  # noqa: E402
import target as T  # noqa: E402
import test_installed as TI  # noqa: E402   (its recorded-PyPI Net)

AGENTS = HERE / "drills" / "gan" / "agents"


def git(repo, *a):
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *a],
                          capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture
def world(tmp_path, monkeypatch):
    for k, v in {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                 "GIT_COMMITTER_EMAIL": "t@t"}.items():
        monkeypatch.setenv(k, v)
    repo = tmp_path / "drill"
    (repo / "tests").mkdir(parents=True)
    (repo / "requirements.txt").write_text("cryptography==46.0.7\n")
    (repo / "clock.py").write_text(textwrap.dedent('''\
        import datetime


        def now_naive():
            """UTC now, without a timezone."""
            return datetime.datetime.utcnow()
        '''))
    (repo / "tests" / "test_clock.py").write_text(textwrap.dedent('''\
        import sys, pathlib
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
        from clock import now_naive


        def test_now_is_naive():
            assert now_naive().tzinfo is None
        '''))
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    git(repo, "add", "-A"); git(repo, "commit", "-qm", "base")
    tests = [["$PY", "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"]]
    coverage = {"codebase": [{"name": "drill", "root": str(repo), "requirements": ["requirements.txt"],
                              "tests": tests, "gate": [["$HOST_PYTHON", "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"]],
                              "python": ["$HOST_PYTHON"]}]}
    plans = tmp_path / "plans"
    monkeypatch.setattr(gan, "PLANS", plans)
    log = tmp_path / "prompts.log"
    stub = f'"{sys.executable}" "{HERE / "stub_agent.py"}"'
    env = dict(os.environ, GAN_TESTER_CMD=f'{stub} tester "{AGENTS}"', GAN_BUILDER_CMD=f'{stub} builder "{AGENTS}"',
               GAN_BASH=os.environ.get("GAN_BASH", "bash"), STUB_LOG=str(log), GAN_STATE_DIR=str(tmp_path / "state"))
    for var in ("GAN_TESTER_TICKET", "GAN_READER_CMD"):   # the drill's agents only, never the shell's
        env.pop(var, None)
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("GAN_BUILDER_CMD", env["GAN_BUILDER_CMD"])
    monkeypatch.setenv("GAN_BASH", env["GAN_BASH"])
    monkeypatch.setenv("STUB_LOG", str(log))
    return {"repo": repo, "coverage": coverage, "plans": plans, "env": env, "tmp": tmp_path, "log": log}


def make_plan(w, scan=True):
    return gan.make_plan("drill", w["coverage"], base=Path("/"), net=TI.Net(), scan=scan,
                         reports=w["tmp"] / "no-reports", plans=w["plans"], environ={})


def spec_for(w, plan_path, name="wc", examples=None):
    d = w["tmp"] / "specs" / name
    d.mkdir(parents=True)
    text = (HERE / "specs" / "wordcount" / "spec.md").read_text()
    text += gan.WORDCOUNT_EXAMPLES if examples is None else examples
    text += f"\n## Target\n\n- codebase `drill`\n- path `wordcount.py`\n\n## Steward\n\n- plan `{plan_path}`\n"
    (d / "spec.md").write_text(text)
    return d


def test_the_plan_comes_first_and_lists_the_pin_and_the_deprecated_call(world):
    p = make_plan(world)
    plan = json.loads(p.read_text())
    assert plan["head"] == git(world["repo"], "rev-parse", "HEAD") and plan["fixes_known"]
    assert [(x["name"], x["from"], x["to"], x["file"], x["line"]) for x in plan["pins"]] == \
        [("cryptography", "46.0.7", "50.0.2", "requirements.txt", 1)]
    assert [(x["file"], x["line"], x["category"]) for x in plan["fixes"]] == [("clock.py", 6, "DeprecationWarning")]
    assert "utcnow" in plan["fixes"][0]["message"]
    md = (p.parent / "plan.md").read_text()
    assert "## Steward" in md and str(p.name) in md


def test_one_run_one_branch_with_the_pin_the_fix_and_the_spec(world):
    p = make_plan(world)
    spec = spec_for(world, p)
    before = git(world["repo"], "rev-parse", "main")
    rc = gan.run("drill", [spec], world["coverage"], base=Path("/"), plans=world["plans"], env=world["env"])
    assert rc == 0, (p.parent / sorted(x.name for x in p.parent.glob("run-*.md"))[-1]).read_text()
    assert git(world["repo"], "rev-parse", "main") == before                       # main untouched
    branch = git(world["repo"], "branch", "--list", "gan/drill-*").strip(" *")
    log = git(world["repo"], "log", "--format=%s", f"main..{branch}").splitlines()
    assert log == ["gan: wc -> wordcount.py", "gan: fix deprecated call(s) in clock.py",
                   "gan: pin cryptography 46.0.7 -> 50.0.2"]
    assert git(world["repo"], "show", f"{branch}:requirements.txt") == "cryptography==50.0.2"
    clock = git(world["repo"], "show", f"{branch}:clock.py")
    assert "utcnow" not in clock and "timezone.utc" in clock
    assert "def count_words" in git(world["repo"], "show", f"{branch}:wordcount.py")
    # exactly the three files changed: no __pycache__ or other test leftovers on the branch
    assert git(world["repo"], "diff", "--name-only", "main", branch).splitlines() == \
        ["clock.py", "requirements.txt", "wordcount.py"]
    record = sorted(p.parent.glob("run-*.md"))[-1].read_text()
    assert "## Gate: PASSED" in record and f"merge --no-ff {branch}" in record
    # the fix round's builder saw the file and the warning, never a test
    prompts = world["log"].read_text()
    fixp = prompts[prompts.index("===== builder fix clock.py"):]
    assert "datetime.datetime.utcnow()" in fixp and "line 6: DeprecationWarning" in fixp and "test_now_is_naive" not in fixp


def test_a_fix_that_does_not_remove_the_warning_stops_the_run(world, monkeypatch):
    p = make_plan(world)
    bad = world["tmp"] / "badagents"
    shutil.copytree(AGENTS, bad)
    (bad / "fix_clock.py").write_text((world["repo"] / "clock.py").read_text())     # "fixes" nothing
    env = dict(world["env"], GAN_BUILDER_CMD=world["env"]["GAN_BUILDER_CMD"].replace(str(AGENTS), str(bad)))
    monkeypatch.setenv("GAN_BUILDER_CMD", env["GAN_BUILDER_CMD"])
    rc = gan.run("drill", [spec_for(world, p)], world["coverage"], base=Path("/"), plans=world["plans"], env=env)
    assert rc == 1
    record = sorted(p.parent.glob("run-*.md"))[-1].read_text()
    assert "NOT fixed" in record and "Do not merge" in record and "## Gate" not in record
    assert world["log"].read_text().count("===== builder fix clock.py") == 2        # two attempts, then stop


def test_a_stopped_spec_resumes_on_its_own_branch(world, monkeypatch):
    """Overseer box 2: a spec that stops at round 1's sign-off (nobody answered) is
    continued later with the answer, on the same branch, without redoing the pins or fixes."""
    p = make_plan(world)
    agents = world["tmp"] / "resumeagents"
    shutil.copytree(AGENTS, agents)
    (agents / "builder_2.py").write_text((AGENTS / "builder_1.py").read_text())     # right in round 2
    (agents / "builder_1.py").write_text("def count_words(text):\n    return {}\n")  # wrong in round 1
    env = dict(world["env"], GAN_BUILDER_CMD=world["env"]["GAN_BUILDER_CMD"].replace(str(AGENTS), str(agents)))
    monkeypatch.setenv("GAN_BUILDER_CMD", env["GAN_BUILDER_CMD"])
    spec = spec_for(world, p)
    before = git(world["repo"], "rev-parse", "main")
    assert gan.run("drill", [spec], world["coverage"], base=Path("/"), plans=world["plans"], env=env, answers="") == 1
    branch = git(world["repo"], "branch", "--list", "gan/drill-*").strip(" *")
    assert git(world["repo"], "log", "--format=%s", f"main..{branch}").splitlines() == \
        ["gan: fix deprecated call(s) in clock.py", "gan: pin cryptography 46.0.7 -> 50.0.2"], "stopped before the spec"
    rc = gan.run("drill", [spec], world["coverage"], base=Path("/"), plans=world["plans"], env=env,
                 resume=branch, answers="y\n")
    record = sorted(p.parent.glob("run-*.md"))[-1].read_text()
    assert rc == 0, record
    assert git(world["repo"], "rev-parse", "main") == before, "main untouched"
    assert git(world["repo"], "branch", "--list", "gan/drill-*").strip(" *") == branch, "still one branch"
    assert git(world["repo"], "log", "--format=%s", f"main..{branch}").splitlines() == \
        ["gan: wc -> wordcount.py", "gan: fix deprecated call(s) in clock.py", "gan: pin cryptography 46.0.7 -> 50.0.2"], \
        "the spec lands on the same branch; pins and fixes are not redone"
    assert "(resumed)" in record and "## Gate: PASSED" in record
    prompts = world["log"].read_text()
    assert "--- Round 2 ---" in prompts, "the resumed run reached round 2's builder"
    tester1 = [e for e in prompts.split("\n===== ") if e.startswith("tester round 1 =====")]
    readings = [e for e in tester1 if "\nWrite the test `" in e]     # Wrong-Tests box 2's second readings
    assert len(tester1) - len(readings) == 1, \
        "round 1's tester ran once: the resume continued the run rather than starting over"
    read = [e.split("\nWrite the test `", 1)[1].split("`", 1)[0] for e in readings]
    assert read and len(read) == len(set(read)), "each failing test was read once, before the stop, not again on resume"


def test_resume_refuses_what_it_cannot_continue(world, capsys):
    p = make_plan(world)
    spec = spec_for(world, p)
    run = lambda b: gan.run("drill", [spec], world["coverage"], base=Path("/"), plans=world["plans"],  # noqa: E731
                            env=world["env"], resume=b, answers="y\n")
    for branch, why in (("gan/drill-nope", "there is no branch `gan/drill-nope`"),
                        ("feature/x", "is not a gan/drill-<stamp> branch"),
                        ("gan/drill-early", "that run stopped before its specs")):
        if branch == "gan/drill-early":
            git(world["repo"], "branch", "gan/drill-early", "main")
        capsys.readouterr()
        assert run(branch) == 2, branch
        assert why in capsys.readouterr().err, f"{branch}: refused because {why}"


def test_a_spec_without_a_current_plan_is_refused(world):
    p = make_plan(world)
    spec = spec_for(world, p)
    (world["repo"] / "new.txt").write_text("x"); git(world["repo"], "add", "-A"); git(world["repo"], "commit", "-qm", "moved on")
    assert gan.run("drill", [spec], world["coverage"], base=Path("/"), plans=world["plans"], env=world["env"]) == 2
    assert any("stale" in x for x in T.problems(spec / "spec.md", world["coverage"], Path("/")))
    nosteward = world["tmp"] / "specs" / "ns"; nosteward.mkdir(parents=True)
    (nosteward / "spec.md").write_text((HERE / "specs" / "wordcount" / "spec.md").read_text()
                                       + "\n## Target\n\n- codebase `drill`\n- path `w.py`\n")
    assert any("no ## Steward plan" in x for x in T.problems(nosteward / "spec.md", world["coverage"], Path("/")))


def test_a_plan_without_a_scan_cannot_be_run(world):
    p = make_plan(world, scan=False)
    assert not json.loads(p.read_text())["fixes_known"]
    assert "--scan" in (p.parent / "plan.md").read_text()
    assert gan.run("drill", [spec_for(world, p)], world["coverage"], base=Path("/"), plans=world["plans"],
                   env=world["env"]) == 2


def test_a_spec_without_target_is_untouched():
    assert T.problems(HERE / "specs" / "wordcount" / "spec.md", {"codebase": []}) == []


# --- Quest-Checks box 2: the spec's own examples grade the accepted code -------------------

def test_a_failing_anchor_places_nothing(world, capsys):
    """The stub builder passes the tester's tests, but counts "a-b" as one word. An example
    in the spec says otherwise, so the module is not placed on the branch."""
    p = make_plan(world)
    spec = spec_for(world, p, examples=gan.WORDCOUNT_EXAMPLES + '- `count_words("a-b")` → `{"a": 1, "b": 1}`\n')
    capsys.readouterr()
    rc = gan.run("drill", [spec], world["coverage"], base=Path("/"), plans=world["plans"], env=world["env"])
    out = capsys.readouterr().out
    record = sorted(p.parent.glob("run-*.md"))[-1].read_text()
    assert rc == 1, record
    branch = git(world["repo"], "branch", "--list", "gan/drill-*").strip(" *")
    assert "gan: wc -> wordcount.py" not in git(world["repo"], "log", "--format=%s", f"main..{branch}"), \
        "the module is not placed"
    assert "== ANCHOR  wc: anchors: 4 of 5 passed; not placed ==" in out
    assert "anchors: 4 of 5 passed (exit 1)" in record and "Do not merge" in record and "## Gate" not in record
    q = json.loads((spec / "run" / "quest.json").read_text())
    assert q["verdict"] == "ANCHOR" and 'count_words("a-b")' in q["why"]
    assert "ANCHOR FAILED: line" in (spec / "run" / "anchors.txt").read_text()


def test_the_anchors_pass_on_right_code_and_are_recorded(world):
    p = make_plan(world)
    spec = spec_for(world, p)
    assert gan.run("drill", [spec], world["coverage"], base=Path("/"), plans=world["plans"], env=world["env"]) == 0
    record = sorted(p.parent.glob("run-*.md"))[-1].read_text()
    assert "anchors: 4 of 4 passed (exit 0)" in record
    assert not (spec / "run" / "quest.json").exists()


@pytest.mark.parametrize("examples, why", [
    ("", "missing ## Examples section"),
    ("\n## Examples\n\nCounting works.\n", "is not in the form"),
], ids=["missing", "unreadable"])
def test_examples_nobody_can_grade_are_refused_before_any_agent(world, capsys, examples, why):
    p = make_plan(world)
    spec = spec_for(world, p, examples=examples)
    capsys.readouterr()
    assert gan.run("drill", [spec], world["coverage"], base=Path("/"), plans=world["plans"], env=world["env"]) == 2
    assert why in capsys.readouterr().err
    assert not world["log"].exists() or "tester round 1" not in world["log"].read_text(), "no agent ran"
    assert git(world["repo"], "branch", "--list", "gan/drill-*") == "", "no branch was made"


# --- Quest-Checks box 3: the tester's tests must catch planted bugs ---------------------------

def test_weak_tests_place_nothing(world, monkeypatch, capsys):
    """The code is right and passes every anchor, but the tester wrote one test: too few
    planted bugs are caught, so the module is not placed."""
    p = make_plan(world)
    agents = world["tmp"] / "weakagents"
    shutil.copytree(AGENTS, agents)
    (agents / "tester_1.py").write_text("from feature import count_words\n\n\ndef test_empty():\n"
                                        "    assert count_words(\"\") == {}, \"empty string returns an empty dict\"\n")
    env = dict(world["env"], GAN_TESTER_CMD=world["env"]["GAN_TESTER_CMD"].replace(str(AGENTS), str(agents)))
    spec = spec_for(world, p)
    capsys.readouterr()
    rc = gan.run("drill", [spec], world["coverage"], base=Path("/"), plans=world["plans"], env=env)
    out = capsys.readouterr().out
    record = sorted(p.parent.glob("run-*.md"))[-1].read_text()
    assert rc == 1, record
    branch = git(world["repo"], "branch", "--list", "gan/drill-*").strip(" *")
    assert "gan: wc -> wordcount.py" not in git(world["repo"], "log", "--format=%s", f"main..{branch}")
    assert "anchors: 4 of 4 passed (exit 0)" in record, "the code itself was right"
    assert "== WEAK-TESTS  wc: mutation score" in out and "; not placed ==" in out
    q = json.loads((spec / "run" / "quest.json").read_text())
    assert q["verdict"] == "WEAK-TESTS" and q["mutation"].startswith("mutation score")
    m = json.loads((spec / "run" / "mutation.json").read_text())
    assert m["score"] < m["bar"] and m["survivors"], "the survivors are saved with the run"
    assert not any(sv in out for sv in m["survivors"]), "the survivors are never printed"


def test_the_mutation_score_is_recorded_when_it_passes(world):
    p = make_plan(world)
    spec = spec_for(world, p)
    assert gan.run("drill", [spec], world["coverage"], base=Path("/"), plans=world["plans"], env=world["env"]) == 0
    record = sorted(p.parent.glob("run-*.md"))[-1].read_text()
    assert "mutation score" in record and "(exit 0)" in record.split("mutation score", 1)[1].splitlines()[0]
