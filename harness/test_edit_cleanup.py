"""Real Dart cleanup and git commits in temporary fixture repos; no model calls."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

import edit_rounds
from test_edit_rounds import FIXTURE, HERE, PYTHON, patch, spec_text


@pytest.mark.parametrize("case", ["green", "frozen", "behavior", "seam", "wrong-branch"])
def test_cleanup_drill(tmp_path, case):
    # Grading uses the loop's credential-store dependencies, not plain pytest's venv.
    result = subprocess.run([str(PYTHON), __file__, str(tmp_path), case],
                            capture_output=True, text=True, encoding="utf-8", timeout=900,
                            env=dict(os.environ, PYTHONUTF8="1"))
    assert result.returncode == 0, result.stdout + result.stderr


def drill(tmp_path, case):
    project = tmp_path / "project"
    shutil.copytree(FIXTURE, project, ignore=shutil.ignore_patterns(".dart_tool"))
    price = project / "lib/price.dart"
    price.write_text("import 'dart:math';\n" + price.read_text(), encoding="utf-8")
    for args in (["init"], ["add", "."], ["-c", "user.name=Drill", "-c", "user.email=drill@example.invalid",
                                            "commit", "-m", "fixture"]):
        edit_rounds.command(["git", *args], project)
    original_head = edit_rounds.command(["git", "rev-parse", "HEAD"], project).strip()
    run = tmp_path / "spec/run"
    run.mkdir(parents=True)
    spec = run.parent / "spec.md"
    spec.write_text(spec_text(project), encoding="utf-8")
    config = edit_rounds.prepare({"project": str(project), "edits": [
        {"file": "lib/price.dart", "symbol": "doubleValue"}], "new_files": ["lib/extra.dart"]}, run)
    canned = tmp_path / "canned"
    canned.mkdir()
    output = json.loads(patch(config["spans"], {
        "doubleValue": "int doubleValue(int value) {\nreturn value.abs()*2;\nreturn 0;\n}\n"}))
    if case == "green":
        output["new_files"] = {"lib/extra.dart": "import 'dart:math';\nint extra(){return 1;return 0;}\n"}
    (canned / "builder_1.py").write_text(json.dumps(output), encoding="utf-8")
    behavior = """import 'package:fixture/price.dart';
import 'package:test/test.dart';
void main() {
  test('absolute double', () { expect(doubleValue(-3), 6); });
}
"""
    seams = """import 'package:fixture/cart.dart';
import 'package:fixture/amount.dart';
import 'package:test/test.dart';
void main() {
  test('seam_checkout', () { expect(checkout(const Amount(-4)).value, 8); });
}
"""
    (canned / "tester_1.dart").write_text(behavior, encoding="utf-8")
    (canned / "tester_1_seams.dart").write_text(seams, encoding="utf-8")

    def agent(role, prompt):
        return subprocess.run([str(PYTHON), str(HERE / "stub_agent.py"), role, str(canned)],
                              input=prompt, capture_output=True, text=True, encoding="utf-8", check=True).stdout

    tests = agent("tester", "Write behavior tests from the spec.\n" + spec.read_text())
    built = edit_rounds.build(config, agent("builder", edit_rounds.build_prompt(config, spec.read_text(), 1)), run, 1)
    assert not built["refusal"], built
    tests = edit_rounds.merge_tests(tests, agent("tester", edit_rounds.seam_prompt(spec.read_text(), 1, built["map"])))
    graded = edit_rounds.grade(config, built, tests, str(spec), run)
    assert graded["results"] and all(o["kind"] == "pass" for o in graded["results"]), graded
    work = Path(built["work"])
    before_tests = (work / "test/fixture_test.dart").read_bytes()
    real_command = edit_rounds.command

    def command(args, cwd):
        output = real_command(args, cwd)
        # Inject a faulty cleanup after real fix/format, so real tests must veto it.
        if "format" in args and case in {"frozen", "behavior", "seam"}:
            expression = {"frozen": "value < 0 ? value.abs() * 2 : 0",
                          "behavior": "value == -3 ? 0 : value.abs() * 2",
                          "seam": "value == -4 ? 0 : value.abs() * 2"}[case]
            path = work / "lib/price.dart"
            path.write_text(path.read_text().replace("value.abs() * 2", expression), encoding="utf-8")
        return output

    edit_rounds.command = command
    if case == "wrong-branch":
        built["branch"] = "gan/not-this-run"
    history = [{"round": 1, "widening": {"files": ["lib/cart.dart"], "rings": 2}}]
    result = edit_rounds.cleanup_commit(config, built, tests, str(spec), run, history)
    assert (work / "test/fixture_test.dart").read_bytes() == before_tests
    assert edit_rounds.command(["git", "status", "--porcelain"], project) == ""
    assert edit_rounds.command(["git", "rev-parse", "HEAD"], project).strip() == original_head
    count = int(edit_rounds.command(["git", "rev-list", "--count", original_head + "..HEAD"], work))
    if case == "green":
        assert result["verdict"] == "PASS", result
        assert count == 1 and result["commit"]
        assert edit_rounds.command(["git", "status", "--porcelain"], work) == ""
        source = (work / "lib/price.dart").read_text()
        assert "dart:math" not in source and "return 0;" not in source
        assert "  return value.abs() * 2;" in source
        extra = (work / "lib/extra.dart").read_text()
        assert "dart:math" not in extra and "return 0;" not in extra and "  return 1;" in extra
        message = edit_rounds.command(["git", "log", "-1", "--format=%B"], work)
        assert all(s in message for s in ["lib/price.dart", "Rounds: 1", "lib/cart.dart", "Re-grade: PASS"])
        again = edit_rounds.cleanup_commit(config, built, tests, str(spec), run, history)
        assert again["verdict"] == "HALT" and "already has a commit" in again["reason"]
        assert int(edit_rounds.command(["git", "rev-list", "--count", original_head + "..HEAD"], work)) == 1
    else:
        assert result["verdict"] == "HALT" and result["commit"] is None and count == 0, result
        expected = {"frozen": "frozen::", "behavior": "absolute double", "seam": "seam_checkout"}
        if case in expected:
            assert any(expected[case] in name for name in result["failed"]), result
        else:
            assert "run's gan/ branch" in result["reason"]


if __name__ == "__main__":
    drill(Path(sys.argv[1]), sys.argv[2])
