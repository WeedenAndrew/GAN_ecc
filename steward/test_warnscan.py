"""DoD box 2: deprecation warnings caught at test time, split into ours and a dependency's.

Runs the drill codebase (drills/warnings/) through warnscan exactly as a
covered codebase is run: its own pytest command, the recording plugin loaded
through PYTEST_ADDOPTS.
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import detect  # noqa: E402
import warnscan  # noqa: E402

COVERAGE = {"codebase": [{"name": "drill", "root": "drills/warnings/code",
                          "tests": [["$PY", "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"]],
                          "python": ["$HOST_PYTHON"]}]}


def scanned():
    return warnscan.scan(COVERAGE, base=HERE)


def test_each_planted_category_is_caught_with_its_file_and_line():
    found = scanned()
    ours = found.get("ours:drill", [])
    by_plant = {w["message"].split()[0]: w for w in ours}
    assert set(by_plant) == {"PLANT-1", "PLANT-2", "PLANT-3", "PLANT-4", "PLANT-5"}, ours
    cats = {p: w["category"] for p, w in by_plant.items()}
    assert cats == {"PLANT-1": "DeprecationWarning", "PLANT-2": "PendingDeprecationWarning",
                    "PLANT-3": "FutureWarning", "PLANT-4": "CryptographyDeprecationWarning",
                    "PLANT-5": "PytestRemovedIn99Warning"}
    src = (HERE / "drills/warnings/code/mycode.py").read_text().splitlines()
    for p, w in by_plant.items():
        file, line = w["where"].rsplit(":", 1)
        assert Path(file).name == "mycode.py" and p in src[int(line) - 1], (p, w["where"])
        assert w["origin"] == "ours (drill)"


def test_a_dependency_s_warning_is_its_own():
    dep = scanned().get("fakedep", [])
    assert len(dep) == 1 and dep[0]["message"].startswith("PLANT-6") and dep[0]["origin"] == "dependency fakedep"
    assert "site-packages" in dep[0]["where"]


def test_an_ordinary_userwarning_is_not_a_deprecation():
    found = scanned()
    assert not any("PLANT-X" in w["message"] for ws in found.values() for w in ws)


def test_the_report_turns_them_into_findings():
    findings, problems = detect.run({"codebase": []}, detect.load_policy(), detect.Net(), {}, scanned(), clis=False)
    names = {(f.kind, f.name): f for f in findings}
    assert names[("code", "drill code")].verdict == "deprecated (still works)"
    assert names[("library", "fakedep")].verdict == "deprecated (still works)"
    md = detect.report_md(findings, problems, scanned(), "drill")
    assert "PLANT-4" in md and "ours (drill)" in md and "dependency fakedep" in md
