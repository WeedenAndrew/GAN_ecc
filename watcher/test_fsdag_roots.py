"""Root admission, pre-read exclusions and immutable dependency map generations."""

import builtins
from concurrent.futures import ThreadPoolExecutor
import io
import json
from pathlib import Path
import subprocess
import sys
from threading import Event

import pytest

import explorer
import fsdag_drift
import fsdag_drift_jobs
import fsdag_index as dag
import fsdag_roots as roots
import gan_memory_mcp as memory
import test_chunk_store
from test_chunk_store import FakeCache


@pytest.fixture
def projects(tmp_path, monkeypatch):
    monkeypatch.setattr(roots, "PROJECTS", tmp_path)
    return tmp_path


def folder(projects, root_id):
    path = projects / roots.ROOTS[root_id]
    path.mkdir()
    return path


def junction(path, target):
    if sys.platform == "win32":
        subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(path), str(target)],
                       check=True, capture_output=True)
    else:
        path.symlink_to(target, target_is_directory=True)


def test_only_exact_listed_roots_are_admitted(projects):
    assert list(roots.ROOTS) == ["gan_ecc", "fantasy_blackjack", "goblin_flip", "custom_database"]
    lookalike = projects / "GAN_ecc_copy"
    lookalike.mkdir()
    for value in ("unknown", "../GAN_ecc", "GAN_ECC", str(lookalike), None):
        with pytest.raises(ValueError, match="unknown dependency map root ID"):
            roots.resolve(value)
    with pytest.raises(ValueError, match="missing"):
        roots.resolve("gan_ecc")
    junction(projects / "GAN_ecc", lookalike)
    with pytest.raises(ValueError, match="not the listed folder"):
        roots.resolve("gan_ecc")
    actual = folder(projects, "goblin_flip")
    assert roots.resolve("goblin_flip") == actual.resolve()
    if sys.platform == "win32":
        assert str(roots.resolve("goblin_flip")) == str(actual.resolve()).lower()


@pytest.mark.parametrize("root_id", list(roots.ROOTS))
def test_private_paths_never_opened_or_emitted(projects, root_id, monkeypatch):
    root = folder(projects, root_id)
    excluded = {".EnV-local.md", "server.PEM", "client.key", "id_demo.py", "CredentialsTest.py",
                "sampleSECRET.md", "Daily/private.py", "nested/Feelings/private.md"}
    private_paths = {root / name for name in excluded}
    for path in private_paths:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("private fixture", encoding="utf-8")
    (root / "readme.md").write_text("\n".join(f"[private]({name})" for name in sorted(excluded)) +
                                   "\n[encoded](%2eenv-other.md)\n[external](https://example.org/x.key)\n",
                                   encoding="utf-8")

    def guarded(real_open):
        def open_file(file, *args, **kwargs):
            if not isinstance(file, int):
                assert Path(file) not in private_paths, "excluded path reached open()"
            return real_open(file, *args, **kwargs)
        return open_file

    monkeypatch.setattr(io, "open", guarded(io.open))
    monkeypatch.setattr(builtins, "open", guarded(builtins.open))
    report = dag.fs_links.extract(root, snapshot=None, escapes="escapes root")
    assert report["files"] == ["readme.md"]
    assert report["excluded_path_count"] == len(excluded)
    assert report["edges"] == []
    assert fsdag_drift.snapshot(root_id=root_id)["references"] == []
    assert list(dag.symbol_map.source_paths(root, "python", candidates=True)) == []
    assert "private fixture" not in json.dumps(report)


def test_parent_escape_and_junction_never_followed(projects):
    root = folder(projects, "goblin_flip")
    sibling = folder(projects, "fantasy_blackjack")
    (sibling / "outside.md").write_text("outside", encoding="utf-8")
    junction(root / "alias", sibling)
    (root / "readme.md").write_text("[parent](../Fantasy_Blackjack/outside.md)\n"
                                    "[junction](alias/outside.md)\n", encoding="utf-8")
    report = dag.fs_links.extract(root, snapshot=None, escapes="escapes root")
    assert report["files"] == ["readme.md"]
    assert {"pattern": "alias", "reason": "escapes root"} in report["excluded"]
    assert [(edge["target"], edge["raw"], edge["reason"]) for edge in report["edges"]] == [
        (None, "", "escapes root"), (None, "", "escapes root"),
    ]


@pytest.fixture
def maps(projects, monkeypatch):
    for root_id in ("goblin_flip", "fantasy_blackjack"):
        root = folder(projects, root_id)
        (root / "readme.md").write_text(f"[local]({root_id}.dart)\n", encoding="utf-8")
        (root / f"{root_id}.dart").write_text("import 'untouched.dart';\n", encoding="utf-8")
    monkeypatch.setattr(test_chunk_store, "NAMESPACE", dag.NAMESPACE)
    monkeypatch.setattr(dag.chunk_store.tempfile, "gettempdir", lambda: str(projects))
    monkeypatch.setattr(dag.symbol_map, "cached_metadata", lambda *args: None)
    monkeypatch.setattr(dag, "ping_cache", lambda: None)
    fake = FakeCache()
    monkeypatch.setattr(dag, "STORE", dag.chunk_store.ChunkStore(fake, dag.NAMESPACE))
    return fake


def test_generations_are_root_bound_through_both_readers(maps):
    keys = []
    for root_id in ("goblin_flip", "fantasy_blackjack"):
        before = set(maps.data)
        metrics = dag.refresh(root_id)
        assert metrics["imports_not_extracted"]["dart"] == 1
        keys.append(set(maps.data) - before)
        assert all(key.startswith(root_id + "/v2") for key in keys[-1])
        record = memory.fsdag("", "readme.md", root=root_id)
        assert json.loads(record["content"])["links_out"][0]["target"] == root_id + ".dart"
        snapshot = explorer.read_cache(roots.resolve(root_id), explorer.load_graph, root_id)
        assert snapshot.status == "fresh"
        assert snapshot.data.record["root_id"] == root_id
    assert keys[0].isdisjoint(keys[1])


def test_manifest_without_symbols_uses_a_cache_supported_identity(maps):
    root_id = "goblin_flip"
    dag.refresh(root_id)
    reader = dag.Reader(root_id)
    assert reader.record["identities"]["symbol_owner_sha256"] == ""


@pytest.mark.parametrize("stage", ["manifest", "pointer"])
def test_interruption_preserves_complete_generation(maps, monkeypatch, stage):
    root_id = "goblin_flip"
    dag.refresh(root_id)
    previous = dag.Reader(root_id)
    pointer = dag.owner_key(root_id)
    monkeypatch.setattr(dag, "uuid4", lambda: type("Generation", (), {"hex": "a" * 32})())
    maps.fail = ("PUT", pointer + "/" + "a" * 32 if stage == "manifest" else pointer)
    with pytest.raises(dag.chunk_store.CacheRefusal, match="fixture connection reset"):
        dag.refresh(root_id)
    assert dag.Reader(root_id).repo == previous.repo
    maps.fail = None
    dag.refresh(root_id)
    assert dag.Reader(root_id).repo != previous.repo
    assert previous.read_file("readme.md")["links_out"][0]["target"] == "goblin_flip.dart"


def test_refresh_lock_covers_extraction_and_is_per_root(maps, monkeypatch):
    first, second, unblock = Event(), Event(), Event()
    root_id = "goblin_flip"
    extract = dag.fs_links.extract

    def blocking_extract(root, **kwargs):
        if root == roots.resolve(root_id):
            if not first.is_set():
                first.set()
                assert unblock.wait(10)
            else:
                second.set()
        return extract(root, **kwargs)

    monkeypatch.setattr(dag.fs_links, "extract", blocking_extract)
    with ThreadPoolExecutor(3) as pool:
        running = pool.submit(dag.refresh, root_id)
        try:
            assert first.wait(5)
            waiting = pool.submit(dag.refresh, root_id)
            independent = pool.submit(dag.refresh, "fantasy_blackjack")
            assert independent.result(timeout=5)["file_count"] == 2
            assert not second.is_set()
        finally:
            unblock.set()
        assert running.result(timeout=5)["file_count"] == waiting.result(timeout=5)["file_count"]
        assert second.is_set()


def test_existing_gan_map_is_generation_zero(projects, monkeypatch, maps):
    root = folder(projects, "gan_ecc")
    (root / "readme.md").write_text("fixture", encoding="utf-8")
    monkeypatch.setattr(dag.symbol_map, "cached_metadata", lambda *args: {"language": "python", "files_sha256": {}})
    baseline = dag.identities(roots.resolve("gan_ecc"), "gan_ecc", legacy=True)
    dag.STORE.publish(dag.REPO, {"file/readme.md": {"path": "readme.md", "unresolved_out": []}},
                      dag.CHUNK_BYTES, {"format": 1, "root": str(root), "identities": baseline,
                                        "chunk_starts": ["file/readme.md"]})
    reader = dag.Reader()
    assert reader.legacy and reader.repo == dag.REPO
    assert json.loads(memory.fsdag("", "readme.md")["content"])["path"] == "readme.md"


def test_drift_job_selection_keeps_its_baseline_root(projects, tmp_path):
    folder(projects, "gan_ecc")
    root = folder(projects, "goblin_flip")
    job = tmp_path / "job"
    job.mkdir()
    assert fsdag_drift_jobs.job_root(job)[0] == "gan_ecc"
    (job / fsdag_drift_jobs.ROOT_FILE).write_text("goblin_flip\n", encoding="utf-8")
    assert fsdag_drift_jobs.job_root(job) == ("goblin_flip", root)
    with pytest.raises(ValueError, match="differs from its baseline"):
        fsdag_drift_jobs.compare_job({}, {}, "goblin_flip")


def test_explorer_cli_uses_map_root_or_plain_disk_path(projects, monkeypatch):
    root = folder(projects, "goblin_flip")
    observed = []

    class Probe:
        def __init__(self, disk, *, mouse, root_id):
            observed.append((disk, root_id))
            self.app = self

        def start(self):
            pass

        def run(self, *, pre_run):
            pre_run()

    monkeypatch.setattr(explorer, "Explorer", Probe)
    explorer.main(["--root", "goblin_flip"])
    explorer.main([str(root)])
    assert observed == [(root, "goblin_flip"), (root, None)]
    with pytest.raises(SystemExit) as error:
        explorer.main(["--root", "../Goblin-Flip"])
    assert error.value.code == 2
