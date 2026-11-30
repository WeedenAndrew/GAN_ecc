"""Architecture map regression cases, isolated from real schedules and cache."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gan_memory_mcp as reader
import harness_map as maps


def test_missing_and_old_cache_build_every_field(monkeypatch):
    for cached in (None, {"value": {"v": {"files": {"old": "old"}}}}):
        monkeypatch.setattr(reader.cache_helper, "request", lambda *args: cached)
        result = reader.harness()
        assert result["fallback"] and result["reason"]
        assert set(result["files"]) == {"AGENTS.md", "PICKUP.md"}
        assert result["current_jobs"]["value"]["taken_at"]
        assert result["component_map"]["sha256"] == maps.sha(result["component_map"]["value"])


def test_snapshot_job_states_and_hashes(tmp_path, monkeypatch):
    state, handoffs = tmp_path / "state", tmp_path / "handoffs"
    state.mkdir()
    handoffs.mkdir()
    monkeypatch.setenv("UNIVERSAL_STATE", str(state))
    monkeypatch.setenv("HANDOFF_DIR", str(handoffs))
    for name in ("staged", "scheduled", "ready", "finished"):
        folder = handoffs / name
        folder.mkdir()
        (folder / "common.md").write_text("common")
        (folder / "part-01.md").write_text("part")
    (handoffs / "ready/READY").touch()
    (handoffs / "finished/DONE").touch()
    (state / "schedules.json").write_text(json.dumps({name: {
        "job": name, "sha256": "saved", "lane": "handoff", "run_at": "future", "released_at": None
    } for name in ("scheduled", "finished")}))
    result = maps.current_jobs()
    jobs = {entry["job"]: entry for entry in result["jobs"]}
    assert jobs["staged"]["release_state"] == "staged"
    assert jobs["ready"]["release_state"] == "ready"
    assert jobs["scheduled"]["release_state"] == "scheduled"
    assert jobs["finished"]["release_state"] == "done"
    assert jobs["scheduled"]["sha256"] == "saved"
    old = jobs["scheduled"]["current_sha256"]
    (handoffs / "scheduled/part-01.md").write_text("changed part")
    changed = {entry["job"]: entry for entry in maps.current_jobs()["jobs"]}["scheduled"]
    assert changed["sha256"] == "saved" and changed["current_sha256"] != old


def test_reader_has_no_write_tool():
    assert {tool["name"] for tool in reader.TOOLS} == {"harness", "pins", "symbols"}


def test_snapshot_is_cache_compatible():
    result = maps.snapshot(reader.SOURCES)
    def no_null(value):
        assert value is not None
        if isinstance(value, dict):
            for item in value.values():
                no_null(item)
        elif isinstance(value, (list, tuple)):
            for item in value:
                no_null(item)
    no_null(result)
    assert result["component_map"]["sha256"] == maps.sha(result["component_map"]["value"])
