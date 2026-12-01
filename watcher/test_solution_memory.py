"""Solution memory (save_solution / find_solution) and write_path_forward, on in-memory stores."""
import hashlib
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gan_memory_mcp as reader
import lookup_cache
import solution_memory as sm
import staging_mcp
from test_lookup_cache import Clock, MemoryStore

DAY = lookup_cache.DAY
SOLUTION = ("The builder imported `yaml` but the sandbox venv had no PyYAML, so loading spec.yaml raised "
            "ModuleNotFoundError on every round. Fix-1 added PyYAML to the job's requirements line and named "
            "the import in part-01.md.\n\n" + "Detail sentence about the loader and its safe_load call. " * 50)


@pytest.fixture
def mem(tmp_path, monkeypatch):
    handoffs = tmp_path / "handoffs"
    for name, marker in (("yaml-job", None), ("yaml-job-fix-1", "DONE"), ("open-job", None)):
        (handoffs / name).mkdir(parents=True)
        if marker:
            (handoffs / name / marker).write_text("done\n")
    (handoffs / "yaml-job" / "CLAUDE-PROMPT.md").write_text("Build harness/specs/config-loader.\n")
    monkeypatch.setenv("HANDOFF_DIR", str(handoffs))
    clock = Clock()
    store, cold_store = MemoryStore(clock), MemoryStore(clock)
    cold = lookup_cache.ColdStore(cold_store, spool=tmp_path / "cold", clock=clock, head=lambda: "HEAD")
    memory = sm.Memory(store, cold, clock)
    monkeypatch.setattr(reader, "SOLUTIONS", memory)
    return memory, store, cold_store, clock, handoffs


def test_save_refused_without_done(mem):
    memory = mem[0]
    with pytest.raises(ValueError, match="no DONE marker"):
        memory.save("open-job", "problem", "solution", [])


@pytest.mark.parametrize("text", ["def test_load():\n    pass", "then assert load(x) == 3"])
def test_save_refused_with_a_test_body(mem, text):
    with pytest.raises(ValueError, match="test body"):
        mem[0].save("yaml-job", "ModuleNotFoundError on load", text, [])


def test_save_limits(mem):
    with pytest.raises(ValueError, match="at most 1000"):
        mem[0].save("yaml-job", "p" * 1001, "s", [])
    with pytest.raises(ValueError, match="at most 4000"):
        mem[0].save("yaml-job", "p", "s" * 4001, [])


def test_chunks_reassemble_with_their_sha(mem):
    memory, store = mem[0], mem[1]
    saved = memory.save("yaml-job", "spec.yaml load fails: ModuleNotFoundError (BEHAVIOUR)", SOLUTION,
                        ["https://pypi.org/project/PyYAML/"])
    assert saved["chunks"] > 1 and saved["stored_in"] == "L2 gan-solutions"
    parts = sorted((store.get(k)["payload"] for k in store.keys("save_solution:")), key=lambda p: p["n"])
    assert "".join(p["text"] for p in parts) == SOLUTION
    assert all(len(p["text"]) <= sm.CHUNK and p["sha256"] == hashlib.sha256(p["text"].encode()).hexdigest()
               for p in parts)
    index = parts[0]["index"]
    assert index["category"] == ["BEHAVIOUR"] and "ModuleNotFoundError" in index["exceptions"]
    assert index["spec"] == ["config-loader"] and {"yaml", "PyYAML"} <= set(index["libraries"])


def test_find_solution_finds_a_planted_solution(mem):
    memory = mem[0]
    memory.save("yaml-job", "spec.yaml load fails: ModuleNotFoundError", SOLUTION, ["https://pypi.org/project/PyYAML/"])
    memory.save("yaml-job", "Docker daemon not running: ConnectionRefusedError",
                "Start Docker Desktop before the round; the job now checks docker first.", [])
    out = reader.call("find_solution", {"query": "ModuleNotFoundError yaml import"})
    assert out["solutions"][0]["job"] == "yaml-job" and "PyYAML" in out["solutions"][0]["sources"][0]
    assert "PyYAML" in out["solutions"][0]["chunks"][0]["text"]
    assert len(json.dumps(out, ensure_ascii=False)) <= sm.FIND_MAX
    assert reader.call("find_solution", {"query": "quokka"})["solutions"] == []


def test_eviction_after_8_days_leaves_it_in_cold(mem):
    memory, store, cold_store, clock, _ = mem
    memory.save("yaml-job", "spec.yaml load fails: ModuleNotFoundError", SOLUTION, [])
    clock.now += 8 * DAY
    swept = memory.sweep()
    assert swept["evicted"] >= 2 and swept["cold_saved"] == swept["evicted"]
    assert store.keys("save_solution:") == []
    rows = cold_store.hgetall(lookup_cache.COLD_INDEX)
    assert rows and all(r["tool"] == "save_solution" and r["kind"] == "value" for r in rows.values())
    out = memory.find("ModuleNotFoundError yaml")
    assert out["solutions"][0]["from"] == "cold" and out["solutions"][0]["job"] == "yaml-job"


def test_a_hit_slides_the_window(mem):
    memory, store, _, clock, _ = mem
    memory.save("yaml-job", "spec.yaml load fails", "Install PyYAML in the sandbox venv.", [])
    clock.now += 6 * DAY
    assert memory.find("PyYAML")["solutions"]
    clock.now += 6 * DAY
    memory.sweep()
    assert store.keys("save_solution:")


def test_cache_down_saves_straight_to_cold(mem):
    memory, store = mem[0], mem[1]
    store.down = True
    saved = memory.save("yaml-job", "spec.yaml load fails", "Install PyYAML in the sandbox venv.", [])
    assert saved["stored_in"].startswith("gan-lookup-cold")
    store.down = False
    assert memory.find("PyYAML")["solutions"][0]["from"] == "cold"


@pytest.fixture
def staging(tmp_path, monkeypatch):
    handoffs = tmp_path / "handoffs"
    (handoffs / "yaml-job-fix-1").mkdir(parents=True)
    (handoffs / "yaml-job-fix-1" / "CLAUDE-PROMPT.md").write_text("prompt\n")
    monkeypatch.setattr(staging_mcp.u, "H", handoffs)
    return handoffs


@pytest.mark.parametrize("job, name, why", [
    ("../outside", "path-forward.md", "bad job name"),
    ("yaml-job-fix-1", "../escape.md", "outside that job's folder"),
    ("yaml-job-fix-1", "sub/escape.md", "outside that job's folder"),
    ("yaml-job-fix-1", "CLAUDE-PROMPT.md", "not a job file"),
    ("yaml-job-fix-1", "path-forward.txt", "not a job file"),
    ("no-such-job", "path-forward.md", "no job folder"),
])
def test_write_path_forward_refuses_paths_outside_the_job_folder(staging, job, name, why):
    with pytest.raises(ValueError, match=why):
        staging_mcp.path_forward(job, "## Likely cause\n...", name)
    assert (staging / "yaml-job-fix-1" / "CLAUDE-PROMPT.md").read_text() == "prompt\n"


def test_write_path_forward_writes_only_path_forward(staging):
    with pytest.raises(ValueError, match="at most 6000"):
        staging_mcp.path_forward("yaml-job-fix-1", "x" * 6001)
    assert "wrote" in staging_mcp.path_forward("yaml-job-fix-1", "## Likely cause\nPyYAML missing.\n")
    assert (staging / "yaml-job-fix-1" / "path-forward.md").is_file()


def test_tools_are_overseer_only():
    assert {"save_solution", "write_path_forward"} <= {t["name"] for t in staging_mcp.TOOLS}
    assert "find_solution" in reader.READS
    assert lookup_cache.important("save_solution", {})
