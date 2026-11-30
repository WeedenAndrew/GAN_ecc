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


def run_loop(tmp_path, scanners_on, table=None, builder_flags="", tester_flags=""):
    spec_dir = tmp_path / "spec"
    spec_dir.mkdir()
    shutil.copy(SPEC, spec_dir / "spec.md")
    if table is not None:
        (spec_dir / "tools.json").write_text(json.dumps(table), encoding="utf-8")
    home = tmp_path / "home"
    sk = home / ".claude" / "skills"
    skill(sk, "word-frequency-counting", "Count word frequency in text: whitespace, case-insensitive words, "
          "punctuation stripping.", "BUILDER-SKILL-BODY-MARKER")
    skill(sk, "pytest-word-counts", "Write pytest unit tests for word frequency counting: punctuation, "
          "case-insensitive words, empty string.", "TESTER-SKILL-BODY-MARKER")
    log, systmp = tmp_path / "prompts.log", tmp_path / "systmp"
    systmp.mkdir()
    stub = f'"{sys.executable}" "{HERE / "stub_agent.py"}"'
    env = dict(os.environ, GAN_TESTER_CMD=f'{stub} tester "{CASE}"{tester_flags}', GAN_BUILDER_CMD=f'{stub} builder "{CASE}"{builder_flags}',
               GAN_BASH=os.environ.get("GAN_BASH", "bash"), STUB_LOG=str(log), GAN_SCAN_HOME=str(home),
               GAN_STATE_DIR=str(tmp_path / "state"), TMPDIR=str(systmp), TEMP=str(systmp), TMP=str(systmp),
               STUB_CONFIG_LOG=str(tmp_path / "configs.jsonl"), STUB_ARGV_LOG=str(tmp_path / "argv.jsonl"))
    for var in ("GAN_TESTER_TICKET", "GAN_READER_CMD", "GAN_REVIEWER_CMD", "GAN_SCANNERS", "GAN_SCANNERS_ONLINE"):
        env.pop(var, None)
    if scanners_on:
        env["GAN_SCANNERS"] = "1"
    p = subprocess.run([sys.executable, str(HERE / "rounds.py"), str(spec_dir)], input="", env=env,
                       capture_output=True, text=True, timeout=300)
    return p, spec_dir / "run", log.read_text(encoding="utf-8") if log.exists() else ""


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


def table_fixture():
    return {"version": 1, "generated_by": {"scanner": "scanners.py", "version": "1", "inputs": {}},
            "roles": {
                "builder": {"skills": [{"name": "builder-only", "why": "Build code."}],
                            "mcp_servers": [{"name": "builder-server", "config": {"command": "builder-mcp", "args": ["serve"]}, "why": "Build tools."}],
                            "note": "BUILDER TABLE NOTE"},
                "tester": {"skills": [{"name": "tester-only", "why": "Write tests."}],
                           "mcp_servers": [{"name": "tester-server", "config": {"command": "tester-mcp", "args": ["serve"]}, "why": "Test tools."}],
                           "note": "TESTER TABLE NOTE"}}}


def test_tools_table_overrides_scanners_and_is_role_separated(tmp_path):
    table = table_fixture()
    p, run, log = run_loop(tmp_path, True, table)
    assert p.returncode == 0, p.stdout + p.stderr
    pre = json.loads((run / "preflight.json").read_text())
    assert pre["source"] == "tools.json" and len(pre["tools_json_sha256"]) == 64
    assert pre["roles"] == {"builder": ["builder-only", "builder-server"], "tester": ["tester-only", "tester-server"]}
    builder, tester = prompts(log, "builder"), prompts(log, "tester")
    assert builder and tester
    assert all("BUILDER TABLE NOTE" in x and "TESTER TABLE NOTE" not in x for x in builder)
    assert all("TESTER TABLE NOTE" in x and "BUILDER TABLE NOTE" not in x for x in tester)
    configs = [json.loads(line) for line in (tmp_path / "configs.jsonl").read_text().splitlines()]
    assert {x["role"]: x["config"]["mcpServers"] for x in configs} == {
        "builder": {"builder-server": {"command": "builder-mcp", "args": ["serve"]}},
        "tester": {"tester-server": {"command": "tester-mcp", "args": ["serve"]}}}
    assert {x["role"]: x["skills"] for x in configs} == {
        "builder": table["roles"]["builder"]["skills"], "tester": table["roles"]["tester"]["skills"]}
    builder_env = next(x for x in configs if x["role"] == "builder")
    assert builder_env["home"] != builder_env["codex_home"]
    assert Path(builder_env["home"]).name.startswith("gan-builder-")


def test_tools_table_empty_role_has_no_note_or_tools(tmp_path):
    table = table_fixture()
    table["roles"]["tester"] = {"skills": [], "mcp_servers": [], "note": ""}
    p, run, log = run_loop(tmp_path, False, table)
    assert p.returncode == 0, p.stdout + p.stderr
    tester, builder = prompts(log, "tester"), prompts(log, "builder")
    assert tester and all("TABLE NOTE" not in x for x in tester)
    configs = [json.loads(line) for line in (tmp_path / "configs.jsonl").read_text().splitlines()]
    empty_tester = next(x for x in configs if x["role"] == "tester")
    assert empty_tester["config"] == {"mcpServers": {}} and empty_tester["skills"] == []
    assert all("BUILDER TABLE NOTE" in x for x in builder)


def test_tools_table_flags_are_deduplicated_when_already_in_commands(tmp_path):
    table = table_fixture()
    p, run, _ = run_loop(tmp_path, False, table, " --ignore-user-config",
                         " --safe-mode --strict-mcp-config")
    assert p.returncode == 0, p.stdout + p.stderr
    rows = [json.loads(line) for line in (tmp_path / "argv.jsonl").read_text().splitlines()]
    by_role = {x["role"]: x["argv"] for x in rows}
    assert by_role["builder"].count("--ignore-user-config") == 1
    assert by_role["tester"].count("--safe-mode") == 1
    assert by_role["tester"].count("--strict-mcp-config") == 1
    assert by_role["tester"].count("--mcp-config") == 1
    configs = [json.loads(line) for line in (tmp_path / "configs.jsonl").read_text().splitlines()]
    assert {x["role"]: x["config"]["mcpServers"] for x in configs} == {
        "builder": {"builder-server": {"command": "builder-mcp", "args": ["serve"]}},
        "tester": {"tester-server": {"command": "tester-mcp", "args": ["serve"]}}}


def test_tools_table_flags_are_added_when_missing(tmp_path):
    p, _, _ = run_loop(tmp_path, False, table_fixture())
    assert p.returncode == 0, p.stdout + p.stderr
    rows = [json.loads(line) for line in (tmp_path / "argv.jsonl").read_text().splitlines()]
    by_role = {x["role"]: x["argv"] for x in rows}
    assert by_role["builder"].count("--ignore-user-config") == 1
    assert by_role["tester"].count("--safe-mode") == 1
    assert by_role["tester"].count("--strict-mcp-config") == 1
    assert by_role["tester"].count("--mcp-config") == 1


def test_tools_table_refuses_conflicting_mcp_config_before_agents(tmp_path):
    p, _, _ = run_loop(tmp_path, False, table_fixture(), tester_flags=" --mcp-config other.json")
    assert p.returncode == 2
    assert p.stderr.strip() == ("REFUSED: tester command already names an MCP config; "
                                "tools.json supplies the role config.")
    assert not (tmp_path / "argv.jsonl").exists()


def test_table_preflight_never_calls_scanner(tmp_path, monkeypatch):
    import rounds
    spec_dir = tmp_path / "spec"
    spec_dir.mkdir()
    (spec_dir / "tools.json").write_text(json.dumps(table_fixture()), encoding="utf-8")
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    monkeypatch.setattr(rounds.scanners, "scan", lambda *a, **k: pytest.fail("scanner search was called"))
    old = os.environ.get("GAN_TOOLS_TABLE")
    try:
        rounds.preflight("spec", [], {"spec": str(spec_dir / "spec.md")}, run_dir)
        pre = json.loads((run_dir / "preflight.json").read_text())
        assert pre["source"] == "tools.json"
    finally:
        if old is None:
            os.environ.pop("GAN_TOOLS_TABLE", None)
        else:
            os.environ["GAN_TOOLS_TABLE"] = old


def test_tools_scan_job_refuses_bad_filters_and_writes_only_table(tmp_path):
    if not os.environ.get("GAN_BASH"):
        pytest.skip("watcher check proof requires Git Bash")
    repo = HERE.parent
    checks_runs = tmp_path / "checks-runs"
    inbox = checks_runs / "_inbox"
    inbox.mkdir(parents=True)
    spec_dir = repo / "harness" / "specs" / "proof-tools-scan"
    spec_dir.mkdir()

    def run_request(name, filter_value):
        (inbox / f"{name}.req").write_text(f"job: tools-scan\nfilter: {filter_value}\n", encoding="utf-8")
        env = dict(os.environ, CHECKS_ROOT=str(repo), CHECKS_RUNS=str(checks_runs), CHECKS_POLL="0")
        p = subprocess.run([os.environ["GAN_BASH"], str(repo / "checks" / "watch.sh"), "--once"],
                           cwd=repo, env=env, capture_output=True, text=True, timeout=30)
        assert p.returncode == 0, p.stdout + p.stderr
        folders = [p for p in checks_runs.iterdir() if p.is_dir() and not p.name.startswith("_")]
        if folders:
            return folders[-1]
        refused = [p for p in (checks_runs / "_refused").glob(f"{name}.req-*") if not p.name.endswith(".why")]
        assert refused, p.stdout + p.stderr
        return refused[-1]

    try:
        missing = run_request("tools-missing", "")
        assert "existing harness/specs folder" in Path(str(missing) + ".why").read_text(encoding="utf-8")
        unknown = run_request("tools-unknown", "missing-spec")
        assert "existing harness/specs folder" in Path(str(unknown) + ".why").read_text(encoding="utf-8")
        (spec_dir / "spec.md").write_text("# Proof spec\n\n## What it must do\n- Work.\n", encoding="utf-8")
        before = set(p.name for p in spec_dir.iterdir())
        result = run_request("tools-real", "proof-tools-scan")
        assert (result / "exit").read_text().strip() == "0"
        assert set(p.name for p in spec_dir.iterdir()) == before | {"tools.json"}
        data = json.loads((spec_dir / "tools.json").read_text(encoding="utf-8"))
        assert data["generated_by"]["scanner"] == "scanners.py"
    finally:
        shutil.rmtree(spec_dir, ignore_errors=True)
