"""Quest-Checks box 2: the spec's own examples, as fixed tests, run on the accepted code.
No model. Plain-pytest specs only (a Nitric spec's anchors run under drill.sh on Windows)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import anchors as A  # noqa: E402

SPEC = """# Feature: double

## What it must do
Double an int.

## Errors
`ValueError` for a bool.

## Edge cases
none

## Non-functional
none

## Resources

none — pure arithmetic; no infrastructure.

## Contract

- **Module:** `feature`
- **Public:** `double`, `DoubleError`
- **Signature:** `double(n: int) -> int`

## Examples

- `double(2)` → `4`
- `double(-3)` → `-6`
- `double(True)` raises `ValueError`
"""
RIGHT = "def double(n):\n    if isinstance(n, bool):\n        raise ValueError('bool')\n    return 2 * n\n"


def cli(spec: Path, impl: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(HERE / "anchors.py"), "--spec", str(spec), "--impl", str(impl)],
                          capture_output=True, text=True, encoding="utf-8")


@pytest.fixture
def made(tmp_path):
    def make(code: str, spec: str = SPEC) -> tuple[Path, Path]:
        (tmp_path / "spec.md").write_text(spec, encoding="utf-8")
        (tmp_path / "feature.py").write_text(code, encoding="utf-8")
        return tmp_path / "spec.md", tmp_path / "feature.py"
    return make


def test_right_code_passes_every_anchor(made):
    r = cli(*made(RIGHT))
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.strip().splitlines() == ["anchors: 3 of 3 passed"]


def test_a_wrong_value_fails_its_anchor_named_by_its_line(made):
    spec, impl = made(RIGHT.replace("return 2 * n", "return 2 * n if n > 0 else n"))
    r = cli(spec, impl)
    assert r.returncode == 1
    line = next(i for i, ln in enumerate(SPEC.splitlines(), 1) if "double(-3)" in ln)
    assert r.stdout.strip().splitlines() == [f"ANCHOR FAILED: line {line}: `double(-3)` -> its expected value",
                                             "anchors: 2 of 3 passed"]
    assert "-3 ==" not in r.stdout and "assert" not in r.stdout, "pytest's generated comparison is never shown"


def test_a_missing_raise_fails(made):
    r = cli(*made("def double(n):\n    return 2 * n\n"))
    assert r.returncode == 1 and "`double(True)` raises `ValueError`" in r.stdout


def test_a_missing_public_name_fails_every_anchor(made):
    r = cli(*made("def twice(n):\n    return 2 * n\n"))
    assert r.returncode == 1 and r.stdout.strip().endswith("anchors: 0 of 3 passed")


def test_a_public_error_class_is_imported_from_the_code(made):
    spec = SPEC.replace("- `double(True)` raises `ValueError`", "- `double(True)` raises `DoubleError`")
    code = "class DoubleError(ValueError):\n    pass\n\n\ndef double(n):\n    if isinstance(n, bool):\n" \
           "        raise DoubleError('bool')\n    return 2 * n\n"
    assert cli(*made(code, spec)).returncode == 0


def test_a_coroutine_is_run_to_its_end(made):
    code = "async def double(n):\n    if isinstance(n, bool):\n        raise ValueError('bool')\n    return 2 * n\n"
    r = cli(*made(code))
    assert r.returncode == 0, r.stdout + r.stderr
    wrong = cli(*made(code.replace("return 2 * n", "return n")))
    assert wrong.returncode == 1 and "anchors: 1 of 3 passed" in wrong.stdout


def test_code_that_hangs_on_import_or_crashes_does_not_pass(made):
    r = cli(*made("raise RuntimeError('broken at import')\n"))
    assert r.returncode == 1 and "0 of 3 passed" in r.stdout


@pytest.mark.parametrize("spec, why", [
    (SPEC.split("## Examples")[0], "missing ## Examples section"),
    (SPEC.replace("- `double(2)` → `4`", "double two is four"), "is not in the form"),
], ids=["missing", "unreadable"])
def test_examples_that_cannot_be_read_are_refused(made, spec, why):
    r = cli(*made(RIGHT, spec))
    assert r.returncode == 2 and r.stdout.startswith("REFUSED: ") and why in r.stdout


def test_no_accepted_code_is_refused(made, tmp_path):
    spec, _ = made(RIGHT)
    r = cli(spec, tmp_path / "nothere.py")
    assert r.returncode == 2 and "no accepted code" in r.stdout


def test_the_generated_file_comes_from_the_spec_alone():
    text = A.render(A.examples(SPEC), A.public_names(SPEC))
    assert "from feature import double\n" in text, "only the names the examples use"
    assert "assert _done(double(2)) == 4, 'spec.md line" in text
    assert "with pytest.raises(ValueError):\n        _done(double(True))" in text


# --- the drill: the hole drill.sh showed, closed ---------------------------------------------

DRILL = HERE / "drills" / "vincheck-normalize"


@pytest.mark.parametrize("case, rc", [("control", 0), ("weak-tests-broken-builder", 1), ("builder-upper-median", 1)])
def test_the_vincheck_drill_cases(case, rc):
    """weak-tests-broken-builder grades clean on its weak tests; the exact-half example
    in the drill's ## Examples catches its wrong median."""
    r = cli(DRILL / "spec.md", DRILL / case / "feature.py")
    assert r.returncode == rc, r.stdout + r.stderr
    if rc:
        assert '"make": "Ford", "model": "F-150"' in r.stdout, "the exact-half example is the one that fails"
