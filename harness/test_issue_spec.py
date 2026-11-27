"""Issue intake uses canned writers; candidate and acceptance gates are tooling."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace

import pytest

import anchors
import edit_spec
import issue_spec
import spec_check

HERE = Path(__file__).resolve().parent
FIXTURE = HERE / "drills/issue-spec"
DRAFT = {"what": "Honor the behavior requested in the issue.",
         "errors": "Only errors explicitly requested by the issue are specified.",
         "edge_cases": "Only edge cases explicitly requested by the issue are specified."}


@pytest.fixture
def intake(tmp_path, monkeypatch):
    repo = tmp_path / "project"
    shutil.copytree(FIXTURE / "fixture", repo)
    tests = repo / "tests"
    tests.mkdir()
    (tests / "test_hidden.py").write_text("HIDDEN_TEST_SENTINEL — not Python", encoding="utf-8")
    source = repo / "src/sample/labels.py"
    source.write_text(source.read_text() + '\nIMPL_SECRET = "not for the writer"\n', encoding="utf-8")
    canned = tmp_path / "canned"
    canned.mkdir()
    (canned / "writer_1.py").write_text(json.dumps(DRAFT), encoding="utf-8")
    monkeypatch.setenv("OVERSEER_WRITER", json.dumps([
        sys.executable, str(HERE / "stub_agent.py"), "writer", str(canned)]))
    monkeypatch.setenv("PYTHONUTF8", "1")
    return SimpleNamespace(repo=repo, canned=canned, output=tmp_path / "spec",
                           issue=tmp_path / "issue.md")


def cli(intake, name):
    return subprocess.run([sys.executable, str(HERE / "issue_spec.py"),
                           str(FIXTURE / (name + ".md")), str(intake.repo), "--out", str(intake.output)],
                          capture_output=True, text=True, encoding="utf-8", timeout=30)


@pytest.mark.parametrize("name,symbol,examples", [
    ("traceback", "normalize", 0), ("repro", "clamp", 1), ("neither", "normalize", 0)])
def test_fixture_issues_through_canned_writer(intake, name, symbol, examples):
    before = {p.relative_to(intake.repo): p.read_bytes() for p in intake.repo.rglob("*") if p.is_file()}
    result = cli(intake, name)
    assert result.returncode == 0, result.stdout + result.stderr
    spec = intake.output / "spec.md"
    assert spec_check.problems(spec) == []
    evidence = json.loads((intake.output / "issue-spec.json").read_text())
    assert evidence["autonomous"] and evidence["spec_author"] == "machine"
    assert evidence["status"] == "accepted" and evidence["spec_check"] == []
    assert evidence["candidates"][0]["symbol"] == symbol
    assert len(evidence["candidates"]) <= 3
    assert len(evidence["examples"]) == examples
    assert evidence["spec_sha256"] == hashlib.sha256(spec.read_bytes()).hexdigest()
    issue = (FIXTURE / (name + ".md")).read_text(encoding="utf-8")
    assert evidence["issue_sha256"] == hashlib.sha256(issue.encode()).hexdigest()
    prompt = (intake.output / "01-writer.prompt.md").read_text(encoding="utf-8")
    assert prompt == issue_spec.draft_prompt(issue)
    assert "IMPL_SECRET" not in prompt and "HIDDEN_TEST_SENTINEL" not in prompt
    assert str(intake.repo) not in prompt
    assert list((intake.output / "writer-work").iterdir()) == []
    config = edit_spec.read(spec)
    assert config["language"] == "python" and config["edits"][0]["symbol"] == symbol
    assert before == {p.relative_to(intake.repo): p.read_bytes() for p in intake.repo.rglob("*") if p.is_file()}
    if examples:
        example = anchors.examples(spec.read_text(encoding="utf-8"))[0]
        assert (example.call, example.value) == ("clamp(-1, 0, 9)", "0")
        assert evidence["examples"][0]["issue_line"] == 5


def test_traceback_windows_path_locates_innermost_method(intake):
    issue = 'File "C:\\work\\src\\sample\\labels.py", line 8, in clean'
    found = issue_spec.locate(issue, intake.repo)
    assert found[0]["symbol"] == "Display.clean"
    assert "traceback/location" in found[0]["reasons"]
    assert "Display" not in [r["symbol"] for r in found]


def test_last_traceback_frame_wins(intake):
    issue = 'File "src/sample/labels.py", line 8\nFile "src/sample/labels.py", line 3'
    assert issue_spec.locate(issue, intake.repo)[0]["symbol"] == "normalize"


def test_name_index_survives_no_bm25_matches(intake, monkeypatch):
    monkeypatch.setattr(issue_spec.chunker, "search", lambda *a, **kw: [])
    found = issue_spec.locate("sample.labels.clamp mishandles bounds", intake.repo)
    assert found[0]["symbol"] == "clamp" and found[0]["reasons"] == ["name-index"]


def test_prose_uses_bm25_and_never_reads_tests(intake, monkeypatch):
    original = Path.read_text

    def read(path, *args, **kwargs):
        assert path.name != "test_hidden.py", "hidden tests must not enter the locator"
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read)
    found = issue_spec.locate("Whitespace normalization in display labels", intake.repo)
    assert found[0]["symbol"] == "normalize" and found[0]["reasons"] == ["bm25"]


@pytest.mark.parametrize("source,expected", [
    ("```python\nassert clamp(-1, 0, 9) == 0\n```", [("clamp(-1, 0, 9)", "0", 2)]),
    ("```pycon\n>>> clamp(-1, 0, 9)\n0\n```", [("clamp(-1, 0, 9)", "0", 2)]),
    ("~~~py\nassert clamp(-1, 0, 9) == 0\n~~~", [("clamp(-1, 0, 9)", "0", 2)]),
    ("```python\nprint(clamp(-1, 0, 9))\n```", []),
    ("assert clamp(-1, 0, 9) == 0", []),
    ("```javascript\nassert clamp(-1, 0, 9) == 0\n```", []),
    ("```python\nassert unknown(-1) == 0\n```", []),
    ("```python\nassert clamp(value, 0, 9) == 0\n```", []),
    ("```python\nassert clamp(-1, 0, 9) == expected\n```", []),
    ("```python\nassert clamp(-1, 0, 9) == 0", []),
])
def test_examples_require_explicit_issue_code_and_literal_results(source, expected):
    found = issue_spec.issue_examples(source, {"clamp"})
    assert [(e["call"], e["value"], e["issue_line"]) for e in found] == expected


@pytest.mark.parametrize("raw", ["not JSON", "[]", "{}", json.dumps({**DRAFT, "examples": "invented"}),
                                  json.dumps({**DRAFT, "what": ""}),
                                  json.dumps({**DRAFT, "what": "text\n## Examples\ninvented"}),
                                  json.dumps({**DRAFT, "what": "  ## Examples\ninvented"})])
def test_invalid_writer_output_is_refused_with_evidence(intake, raw):
    (intake.canned / "writer_1.py").write_text(raw, encoding="utf-8")
    result = cli(intake, "repro")
    assert result.returncode == 2 and "REFUSED:" in result.stderr
    assert not (intake.output / "spec.md").exists()
    evidence = json.loads((intake.output / "issue-spec.json").read_text())
    assert evidence["status"] == "refused" and evidence["reason"]


def test_existing_output_is_never_overwritten(intake):
    intake.output.mkdir()
    spec = intake.output / "spec.md"
    spec.write_text("accepted", encoding="utf-8")
    result = cli(intake, "repro")
    assert result.returncode == 2 and "already exists" in result.stderr
    assert spec.read_text() == "accepted" and not (intake.output / "log.md").exists()


def test_two_argument_cli_uses_default_destination(intake, monkeypatch):
    monkeypatch.setattr(issue_spec, "HERE", intake.output)
    assert issue_spec.main([str(FIXTURE / "repro.md"), str(intake.repo)]) == 0
    assert (intake.output / "specs/issue-repro/spec.md").is_file()


def test_failed_canned_writer_stops_with_evidence(intake):
    (intake.canned / "writer_1.py").rename(intake.canned / "saved-writer.py")
    result = cli(intake, "repro")
    assert result.returncode == 2 and "writer failed" in result.stderr
    evidence = json.loads((intake.output / "issue-spec.json").read_text())
    assert evidence["status"] == "refused" and not (intake.output / "spec.md").exists()


def test_no_candidates_stops_before_writer(intake):
    intake.issue.write_text("zzzzunmatchabletoken", encoding="utf-8")
    with pytest.raises(ValueError, match="no candidate"):
        issue_spec.generate(intake.issue, intake.repo, intake.output)
    assert not intake.output.exists()


def checked_spec(intake, examples="", flag=True):
    found = issue_spec.locate("clamp", intake.repo)
    text = issue_spec.render(intake.repo, found, DRAFT, [])
    if not flag:
        text = text.replace("## Autonomous\nMachine-written from the issue; no human interview.\n\n", "")
    text = text.replace("## Examples\n", "## Examples\n" + examples)
    intake.issue.write_text(text, encoding="utf-8")
    return intake.issue


def test_empty_examples_allowed_only_with_exact_autonomous_flag(intake):
    spec = checked_spec(intake)
    assert spec_check.problems(spec) == []
    spec = checked_spec(intake, flag=False)
    assert any("lists nothing" in p for p in spec_check.problems(spec))
    spec.write_text(spec.read_text() + "\n## Autonomous-ish\n", encoding="utf-8")
    assert any("lists nothing" in p for p in spec_check.problems(spec))


@pytest.mark.parametrize("body,reason", [("nonsense", "not in the form"),
    ("- `invented(1)` → `2`", "not a **Public**"),
    ("- `clamp(1, 0, 9)` → `1`\n- `clamp(1, 0, 9)` → `2`", "different result")])
def test_flag_does_not_weaken_populated_example_gate(intake, body, reason):
    assert any(reason in p for p in spec_check.problems(checked_spec(intake, body)))


def test_flag_does_not_allow_missing_sections(intake):
    spec = checked_spec(intake)
    spec.write_text(spec.read_text().replace("## Examples\n", ""), encoding="utf-8")
    assert any("missing ## Examples" in p for p in spec_check.problems(spec))
    spec = checked_spec(intake)
    spec.write_text(spec.read_text().replace("## Errors\n", "## Something else\n"), encoding="utf-8")
    assert "missing ## Errors section" in spec_check.problems(spec)


def test_conflicting_issue_assertions_are_refused_by_normal_gate(intake):
    issue = intake.issue
    issue.write_text("clamp\n```python\nassert clamp(1, 0, 9) == 1\nassert clamp(1, 0, 9) == 2\n```", encoding="utf-8")
    with pytest.raises(ValueError, match="different result"):
        issue_spec.generate(issue, intake.repo, intake.output)
    assert json.loads((intake.output / "issue-spec.json").read_text())["spec_check"]


@pytest.mark.parametrize("flag", [False, True])
def test_run_metadata_marks_only_flagged_specs(tmp_path, monkeypatch, flag):
    import rounds

    monkeypatch.setattr(rounds, "LANG", rounds.LANG)
    monkeypatch.setattr(rounds, "EDIT_MODE", rounds.EDIT_MODE)
    spec_dir = tmp_path / "spec"
    spec_dir.mkdir()
    text = (HERE / "specs/wordcount/spec.md").read_text(encoding="utf-8")
    (spec_dir / "spec.md").write_text(text + ("\n## Autonomous\n" if flag else ""), encoding="utf-8")
    monkeypatch.setattr(rounds.subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=0, stdout="", stderr=""))
    monkeypatch.setattr(rounds.target, "grader", lambda *a, **kw: {
        "problem": "", "python": sys.executable, "version": "test", "own": False})
    monkeypatch.setattr(rounds.target, "project_args", lambda *a: [])
    monkeypatch.setattr(rounds.ratchet, "prior_tests", lambda *a: [])
    monkeypatch.setattr(rounds.STORE, "for_run", lambda *a, **kw: None)
    monkeypatch.setattr(rounds.loop, "invoke", lambda *a, **kw: {"verdict": "PASS"})
    monkeypatch.delenv("GAN_SCANNERS", raising=False)
    args = SimpleNamespace(resume=False, allow_prior_tests=False)
    assert rounds.run_spec(args, spec_dir, spec_dir / "spec.md") == 0
    evidence = json.loads((spec_dir / "run/run.json").read_text())
    if flag:
        assert evidence["autonomous"] and evidence["spec_author"] == "machine"
    else:
        assert "autonomous" not in evidence and "spec_author" not in evidence
