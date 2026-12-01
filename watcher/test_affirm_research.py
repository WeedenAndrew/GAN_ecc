"""affirm_tools (gan-staging) and research on failure (mcp_server --planner): Parts 2 and 3 of
overseer-cold-save-restart. Everything runs in a temporary repo; no real research is queued."""
import hashlib
import io
import json
from pathlib import Path
import sys

import pytest

WATCHER = Path(__file__).resolve().parent
sys.path.insert(0, str(WATCHER))
sys.path.insert(0, str(WATCHER.parent / "harness"))
import mcp_server  # noqa: E402
import research_gate  # noqa: E402
import staging_mcp  # noqa: E402
import tools_affirm  # noqa: E402

SPEC = "# Word count\n\n## What it must do\n- Count word frequency in text, case-insensitive.\n"
TEST_FILE = "from feature import count\n\ndef test_hidden():\n    assert count('Zebra zebra quokka') == {'zebra': 2, 'quokka': 1}\n"


def server(name, command, *args):
    return {"name": name, "config": {"command": command, "args": list(args)}, "why": f"{name} server",
            "score": 1.0, "reason": "ranked against the spec"}


@pytest.fixture
def repo(tmp_path, monkeypatch):
    spec = tmp_path / "harness" / "specs" / "wordcount"
    (spec / "run" / "tests").mkdir(parents=True)
    (spec / "spec.md").write_text(SPEC, encoding="utf-8")
    (spec / "run" / "tests" / "test_feature.py").write_text(TEST_FILE, encoding="utf-8")
    candidates = {"version": 1, "candidates": True,
                  "generated_by": {"scanner": "scanners.py", "excluded_skills": [{"name": "find-skills", "reason": "x"}]},
                  "roles": {
                      "builder": {"skills": [{"name": "word-tools", "why": "Word counting.", "score": 2.0,
                                              "reason": "BM25", "body": "BUILDER BODY"}],
                                  "mcp_servers": [server("docs", "docs-mcp", "serve"),
                                                  server("filesystem", "npx", "@modelcontextprotocol/server-filesystem", "C:/x"),
                                                  server("reader", "reader-mcp", "--root", "harness/specs/wordcount/run/tests")],
                                  "note": "scanner note"},
                      "tester": {"skills": [{"name": "pytest-words", "why": "Testing words.", "score": 1.0,
                                             "reason": "BM25", "body": "TESTER BODY"}],
                                 "mcp_servers": [server("git", "uvx", "mcp-server-git"), server("lint", "lint-mcp")],
                                 "note": "scanner note"}}}
    (spec / "tools.candidates.json").write_text(json.dumps(candidates), encoding="utf-8")
    research = tmp_path / "research"
    (research / "runs" / "_inbox").mkdir(parents=True)
    (research / "handoffs").mkdir()
    monkeypatch.setattr(tools_affirm, "REPO", tmp_path)
    monkeypatch.setattr(research_gate, "REPO", tmp_path)
    monkeypatch.setenv("HANDOFF_DIR", str(research / "handoffs"))
    monkeypatch.setenv("RESEARCH_RUNS", str(research / "runs"))
    return tmp_path


def affirm(builder=(), tester=(), **notes):
    return tools_affirm.affirm("wordcount", list(builder), list(tester), notes.get("builder_note"), notes.get("tester_note"))


WHY = "Looks up the word frequency rules the spec names."


# --- Part 2: affirm_tools ---------------------------------------------------------------------

def test_affirm_writes_only_the_chosen_subset(repo):
    out = affirm([{"name": "docs", "why": WHY}, {"name": "word-tools", "why": "Word counting for the spec."}],
                 [{"name": "lint", "why": "Checks the test file for the word count spec."}])
    table = json.loads((repo / "harness/specs/wordcount/tools.json").read_text(encoding="utf-8"))
    assert table["affirmed_by"] == "overseer" and table["affirmed_at"] == out["affirmed_at"]
    assert table["candidates_sha256"] == hashlib.sha256(
        (repo / "harness/specs/wordcount/tools.candidates.json").read_bytes()).hexdigest()
    assert [m["name"] for m in table["roles"]["builder"]["mcp_servers"]] == ["docs"]
    assert table["roles"]["builder"]["mcp_servers"][0]["config"] == {"command": "docs-mcp", "args": ["serve"]}
    assert table["roles"]["builder"]["mcp_servers"][0]["why"] == WHY
    assert [m["name"] for m in table["roles"]["tester"]["mcp_servers"]] == ["lint"]
    assert table["roles"]["tester"]["skills"] == []
    assert "BUILDER BODY" in table["roles"]["builder"]["note"] and "TESTER" not in table["roles"]["builder"]["note"]
    assert tools_affirm.check(repo / "harness/specs/wordcount")["affirmed_by"] == "overseer"


def test_empty_affirmation_is_an_empty_table(repo):
    affirm()
    table = json.loads((repo / "harness/specs/wordcount/tools.json").read_text(encoding="utf-8"))
    assert tools_affirm.empty(table)


@pytest.mark.parametrize("builder,tester,message", [
    ([{"name": "pytest-words", "why": WHY}], [], "not a builder candidate"),
    ([], [{"name": "docs", "why": WHY}], "not a tester candidate"),
    ([{"name": "docs", "why": "  "}], [], "why is empty"),
    ([{"name": "docs", "why": WHY * 5}], [], "at most 200"),
    ([{"name": "docs", "why": "Helps."}], [], "shares no word with spec.md"),
    ([{"name": "filesystem", "why": WHY}], [], "filesystem, shell or git"),
    ([{"name": "reader", "why": WHY}], [], "run, impl or tests path"),
    ([], [{"name": "git", "why": "Reads the word count history."}], "filesystem, shell or git"),
    ([{"name": "find-skills", "why": WHY}], [], "tool-finding skill"),
])
def test_affirm_refusals(repo, builder, tester, message):
    with pytest.raises(tools_affirm.Refused, match=message):
        affirm(builder, tester)
    assert not (repo / "harness/specs/wordcount/tools.json").exists()


def test_unaffirmed_and_stale_tables_fail_the_gate(repo):
    folder = repo / "harness/specs/wordcount"
    candidates = json.loads((folder / "tools.candidates.json").read_text(encoding="utf-8"))
    (folder / "tools.json").write_text(json.dumps(candidates), encoding="utf-8")   # scanner output as-is
    with pytest.raises(tools_affirm.Refused, match="run affirm_tools"):
        tools_affirm.check(folder)
    affirm([{"name": "docs", "why": WHY}])
    (folder / "tools.candidates.json").write_text(json.dumps({**candidates, "roles": candidates["roles"]}) + " ",
                                                  encoding="utf-8")
    with pytest.raises(tools_affirm.Refused, match="affirm_tools again"):
        tools_affirm.check(folder)


def test_affirm_tools_over_stdio_says_refused(repo, monkeypatch):
    calls = [{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "affirm_tools", "arguments": {
                 "spec": "wordcount", "builder": [{"name": "filesystem", "why": WHY}], "tester": []}}},
             {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "affirm_tools", "arguments": {
                 "spec": "wordcount", "builder": [{"name": "docs", "why": WHY}], "tester": []}}},
             {"jsonrpc": "2.0", "id": 3, "method": "tools/list"}]
    monkeypatch.setattr(sys, "stdin", io.StringIO("\n".join(json.dumps(c) for c in calls) + "\n"))
    out = io.StringIO()
    monkeypatch.setattr(sys, "stdout", out)
    staging_mcp.main()
    replies = [json.loads(line)["result"] for line in out.getvalue().splitlines()]
    assert replies[0]["isError"] and replies[0]["content"][0]["text"].startswith("REFUSED: builder: MCP server")
    assert json.loads(replies[1]["content"][0]["text"])["builder"] == ["docs"]
    assert "affirm_tools" in {t["name"] for t in replies[2]["tools"]}


# --- Part 3: research on failure ------------------------------------------------------------

def research_map(repo, folder="fail-gan-run-1-20261201-010000"):
    run = repo / "research" / "runs" / folder
    run.mkdir(parents=True)
    (run / "map.md").write_text("# map\n## YOUR CALL\n", encoding="utf-8")
    return f"research/runs/{folder}"


NOTE = "Python's str.casefold() is the right fold for case-insensitive words. Source: https://docs.python.org/3/library/stdtypes.html#str.casefold"


def test_note_reaches_only_its_role(repo):
    run = research_map(repo)
    affirm(builder_note={"text": NOTE, "research_run": run})
    table = json.loads((repo / "harness/specs/wordcount/tools.json").read_text(encoding="utf-8"))
    assert NOTE in table["roles"]["builder"]["note"] and run in table["roles"]["builder"]["note"]
    assert table["roles"]["builder"]["research"] == {"text": NOTE, "research_run": run}
    assert NOTE not in json.dumps(table["roles"]["tester"])
    assert tools_affirm.check(repo / "harness/specs/wordcount")["affirmed_by"] == "overseer"


@pytest.mark.parametrize("note,message", [
    ({"text": NOTE + "x" * 1500}, "at most 1500"),
    ({"text": "No sources here at all."}, "cite its sources"),
    ({"text": NOTE, "research_run": "research/runs/missing"}, "research_run"),
    ({"text": NOTE + " def test_x(): pass"}, "test body"),
    ({"text": NOTE + " assert count('Zebra zebra quokka') == {'zebra': 2, 'quokka': 1}"}, "test body"),
])
def test_note_refusals(repo, note, message):
    run = research_map(repo)
    with pytest.raises(tools_affirm.Refused, match=message):
        affirm(builder_note={"research_run": run, **note})


def test_tester_note_is_spec_level_only(repo):
    run = research_map(repo)
    with pytest.raises(tools_affirm.Refused, match="spec-level facts only"):
        affirm(tester_note={"text": NOTE + "\n```python\nx = 1\n```", "research_run": run})
    affirm(tester_note={"text": NOTE, "research_run": run})


def stopped_job(repo, job="gan-run"):
    folder = repo / "research" / "handoffs" / job
    folder.mkdir()
    (folder / "common.md").write_text("Run harness/specs/wordcount.\n", encoding="utf-8")
    return folder


QUESTION = "Spec: word count. Failure: BEHAVIOUR. Failing test: test_hidden. TypeError: unhashable type 'list'."


@pytest.mark.parametrize("name", ["gan-run-1", "fail-gan-run-3", "fail-gan-run-0", "fail-gan-run", "fail--1"])
def test_research_name_pattern(repo, name):
    stopped_job(repo)
    (repo / "research/handoffs/gan-run/STOPPED").write_text("x", encoding="utf-8")
    with pytest.raises(ValueError, match="fail-<job>-<n>"):
        research_gate.check(name, QUESTION)


def test_research_refused_without_a_failure_then_accepted(repo):
    folder = stopped_job(repo)
    with pytest.raises(ValueError, match="has no failure"):
        research_gate.check("fail-gan-run-1", QUESTION)
    with pytest.raises(ValueError, match="has no failure"):
        research_gate.check("fail-no-such-job-1", QUESTION)
    run = repo / "harness/specs/wordcount/run"
    (run / "rounds.json").write_text(json.dumps({"verdict": "PASS"}), encoding="utf-8")
    with pytest.raises(ValueError, match="has no failure"):
        research_gate.check("fail-gan-run-1", QUESTION)
    (run / "rounds.json").write_text(json.dumps({"verdict": "CAP"}), encoding="utf-8")
    assert "verdict CAP" in research_gate.check("fail-gan-run-1", QUESTION)
    (folder / "STOPPED").write_text("stopped", encoding="utf-8")
    assert research_gate.check("fail-gan-run-1", QUESTION) == "STOPPED marker"


def test_research_cap_two_per_job(repo):
    (stopped_job(repo) / "STOPPED").write_text("x", encoding="utf-8")
    runs = repo / "research" / "runs"
    (runs / "_inbox" / "fail-gan-run-1.md").write_text("queued", encoding="utf-8")
    with pytest.raises(ValueError, match="already asked"):
        research_gate.check("fail-gan-run-1", QUESTION)
    assert research_gate.check("fail-gan-run-2", QUESTION)
    (runs / "fail-gan-run-2-20261201-020000").mkdir()
    with pytest.raises(ValueError, match="already asked"):
        research_gate.check("fail-gan-run-2", QUESTION)


@pytest.mark.parametrize("text", [
    QUESTION + "\ndef test_hidden():",
    QUESTION + "\nassert count(x) == 3",
    QUESTION + "\n" + TEST_FILE,
    QUESTION + "\nExpected: count('Zebra zebra quokka') == {'zebra': 2, 'quokka': 1}",   # a hidden expected value
])
def test_research_refuses_test_bodies(repo, text):
    (stopped_job(repo) / "STOPPED").write_text("x", encoding="utf-8")
    with pytest.raises(ValueError, match="question refused"):
        research_gate.check("fail-gan-run-1", text)


def test_planner_bridge_lists_and_gates_submit_research(repo, monkeypatch):
    (stopped_job(repo) / "STOPPED").write_text("x", encoding="utf-8")
    sent = []
    monkeypatch.setattr(mcp_server, "call", lambda name, args: sent.append((name, args)) or "queued (stub lane)")
    calls = [{"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
             {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "submit_research",
              "arguments": {"name": "fail-gan-run-1", "text": QUESTION + "\ndef test_hidden():"}}},
             {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "submit_research",
              "arguments": {"name": "fail-gan-run-1", "text": QUESTION}}},
             {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "submit_research",
              "arguments": {"name": "why-is-the-sky-blue", "text": "Why?"}}}]
    monkeypatch.setattr(sys, "argv", ["mcp_server.py", "--planner"])
    monkeypatch.setattr(sys, "stdin", io.StringIO("\n".join(json.dumps(c) for c in calls) + "\n"))
    out = io.StringIO()
    monkeypatch.setattr(sys, "stdout", out)
    mcp_server.main()
    replies = [json.loads(line)["result"] for line in out.getvalue().splitlines()]
    assert "submit_research" in {t["name"] for t in replies[0]["tools"]}
    assert replies[1]["isError"] and "test body" in replies[1]["content"][0]["text"]
    assert replies[2]["content"][0]["text"] == "queued (stub lane)"
    assert replies[3]["isError"] and "fail-<job>-<n>" in replies[3]["content"][0]["text"]
    assert sent == [("submit_research", {"name": "fail-gan-run-1", "text": QUESTION})]
