"""skills-scanner and mcp-scanner on a fixture home: inventory, ranking, role split, language fit, online."""
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scanners  # noqa: E402

SPEC = """# Feature: settle blackjack hands with split and double down

## What it must do

- Settle each hand against the dealer: blackjack pays 3:2, a push returns the bet.
- Split pairs into two hands; double down doubles the bet and takes one card.

## Contract

- **Module:** `rules.settle`
- **Public:** `settle`
"""


def skill(root, name, desc, body="Body text."):
    d = root / name
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text(f"---\nname: {name}\ndescription: {desc}\n---\n\n{body}\n")


@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / "home"
    sk = h / ".claude" / "skills"
    skill(sk, "blackjack-settlement", "Blackjack settlement rules: split hands, double down, push and 3:2 payouts.",
          "Use integer cents for payouts.")
    skill(sk, "pytest-patterns", "Write pytest unit tests: fixtures, parametrize, edge cases for payouts and hands.")
    skill(sk, "poster-design", "Design posters and flyers with bold typography.")
    skill(sk, "dart-add-unit-test", "Add Dart unit tests with package:test for hands and payouts.")
    (h / ".claude.json").write_text(json.dumps({"mcpServers": {"blackjack-odds": {"command": "odds", "args": ["serve"]}}}))
    (h / ".codex").mkdir()
    (h / ".codex" / "config.toml").write_text('[mcp_servers.dart]\ncommand = "dart"\nargs = ["mcp-server"]\n')
    monkeypatch.setenv("GAN_SCAN_HOME", str(h))
    return h


def test_inventory(home):
    names = {s["name"] for s in scanners.inventory_skills(None)}
    assert {"blackjack-settlement", "pytest-patterns", "poster-design", "dart-add-unit-test"} <= names
    assert "grill-me" not in names                                   # GAN_ecc's own interview skill
    mcp = {m["name"]: m for m in scanners.inventory_mcp(None)}
    assert mcp["blackjack-odds"]["command"] == "odds serve" and "analyzer" in mcp["dart"]["description"]


def test_role_split_and_language_fit(home):
    r = scanners.scan(SPEC)
    assert r["record"]["roles"]["tester"] == ["pytest-patterns"]          # testing skill to the tester only
    assert "blackjack-settlement" in r["record"]["roles"]["builder"]
    assert "poster-design" not in str(r["record"]) and "dart-add-unit-test" not in str(r["record"])
    assert "blackjack-odds" in r["record"]["roles"]["builder"]           # MCP: builder only
    assert "pytest-patterns" not in r["notes"]["builder"] and "blackjack-settlement" not in r["notes"]["tester"]
    assert "Use integer cents" in r["notes"]["builder"]                  # the top skills carry their body


def test_nothing_fits_means_no_note(home):
    r = scanners.scan("# Feature: a lighthouse keeper's logbook\n\n## What it must do\n\n- Record ships.\n")
    assert r["notes"] == {"builder": "", "tester": r["notes"]["tester"]} and r["record"]["roles"]["builder"] == []


def test_body_budget(home, monkeypatch):
    monkeypatch.setattr(scanners, "BODY_BUDGET", 10)
    note = scanners.scan(SPEC)["notes"]["builder"]
    assert "Use intege" in note and "Use integer cents" not in note


def test_online_candidates_and_failure(home):
    html = '<a href="/tools/skills/blackjack-basic-strategy">x</a><a href="/server/casino-odds">y</a>'
    r = scanners.scan(SPEC, use_online=True, fetch=lambda url: html)["record"]["online"]
    assert r["skills"] == ["blackjack-basic-strategy"] and r["servers"] == ["casino-odds"] and not r["error"]
    def boom(url):
        raise OSError("offline")
    r = scanners.scan(SPEC, use_online=True, fetch=boom)["record"]["online"]
    assert "offline" in r["error"] and r["skills"] == []


def test_dart_spec_drops_python_and_unmentioned_flutter(home):
    skill(home / ".claude" / "skills", "flutter-add-widget-test", "Flutter widget tests for hands and payouts.")
    dart = SPEC.replace("## Contract", "## Language\n\ndart\n\n## Contract")
    roles = scanners.scan(dart)["record"]["roles"]
    assert "pytest-patterns" not in roles["tester"] and "flutter-add-widget-test" not in roles["tester"]
    assert "dart-add-unit-test" in roles["tester"]
    assert "dart" in roles["builder"]                                    # the language's own MCP server
    assert "dart" not in scanners.scan(SPEC)["record"]["roles"]["builder"]


def test_tools_table_excludes_tool_finding_skills_but_scan_is_unchanged(home, tmp_path):
    skill(home / ".claude" / "skills", "find-skills",
          "Find skills for a task with npx skills find, then install them with npx skills add. "
          "Find blackjack settlement skills for split pairs, double down, blackjack payouts, push, and dealer hands.")
    spec = tmp_path / "spec.md"
    spec.write_text(SPEC, encoding="utf-8")

    scanned = scanners.scan(SPEC)
    assert any("find-skills" in names for names in scanned["record"]["roles"].values())

    out = tmp_path / "tools.json"
    table = scanners.make_table(spec, out)
    excluded = table["generated_by"]["excluded_skills"]
    assert excluded == [{"name": "find-skills", "reason": scanners.TOOL_DISCOVERY_REASON}]
    assert "blackjack-settlement" in {s["name"] for s in table["roles"]["builder"]["skills"]}
    for role in ("builder", "tester"):
        assert "find-skills" not in {s["name"] for s in table["roles"][role]["skills"]}
        assert "npx skills" not in table["roles"][role]["note"]


def test_tools_table_records_empty_exclusions(home, tmp_path):
    spec = tmp_path / "spec.md"
    spec.write_text(SPEC, encoding="utf-8")
    table = scanners.make_table(spec, tmp_path / "tools.json")
    assert table["generated_by"]["excluded_skills"] == []
