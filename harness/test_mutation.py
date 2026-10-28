"""Quest-Checks box 3: the mutation score grades the tester's tests. No model. Plain-pytest
specs here; the Nitric mode's own service script is run directly (without nitric) to check
that it grades planted bugs exactly as mutate.kills() does."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "overhead")]
import mutate as M  # noqa: E402
import nitric_pytest as N  # noqa: E402

SPEC = """# Feature: clamp

## Resources

none — pure arithmetic; no infrastructure.

## Contract

- **Module:** `feature`
- **Public:** `clamp`
- **Signature:** `clamp(n: int, lo: int, hi: int) -> int`

## Examples

- `clamp(5, 0, 10)` → `5`
"""
CODE = """def clamp(n, lo, hi):
    if lo > hi:
        raise ValueError("lo > hi")
    if n < lo:
        return lo
    if n > hi:
        return hi
    return n
"""
STRONG = """import pytest
from feature import clamp


def test_inside():
    assert clamp(5, 0, 10) == 5


def test_below():
    assert clamp(-1, 0, 10) == 0


def test_above():
    assert clamp(11, 0, 10) == 10


def test_edges():
    assert clamp(0, 0, 10) == 0 and clamp(10, 0, 10) == 10


def test_bad_range():
    with pytest.raises(ValueError):
        clamp(1, 5, 0)


def test_equal_range():
    assert clamp(3, 3, 3) == 3
"""
WEAK = "from feature import clamp\n\n\ndef test_inside():\n    assert clamp(5, 0, 10) == 5\n"


@pytest.fixture
def run_dir(tmp_path):
    def make(tests: str, code: str = CODE) -> tuple[Path, Path]:
        (tmp_path / "spec.md").write_text(SPEC, encoding="utf-8")
        rd = tmp_path / "run"
        (rd / "impl").mkdir(parents=True, exist_ok=True)
        (rd / "tests").mkdir(parents=True, exist_ok=True)
        (rd / "impl" / "feature.py").write_text(code, encoding="utf-8")
        (rd / "tests" / "test_feature.py").write_text(tests, encoding="utf-8")
        return tmp_path / "spec.md", rd
    return make


def cli(spec: Path, rd: Path, **env) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(HERE / "mutation.py"), "--spec", str(spec), "--run-dir", str(rd)],
                          capture_output=True, text=True, encoding="utf-8", env=dict(os.environ, **env))


def test_a_strong_suite_passes_and_equivalent_bugs_count_as_missed(run_dir):
    """`n < lo` -> `n <= lo` and `n > hi` -> `n >= hi` return the same value at the edge:
    no test can catch them. With one suite they cannot be told from missed bugs, so they
    count against the score (the strict default the DoD names), and are listed."""
    spec, rd = run_dir(STRONG)
    r = cli(spec, rd)
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.strip() == "mutation score 0.67: 4 of 6 planted bugs caught (bar 0.60)"
    assert json.loads((rd / "mutation.json").read_text())["survivors"] == ["line 4: Lt -> LtE", "line 6: Gt -> GtE"]


def test_a_weak_suite_is_blocked_and_its_survivors_are_saved_not_printed(run_dir):
    spec, rd = run_dir(WEAK)
    r = cli(spec, rd)
    assert r.returncode == 1, r.stdout + r.stderr
    saved = json.loads((rd / "mutation.json").read_text())
    assert saved["score"] < 0.60 and saved["survivors"] and saved["planted"] == saved["caught"] + len(saved["survivors"])
    assert not any(s in r.stdout for s in saved["survivors"]), "survivors stay in the file"


def test_the_bar_can_be_set(run_dir):
    assert cli(*run_dir(WEAK), GAN_MUTATION_BAR="0.05").returncode == 0


def test_a_wrong_test_is_left_out_and_noted(run_dir):
    r = cli(*run_dir(STRONG + "\n\ndef test_wrong():\n    assert clamp(1, 0, 10) == 2\n"))
    assert r.returncode == 0, r.stdout
    assert r.stdout.startswith("note: 1 of 7 test(s) fail against the accepted code and were left out")


@pytest.mark.parametrize("tests, code, why", [
    (STRONG, "def clamp(n, lo, hi:\n", "does not parse"),
    (STRONG, "VALUE = 'x'\n", "no place to plant a bug"),
    ("", CODE, "no test ran"),
], ids=["unparsable", "nothing-to-plant", "no-tests"])
def test_what_cannot_be_measured_is_refused(run_dir, tests, code, why):
    r = cli(*run_dir(tests, code))
    assert r.returncode == 2 and r.stdout.startswith("REFUSED: ") and why in r.stdout


def test_missing_files_are_refused(run_dir, tmp_path):
    spec, rd = run_dir(STRONG)
    (rd / "tests" / "test_feature.py").unlink()
    r = cli(spec, rd)
    assert r.returncode == 2 and "no tester's tests" in r.stdout


def test_the_nitric_service_grades_like_mutate_kills(tmp_path):
    """The script nitric_pytest.py --mutants runs inside nitric start, run here directly."""
    rd = tmp_path / "rd"
    (rd / "impl").mkdir(parents=True)
    (rd / "tests").mkdir()
    (rd / "impl" / "feature.py").write_text(CODE)
    suite = STRONG.replace("def test_edges():", "def test_edges_only_low():").replace(
        "clamp(0, 0, 10) == 0 and clamp(10, 0, 10) == 10", "clamp(0, 0, 10) == 0") \
        + "\n\ndef test_wrong():\n    assert clamp(1, 0, 10) == 2\n"
    (rd / "tests" / "test_feature.py").write_text(suite)
    planted = M.mutants(CODE)
    for n, m in enumerate(planted):
        (rd / "mutants" / f"m{n:03d}").mkdir(parents=True)
        (rd / "mutants" / f"m{n:03d}" / "feature.py").write_text(m["source"])
    svc = tmp_path / "svc"
    svc.mkdir()
    (svc / "grade_impl.py").write_text(N.MUTANTS.replace("__RUN__", str(rd)))
    subprocess.run([sys.executable, str(svc / "grade_impl.py")], cwd=rd, check=True, capture_output=True, timeout=600)
    got = json.loads((rd / "mutants.json").read_text())
    want = M.kills(suite, CODE, [m["source"] for m in planted])
    assert got["kills"] == want["kills"] and got["wrong_tests"] == want["wrong_tests"] == 1
    assert got["tests"] == want["tests"] and not all(got["kills"]) and any(got["kills"])
    assert (svc / "done.json").is_file()
