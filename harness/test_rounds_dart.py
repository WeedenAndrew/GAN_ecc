"""The round-loop drill for a Dart spec: stub agents, no models, real `dart test`.

    harness/drill-rounds-dart.sh      (sets GAN_BASH and uses the loop's venv)

Each case in drills/rounds-dart/ runs rounds.py end to end on a copy of
specs/wordcount-dart with canned agents, and checks the verdict, the number of
rounds, the Dart wording each side was given, and that neither side saw the
other's work. Needs `dart` on PATH.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
DRILLS = HERE / "drills" / "rounds-dart"
SPEC = HERE / "specs" / "wordcount-dart" / "spec.md"
EXIT = {"PASS": 0, "HALT": 5, "STALL": 6, "CAP": 7, "STOPPED": 8}
CASES = sorted(p.name for p in DRILLS.iterdir() if (p / "expect").is_file())
if os.name == "nt" and not os.environ.get("GAN_BASH"):
    pytest.exit("run this drill through harness/drill-rounds-dart.sh, which sets GAN_BASH", returncode=2)
if not (shutil.which("dart") or shutil.which("dart.bat")):
    pytest.exit("dart is not on PATH", returncode=2)


def run_case(tmp_path: Path, case: str):
    spec_dir = tmp_path / "spec"
    spec_dir.mkdir()
    shutil.copy(SPEC, spec_dir / "spec.md")
    log = tmp_path / "prompts.log"
    systmp = tmp_path / "systmp"
    systmp.mkdir()
    stub = f'"{sys.executable}" "{HERE / "stub_agent.py"}"'
    env = dict(os.environ, GAN_TESTER_CMD=f'{stub} tester "{DRILLS / case}"',
               GAN_BUILDER_CMD=f'{stub} builder "{DRILLS / case}"',
               GAN_BASH=os.environ.get("GAN_BASH", "bash"), STUB_LOG=str(log),
               GAN_STATE_DIR=str(tmp_path / "state"), TMPDIR=str(systmp), TEMP=str(systmp), TMP=str(systmp))
    for var in ("GAN_TESTER_TICKET", "GAN_READER_CMD", "GAN_REVIEWER_CMD"):
        env.pop(var, None)
    answers = DRILLS / case / "answers"
    p = subprocess.run([sys.executable, str(HERE / "rounds.py"), str(spec_dir)],
                       input=answers.read_text() if answers.is_file() else "", env=env,
                       capture_output=True, text=True, timeout=900)
    return p, spec_dir / "run", log.read_text(encoding="utf-8") if log.is_file() else ""


def prompts(log: str, role: str) -> list[str]:
    """Each prompt the stub was given in that role (stub_agent.py's "===== <role> round N =====" entries)."""
    return [p.split(" =====\n", 1)[1] for p in log.split("\n===== ") if p.startswith(f"{role} round")]


@pytest.mark.parametrize("case", CASES)
def test_case(tmp_path, case):
    verdict, rounds = (DRILLS / case / "expect").read_text().split()
    p, run, log = run_case(tmp_path, case)
    out = p.stdout + p.stderr
    assert p.returncode == EXIT[verdict], out
    summary = json.loads((run / "rounds.json").read_text())
    assert summary["verdict"] == verdict and len(summary["rounds"]) == int(rounds), out

    # The final artefacts are the Dart files, and no round left its tests on disk.
    assert (run / "tests" / "feature_test.dart").is_file() and (run / "impl" / "feature.dart").is_file()
    assert not list(run.glob("round-*/tests")) and not list(run.glob("round-*/report.xml")), out

    # Each side was asked in Dart, never in pytest's words.
    for role in ("tester", "builder"):
        for text in prompts(log, role):
            assert "pytest" not in text and "Print ONLY Python code" not in text, text[:400]
            assert "Dart" in text, text[:400]

    # Neither side saw the other's work.
    spec_text = SPEC.read_text()
    def lines(glob):
        found = set()
        for f in (DRILLS / case).glob(glob):
            for line in f.read_text().splitlines():
                s = line.strip()
                if len(s) > 12 and s not in spec_text and not s.startswith(("import ", "void main", "//")):
                    found.add(s)
        return found
    test_lines, impl_lines = lines("tester_*.dart"), lines("builder_*.dart")
    for bp in prompts(log, "builder"):
        for s in test_lines:
            if "expect(" in s:
                assert s not in bp, f"builder saw test source: {s}"
        assert "Expected:" not in bp and "Actual:" not in bp, "builder saw the matcher's generated text"
    for tp in prompts(log, "tester"):
        for s in impl_lines - test_lines:
            assert s not in tp, f"tester saw implementation: {s}"
