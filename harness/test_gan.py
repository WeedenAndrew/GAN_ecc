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
    monkeypatch.setenv("GAN_BUILDER_CMD", env["GAN_BUILDER_CMD"])
    monkeypatch.setenv("GAN_BASH", env["GAN_BASH"])
    monkeypatch.setenv("STUB_LOG", str(log))
    return {"repo": repo, "coverage": coverage, "plans": plans, "env": env, "tmp": tmp_path, "log": log}


def make_plan(w, scan=True):
    return gan.make_plan("drill", w["coverage"], base=Path("/"), net=TI.Net(), scan=scan,
                         reports=w["tmp"] / "no-reports", plans=w["plans"], environ={})


def spec_for(w, plan_path, name="wc"):
    d = w["tmp"] / "specs" / name
    d.mkdir(parents=True)
    text = (HERE / "specs" / "wordcount" / "spec.md").read_text()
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
