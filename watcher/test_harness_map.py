"""Architecture map regression cases, isolated from real schedules and cache."""
import hashlib
import io
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gan_memory_mcp as reader
import harness_map as maps
import sync_overseer_harness as writer
import lookup_cache
import pytest
from test_lookup_cache import Clock, MemoryStore


@pytest.fixture(autouse=True)
def fresh_lookup_cache(monkeypatch):
    """Each case gets its own L1/L2, never the real gan-lookup namespace."""
    clock = Clock()
    monkeypatch.setattr(reader, "CACHE", lookup_cache.Cascade(MemoryStore(clock), clock))


def plain(result):
    """The cascade adds sha and tier to every read; compare the payload itself."""
    return {k: v for k, v in result.items() if k not in ("sha", "tier")}


def test_symbols_current_checks_manifest_hashes_with_no_chunk_get(tmp_path, monkeypatch):
    source = tmp_path / "a.py"
    source.write_text("def first(): pass\n")
    route = "values/" + reader.cache_helper.b64("fixture")
    record = {
        "format": 2, "root": str(tmp_path), "language": "python",
        "python_identity": reader.symbol_map.python_identity(tmp_path),
        "files_sha256": {"a.py": reader.file_sha(source)},
        "chunk_manifest": {"format": 1, "chunks": ["a" * 64]},
    }
    calls = []

    def request(method, namespace, suffix):
        calls.append((method, namespace, suffix))
        assert (method, namespace, suffix) == ("GET", "gan-symbols", route), "Freshness reads only the owner"
        return {"value": {"v": record}}

    monkeypatch.setattr(reader.symbol_map, "repo_folder", lambda repo: tmp_path)
    monkeypatch.setattr(reader.cache_helper, "request", request)
    assert reader.symbols_current("fixture"), "Matching file hashes make the index current"
    source.write_text("def second(): pass\n")
    assert not reader.symbols_current("fixture"), "Changed file bytes invalidate the index"
    assert calls == [("GET", "gan-symbols", route)] * 2, "Each check fetches the owner exactly once"


def test_missing_and_old_cache_build_every_field(monkeypatch):
    old = maps.snapshot(reader.SOURCES)
    for cached in (None, {"value": {"v": old}}):
        monkeypatch.setattr(reader.cache_helper, "request", lambda *args: cached)
        result = reader.harness()
        assert result["fallback"] and result["reason"]
        assert set(result["files"]) == {"AGENTS.md", "PICKUP.md"}
        assert isinstance(result["current_jobs"], list)
        assert set(result["component_map"]) == set(old["component_map"]["value"])
        assert all(set(entry) == {"version", "sha256"} for entry in result["files"].values())
        assert result["version"] is None and result["sync_time"] is None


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
    # Andrew 2026-12-03: "yes stage a3 with the commit".
    assert {tool["name"] for tool in reader.TOOLS} == {"harness", "harness_section", "pins", "symbols", "fsdag",
                                                       "skills", "skill", "lookup_stats",
                                                       "cold_index", "cold_get",
                                                       "find_solution",
                                                       "journal_index", "journal",  # read-only (2026-12-01)
                                                       "spec_index", "find_spec", "spec", "find_note"}  # 2026-12-02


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


def test_default_harness_fits_on_current_repo(monkeypatch):
    monkeypatch.setattr(reader.cache_helper, "request", lambda *args: None)
    result = reader.harness()
    assert len(json.dumps(result, ensure_ascii=False)) <= 8000
    assert all(set(entry) == {"summary", "chars", "sha256", "sources"}
               for entry in result["component_map"].values())


def test_sync_round_trip_keeps_full_values_and_paginates(monkeypatch):
    payload = {}
    monkeypatch.setattr(reader.cache_helper, "request", lambda *args: payload or None)
    monkeypatch.setattr(writer.cache_helper, "put", lambda ns, key, value: payload.update(value={"v": value}))
    full = writer.sync()
    index = reader.harness()
    assert plain(index) == {**full["index"], "fallback": False}
    assert index["version"] == full["version"] and index["sync_time"] == full["sync_time"]
    assert len(json.dumps(index, ensure_ascii=False)) <= 8000
    components = full["component_map"]["value"]
    sections = {**components, "jobs": full["current_jobs"]["value"], "files": full["files"]}
    assert set(reader.harness_section("unknown")["valid_names"]) == set(sections)
    for name, value in sections.items():
        expected = json.dumps(value, ensure_ascii=False)
        parts, offset = [], 0
        while offset is not None:
            page = reader.harness_section(name, offset, max_chars=1373)
            assert page["total_chars"] == len(expected) and page["offset"] == offset
            assert len(page["content"]) <= 1373
            parts.append(page["content"])
            assert page.get("next_offset") == (offset + 1373 if offset + 1373 < len(expected) else None)
            offset = page.get("next_offset")
        assert "".join(parts).encode("utf-8") == expected.encode("utf-8")
        if name in components:
            legacy_bytes = json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
            assert index["component_map"][name]["sha256"] == hashlib.sha256(legacy_bytes).hexdigest()
            assert index["component_map"][name]["chars"] == len(expected)
            assert all(ref.rsplit(":", 1)[1].replace(",", "").isdigit()
                       for ref in index["component_map"][name]["sources"])


def test_mcp_paging_keeps_fallback_snapshot_between_requests(monkeypatch):
    full = reader.disk_harness("fixture")
    expected = maps.section_text(full["current_jobs"]["value"])
    snapshots = iter([full])
    monkeypatch.setattr(reader, "full_harness", lambda: next(snapshots))
    monkeypatch.setattr(reader, "section_pages", {})
    requests = [{"name": "jobs", "offset": 0, "max_chars": 11},
                {"name": "jobs", "offset": 11, "max_chars": len(expected)}]
    stdin = io.StringIO("\n".join(json.dumps({"id": i, "method": "tools/call",
        "params": {"name": "harness_section", "arguments": args}}) for i, args in enumerate(requests)))
    stdout = io.StringIO()
    monkeypatch.setattr(sys, "stdin", stdin)
    monkeypatch.setattr(sys, "stdout", stdout)
    reader.main()
    first, rest = [json.loads(json.loads(line)["result"]["content"][0]["text"])
                   for line in stdout.getvalue().splitlines()]
    assert first["fallback"] and rest["fallback"]
    assert first["next_offset"] == 11 and "next_offset" not in rest
    assert first["content"] + rest["content"] == expected


def test_index_filters_jobs_and_orders_finishes_by_marker_time(tmp_path, monkeypatch):
    handoffs = tmp_path / "handoffs"
    handoffs.mkdir()
    monkeypatch.setenv("HANDOFF_DIR", str(handoffs))
    monkeypatch.setenv("UNIVERSAL_STATE", str(tmp_path / "state"))

    def add(name, marker=None, seconds=100):
        folder = handoffs / name
        folder.mkdir()
        (folder / "common.md").write_text("common")
        (folder / "part-01.md").write_text("part")
        if marker:
            path = folder / marker
            path.touch()
            os.utime(path, (seconds, seconds))

    for number in range(6):
        add(f"done-{number}", "DONE", 200 - number)
    add("fixed", "STOPPED")
    add("fixed-fix-1", "STOPPED")
    add("fixed-fix-2")
    add("needs-fix", "STOPPED")
    add("released", "READY")
    add("running", ".running")
    add("staged")
    state = tmp_path / "state"
    state.mkdir()
    (state / "schedules.json").write_text(json.dumps({"scheduled": {
        "job": "scheduled", "sha256": "a" * 64, "lane": "handoff", "run_at": "2030-01-01T00:00:00+00:00"
    }}))

    jobs = maps.indexed_jobs(maps.current_jobs())
    assert [(job["name"], job["state"]) for job in jobs[:4]] == [
        ("needs-fix", "stopped"), ("released", "released"), ("running", "running"), ("scheduled", "scheduled")]
    assert [job["name"] for job in jobs[4:]] == [f"done-{number}" for number in range(5)]
    assert all(set(job) == {"name", "lane", "state", "sha", "time"} and len(job["sha"]) == 12 for job in jobs)
    assert jobs[3]["time"] == "2030-01-01T00:00:00+00:00"
