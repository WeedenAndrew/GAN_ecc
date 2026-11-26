"""The round loop with GAN_SCANNERS=1: each role gets only its own tools note; off, nothing changes.

    harness/drill-scanners.sh      (sets GAN_BASH; stub agents, no model)
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
CASE = HERE / "drills" / "rounds" / "pass"
SPEC = HERE / "specs" / "wordcount" / "spec.md"
if os.name == "nt" and not os.environ.get("GAN_BASH"):
    pytest.exit("run this drill through harness/drill-scanners.sh, which sets GAN_BASH", returncode=2)


def skill(root, name, desc, body):
    d = root / name
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text(f"---\nname: {name}\ndescription: {desc}\n---\n\n{body}\n")


def run_loop(tmp_path, scanners_on):
    spec_dir = tmp_path / "spec"
    spec_dir.mkdir()
    shutil.copy(SPEC, spec_dir / "spec.md")
    home = tmp_path / "home"
    sk = home / ".claude" / "skills"
    skill(sk, "word-frequency-counting", "Count word frequency in text: whitespace, case-insensitive words, "
          "punctuation stripping.", "BUILDER-SKILL-BODY-MARKER")
    skill(sk, "pytest-word-counts", "Write pytest unit tests for word frequency counting: punctuation, "
          "case-insensitive words, empty string.", "TESTER-SKILL-BODY-MARKER")
    log, systmp = tmp_path / "prompts.log", tmp_path / "systmp"
    systmp.mkdir()
    stub = f'"{sys.executable}" "{HERE / "stub_agent.py"}"'
    env = dict(os.environ, GAN_TESTER_CMD=f'{stub} tester "{CASE}"', GAN_BUILDER_CMD=f'{stub} builder "{CASE}"',
               GAN_BASH=os.environ.get("GAN_BASH", "bash"), STUB_LOG=str(log), GAN_SCAN_HOME=str(home),
               GAN_STATE_DIR=str(tmp_path / "state"), TMPDIR=str(systmp), TEMP=str(systmp), TMP=str(systmp))
    for var in ("GAN_TESTER_TICKET", "GAN_READER_CMD", "GAN_REVIEWER_CMD", "GAN_SCANNERS", "GAN_SCANNERS_ONLINE"):
        env.pop(var, None)
    if scanners_on:
        env["GAN_SCANNERS"] = "1"
    p = subprocess.run([sys.executable, str(HERE / "rounds.py"), str(spec_dir)], input="", env=env,
                       capture_output=True, text=True, timeout=300)
    return p, spec_dir / "run", log.read_text(encoding="utf-8")


def prompts(log, role):
    return [p for p in log.split("\n===== ") if p.startswith(f"{role} round")]


def test_scanners_on(tmp_path):
    p, run, log = run_loop(tmp_path, True)
    assert p.returncode == 0, p.stdout + p.stderr
    pre = json.loads((run / "preflight.json").read_text())
    assert pre["roles"] == {"builder": ["word-frequency-counting"], "tester": ["pytest-word-counts"]}
    assert "MARKER" not in (run / "preflight.json").read_text()          # names on disk, notes in memory
    builder, tester = prompts(log, "builder"), prompts(log, "tester")
    assert builder and tester
    assert all("BUILDER-SKILL-BODY-MARKER" in b and "TESTER-SKILL-BODY-MARKER" not in b for b in builder)
    assert all("TESTER-SKILL-BODY-MARKER" in t and "BUILDER-SKILL-BODY-MARKER" not in t for t in tester)


def test_scanners_off_is_the_baseline(tmp_path):
    p, run, log = run_loop(tmp_path, False)
    assert p.returncode == 0, p.stdout + p.stderr
    assert not (run / "preflight.json").exists() and "SKILL-BODY-MARKER" not in log
