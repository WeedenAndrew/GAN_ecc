"""Python edit rounds with canned agents and real isolated pytest projects."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

import edit_rounds
import edit_slice
from test_edit_rounds import HERE, PYTHON, BASH, patch

FIXTURE = HERE / "drills/edit-python/fixture"


def spec_text(project):
    return f"""# Absolute pricing
## Language
python
## Edit
- project {chr(96)}{project.as_posix()}{chr(96)}
- symbol {chr(96)}src/pricing/price.py{chr(96)} {chr(96)}double_value{chr(96)}
## Contract
- **Module:** {chr(96)}pricing.price{chr(96)}, {chr(96)}pricing.cart{chr(96)}, {chr(96)}pricing.amount{chr(96)}
- **Public:** {chr(96)}double_value{chr(96)}, {chr(96)}price{chr(96)}, {chr(96)}cart_total{chr(96)}, {chr(96)}checkout{chr(96)}, {chr(96)}Amount{chr(96)}
- **Signature:** {chr(96)}double_value(value: int) -> int{chr(96)}; {chr(96)}checkout(amount: Amount) -> Amount{chr(96)}
## What it must do
Double the absolute input value. Checkout accepts negative values too.
## Resources
none
"""


BEHAVIOR = """from pricing.price import double_value

def test_absolute_double():
    assert double_value(-3) == 6, "double the absolute input"
"""
SEAMS = """from pricing.cart import checkout
from pricing.amount import Amount

def test_seam_checkout():
    assert checkout(Amount(-4)).value == 8, "checkout accepts negative values"
"""
GOOD = "def double_value(value: int) -> int:\n    return abs(value) * 2\n"


def project_repo(tmp_path, missed=False):
    project = tmp_path / "project"
    shutil.copytree(FIXTURE, project)
    if missed:
        path = project / "src/pricing/cart.py"
        path.write_text(path.read_text().replace("    return price(amount)",
                        "    if amount.value < 0:\n        raise ValueError('negative caller')\n    return price(amount)"),
                        encoding="utf-8")
    for args in (["init"], ["add", "."], ["-c", "user.name=Drill", "-c", "user.email=drill@example.invalid",
                                        "commit", "-m", "fixture"]):
        edit_rounds.command(["git", *args], project)
    return project


@pytest.mark.parametrize("case", ["inside", "outside", "missed-caller", "frozen-regression"])
def test_python_edit_drill(tmp_path, case):
    project = project_repo(tmp_path, case == "missed-caller")
    original_head = edit_rounds.command(["git", "rev-parse", "HEAD"], project).strip()
    seeds = [{"file": "src/pricing/price.py", "symbol": "double_value"}]
    spans = edit_slice.slice(project, seeds, language="python")
    wide = edit_slice.slice(project, seeds, 2, language="python")
    changes = {"double_value": GOOD}
    first = patch(spans, changes)
    if case == "inside":
        first = patch(spans, {"double_value": GOOD + "    return 0\n"})
    if case == "frozen-regression":
        first = patch(spans, {"double_value": "def double_value(value: int) -> int:\n"
                                            "    return abs(value) * 2 if value < 0 else value\n"})
    if case == "outside":
        first = json.dumps({"replacements": [{"file": "src/pricing/price.py",
                            "first": 11, "last": 12, "text": "def unrelated():\n    return 0\n"}], "new_files": {}})
    if case == "missed-caller":
        changes["cart_total"] = "def cart_total(amount: Amount) -> Amount:\n    return price(amount)\n"
    canned = tmp_path / "canned"
    canned.mkdir()
    for name, text in {"builder_1.py": first,
                       "builder_2.py": patch(wide if case == "missed-caller" else spans, changes),
                       "tester_1.py": BEHAVIOR, "tester_1_seams.py": SEAMS, "tester_2_seams.py": SEAMS}.items():
        (canned / name).write_text(text, encoding="utf-8")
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
    result = subprocess.run([str(PYTHON), str(FIXTURE.parent / "run_rounds.py"), str(spec_dir)],
                            input="y\ny\ny\n", env=env, capture_output=True, text=True,
                            encoding="utf-8", timeout=900)
    assert result.returncode == 0, result.stdout + result.stderr
    summary = json.loads((spec_dir / "run/rounds.json").read_text())
    assert summary["verdict"] == "PASS"
    assert len(summary["rounds"]) == (1 if case == "inside" else 2)
    checkpoint = tmp_path / "state/checkpoints.json"
    records = json.loads(checkpoint.read_text()) if checkpoint.exists() else []
    assert [r["round"] for r in records] == ([] if case == "inside" else [1]), "only continuing rounds save"
    run_id = json.loads((spec_dir / "run/run.json").read_text())["run_id"]
    assert all(r["run_id"] == run_id and isinstance(r["sealed"], str) for r in records), "checkpoints belong to this run"
    assert len(summary["edit"]["passed_before"]) == 2
    if case == "outside":
        assert summary["rounds"][0]["ifc_blocked"]
    if case == "missed-caller":
        assert summary["rounds"][0]["widening"] == {"files": ["src/pricing/cart.py"], "rings": 2}
    if case == "frozen-regression":
        assert len(summary["rounds"][0]["failing"]["behaviour"]) == 2
        assert all(name.startswith("frozen::") for name in summary["rounds"][0]["failing"]["behaviour"])
    cleanup = summary["edit"]["cleanup"]
    assert cleanup["verdict"] == "PASS" and cleanup["commit"], cleanup
    work = Path(summary["edit"]["build"]["work"])
    assert edit_rounds.command(["git", "rev-parse", "HEAD~1"], work).strip() == original_head
    assert edit_rounds.command(["git", "rev-parse", "HEAD"], project).strip() == original_head
    assert edit_rounds.command(["git", "status", "--porcelain"], project) == ""
    assert not (work / "tests/test_gan_edit.py").exists()
    if case == "inside":
        assert "return 0" not in (work / "src/pricing/price.py").read_text()
    for part in log.read_text(encoding="utf-8").split("\n===== "):
        if part.startswith("tester round"):
            assert "return abs(value) * 2" not in part
        elif part.startswith("builder round"):
            assert "assert checkout" not in part and "assert double_value" not in part


@pytest.mark.parametrize("case", ["green", "frozen", "behavior", "seam", "wrong-branch"])
def test_python_cleanup_regrade(tmp_path, monkeypatch, case):
    project = project_repo(tmp_path)
    run = tmp_path / "spec/run"
    run.mkdir(parents=True)
    spec = run.parent / "spec.md"
    spec.write_text(spec_text(project), encoding="utf-8")
    config = edit_rounds.prepare({"language": "python", "project": str(project), "edits": [
        {"file": "src/pricing/price.py", "symbol": "double_value"}], "new_files": []}, run)
    canned = tmp_path / "canned"
    canned.mkdir()
    for name, text in {"builder_1.py": patch(config["spans"], {"double_value": GOOD + "    return 0\n"}),
                       "tester_1.py": BEHAVIOR, "tester_1_seams.py": SEAMS}.items():
        (canned / name).write_text(text, encoding="utf-8")

    def agent(role, prompt):
        return subprocess.run([str(PYTHON), str(HERE / "stub_agent.py"), role, str(canned)],
                              input=prompt, capture_output=True, text=True, encoding="utf-8", check=True).stdout

    built = edit_rounds.build(config, agent("builder", edit_rounds.build_prompt(config, spec.read_text(), 1)), run, 1)
    assert not built["refusal"], built
    tests = edit_rounds.merge_tests(agent("tester", spec.read_text()),
            agent("tester", edit_rounds.seam_prompt(spec.read_text(), 1, built["map"], language="python")),
            language="python")
    graded = edit_rounds.grade(config, built, tests, str(spec), run)
    assert graded["results"] and all(o["kind"] == "pass" for o in graded["results"]), graded
    work = Path(built["work"])
    frozen = (work / "tests/pricing_cases.py").read_bytes()
    real_remove = edit_rounds.remove_dead_code

    def remove(root, name, language="dart"):
        count = real_remove(root, name, language=language)
        if case in {"frozen", "behavior", "seam"}:
            expression = {"frozen": "abs(value) * 2 if value < 0 else 0",
                          "behavior": "0 if value == -3 else abs(value) * 2",
                          "seam": "0 if value == -4 else abs(value) * 2"}[case]
            path = work / name
            path.write_text(path.read_text().replace("abs(value) * 2", expression), encoding="utf-8")
        return count

    monkeypatch.setattr(edit_rounds, "remove_dead_code", remove)
    if case == "wrong-branch":
        built["branch"] = "gan/not-this-run"
    result = edit_rounds.cleanup_commit(config, built, tests, str(spec), run, [{"round": 1}])
    assert (work / "tests/pricing_cases.py").read_bytes() == frozen
    assert edit_rounds.command(["git", "status", "--porcelain"], project) == ""
    count = int(edit_rounds.command(["git", "rev-list", "--count", "HEAD"], work))
    if case == "green":
        assert result["verdict"] == "PASS" and count == 2, result
        assert "return 0" not in (work / "src/pricing/price.py").read_text()
        repeated = edit_rounds.cleanup_commit(config, built, tests, str(spec), run, [])
        assert repeated["verdict"] == "HALT"
    else:
        assert result["verdict"] == "HALT" and count == 1 and result["commit"] is None, result
