"""Planning symbol map: incremental parsing, conservative edges and read-only fallbacks."""
import ast
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace

import pytest
import symbol_map as maps

FIXTURE = Path(__file__).parent / "drills/edit-python/fixture"


def make_directory_link(target, link):
    if os.name == "nt":
        from _winapi import CreateJunction
        CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


def test_symbol_map_prunes_nested_trash_before_checking_links(tmp_path):
    source = tmp_path / "src"
    trash = source / "_to_delete"
    trash.mkdir(parents=True)
    (source / "visible.py").write_text("def visible(): pass\n")
    (trash / "discarded.py").write_text("def discarded(): pass\n")
    make_directory_link(source, trash / "linked_source")

    value = maps.python_map(tmp_path, {})
    assert set(value["files"]) == {"src/visible.py"}, "Trash files and links stay out of the map"


def test_symbol_map_prunes_reference_and_harness_drill_sources(tmp_path):
    for relative in ("_reference", "harness/drills", "src/drills"):
        (tmp_path / relative).mkdir(parents=True)
    (tmp_path / "_reference/invalid-import.py").write_text("def vendored(): pass\n")
    (tmp_path / "harness/drills/broken.py").write_text("    unexpected_indent()\n")
    (tmp_path / "src/drills/visible.py").write_text("def visible(): pass\n")

    value = maps.python_map(tmp_path, {})
    assert set(value["files"]) == {"src/drills/visible.py"}, "Only harness drills are pruned"


def test_symbol_map_refuses_bad_python_in_other_drills(tmp_path):
    source = tmp_path / "src/drills"
    source.mkdir(parents=True)
    (source / "broken.py").write_text("    unexpected_indent()\n")

    with pytest.raises(IndentationError) as error:
        maps.python_map(tmp_path, {})
    assert error.value.filename == "src/drills/broken.py", "Walked source still refuses parse errors"


def test_symbol_map_refuses_links_in_source(tmp_path):
    source = tmp_path / "src"
    source.mkdir()
    link = tmp_path / "linked_source"
    make_directory_link(source, link)

    with pytest.raises(ValueError) as error:
        maps.python_map(tmp_path, {})
    assert str(error.value) == f"symbol index refuses links: {link}"


def test_incremental_parse_and_deleted_bindings(tmp_path, monkeypatch):
    project = tmp_path / "fixture"
    shutil.copytree(FIXTURE, project)
    for folder in (".venv-rounds", "run", "tests"):
        (project / folder).mkdir(exist_ok=True)
        (project / folder / "hidden.py").write_text("not valid Python !!!")
    first = maps.python_map(project, {})
    assert first["counts"]["reindexed"] == 5, "Configured test files are indexed alongside sources"
    assert "tests/pricing_cases.py" in first["files"], "pytest python_files patterns apply"
    real_parse = ast.parse
    parsed = []
    def parse(*args, **kwargs):
        if "filename" in kwargs:
            parsed.append(kwargs["filename"])
        return real_parse(*args, **kwargs)
    monkeypatch.setattr(ast, "parse", parse)
    price = project / "src/pricing/price.py"
    price.write_text(price.read_text().replace("value * 2", "value * 3"))
    second = maps.python_map(project, first)
    assert parsed == ["src/pricing/price.py"], "Only changed source is parsed"
    assert second["counts"] == {"reindexed": 1, "reused": 4, "deleted": 0}
    assert {"file": "src/pricing/cart.py", "name": "cart_total"} in maps.lookup(second, "price")["callers"]
    price.unlink()
    parsed.clear()
    third = maps.python_map(project, second)
    assert not parsed and third["counts"] == {"reindexed": 0, "reused": 4, "deleted": 1}
    assert "unknown" in maps.lookup(third, "cart_total")["callees"]


def test_signatures_unknown_calls_and_diff(tmp_path):
    (tmp_path / "a.py").write_text("class Value:\n    pass\n\ndef callee(v: 'Value') -> 'Value':\n    return v\n")
    (tmp_path / "b.py").write_text("from a import callee, Value\ndef caller(v: Value):\n    return callee(v)\ndef dynamic(obj):\n    return obj.callee('BODY_SECRET')\n")
    value = maps.python_map(tmp_path, {})
    assert "BODY_SECRET" not in json.dumps(value), "Cache stores literal-free syntax facts"
    assert "unknown" in maps.lookup(value, "dynamic")["callees"]
    assert {e["kind"] for e in value["files"]["b.py"]["edges"]} == {"call", "import", "signature_type"}
    diff = maps.lookup(value, {"changes": [{"file": "a.py", "first": 5, "last": 5}]})
    assert {"file": "a.py", "name": "callee"} in diff["affected_symbols"]
    assert {"file": "b.py", "name": "caller"} in diff["affected_symbols"]
    assert maps.python_map(tmp_path, value)["files"] == value["files"], "Reused facts preserve signatures and edges"


def test_reader_miss_down_and_invalid_repo_never_indexes(tmp_path, monkeypatch):
    (tmp_path / "steward").mkdir()
    (tmp_path / "steward/coverage.toml").write_text('[[codebase]]\nname="fixture"\nroot="fixture"\n')
    (tmp_path / "fixture").mkdir()
    monkeypatch.setattr(maps, "ROOT", tmp_path)
    calls = []
    def request(method, *args):
        calls.append(method)
        assert method == "GET", "Reader may only read cache"
        return None
    monkeypatch.setattr(maps.cache_helper, "request", request)
    assert maps.symbols("fixture", "x")["fallback"]
    def down(*args):
        raise OSError("closed fixture endpoint")
    monkeypatch.setattr(maps.cache_helper, "request", down)
    result = maps.symbols("fixture", "x")
    assert result["fallback"] and "closed fixture endpoint" in result["reason"]
    for repo in ("", "outside", "../fixture", str(tmp_path)):
        with pytest.raises(ValueError):
            maps.refresh(repo)
    assert calls == ["GET"], "Invalid writer requests perform no cache access"


@pytest.mark.parametrize(("configured", "expected"), [(None, 30.0), ("12", None)])
def test_refresh_uses_snapshot_timeout_unless_configured(tmp_path, monkeypatch, configured, expected):
    import adapters

    if configured is None:
        monkeypatch.delenv("CACHE_TIMEOUT", raising=False)
    else:
        monkeypatch.setenv("CACHE_TIMEOUT", configured)
    monkeypatch.setattr(maps, "repo_folder", lambda repo: tmp_path)
    observed = []

    def request(method, namespace, route, body=None):
        timeout = maps.cache_helper.CALL_TIMEOUT.get()
        if method == "GET" and route.startswith("keys?prefix="):
            observed.append(("prune", timeout))
            return {"keys": []}
        assert route.startswith("values/"), "Index access uses the cache's value route"
        observed.append(("read" if method == "GET" else "write", timeout))

    def index(*args, **kwargs):
        observed.append(("index", maps.cache_helper.CALL_TIMEOUT.get()))
        return maps.result({}, {}, [])

    monkeypatch.setattr(adapters, "load", lambda language: SimpleNamespace(call=index))
    monkeypatch.setattr(maps.cache_helper, "request", request)

    maps.refresh("fixture")

    assert observed == [("read", expected), ("index", None), ("write", expected), ("prune", expected)], (
        "Only cache requests use the longer default and the environment override takes precedence"
    )
    assert maps.cache_helper.CALL_TIMEOUT.get() is None, "The cache timeout is restored after refresh"


def test_refresh_replaces_format_one_and_cached_reassembles_the_files(tmp_path, monkeypatch):
    import adapters

    owner = "values/" + maps.cache_helper.b64("fixture")
    values = {owner: {"v": {"format": 1, "files": {"obsolete.py": {}}}}}
    files = {name: {"sha256": name, "symbols": [], "edges": []} for name in ("a.py", "b.py")}
    reads = []

    def request(method, namespace, route, body=None):
        assert namespace == maps.NAMESPACE, "Symbol index uses its own namespace"
        if method == "PUT":
            values[route] = body["value"]
        elif route.startswith("keys?prefix="):
            return {"keys": []}
        else:
            reads.append(route)
            return {"value": values[route]}

    def index(*args, previous, **kwargs):
        assert previous == {}, "The old format must trigger a full reindex"
        return maps.result(files, {}, list(files))

    monkeypatch.setattr(maps, "repo_folder", lambda repo: tmp_path)
    monkeypatch.setattr(maps.cache_helper, "request", request)
    monkeypatch.setattr(maps, "CHUNK_MAX_BYTES", 70)
    monkeypatch.setattr(adapters, "load", lambda language: SimpleNamespace(call=index))

    assert maps.cached("fixture") is None, "The legacy index is absent to readers"
    assert reads == [owner], "Legacy data needs only an owner lookup"
    result = maps.refresh("fixture")
    assert result["counts"]["reindexed"] == len(files), "Every file is reindexed"
    record = values[owner]["v"]
    assert len(record["chunk_manifest"]["chunks"]) == 2, "Each test file has its own chunk"
    assert record["files_sha256"] == {name: name for name in files}, "The owner carries the freshness hashes"
    assert "files" not in record and record["format"] == 2, "The owner stores only versioned metadata"
    restored = maps.cached("fixture")
    assert restored["files"] == files and restored["root"] == str(tmp_path), "Readers see the original symbol rows"
    assert set(restored) == {
        "files", "format", "repo", "root", "language", "at", "counts", "reindexed_files", "deleted_files",
    }, "The reassembled view keeps its public shape"


def test_dart_map_uses_analyzer_and_reuses_files(tmp_path, monkeypatch):
    import adapters
    dart = Path(os.environ.get("DART_BIN", r"C:\Users\andre\AppData\Local\flutter\bin\cache\dart-sdk\bin\dart.exe"))
    if not dart.is_file():
        pytest.skip("Dart SDK unavailable")
    monkeypatch.setenv("DART_BIN", str(dart))
    project = tmp_path / "dart"
    shutil.copytree(Path(__file__).parent / "drills/edit-dart/fixture", project)
    before = {p.relative_to(project).as_posix(): p.read_bytes() for p in project.rglob("*") if p.is_file()}
    first = adapters.load("dart").call("seams", project=str(project), symbol_map=True)
    assert {"file": "lib/cart.dart", "name": "cartTotal"} in maps.lookup(first, "price")["callers"]
    assert before == {p.relative_to(project).as_posix(): p.read_bytes() for p in project.rglob("*") if p.is_file()}, "Indexing writes no target files"
    second = adapters.load("dart").call("seams", project=str(project), symbol_map=True, previous=first)
    assert second["counts"]["reindexed"] == 0 and second["counts"]["reused"] == len(first["files"])
    price = project / "lib/price.dart"
    price.write_text(price.read_text().replace("value * 2", "value * 3") +
                     "\ndynamic dynamicCaller(dynamic obj) => obj.missing();\n")
    third = adapters.load("dart").call("seams", project=str(project), symbol_map=True, previous=second)
    assert third["counts"]["reindexed"] == 1 and third["reindexed_files"] == ["lib/price.dart"]
    assert "unknown" in maps.lookup(third, "dynamicCaller")["callees"]
    price.unlink()
    fourth = adapters.load("dart").call("seams", project=str(project), symbol_map=True, previous=third)
    assert fourth["counts"]["deleted"] == 1 and "lib/price.dart" not in fourth["files"]
    assert "unknown" in maps.lookup(fourth, "cartTotal")["callees"]


@pytest.mark.parametrize("field", ["adapter_sha256", "resolver_version", "inventory_sha256"])
def test_stale_python_owner_is_absent_and_reindexed(tmp_path, monkeypatch, field):
    import adapters
    (tmp_path / "source.py").write_text("def source(): pass\n", encoding="utf-8")
    first = maps.python_map(tmp_path, {})
    identity = dict(first["python_identity"], **{field: "previous"})
    stale = {"repo": "fixture", "root": str(tmp_path), "format": maps.FORMAT,
             "language": "python", "python_identity": identity}
    monkeypatch.setattr(maps, "repo_folder", lambda _: tmp_path)
    monkeypatch.setattr(maps.STORE, "record", lambda _: stale)

    def unexpected_read(*args):
        pytest.fail("A stale owner must be rejected before reading chunks")

    monkeypatch.setattr(maps.STORE, "read", unexpected_read)
    assert maps.cached("fixture") is None, "Each identity field invalidates a cached owner"

    def index(*args, previous, **kwargs):
        assert previous == {}, "The refresh must fully reindex after any identity change"
        return maps.python_map(tmp_path, previous)

    def publish(owner, files, max_bytes, metadata):
        assert metadata["python_identity"] == first["python_identity"], "The owner carries all current identity fields"
        assert set(files) == {"source.py"}, "The new generation contains freshly indexed source"

    monkeypatch.setattr(adapters, "load", lambda _: SimpleNamespace(call=index))
    monkeypatch.setattr(maps.STORE, "publish", publish)
    assert maps.refresh("fixture")["counts"]["reindexed"] == 1, "Refresh rebuilds the generation"


def test_lookup_shows_file_only_import_for_change_with_no_declaration(tmp_path):
    (tmp_path / "values.py").write_text("VALUE = 1\n", encoding="utf-8")
    (tmp_path / "consumer.py").write_text("from values import VALUE\n", encoding="utf-8")
    result = maps.lookup(maps.python_map(tmp_path, {}),
                         {"changes": [{"file": "values.py", "first": 1, "last": 1}]})
    assert [edge["target"] for edge in result["edges"]] == [{"file": "values.py"}], "File-level targets surface in lookup"


def test_manifest_edit_reindexes_without_changing_printed_adapter_hash(tmp_path):
    (tmp_path / "source.py").write_text("import helper\n", encoding="utf-8")
    (tmp_path / "helper.py").write_text("pass\n", encoding="utf-8")
    manifest = tmp_path / "python_launch_profiles.toml"
    manifest.write_text("# Launch inventory\n", encoding="utf-8")
    command = [sys.executable, "-B", "watcher/approve_adapter.py", "python"]
    output = subprocess.check_output(command, cwd=maps.ROOT, text=True)
    first = maps.python_map(tmp_path, {})
    reused = maps.python_map(tmp_path, first)
    assert reused["counts"]["reindexed"] == 0, "An unchanged manifest allows reuse"

    manifest.write_text('[[launch]]\nscripts=["source.py"]\n', encoding="utf-8")
    updated = maps.python_map(tmp_path, first)
    before, after = first["python_identity"], updated["python_identity"]
    assert after["inventory_sha256"] != before["inventory_sha256"], "Manifest edits update the cache identity"
    assert after["resolver_version"] == before["resolver_version"], "The resolver version is stable across manifest edits"
    assert after["adapter_sha256"] == before["adapter_sha256"], "Project data leaves the adapter identity stable"
    assert f'sha256: {after["adapter_sha256"]}' in output.splitlines(), "The owner identifies the printed adapter hash"
    assert subprocess.check_output(command, cwd=maps.ROOT, text=True) == output, "The hash print is identical after the edit"
    assert updated["counts"]["reindexed"] == 2, "A changed manifest forces a full reindex"
    edge = updated["files"]["source.py"]["edges"][0]
    assert edge["profiles"] == ["script:.,<stdlib>"], "Reindexing applies the new launch"
