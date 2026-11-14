"""The database drill: a spec that declares a database, graded in a target's own venv,
inside a real `nitric start`. Stub agents, no model.

    & "C:\\Program Files\\Git\\bin\\bash.exe" harness/drill-rounds.sh      (runs this file too)

This is the path the 2026-11-14 target-venv work named as not drilled: a spec WITH
resources, graded on a target's own interpreter. The spec's `## Resources` lists one
database. The stub builder's code declares it with `sql("drill-notes")`, asks Nitric for
the connection string, opens it with asyncpg, creates a table, writes a row and reads it
back. The stub tester's tests check that round trip. Docker Desktop must be running.

The packages. The fixture target's `.venv` needs the Nitric SDK, asyncpg and pytest, and
asyncpg is in none of GAN_ecc's venvs. They are installed from PyPI ONCE, pinned, into
`harness/.venv-sql-drill/py<version>/` (not committed), and every later run reuses that
folder and needs no network. The fixture `.venv` itself is made fresh in a temp folder
each run and is lent that folder's packages by a `.pth` file, as test_target_venv.py
lends pytest. With no network and no such folder yet, the drill fails and says so; it
is never skipped.

What is NOT shown here: that the run fails without `preview: [sql-databases]`. On
Andrew's PC (Nitric CLI 1.61.1, 2026-11-14) the same code passed with and without the
line, so there is no failure to show. The line is written because Nitric's SQL page
names it (nitric_pytest.py, project_yaml), and this drill checks that it is written.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "steward")]
import gan  # noqa: E402
import nitric_pytest as NP  # noqa: E402
import test_installed as TI  # noqa: E402   (its recorded-PyPI Net)

WIN = os.name == "nt"
VENV_LIST = [".venv/Scripts/python.exe", ".venv/bin/python"]
# The fixture venv's pins. The SDK is the runner's own pin; pytest is the version this
# drill itself runs on. asyncpg 0.32.0 is the pin custom_Database's requirements.txt has.
ASYNCPG_PIN = "asyncpg==0.32.0"
PINS = [NP.SDK_PIN, ASYNCPG_PIN, f"pytest=={pytest.__version__}"]
CACHE = HERE / ".venv-sql-drill" / ("py%d%d" % sys.version_info[:2])

NONFUNCTIONAL = "- The only packages beyond the standard library are `nitric` and `asyncpg`, which the target pins."
SPEC = f"""# Feature: notes kept in a database

## What it must do

- `save_note(key, text)` stores the text under the key in the declared database.
  Saving again for the same key replaces the text. It returns `None`.
- `read_note(key)` returns the stored text, or `None` if that key was never saved.
- Keys are compared after stripping whitespace.

## Errors

Raise `ValueError` when:

- `key` is not a `str`, or is empty after stripping.
- `text` is not a `str`.

## Edge cases

- An empty text is stored, and read back as `""`.

## Examples

- `save_note("anchor-key", "hello")` → `None`
- `read_note("anchor-key-that-was-never-saved")` → `None`
- `save_note("  ", "x")` raises `ValueError`

## Non-functional

{NONFUNCTIONAL}

## Resources

- database `drill-notes` — one table of notes, keyed by the note's key

## Contract

- **Module:** `feature`
- **Public:** `save_note`, `read_note`
- **Signature:** `async save_note(key: str, text: str) -> None`, `async read_note(key: str) -> str | None`
- **Raises:** `ValueError` for a bad key or text.
- **Frozen:** yes
"""
BUILDER = '''import asyncpg
from nitric.resources import sql

notes = sql("drill-notes")
TABLE = "CREATE TABLE IF NOT EXISTS notes (key text PRIMARY KEY, body text NOT NULL)"
UPSERT = "INSERT INTO notes (key, body) VALUES ($1, $2) ON CONFLICT (key) DO UPDATE SET body = EXCLUDED.body"


def _clean(key):
    if not isinstance(key, str) or not key.strip():
        raise ValueError("key must be a non-empty str")
    return key.strip()


async def _connect():
    conn = await asyncpg.connect(await notes.connection_string())
    await conn.execute(TABLE)
    return conn


async def save_note(key, text):
    key = _clean(key)
    if not isinstance(text, str):
        raise ValueError("text must be a str")
    conn = await _connect()
    try:
        await conn.execute(UPSERT, key, text)
    finally:
        await conn.close()


async def read_note(key):
    key = _clean(key)
    conn = await _connect()
    try:
        return await conn.fetchval("SELECT body FROM notes WHERE key = $1", key)
    finally:
        await conn.close()
'''
# The local PostgreSQL keeps its rows between runs (a Docker volume named after the
# project), so every test uses a key nobody has used before.
TESTER = '''import asyncio
import uuid

import pytest

LOOP = asyncio.new_event_loop()
asyncio.set_event_loop(LOOP)

from feature import read_note, save_note  # noqa: E402


def done(coro):
    return LOOP.run_until_complete(coro)


def fresh():
    return "drill-" + uuid.uuid4().hex


def test_a_saved_note_is_read_back():
    key = fresh()
    assert done(save_note(key, "hello")) is None, "save_note returns None"
    assert done(read_note(key)) == "hello", "the stored text is returned"


def test_a_key_never_saved_reads_as_none():
    assert done(read_note(fresh())) is None, "None if that key was never saved"


def test_saving_again_replaces_the_text():
    key = fresh()
    done(save_note(key, "first"))
    done(save_note(key, "second"))
    assert done(read_note(key)) == "second", "saving again for the same key replaces the text"


def test_keys_are_compared_after_stripping():
    key = fresh()
    done(save_note("  " + key + " ", "padded"))
    assert done(read_note(key)) == "padded", "keys are compared after stripping whitespace"


def test_an_empty_text_is_stored():
    key = fresh()
    done(save_note(key, ""))
    assert done(read_note(key)) == "", "an empty text is stored and read back"


def test_an_empty_key_is_refused():
    with pytest.raises(ValueError):
        done(save_note("   ", "x"))
    with pytest.raises(ValueError):
        done(read_note(""))


def test_a_key_that_is_not_text_is_refused():
    with pytest.raises(ValueError):
        done(save_note(7, "x"))


def test_a_text_that_is_not_text_is_refused():
    with pytest.raises(ValueError):
        done(save_note(fresh(), 7))
'''


def git(repo, *a):
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *a],
                          capture_output=True, text=True, check=True).stdout.strip()


def venv_python(venv: Path) -> Path:
    return venv / ("Scripts/python.exe" if WIN else "bin/python")


def has(py, module: str) -> bool:
    return subprocess.run([str(py), "-c", f"import {module}"], capture_output=True).returncode == 0


def packages() -> Path:
    """The folder that holds the drill's pinned packages -> its site-packages.

    Made once per Python version, from PyPI; a later run finds the pins already there
    and touches no network. Nothing is ever removed: a changed pin is installed over
    the old one."""
    py, stamp = venv_python(CACHE), CACHE / ".pins-installed"
    if not py.is_file():
        subprocess.run([sys.executable, "-m", "venv", str(CACHE)], check=True, capture_output=True)
    if not stamp.is_file() or stamp.read_text(encoding="utf-8").split() != PINS:
        p = subprocess.run([str(py), "-m", "pip", "install", "-q", "--disable-pip-version-check", *PINS],
                           capture_output=True, text=True)
        assert p.returncode == 0, (f"the database drill needs {', '.join(PINS)} from PyPI once, in {CACHE}, and pip "
                                   f"could not install them (no network?): {(p.stderr or p.stdout).strip()[-400:]}")
        stamp.write_text("\n".join(PINS) + "\n", encoding="utf-8")
    return Path(subprocess.run([str(py), "-c", "import sysconfig; print(sysconfig.get_paths()['purelib'])"],
                               capture_output=True, text=True, check=True).stdout.strip())


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("sql-spec")
    mp = pytest.MonkeyPatch()
    for k, v in {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                 "GIT_COMMITTER_EMAIL": "t@t"}.items():
        mp.setenv(k, v)
    repo = tmp / "tgt"
    (repo / "tests").mkdir(parents=True)
    (repo / ".gitignore").write_text(".venv/\n__pycache__/\n")
    (repo / "tests" / "test_nothing.py").write_text("def test_nothing():\n    assert True\n")
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    git(repo, "add", "-A"); git(repo, "commit", "-qm", "base")

    # the target's own venv: a fresh one, lent the pinned packages
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(repo / ".venv")], check=True, capture_output=True)
    py = venv_python(repo / ".venv")
    site = subprocess.run([str(py), "-c", "import sysconfig; print(sysconfig.get_paths()['purelib'])"],
                          capture_output=True, text=True, check=True).stdout.strip()
    Path(site, "lent_by_the_drill.pth").write_text(str(packages()) + "\n", encoding="utf-8")

    agents = tmp / "agents"
    agents.mkdir()
    (agents / "builder_1.py").write_text(BUILDER)
    (agents / "tester_1.py").write_text(TESTER)
    coverage = {"codebase": [{"name": "tgt", "root": str(repo), "requirements": [], "python": VENV_LIST,
                              "tests": [["$PY", "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"]],
                              "gate": [["$HOST_PYTHON", "-c", "print('the gate ran')"]]}]}
    stub = f'"{sys.executable}" "{HERE / "stub_agent.py"}"'
    env = dict(os.environ, GAN_TESTER_CMD=f'{stub} tester "{agents}"', GAN_BUILDER_CMD=f'{stub} builder "{agents}"',
               GAN_BASH=os.environ.get("GAN_BASH", "bash"), GAN_STATE_DIR=str(tmp / "state"),
               STUB_LOG=str(tmp / "prompts.log"))
    for var in ("GAN_TESTER_TICKET", "GAN_READER_CMD", "GAN_REVIEWER_CMD", "GAN_COVERAGE", "GAN_BASE"):
        env.pop(var, None)
        mp.delenv(var, raising=False)
    mp.setenv("GAN_BUILDER_CMD", env["GAN_BUILDER_CMD"])
    mp.setenv("GAN_BASH", env["GAN_BASH"])
    yield {"tmp": tmp, "repo": repo, "py": py, "coverage": coverage, "env": env}
    mp.undo()


def test_the_driver_is_only_in_the_targets_venv(world):
    assert has(world["py"], "asyncpg") and has(world["py"], "nitric") and has(world["py"], "pytest"), \
        "the target's venv holds the driver, the Nitric SDK and pytest"
    assert not has(sys.executable, "asyncpg"), "the harness's interpreter has no driver"
    assert not has(NP.venv_python(), "asyncpg"), "nor does the Nitric runner's venv"


def test_the_runner_writes_the_sql_preview_line():
    y = NP.project_yaml("gan-ecc-grade", "C:/x/python.exe")
    assert y.endswith("preview:\n  - sql-databases\n"), y
    assert y.startswith("name: gan-ecc-grade\nservices:\n  - match: services/*.py\n    start: C:/x/python.exe $SERVICE_PATH\n")


def test_a_database_spec_passes_in_the_targets_own_venv(world):
    """The whole run: the plan, round 1 graded inside `nitric start` on the target's
    interpreter, the anchors, the planted bugs, the code placed on the run's branch."""
    d = world["tmp"] / "run"
    plan = gan.make_plan("tgt", world["coverage"], base=Path("/"), net=TI.Net(), scan=True,
                         reports=d / "no-reports", plans=d / "plans", environ={})
    spec = d / "specs" / "notes"
    spec.mkdir(parents=True)
    (spec / "spec.md").write_text(SPEC + f"\n## Target\n\n- codebase `tgt`\n- path `notes.py`\n\n"
                                         f"## Steward\n\n- plan `{plan}`\n", encoding="utf-8")
    rc = gan.run("tgt", [spec], world["coverage"], base=Path("/"), plans=d / "plans", env=world["env"], answers="")
    records = sorted(plan.parent.glob("run-*.md"))
    record = records[-1].read_text(encoding="utf-8") if records else ""
    assert rc == 0, record
    py = str(world["py"])
    meta = json.loads((spec / "run" / "run.json").read_text())
    assert os.path.samefile(meta["python"], py), meta
    assert f"graded with `{meta['python']}`" in record and "tgt's own environment" in record
    summary = json.loads((spec / "run" / "rounds.json").read_text())
    assert summary["verdict"] == "PASS" and summary["rounds"][0]["passed"] == 8, summary
    assert "anchors: 3 of 3 passed (exit 0)" in record
    assert "mutation score" in record and "(exit 0)" in record.split("mutation score", 1)[1].splitlines()[0]
    assert "## Gate: PASSED" in record
    branch = git(world["repo"], "branch", "--list", "gan/tgt-*").split()[-1]
    assert 'sql("drill-notes")' in git(world["repo"], "show", f"{branch}:notes.py")
    # both agents got the spec's packages line and nothing about the environment
    prompts = Path(world["env"]["STUB_LOG"]).read_text(encoding="utf-8")
    assert NONFUNCTIONAL in prompts
    for leak in (py, str(world["repo"]), ".venv", "site-packages", str(CACHE)):
        assert leak not in prompts, f"a prompt holds something about the environment: {leak}"


def test_the_round_trip_inside_nitric_start_and_not_without_the_driver(world, tmp_path):
    """nitric_pytest.py on its own, as rounds.py calls it: the same code and tests pass on
    the target's interpreter and cannot be imported on the runner's own venv, which has
    no driver. The project it leaves behind shows the preview line and the wait."""
    rd = tmp_path / "rd"
    (rd / "impl").mkdir(parents=True); (rd / "tests").mkdir()
    (rd / "impl" / "feature.py").write_text(BUILDER)
    (rd / "tests" / "test_feature.py").write_text(TESTER)

    def grade(*extra: str) -> tuple[str, str]:
        p = subprocess.run([sys.executable, str(HERE / "nitric_pytest.py"), "--run-dir", ".", *extra], cwd=rd,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
        assert p.returncode == 0 and (rd / "report.xml").is_file(), p.stdout + p.stderr
        return (rd / "report.xml").read_text(encoding="utf-8"), p.stdout
    report, out = grade("--python", str(world["py"]))
    assert 'tests="8"' in report and 'failures="0"' in report and 'errors="0"' in report, report + out
    assert "the code declares a database: waited " in out, out
    assert f"interpreter {world['py'].resolve()}" in out
    yaml = (rd / ".nitric-project" / "nitric.yaml").read_text(encoding="utf-8")
    assert "preview:\n  - sql-databases\n" in yaml, yaml
    report, out = grade()                                   # the runner's own venv: no driver there
    assert "ModuleNotFoundError" in report and "asyncpg" in report, report
