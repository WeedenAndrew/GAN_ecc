"""Stub specs exercise the standalone checker through its command line."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

CHECKER = Path(__file__).with_name("spec_check.py")
FIELDS = ("Module", "Public", "Signature")
DECLARATIONS = (
    "- **Module:** `feature`",
    "- **Public:** `double`",
    "- **Signature:** `double(value: int) -> int`",
)


@pytest.fixture
def sections():
    return {
        "What it must do — approved": "Return twice the supplied integer.",
        "Errors — raise `ValueError`": "Reject non-integers, including bool.",
        "Edge cases that must be handled": "Zero returns zero; negatives stay negative.",
        "Non-functional — limits": "Standard library only; no side effects.",
        "Resources": "none — pure arithmetic; no infrastructure.",
        "Contract": "\n".join(DECLARATIONS),
    }


def run_spec(tmp_path, sections):
    spec = tmp_path / "spec.md"
    text = "# Feature: double an integer\n\n" + "\n\n".join(
        f"## {heading}\n\n{body}" for heading, body in sections.items()
    ) + "\n"
    with open(spec, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(text)
    return subprocess.run(
        [sys.executable, "-B", str(CHECKER), "--spec", str(spec)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8"),
        check=False,
    )


def refusal_lines(result):
    assert result.stderr == "", result.stderr
    assert result.returncode == 2, result.stdout
    lines = result.stdout.splitlines()
    assert lines and all(line.startswith("REFUSED: ") for line in lines), result.stdout
    return lines


@pytest.mark.parametrize("resources", [
    "none — pure arithmetic; no infrastructure.",
    "- kv `numbers` — stores integer values",
], ids=["none", "listed-resource"])
def test_complete_spec_passes(tmp_path, sections, resources):
    sections["Resources"] = resources
    result = run_spec(tmp_path, sections)
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout == "", result.stdout
    assert result.stderr == "", result.stderr


@pytest.mark.parametrize("heading, section", [
    ("What it must do — approved", "What it must do"),
    ("Errors — raise `ValueError`", "Errors"),
    ("Edge cases that must be handled", "Edge cases"),
    ("Non-functional — limits", "Non-functional"),
    ("Resources", "Resources"),
    ("Contract", "Contract"),
], ids=["what", "errors", "edge-cases", "non-functional", "resources", "contract"])
def test_each_missing_heading_is_refused(tmp_path, sections, heading, section):
    del sections[heading]
    lines = refusal_lines(run_spec(tmp_path, sections))
    assert len(lines) == 1, lines
    assert f"## {section}" in lines[0], lines


@pytest.mark.parametrize("body, reason", [
    ("- kv numbers — missing backticks", "cannot read"),
    ("- spaceship `numbers` — unknown kind", "unknown resource kind"),
    ("- kv `numbers` — first\n- kv `numbers` — repeated", "listed twice"),
    ("only prose; neither none nor a resource", "lists nothing"),
    ("none — no infrastructure\n- kv `numbers` — contradictory", "says none but also lists"),
], ids=["malformed", "unknown-kind", "duplicate", "empty-list", "none-with-resource"])
def test_each_resources_refusal_is_reported(tmp_path, sections, body, reason):
    sections["Resources"] = body
    lines = refusal_lines(run_spec(tmp_path, sections))
    assert len(lines) == 1, lines
    assert "## Resources" in lines[0], lines
    assert reason in lines[0], lines


@pytest.mark.parametrize("field", FIELDS)
def test_each_missing_contract_line_is_refused(tmp_path, sections, field):
    sections["Contract"] = "\n".join(
        line for line in DECLARATIONS if not line.startswith(f"- **{field}:**")
    )
    lines = refusal_lines(run_spec(tmp_path, sections))
    assert lines == [f"REFUSED: ## Contract is missing **{field}:**"], lines


@pytest.mark.parametrize("field", FIELDS)
def test_empty_contract_value_does_not_borrow_next_line(tmp_path, sections, field):
    sections["Contract"] = "\n".join(
        f"- **{field}:**   " if line.startswith(f"- **{field}:**") else line
        for line in DECLARATIONS
    )
    lines = refusal_lines(run_spec(tmp_path, sections))
    assert lines == [f"REFUSED: ## Contract is missing **{field}:**"], lines


def test_contract_accepts_classifier_list_markers_and_optional_colons(tmp_path, sections):
    sections["Contract"] = "\n".join(
        line.replace("- **", "* **", 1).replace(":**", "**", 1)
        for line in DECLARATIONS
    )
    result = run_spec(tmp_path, sections)
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout == result.stderr == "", result.stdout + result.stderr


def test_target_without_steward_uses_existing_target_refusal(tmp_path, sections, monkeypatch):
    coverage = tmp_path / "coverage.toml"
    coverage.write_text('[[codebase]]\nname = "sample"\nroot = "."\n', encoding="utf-8", newline="\n")
    monkeypatch.setenv("GAN_COVERAGE", str(coverage))
    monkeypatch.setenv("GAN_BASE", str(tmp_path))
    sections["Target"] = "- codebase `sample`\n- path `feature.py`"
    lines = refusal_lines(run_spec(tmp_path, sections))
    assert len(lines) == 1, lines
    assert "## Target" in lines[0] and "no ## Steward plan" in lines[0], lines
    assert "harness/gan.sh sample" in lines[0], lines


def test_multiple_missing_sections_are_all_reported(tmp_path):
    lines = refusal_lines(run_spec(tmp_path, {}))
    assert len(lines) == 6, lines
    for section in ("What it must do", "Errors", "Edge cases", "Non-functional", "Resources", "Contract"):
        assert sum(f"## {section}" in line for line in lines) == 1, lines


def test_missing_spec_file_is_refused(tmp_path):
    result = subprocess.run(
        [sys.executable, "-B", str(CHECKER), "--spec", str(tmp_path / "missing.md")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8"),
        check=False,
    )
    lines = refusal_lines(result)
    assert len(lines) == 1 and "spec could not be read" in lines[0], lines
