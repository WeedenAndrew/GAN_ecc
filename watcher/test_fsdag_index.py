"""File graph, chunked publication, and read-only MCP contract."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

import fsdag_index as dag
import gan_memory_mcp as memory
from test_chunk_store import FakeCache
import test_chunk_store


# Andrew 2026-12-03: "yes stage a3 with the commit".
@pytest.fixture
def world(tmp_path, monkeypatch):
    root = tmp_path / dag.REPO
    for folder in ("x", "y"):
        (root / folder).mkdir(parents=True)
    for path in ("x/a.md", "y/b.py", "self.py", "isolated.txt"):
        (root / path).write_text("fixture\n", encoding="utf-8")
    symbols = {"language": "python", "at": "generation 1",
               "files_sha256": {path: dag.file_digest(root / path) for path in ("y/b.py", "self.py")}}
    monkeypatch.setattr(dag.fsdag_roots, "PROJECTS", tmp_path)
    monkeypatch.setattr(dag.symbol_map, "cached_metadata", lambda repo, root: symbols)
    monkeypatch.setattr(dag.fs_links, "current_symbols", lambda root, repo: {"files": symbols["files_sha256"]})
    monkeypatch.setattr(dag.chunk_store.tempfile, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(test_chunk_store, "NAMESPACE", dag.NAMESPACE)
    monkeypatch.setattr(dag, "CHUNK_BYTES", 430)
    fake = FakeCache()
    monkeypatch.setattr(dag, "STORE", dag.chunk_store.ChunkStore(fake, dag.NAMESPACE))
    return root, symbols, fake


def report():
    ref = dag.fs_links.record
    return {
        "files": ["x/a.md", "y/b.py", "self.py", "isolated.txt"],
        "excluded": [], "excluded_path_count": 0,
        "edges": [
            ref("markdown_link", "x/a.md", 3, "../y/b.py", "x", "markdown", target="y/b.py"),
            ref("import", "y/b.py", 4, "x", "y", "python", target="x/a.md"),
            ref("import", "self.py", 1, "self", ".", "python", target="self.py"),
            ref("config_path", "x/a.md", None, "raw", "x", "toml", reason="missing"),
        ],
    }


@pytest.fixture
def published(world, monkeypatch):
    root, symbols, fake = world
    monkeypatch.setattr(dag.fs_links, "extract", lambda root, **kwargs: report())
    monkeypatch.setattr(dag, "ping_cache", lambda: fake.calls.append(("PING", "", None)))
    metrics = dag.refresh(dag.REPO)
    return root, symbols, fake, metrics


def test_graph_records_and_lazy_folder_projection(published):
    _, _, fake, metrics = published
    assert metrics["cycles"] == [["x/a.md", "y/b.py"]]
    assert [metrics[key] for key in ("file_count", "group_count", "component_count", "folder_count")] == [4, 3, 3, 3]
    assert metrics["link_counts"]["import"] == {"resolved": 2, "unresolved": 0}
    assert metrics["link_counts"]["config_path"] == {"resolved": 0, "unresolved": 1}
    fake.calls.clear()
    index = dag.Reader()
    folder = index.folder_entry("x")
    pointer_get, owner_get, chunk_get = fake.calls
    assert pointer_get == ("GET", dag.owner_key(dag.fsdag_roots.DEFAULT), None)
    assert owner_get == ("GET", index.repo, None)
    assert chunk_get[0] == "GET" and chunk_get[1].startswith(index.repo + "/chunks/")
    assert len(index.loaded) == 1 < metrics["chunk_count"]
    summary, = folder["files"]
    assert summary == {"path": "x/a.md", "group": 2, "component": 2, "cycle": True,
                       "links_out": 1, "links_in": 1, "unresolved_out": 1}
    assert index.read_folder("x") == {"groups": {2: ["x/a.md", "y/b.py"]},
                                      "components": {2: [2]}, "folders": {"x": {"x/a.md": 2}}}
    row = index.read_file("x/a.md")
    assert row["links_in"] == [{"kind": "import", "location": "y/b.py:4", "source": "y/b.py"}]
    assert row["links_out"] == [{"kind": "markdown_link", "location": "x/a.md:3", "target": "y/b.py"}]
    assert row["unresolved_out"] == [{"kind": "config_path", "location": "x/a.md", "raw": "raw", "reason": "missing"}]
    assert index.read_file("self.py")["cycle"] is False


@pytest.mark.parametrize("input_name", ["extractor", "core", "symbols", "markdown", "python", "inventory"])
def test_staleness_refuses_before_chunk_reads(published, monkeypatch, input_name):
    root, symbols, fake, _ = published
    if input_name in ("extractor", "core"):
        module = dag.fs_links if input_name == "extractor" else dag.fs_dag_views
        edited = root.parent / "edited.py"
        edited.write_text("# changed", encoding="utf-8")
        monkeypatch.setattr(module, "__file__", str(edited))
    elif input_name == "symbols":
        symbols["at"] = "generation 2"
    else:
        path = {"markdown": "x/a.md", "python": "y/b.py", "inventory": "new.txt"}[input_name]
        (root / path).write_text("changed", encoding="utf-8")
    fake.calls.clear()
    assert memory.fsdag("x")["status"] == "stale"
    pointer = dag.owner_key(dag.fsdag_roots.DEFAULT)
    manifest = pointer + "/" + fake.data[pointer]["v"]["generation"]
    assert fake.calls == [("GET", pointer, None), ("GET", manifest, None)]


def test_missing_owner_path_and_chunk(world, monkeypatch):
    _, _, fake = world
    assert memory.fsdag("x")["status"] == "missing"
    monkeypatch.setattr(dag.fs_links, "extract", lambda root, **kwargs: report())
    monkeypatch.setattr(dag, "ping_cache", lambda: None)
    dag.refresh(dag.REPO)
    assert memory.fsdag("x", "x/unknown.md")["status"] == "missing"
    key = dag.Reader().repo
    owner = fake.data[key]["v"]
    for digest in owner["chunk_manifest"]["chunks"]:
        fake.data.pop(key + "/chunks/" + digest)
    assert memory.fsdag("x") == {"status": "missing", "reason": "dependency map chunk is missing"}


def test_publication_sizes_and_order(published):
    _, _, fake, metrics = published
    writes = [(key, len(json.dumps(body, allow_nan=False).encode("utf-8")))
              for method, key, body in fake.calls if method == "PUT"]
    assert fake.calls[0][0] == "PING"
    assert len(writes) == metrics["chunk_count"] + 2
    assert max(size for _, size in writes) <= 1_048_576
    assert max(size for _, size in writes[:-2]) == metrics["largest_chunk_body"]
    pointer = dag.owner_key(dag.fsdag_roots.DEFAULT)
    assert writes[-2] == (pointer + "/" + fake.data[pointer]["v"]["generation"], metrics["owner_body"])
    assert writes[-1][0] == pointer


def test_cache_health_and_single_timeout_retry(world, monkeypatch):
    _, _, fake = world
    monkeypatch.setattr(dag.fs_links, "extract", lambda root, **kwargs: report())

    def unhealthy():
        raise dag.UnhealthyCache("cache unhealthy")

    monkeypatch.setattr(dag, "ping_cache", unhealthy)
    with pytest.raises(dag.UnhealthyCache, match="cache unhealthy"):
        dag.refresh(dag.REPO)
    assert fake.calls == []

    events = []
    monkeypatch.setattr(dag, "ping_cache", lambda: events.append("ping"))
    monkeypatch.setattr(dag.time, "sleep", events.append)
    real_publish = dag.STORE.publish

    def timeout_once(*args, **kwargs):
        events.append("publish")
        if events.count("publish") == 1:
            try:
                raise TimeoutError("timed out")
            except TimeoutError as error:
                raise dag.chunk_store.CacheRefusal("REFUSED: cache PUT fixture") from error
        return real_publish(*args, **kwargs)

    monkeypatch.setattr(dag.STORE, "publish", timeout_once)
    dag.refresh(dag.REPO)
    assert events == ["ping", "publish", 60, "ping", "publish"]


@pytest.mark.parametrize("file, cap", [(None, 4000), ("x/a.md", 8000)])
def test_mcp_paging_sha_and_serialized_reply_cap(monkeypatch, file, cap):
    rows = [{"path": f"x/{i}.py", "group": i, "cycle": False, "component": i, "links_out": 0}
            for i in range(100)]
    detail = {"path": file, "links_out": [r'quoted\path"λ' for _ in range(1100)]}

    class Reader:
        def folder_entry(self, folder):
            return {"files": rows}

        def read_file(self, path):
            return detail

    monkeypatch.setattr(dag, "Reader", Reader)
    args = {"folder": "x", "file": file, "max_chars": 100_000}
    page = memory.call("fsdag", args)
    assert page["status"] == "current" and "next_offset" in page
    sha = page["sha"]
    assert memory.call("fsdag", {**args, "if_sha": sha}) == {"unchanged": True, "sha": sha}
    parts = []
    while True:
        assert page["sha"] == sha
        assert len(json.dumps(page, ensure_ascii=False)) <= cap
        parts.append(page["content"])
        if "next_offset" not in page:
            break
        page = memory.call("fsdag", {**args, "offset": page["next_offset"]})
    assert json.loads("".join(parts)) == (rows if file is None else detail)


def test_check_filter_matches_symbol_repo_allowlist(tmp_path):
    bash = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Git/bin/bash.exe"
    bash = str(bash) if os.name == "nt" else shutil.which("bash")
    if not bash or not Path(bash).is_file():
        pytest.skip("Git Bash is unavailable")
    root, runs = tmp_path / "root", tmp_path / "runs"
    inbox = runs / "_inbox"
    inbox.mkdir(parents=True)
    interpreter = root / "harness/.venv-rounds/bin/python"
    interpreter.parent.mkdir(parents=True)
    validation = (dag.ROOT / "harness/symbol_map.py").as_posix()
    interpreter.write_text(
        '#!/usr/bin/env bash\n'
        'if [[ "$2" == */harness/symbol_map.py ]]; then\n'
        f'  exec "{Path(sys.executable).as_posix()}" -B "{validation}" "${{@:3}}"\n'
        'fi\nprintf "%s\\n" "$2" "$3"\n', encoding="utf-8", newline="\n")
    interpreter.chmod(0o755)
    for name, value in {"allowed": "GAN_ecc", "absent": "", "traversal": "../GAN_ecc",
                        "unknown": "not_a_covered_repo"}.items():
        (inbox / f"{name}.req").write_text(f"job: fsdag-index\nfilter: {value}\n", encoding="utf-8")
    result = subprocess.run([bash, "checks/watch.sh", "--once"], cwd=dag.ROOT, capture_output=True,
                            text=True, timeout=60, env={**os.environ, "CHECKS_ROOT": root.as_posix(),
                                                       "CHECKS_RUNS": runs.as_posix()})
    assert result.returncode == 0, result.stderr
    output, = runs.glob("allowed-*/output.log")
    assert output.read_text().splitlines() == [root.as_posix() + "/watcher/fsdag_index.py", "GAN_ecc"]
    assert {entry.name.split(".req-", 1)[0] for entry in (runs / "_refused").glob("*.why")} == {
        "absent", "traversal", "unknown",
    }
