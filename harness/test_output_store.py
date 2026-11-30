"""Offline evidence drills: no model commands or external services."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from types import SimpleNamespace

import pytest

import output_store as evidence

HERE = Path(__file__).resolve().parent


def pointer(summary):
    return summary.split("evidence:", 1)[1].splitlines()[0]


def test_buried_pytest_failure(tmp_path):
    text = ("captured progress\n" * 6200
            + "________________ test_buried __________________\n"
            + "E   AssertionError: the ladder must retain its last accepted rung\n"
            + "tests/test_ladder.py:87: AssertionError\n"
            + "captured progress\n" * 6200
            + "FAILED tests/test_ladder.py::test_buried - AssertionError\n1 failed, 7 passed in 0.20s\n")
    assert len(text) > 200_000
    summary = evidence.store(tmp_path, "research", "pytest", text, 1)
    assert len(summary) < evidence.BUDGET
    assert "exit code: 1" in summary
    assert "test_buried" in summary and "tests/test_ladder.py:87" in summary
    assert "retain its last accepted rung" in summary
    assert "7 passed" in summary and "1 failed" in summary
    original = evidence.show(tmp_path, pointer(summary))
    assert original.encode() == text.encode()
    digest = hashlib.sha256(original.encode()).hexdigest()
    assert digest.startswith(pointer(summary))
    assert (tmp_path / "evidence/logs" / (digest + ".log")).read_bytes() == text.encode()
    hits = evidence.search(tmp_path, pointer(summary), "last accepted rung")
    assert any("retain its last accepted rung" in h["text"] for h in hits)
    assert all(len(h["text"]) <= 4000 and h["line"] >= 1 for h in hits)


def test_dart_json(tmp_path):
    rows = [
        {"type": "suite", "suite": {"id": 0, "path": "test/ladder_test.dart"}},
        {"type": "testStart", "test": {"id": 1, "suiteID": 0, "name": "keeps rung", "line": 19}},
        *[{"type": "print", "message": "x" * 1000} for _ in range(100)],
        {"type": "error", "testID": 1, "error": "Expected retained rung, actual empty",
         "stackTrace": "test/ladder_test.dart:19:5"},
        {"type": "testDone", "testID": 1, "result": "failure", "hidden": False},
        {"type": "testStart", "test": {"id": 2, "suiteID": 0, "name": "another"}},
        {"type": "testDone", "testID": 2, "result": "success"},
        {"type": "done", "success": False},
    ]
    text = "\r\n".join(json.dumps(r) for r in rows) + "\r\n"
    summary = evidence.store(tmp_path, "research", "dart", text, 65)
    assert len(summary) < evidence.BUDGET
    for value in ("exit code: 65", "keeps rung", "test/ladder_test.dart:19", "failed: 1", "passed: 1"):
        assert value in summary
    assert evidence.show(tmp_path, pointer(summary)) == text
    assert "Expected retained rung" in evidence.search(tmp_path, pointer(summary), "retained rung")[0]["text"]


def test_junit_counts_and_failure(tmp_path):
    text = ('<testsuites><testsuite><testcase name="ok"/><testcase name="skip"><skipped/></testcase>'
            '<testcase classname="ladder" name="test_limit" file="tests/test_ladder.py" line="42">'
            '<failure message="limit respected">AssertionError: bounded ladder</failure></testcase>'
            '<testcase name="load"><error message="ImportError">missing module</error></testcase>'
            '</testsuite></testsuites>')
    summary = evidence.store(tmp_path, "research", "junit", text, 1)
    for value in ("tests: 4", "passed: 1", "failed: 2", "skipped: 1", "tests/test_ladder.py:42", "limit respected"):
        assert value in summary


def test_pytest_json(tmp_path):
    text = json.dumps({"tests": [
        {"nodeid": "tests/test_rung.py::test_keep", "lineno": 8, "outcome": "failed",
         "call": {"longrepr": "AssertionError: retain accepted rung"}},
        {"nodeid": "tests/test_rung.py::test_other", "outcome": "passed"}]})
    summary = evidence.store(tmp_path, "research", "pytest-json", text, 1)
    assert "1 failed" in summary and "1 passed" in summary
    assert "tests/test_rung.py::test_keep line 8" in summary
    assert "retain accepted rung" in summary


def test_unknown_text_and_exact_unicode_bytes(tmp_path):
    text = "head café\r\n" + "noise\r\n" * 15000 + "ERROR: buried Ω assertion\r\n" + "noise\n" * 15000 + "tail\n"
    summary = evidence.store(tmp_path, "research", "unknown", text, 9)
    assert len(summary) < evidence.BUDGET
    assert "head café" in summary and "tail" in summary and "ERROR: buried Ω assertion" in summary
    assert evidence.show(tmp_path, pointer(summary)).encode() == text.encode()


def test_chunks_reconstruct_headings_and_long_lines():
    text = "preamble\r\n## Failure\n" + "x" * 10001 + "\nassert café\n"
    chunks = evidence.chunks(text)
    assert "".join(part for _, part in chunks) == text
    assert all(0 < len(part) <= 4000 for _, part in chunks)
    assert chunks[1][0] == 2 and chunks[1][1].startswith("## Failure")


def test_dedup_metadata_budget_and_scoped_search(tmp_path):
    text = "AssertionError: unique_rung\n"
    first = evidence.store(tmp_path, "one", "check", text, 1)
    evidence.store(tmp_path, "two", "same check", text, 2)
    other = evidence.store(tmp_path, "three", "other", "AssertionError: other_marker", 3)
    with sqlite3.connect(tmp_path / "evidence/evidence.sqlite") as db:
        assert db.execute("SELECT count(*) FROM calls").fetchone()[0] == 3
        assert db.execute("SELECT count(*) FROM logs").fetchone()[0] == 2
        assert db.execute("SELECT count(*) FROM chunks").fetchone()[0] == 2
    assert evidence.search(tmp_path, pointer(other), "unique_rung") == []
    assert evidence.search(tmp_path, pointer(first), '" OR * : ()') == []
    assert evidence.search(tmp_path, pointer(first), "unique_rung", k=0) == []
    assert len(evidence.store(tmp_path, "one", "check", text * 500, 1, budget=128)) < 128
    with pytest.raises(ValueError, match="at least 128"):
        evidence.store(tmp_path, "one", "check", text, 1, budget=1)


def test_bm25_ranking_and_k(tmp_path):
    text = "## Noise\n" + "unrelated word\n" * 200 + "## Failure\nAssertionError unique_rung unique_rung\n"
    summary = evidence.store(tmp_path, "research", "search", text, 1)
    hits = evidence.search(tmp_path, pointer(summary), "unique_rung", k=1)
    assert len(hits) == 1 and hits[0]["text"].startswith("## Failure")


@pytest.mark.parametrize("sha", ["../outside", "a" * 11, "a" * 65, "A" * 12, "0" * 12])
def test_bad_or_missing_sha_refused(tmp_path, sha):
    with pytest.raises(ValueError):
        evidence.show(tmp_path, sha)


def test_tampering_refused(tmp_path):
    summary = evidence.store(tmp_path, "research", "check", "original", 0)
    next((tmp_path / "evidence/logs").glob("*.log")).write_bytes(b"changed")
    with pytest.raises(ValueError, match="does not match"):
        evidence.show(tmp_path, pointer(summary))


def test_cli_show_and_search(tmp_path):
    text = "AssertionError: café rung\r\n"
    summary = evidence.store(tmp_path, "research", "check", text, 1)
    cmd = [sys.executable, "-B", str(HERE / "output_store.py")]
    shown = subprocess.run(cmd + ["show", str(tmp_path), pointer(summary)], capture_output=True)
    assert shown.returncode == 0 and shown.stdout == text.encode()
    found = subprocess.run(cmd + ["search", str(tmp_path), pointer(summary), "rung", "-k", "1"], capture_output=True)
    assert found.returncode == 0 and json.loads(found.stdout)[0]["text"] == text


def test_default_prompts_stay_identical_with_canned_agents(tmp_path, monkeypatch):
    import rounds
    import edit_rounds
    import reviewer

    spec = importlib.util.spec_from_file_location("containment_overseer", HERE.parent / "overseer/run.py")
    overseer = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, overseer)
    spec.loader.exec_module(overseer)
    rules, example = tmp_path / "rules.md", tmp_path / "example.md"
    rules.write_text("fixture rules", encoding="utf-8")
    example.write_text("fixture reference", encoding="utf-8")
    job = SimpleNamespace(s=SimpleNamespace(skill=rules, example=example, lead_model=""),
                          card=SimpleNamespace(project="fixture", text="keep rung", notes=[]),
                          state={"codebase": "fixture", "plan": "plan.json"})

    def prompts():
        return [rounds.tests_prompt("house", "spec"), rounds.build_prompt("house", "spec"),
                rounds.fix_prompt("house", "spec", 2, "previous", [], "gate"),
                rounds.rewrite_prompt("house", "spec", 2, "test_rung", "invented"),
                rounds.reading_prompt("house", "spec", 2, "test_rung"),
                edit_rounds.seam_prompt("spec", 1, []),
                reviewer.prompt("rung", 1, "PASS", "green", [], {}, {}), overseer.writer_prompt(job)]

    monkeypatch.delenv("GAN_CONTAIN", raising=False)
    baseline = prompts()
    monkeypatch.setenv("GAN_CONTAIN", "1")
    assert prompts() == baseline
    monkeypatch.delenv("GAN_CONTAIN")
    for name in ("tester_1.py", "tester_1_seams.py", "tester_2.py", "tester_2_test_rung.py", "tester_2_read_test_rung.py"):
        (tmp_path / name).write_text("pass\n", encoding="utf-8")
    log = tmp_path / "stub.log"
    for prompt in baseline:
        result = subprocess.run([sys.executable, "-B", str(HERE / "stub_agent.py"), "tester", str(tmp_path)],
                                input=prompt, capture_output=True, text=True, encoding="utf-8",
                                env=dict(os.environ, STUB_LOG=str(log), STUB_FORMAT="", STUB_TAG=""))
        assert result.returncode == 0
    recorded = log.read_bytes().decode("utf-8").replace("\r\n", "\n")
    assert recorded == "".join("\n===== tester round " + ("2" if "--- Round 2 ---" in p else "1")
                               + " =====\n" + p + "\n" for p in baseline)
