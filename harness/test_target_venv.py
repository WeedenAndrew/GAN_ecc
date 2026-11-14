"""The target-venv drill: a spec that names a ## Target is graded in that codebase's own
virtual environment. Stub agents, no model, no network.

    & "C:\\Program Files\\Git\\bin\\bash.exe" harness/drill-rounds.sh      (runs this file too)

The fixture target is a git repository in a temp folder with its own `.venv`. One tiny
package, `gan_drill_onlyhere`, is installed into that venv by pip from a local folder
(a wheel built here, `--no-index`), and GAN_ecc's own venvs do not have it. The stub
builder's code imports it, so the same spec passes when the target's interpreter grades
it and fails when GAN_ecc's does. Both are shown.

How the fixture venv gets pytest without a network: a `.pth` file in it points at the
site-packages folder of the interpreter running this drill. That lends the target venv
GAN_ecc's packages; it does not lend GAN_ecc the target's.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import sysconfig
import textwrap
import zipfile
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "steward")]
import gan  # noqa: E402
import target as T  # noqa: E402
import test_installed as TI  # noqa: E402   (its recorded-PyPI Net)

WIN = os.name == "nt"
VENV_LIST = [".venv/Scripts/python.exe", ".venv/bin/python"]
PKG = "gan_drill_onlyhere"
NONFUNCTIONAL = f"- The only package beyond the standard library is `{PKG}`, which the target pins."
SPEC = f"""# Feature: twice

## What it must do

`twice(n)` returns the whole number n doubled, by calling `{PKG}.double`.
Anything that is not an int (a bool counts as not an int) is a `ValueError`.

## Examples

- `twice(2)` → `4`
- `twice(-3)` → `-6`
- `twice("a")` raises `ValueError`

## Non-functional

{NONFUNCTIONAL}

## Resources

none — pure arithmetic; no infrastructure.

## Contract

- **Module:** `feature`
- **Public:** `twice`
- **Signature:** `twice(n: int) -> int`
- **Raises:** `ValueError` for anything that is not an int.
- **Frozen:** yes
"""
BUILDER = f"""from {PKG} import double


def twice(n):
    if isinstance(n, bool) or not isinstance(n, int):
        raise ValueError("n must be an int")
    return double(n)
"""
TESTER = """import pytest
from feature import twice


def test_doubles_a_positive_number():
    assert twice(2) == 4, "n doubled"


def test_doubles_zero_and_a_negative_number():
    assert twice(0) == 0, "n doubled"
    assert twice(-3) == -6, "n doubled"


def test_text_is_refused():
    with pytest.raises(ValueError):
        twice("a")


def test_a_bool_is_refused():
    with pytest.raises(ValueError):
        twice(True)


def test_a_float_is_refused():
    with pytest.raises(ValueError):
        twice(1.5)
"""


def git(repo, *a):
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *a],
                          capture_output=True, text=True, check=True).stdout.strip()


def venv_python(venv: Path) -> Path:
    return venv / ("Scripts/python.exe" if WIN else "bin/python")


def make_wheel(folder: Path) -> None:
    """A real wheel of the tiny package, written by hand so that no build tool is needed."""
    folder.mkdir(parents=True, exist_ok=True)
    info = f"{PKG}-1.0.dist-info"
    files = {f"{PKG}/__init__.py": "def double(n):\n    return n * 2\n",
             f"{info}/METADATA": "Metadata-Version: 2.1\nName: gan-drill-onlyhere\nVersion: 1.0\n",
             f"{info}/WHEEL": "Wheel-Version: 1.0\nGenerator: gan-drill\nRoot-Is-Purelib: true\nTag: py3-none-any\n"}
    record = ""
    for name, text in files.items():
        digest = base64.urlsafe_b64encode(hashlib.sha256(text.encode()).digest()).rstrip(b"=").decode()
        record += f"{name},sha256={digest},{len(text.encode())}\n"
    files[f"{info}/RECORD"] = record + f"{info}/RECORD,,\n"
    with zipfile.ZipFile(folder / f"{PKG}-1.0-py3-none-any.whl", "w") as z:
        for name, text in files.items():
            z.writestr(name, text)


def make_venv(venv: Path, lend_pytest: bool) -> Path:
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(venv)], check=True, capture_output=True)
    py = venv_python(venv)
    if lend_pytest:
        site = subprocess.run([str(py), "-c", "import sysconfig; print(sysconfig.get_paths()['purelib'])"],
                              capture_output=True, text=True, check=True).stdout.strip()
        Path(site, "lent_by_the_drill.pth").write_text(sysconfig.get_paths()["purelib"] + "\n", encoding="utf-8")
    return py


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("target-venv")
    mp = pytest.MonkeyPatch()
    for k, v in {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                 "GIT_COMMITTER_EMAIL": "t@t"}.items():
        mp.setenv(k, v)
    repo = tmp / "tgt"
    (repo / "tests").mkdir(parents=True)
    (repo / ".gitignore").write_text(".venv/\n.novenv/\n.bare/\n__pycache__/\n")
    (repo / "tests" / "test_nothing.py").write_text("def test_nothing():\n    assert True\n")
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    git(repo, "add", "-A"); git(repo, "commit", "-qm", "base")

    py = make_venv(repo / ".venv", lend_pytest=True)
    make_wheel(tmp / "wheels")
    # pip, run from the harness's interpreter, installs into the target's venv from the local folder only
    subprocess.run([sys.executable, "-m", "pip", "--python", str(py), "install", "-q", "--disable-pip-version-check",
                    "--no-index", "--find-links", str(tmp / "wheels"), "gan-drill-onlyhere"],
                   check=True, capture_output=True, text=True)
    bare = make_venv(repo / ".bare", lend_pytest=False)            # a venv with no pytest in it

    agents = tmp / "agents"
    agents.mkdir()
    (agents / "builder_1.py").write_text(BUILDER)
    (agents / "tester_1.py").write_text(TESTER)
    tests = [["$PY", "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"]]

    def coverage(python: list[str], gate: list | None = None) -> dict:
        return {"codebase": [{"name": "tgt", "root": str(repo), "requirements": [], "tests": tests, "python": python,
                              "gate": gate or [["$HOST_PYTHON", "-c", "print('the gate ran')"]]}]}

    stub = f'"{sys.executable}" "{HERE / "stub_agent.py"}"'
    env = dict(os.environ, GAN_TESTER_CMD=f'{stub} tester "{agents}"', GAN_BUILDER_CMD=f'{stub} builder "{agents}"',
               GAN_BASH=os.environ.get("GAN_BASH", "bash"), GAN_STATE_DIR=str(tmp / "state"))
    for var in ("GAN_TESTER_TICKET", "GAN_READER_CMD", "GAN_REVIEWER_CMD", "GAN_COVERAGE", "GAN_BASE"):
        env.pop(var, None)
        mp.delenv(var, raising=False)
    mp.setenv("GAN_BUILDER_CMD", env["GAN_BUILDER_CMD"])
    mp.setenv("GAN_BASH", env["GAN_BASH"])
    w = {"tmp": tmp, "repo": repo, "py": py, "bare": bare, "coverage": coverage, "env": env, "n": 0}
    yield w
    mp.undo()


def case(w, python: list[str], gate: list | None = None):
    """A fresh plan, spec folder and prompt log for one run against the fixture target."""
    w["n"] += 1
    d = w["tmp"] / f"case-{w['n']}"
    cov = w["coverage"](python, gate)
    plan = gan.make_plan("tgt", w["coverage"](VENV_LIST), base=Path("/"), net=TI.Net(), scan=True,
                         reports=d / "no-reports", plans=d / "plans", environ={})
    spec = d / "specs" / "twice"
    spec.mkdir(parents=True)
    (spec / "spec.md").write_text(SPEC + f"\n## Target\n\n- codebase `tgt`\n- path `twice.py`\n\n"
                                         f"## Steward\n\n- plan `{plan}`\n", encoding="utf-8")
    log = d / "prompts.log"
    return cov, d / "plans", spec, log, dict(w["env"], STUB_LOG=str(log)), plan


def run(w, python: list[str]):
    cov, plans, spec, log, env, plan = case(w, python)
    rc = gan.run("tgt", [spec], cov, base=Path("/"), plans=plans, env=env, answers="")
    record = sorted(plan.parent.glob("run-*.md"))[-1].read_text(encoding="utf-8") if list(plan.parent.glob("run-*.md")) else ""
    return rc, spec, log, record


def test_the_fixture_package_is_only_in_the_targets_venv(world):
    has = lambda py: subprocess.run([str(py), "-c", f"import {PKG}"], capture_output=True).returncode == 0  # noqa: E731
    assert has(world["py"]), "the target's venv has the package"
    assert not has(sys.executable), "the harness's interpreter does not"
    nitric = HERE / ".venv-nitric" / ("Scripts/python.exe" if WIN else "bin/python")
    assert not nitric.is_file() or not has(nitric), "nor does the Nitric runner's venv"


def test_a_target_spec_passes_in_the_targets_own_venv(world):
    rc, spec, log, record = run(world, VENV_LIST)
    assert rc == 0, record
    py = str(world["py"])
    version = subprocess.run([py, "-c", "import sys; print('%d.%d.%d' % sys.version_info[:3])"],
                             capture_output=True, text=True).stdout.strip()
    meta = json.loads((spec / "run" / "run.json").read_text())
    assert os.path.samefile(meta["python"], py) and meta["python_version"] == version, meta
    assert f"graded with `{meta['python']}` (Python {version}), tgt's own environment" in record
    summary = json.loads((spec / "run" / "rounds.json").read_text())
    assert summary["verdict"] == "PASS" and summary["rounds"][0]["passed"] == 5, summary
    # the anchors and the mutation run used the same interpreter: on the harness's they cannot import the code
    assert "anchors: 3 of 3 passed (exit 0)" in record
    assert "mutation score" in record and "(exit 0)" in record.split("mutation score", 1)[1].splitlines()[0]
    assert "## Gate: PASSED" in record
    branch = git(world["repo"], "branch", "--list", "gan/tgt-*").split()[-1]
    assert f"from {PKG} import double" in git(world["repo"], "show", f"{branch}:twice.py")
    # both agents were told the packages in the spec's own words, and nothing about the environment
    prompts = log.read_text(encoding="utf-8")
    entries = [e for e in prompts.split("\n===== ") if e.startswith(("tester round", "builder round"))]
    assert len(entries) == 2, [e[:40] for e in entries]
    for e in entries:
        assert "Packages: import only what the specification's Non-functional section allows." in e
        assert e.count(NONFUNCTIONAL) == 2, "the spec's line, once in the spec and once in the note"
    for leak in (py, str(world["repo"]), ".venv", version, "site-packages"):
        assert leak not in prompts, f"a prompt holds something about the environment: {leak}"


def test_the_same_spec_fails_when_the_harness_interpreter_grades_it(world):
    """The same spec, agents and target; only the coverage differs: it names the harness's
    interpreter, as every codebase did before this change. The code cannot be imported."""
    rc, spec, log, record = run(world, ["$HOST_PYTHON"])
    assert rc == 1, record
    meta = json.loads((spec / "run" / "run.json").read_text())
    assert os.path.samefile(meta["python"], sys.executable)
    assert f"graded with `{meta['python']}`" in record and "the harness's interpreter" in record
    summary = json.loads((spec / "run" / "rounds.json").read_text())
    assert summary["verdict"] != "PASS" and summary["rounds"][0]["passed"] == 0, summary
    report = (spec / "run" / "report.xml").read_text(encoding="utf-8")
    assert "ModuleNotFoundError" in report and PKG in report
    assert "Do not merge" in record and "placed at" not in record


def test_anchors_and_mutation_use_the_targets_interpreter_on_their_own(world):
    """anchors.py and mutation.py, run by hand on a finished run (as quest.sh runs them)."""
    cov, plans, spec, log, env, plan = case(world, VENV_LIST)
    rd = spec / "run"
    (rd / "impl").mkdir(parents=True); (rd / "tests").mkdir()
    (rd / "impl" / "feature.py").write_text(BUILDER)
    (rd / "tests" / "test_feature.py").write_text(TESTER)

    def both(coverage: dict) -> tuple[subprocess.CompletedProcess, subprocess.CompletedProcess]:
        cf = spec.parent / "coverage.json"
        cf.write_text(json.dumps(coverage))
        e = dict(env, GAN_COVERAGE=str(cf), GAN_BASE="/")
        a = subprocess.run([sys.executable, str(HERE / "anchors.py"), "--spec", str(spec / "spec.md"),
                            "--impl", str(rd / "impl" / "feature.py")], capture_output=True, text=True, env=e)
        m = subprocess.run([sys.executable, str(HERE / "mutation.py"), "--spec", str(spec / "spec.md"),
                            "--run-dir", str(rd)], capture_output=True, text=True, env=e)
        return a, m
    a, m = both(cov)
    assert a.returncode == 0 and a.stdout.strip() == "anchors: 3 of 3 passed", a.stdout + a.stderr
    assert m.returncode == 0 and m.stdout.strip().startswith("mutation score"), m.stdout + m.stderr
    a, m = both(world["coverage"](["$HOST_PYTHON"]))
    assert a.returncode == 1 and "anchors: 0 of 3 passed" in a.stdout, a.stdout + a.stderr
    # the test file cannot import the code there, so it counts as one wrong test and catches nothing
    assert m.returncode == 1 and "mutation score 0.00: 0 of 3 planted bugs caught" in m.stdout, m.stdout + m.stderr


def test_a_missing_venv_is_refused_before_any_agent(world, capsys):
    missing = [".novenv/Scripts/python.exe", ".novenv/bin/python"]
    # the gate is where coverage.toml says how a codebase's venv is made; the refusal quotes it
    cov, plans, spec, log, env, plan = case(world, missing, [["$HOST_PYTHON", "-m", "venv", ".venv"],
                                                             ["$VENV_PY", "-m", "pip", "install", "-q", "-e", ".[dev]"],
                                                             ["$VENV_PY", "-m", "pytest"]])
    before = git(world["repo"], "branch", "--list", "gan/tgt-*")
    capsys.readouterr()
    assert gan.run("tgt", [spec], cov, base=Path("/"), plans=plans, env=env, answers="") == 2
    err = capsys.readouterr().err
    assert "REFUSED twice: tgt's virtual environment is missing" in err
    assert ".novenv/Scripts/python.exe" in err and str(world["repo"]) in err, "it names the path"
    assert "python -m venv .venv" in err and "-m pip install -q -e .[dev]" in err, "and how to make it"
    assert not log.exists(), "no agent ran"
    assert git(world["repo"], "branch", "--list", "gan/tgt-*") == before, "no branch was made"
    # rounds.py on its own refuses the same way
    cf = spec.parent / "coverage.json"
    cf.write_text(json.dumps(cov))
    p = subprocess.run([sys.executable, str(HERE / "rounds.py"), str(spec)], input="", capture_output=True, text=True,
                       env=dict(env, GAN_COVERAGE=str(cf), GAN_BASE="/"))
    assert p.returncode == 2 and "REFUSED: tgt's virtual environment is missing" in p.stderr, p.stdout + p.stderr
    assert not log.exists() and not (spec / "run").exists(), "no agent ran and no run folder was made"


def test_a_venv_without_pytest_is_refused_before_any_agent(world, capsys):
    rel = world["bare"].relative_to(world["repo"]).as_posix()
    cov, plans, spec, log, env, plan = case(world, [rel])
    capsys.readouterr()
    assert gan.run("tgt", [spec], cov, base=Path("/"), plans=plans, env=env, answers="") == 2
    err = capsys.readouterr().err
    assert "tgt's virtual environment has no pytest" in err and "-m pip install pytest" in err
    assert not log.exists(), "no agent ran"


def test_a_spec_with_resources_needs_the_nitric_sdk_in_the_targets_venv(world):
    cov, plans, spec, log, env, plan = case(world, VENV_LIST)
    g = T.grader(spec / "spec.md", cov, Path("/"), nitric=True)
    assert "tgt's virtual environment has no Nitric SDK" in g["problem"] and "nitric start" in g["problem"]
    assert T.grader(spec / "spec.md", cov, Path("/"))["problem"] == ""


def test_a_spec_without_target_is_graded_as_before(world, tmp_path):
    """No ## Target: the harness's interpreter, and the prompts get no packages note, even
    when the coverage in force names a codebase with its own venv."""
    plain = HERE / "specs" / "wordcount" / "spec.md"
    g = T.grader(plain, world["coverage"](VENV_LIST), Path("/"))
    assert g == {"python": sys.executable, "version": "%d.%d.%d" % sys.version_info[:3], "own": False,
                 "target": None, "problem": ""}
    spec_dir = tmp_path / "spec"
    spec_dir.mkdir()
    shutil.copy(plain, spec_dir / "spec.md")
    log = tmp_path / "prompts.log"
    stub = f'"{sys.executable}" "{HERE / "stub_agent.py"}"'
    drill = HERE / "drills" / "rounds" / "pass"
    cf = tmp_path / "coverage.json"
    cf.write_text(json.dumps(world["coverage"](VENV_LIST)))
    env = dict(world["env"], GAN_TESTER_CMD=f'{stub} tester "{drill}"', GAN_BUILDER_CMD=f'{stub} builder "{drill}"',
               STUB_LOG=str(log), GAN_STATE_DIR=str(tmp_path / "state"), GAN_COVERAGE=str(cf), GAN_BASE="/")
    p = subprocess.run([sys.executable, str(HERE / "rounds.py"), str(spec_dir)], input="", env=env,
                       capture_output=True, text=True, timeout=300)
    assert p.returncode == 0, p.stdout + p.stderr
    meta = json.loads((spec_dir / "run" / "run.json").read_text())
    assert meta["python"] == sys.executable and meta["python_version"] == "%d.%d.%d" % sys.version_info[:3]
    assert "Packages:" not in log.read_text(encoding="utf-8")


def test_the_packages_note_is_the_specs_own_words():
    note = T.packages_note(SPEC)
    assert note.endswith(NONFUNCTIONAL) and note.count("\n") == 1
    assert "standard library only" in T.packages_note("# Feature\n\n## Contract\n\n- **Module:** `feature`\n")


def test_the_nitric_runner_takes_the_targets_interpreter(world, tmp_path):
    """nitric_pytest.py --python: pytest inside `nitric start` runs on the interpreter given.
    Real `nitric start` (Docker Desktop must be running), as the round loop's drills use."""
    rd = tmp_path / "rd"
    (rd / "impl").mkdir(parents=True); (rd / "tests").mkdir()
    (rd / "impl" / "feature.py").write_text(BUILDER)
    (rd / "tests" / "test_feature.py").write_text(textwrap.dedent("""\
        from feature import twice


        def test_doubles():
            assert twice(2) == 4, "n doubled"
        """))

    def grade(*extra: str) -> tuple[str, str]:
        p = subprocess.run([sys.executable, str(HERE / "nitric_pytest.py"), "--run-dir", ".", *extra], cwd=rd,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
        assert p.returncode == 0 and (rd / "report.xml").is_file(), p.stdout + p.stderr
        return (rd / "report.xml").read_text(encoding="utf-8"), p.stdout
    report, out = grade("--python", str(world["py"]))
    assert 'failures="0"' in report and 'errors="0"' in report and 'tests="1"' in report, report
    assert f"interpreter {world['py'].resolve()}" in out
    report, out = grade()                                   # the runner's own venv: the code cannot be imported
    assert "ModuleNotFoundError" in report and PKG in report, report
