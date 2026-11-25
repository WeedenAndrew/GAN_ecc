"""Edit mode gates and real round drills; every agent is stub_agent.py."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

import edit_rounds
import edit_spec
import edit_slice

HERE = Path(__file__).resolve().parent
FIXTURE = HERE / "drills" / "edit-dart" / "fixture"
BASH = os.environ.get("GAN_BASH") or r"C:\Program Files\Git\bin\bash.exe"
PYTHON = HERE / ".venv-rounds" / "Scripts" / "python.exe"


def spec_text(project):
    return f"""# Absolute pricing
## Language
dart
## Edit
- project `{project.as_posix()}`
- symbol `lib/price.dart` `doubleValue`
## Contract
- **Module:** `package:fixture/price.dart`, `package:fixture/cart.dart`, `package:fixture/amount.dart`
- **Public:** `doubleValue`, `price`, `cartTotal`, `checkout`, `Amount`
- **Signature:** `int doubleValue(int value)`; `Amount checkout(Amount amount)`
## What it must do
Double the absolute input value. Checkout accepts negative values too.
## Resources
none
"""


def test_edit_opt_in_and_malformed(tmp_path):
    path = tmp_path / "spec.md"
    path.write_text("## Language\ndart\n")
    assert edit_spec.read(path) is None
    path.write_text("## Edit\n")
    with pytest.raises(ValueError, match="Language"):
        edit_spec.read(path)
    path.write_text("## Language\ndart\n## Edit\n- nonsense\n")
    with pytest.raises(ValueError, match="expects"):
        edit_spec.read(path)


def test_tester_boundary():
    spec = "the spec"
    entry = {"file": "lib/x.dart", "symbol": "x", "signature": "int x()", "changed": True, "calls": []}
    prompt = edit_rounds.seam_prompt(spec, 1, [entry])
    edit_rounds.check_tester(prompt, spec, "", 1, lambda _: [])
    with pytest.raises(ValueError):
        edit_rounds.check_tester(prompt + "\nint x() => 123;", spec, "", 1, lambda _: [])
    with pytest.raises(ValueError, match="body"):
        edit_rounds.seam_prompt(spec, 1, [{**entry, "signature": "int x() => 123"}])
    with pytest.raises(ValueError, match="outside"):
        edit_rounds.check_tester("spec\nsecret implementation", spec, "", 1, lambda _: ["spec"])


def test_freeze_identity_distinguishes_files():
    rows = []
    for i in (1, 2):
        rows.extend([{"type": "suite", "suite": {"id": i, "path": f"/p/test/{i}_test.dart"}},
                     {"type": "testStart", "test": {"id": i, "suiteID": i, "name": "same"}},
                     {"type": "testDone", "testID": i, "result": "success"}])
    assert len(edit_rounds.inventory(rows)) == 2


def test_only_frozen_failures_can_widen():
    rows = [{"type": "suite", "suite": {"id": 1, "path": "/p/test/old_test.dart"}}]
    for tid, name in enumerate(("was passing", "already failing", "loading old_test.dart")):
        rows += [{"type": "testStart", "test": {"id": tid, "suiteID": 1, "name": name}},
                 {"type": "error", "testID": tid, "error": name}]
    errors = edit_rounds.frozen_errors(rows, ["test/old_test.dart::was passing"])
    assert [r["testID"] for r in errors] == [0, 2]


def test_edit_resources_and_spec_preflight(tmp_path):
    import spec_check
    path = tmp_path / "spec.md"
    path.write_text(spec_text(FIXTURE).replace("## Resources\nnone", "## Resources\n- cache `extra`"))
    with pytest.raises(ValueError, match="Resources as none"):
        edit_spec.read(path)
    assert any("Resources as none" in problem for problem in spec_check.problems(path))


def test_flutter_project_preparation_uses_flutter(tmp_path, monkeypatch):
    (tmp_path / "pubspec.yaml").write_text("dependencies:\n  flutter:\n    sdk: flutter\n")
    monkeypatch.setattr(edit_rounds.shutil, "which", lambda name: "flutter.bat")
    calls = []
    monkeypatch.setattr(edit_rounds, "command", lambda args, root: calls.append(args))
    edit_rounds.pub(tmp_path)
    assert calls == [["flutter.bat", "pub", "get", "--offline"]]


def test_seam_additions_do_not_replace_existing_tests():
    old = "void main() {\n  test('seam_x', () { expect(1, 1); });\n}\n"
    new = "void main() {\n  test('seam_x', () { expect(2, 2); });\n  test('seam_y', () { expect(3, 3); });\n}\n"
    combined = edit_rounds.merge_tests(old, new)
    assert "expect(1, 1)" in combined and "expect(2, 2)" not in combined
    assert "expect(3, 3)" in combined


def test_outside_replacement_is_refused_without_writing(tmp_path):
    config = {"spans": [], "new_files": []}
    output = json.dumps({"replacements": [{"file": "../escaped.dart", "first": 1, "last": 1, "text": "bad"}],
                         "new_files": {}})
    with pytest.raises(ValueError, match="outside slice"):
        edit_rounds.apply(config, output, tmp_path)
    assert not list(tmp_path.iterdir())


def patch(spans, changes):
    return json.dumps({"replacements": [{"file": s["file"], "first": s["first"], "last": s["last"],
                                        "text": changes[s["symbol"]]} for s in spans if s["symbol"] in changes],
                       "new_files": {}})


@pytest.mark.parametrize("case", ["inside", "outside", "missed-caller", "frozen-regression"])
def test_edit_drill(tmp_path, case):
    project = tmp_path / "project"
    shutil.copytree(FIXTURE, project, ignore=shutil.ignore_patterns(".dart_tool"))
    if case == "missed-caller":
        path = project / "lib" / "cart.dart"
        path.write_text(path.read_text().replace("Amount cartTotal(Amount amount) => price(amount);",
                        "Amount cartTotal(Amount amount) {\n"
                        "  if (amount.value < 0) throw StateError('negative caller');\n"
                        "  return price(amount);\n}\n"), encoding="utf-8")
    for args in (["init"], ["add", "."], ["-c", "user.name=Drill", "-c", "user.email=drill@example.invalid",
                                            "commit", "-m", "fixture"]):
        edit_rounds.command(["git", *args], project)
    edit_rounds.pub(project)
    # pub get may create ignored metadata but must not move the fixture baseline.
    before = edit_rounds.command(["git", "status", "--porcelain"], project)
    assert before == ""
    spans = edit_slice.slice(project, [{"file": "lib/price.dart", "symbol": "doubleValue"}])
    wide = edit_slice.slice(project, [{"file": "lib/price.dart", "symbol": "doubleValue"}], 2)
    canned = tmp_path / "canned"
    canned.mkdir()
    behavior = """import 'package:fixture/price.dart';
import 'package:test/test.dart';
void main() {
  test('absolute double', () {
    expect(doubleValue(-3), 6, reason: 'double the absolute input');
  });
}
"""
    seams = """import 'package:fixture/cart.dart';
import 'package:fixture/amount.dart';
import 'package:test/test.dart';
void main() {
  test('seam_checkout', () {
    expect(checkout(const Amount(-3)).value, 6, reason: 'checkout accepts negative values');
  });
}
"""
    changes = {"doubleValue": "int doubleValue(int value) => value.abs() * 2;\n"}
    first = patch(spans, changes)
    if case == "frozen-regression":
        first = patch(spans, {"doubleValue": "int doubleValue(int value) => value < 0 ? value.abs() * 2 : value;\n"})
    if case == "outside":
        first = json.dumps({"replacements": [{"file": "lib/price.dart", "first": 9, "last": 9,
                                              "text": "int unrelated() => 0;\n"}], "new_files": {}})
    (canned / "builder_1.py").write_text(first, encoding="utf-8")
    if case == "missed-caller":
        changes["cartTotal"] = "Amount cartTotal(Amount amount) => price(amount);\n"
    (canned / "builder_2.py").write_text(patch(wide if case == "missed-caller" else spans, changes), encoding="utf-8")
    (canned / "tester_1.dart").write_text(behavior, encoding="utf-8")
    for rnd in (1, 2):
        (canned / f"tester_{rnd}_seams.dart").write_text(seams, encoding="utf-8")
    spec_dir = tmp_path / "spec"
    spec_dir.mkdir()
    (spec_dir / "spec.md").write_text(spec_text(project), encoding="utf-8")
    log = tmp_path / "prompts.log"
    stub = f'"{PYTHON}" "{HERE / "stub_agent.py"}"'
    env = dict(os.environ, GAN_BASH=BASH, GAN_TESTER_CMD=f'{stub} tester "{canned}"',
               GAN_BUILDER_CMD=f'{stub} builder "{canned}"', STUB_LOG=str(log),
               GAN_STATE_DIR=str(tmp_path / "state"), PYTHONUTF8="1")
    for key in ("GAN_READER_CMD", "GAN_REVIEWER_CMD", "GAN_TESTER_TICKET"):
        env.pop(key, None)
    result = subprocess.run([str(PYTHON), str(HERE / "rounds.py"), str(spec_dir)], env=env,
                            input="y\ny\ny\n", capture_output=True, text=True, encoding="utf-8", timeout=900)
    assert result.returncode == 0, result.stdout + result.stderr
    summary = json.loads((spec_dir / "run" / "rounds.json").read_text())
    assert summary["verdict"] == "PASS"
    assert len(summary["rounds"]) == (1 if case == "inside" else 2)
    assert len(summary["edit"]["passed_before"]) == 2
    if case == "outside":
        assert summary["rounds"][0]["ifc_blocked"]
    if case == "missed-caller":
        assert summary["rounds"][0]["widening"] == {"files": ["lib/cart.dart"], "rings": 2}
    if case == "frozen-regression":
        assert len(summary["rounds"][0]["failing"]["behaviour"]) == 2
        assert all(name.startswith("frozen::") for name in summary["rounds"][0]["failing"]["behaviour"])
        assert "widening" not in summary["rounds"][0]
    assert edit_rounds.command(["git", "status", "--porcelain"], project) == before
    # The loop's finish made exactly one cleanup commit, on the run's own
    # branch in its worktree; the target's checkout and HEAD never moved.
    cleanup = summary["edit"]["cleanup"]
    assert cleanup["verdict"] == "PASS" and cleanup["commit"], cleanup
    work = summary["edit"]["build"]["work"]
    assert edit_rounds.command(["git", "branch", "--show-current"], work).strip() == summary["edit"]["build"]["branch"]
    assert edit_rounds.command(["git", "rev-list", "--count", "HEAD~1..HEAD"], work).strip() == "1"
    assert edit_rounds.command(["git", "rev-parse", "HEAD~1"], work).strip() == \
        edit_rounds.command(["git", "rev-parse", "HEAD"], project).strip()
    for part in log.read_text(encoding="utf-8").split("\n===== "):
        if part.startswith("tester round"):
            assert "value.abs() * 2" not in part
        elif part.startswith("builder round"):
            assert "expect(" not in part and "Expected:" not in part
