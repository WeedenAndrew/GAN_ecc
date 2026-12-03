"""Planning symbol map: incremental parsing, conservative edges and read-only fallbacks."""
import ast
import json
import os
from pathlib import Path
import shutil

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
    assert first["counts"]["reindexed"] == 4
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
    assert second["counts"] == {"reindexed": 1, "reused": 3, "deleted": 0}
    assert {"file": "src/pricing/cart.py", "name": "cart_total"} in maps.lookup(second, "price")["callers"]
    price.unlink()
    parsed.clear()
    third = maps.python_map(project, second)
    assert not parsed and third["counts"] == {"reindexed": 0, "reused": 3, "deleted": 1}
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
