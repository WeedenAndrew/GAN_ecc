"""Real analyzer extraction and tree-diff refusal; no model calls."""
import os
from pathlib import Path
import shutil
import subprocess

import pytest

import edit_slice

FIXTURE = Path(__file__).parent / "drills" / "edit-dart" / "fixture"
DART = os.environ.get("DART_BIN") or shutil.which("dart") or shutil.which("dart.bat")
needs_dart = pytest.mark.skipif(not DART, reason="dart SDK missing: analyzer slice requires dart on PATH or DART_BIN")


def dart(*args, cwd):
    result = subprocess.run([DART, *args], cwd=cwd, capture_output=True, text=True,
                            shell=os.name == "nt" and DART.lower().endswith(".bat"), timeout=180)
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


@pytest.fixture(scope="module")
def extracted():
    dart("pub", "get", cwd=edit_slice.TOOLS)
    dart("pub", "get", cwd=FIXTURE)
    return edit_slice.slice(FIXTURE, [{"file": "lib/price.dart", "symbol": "price"}])


@needs_dart
def test_slice_connections(extracted):
    names = {s["symbol"] for s in extracted}
    assert {"price", "cartTotal", "quote", "doubleValue", "Amount"} <= names
    assert "checkout" not in names and "unrelated" not in names
    assert all(not s["file"].startswith("test/") for s in extracted)
    assert next(s for s in extracted if s["symbol"] == "price") == {
        "file": "lib/price.dart", "symbol": "price", "first": 5, "last": 7}


@needs_dart
def test_widen(extracted):
    wide = edit_slice.slice(FIXTURE, [{"file": "lib/price.dart", "symbol": "price"}], 2)
    assert {tuple(s.items()) for s in extracted} <= {tuple(s.items()) for s in wide}
    assert "checkout" in {s["symbol"] for s in wide}


@needs_dart
def test_fixture_suite(extracted):
    assert "All tests passed" in dart("test", "--reporter", "expanded", cwd=FIXTURE)


@pytest.fixture
def trees(tmp_path):
    before, after = tmp_path / "before", tmp_path / "after"
    for root in (before, after):
        shutil.copytree(FIXTURE, root, ignore=shutil.ignore_patterns(".dart_tool"))
    return before, after


@needs_dart
def test_inside_passes(trees, extracted):
    before, after = trees
    file = after / "lib/price.dart"
    file.write_bytes(file.read_bytes().replace(b"return Amount(doubleValue(amount.value));",
                                              b"final value = doubleValue(amount.value);\n  return Amount(value);"))
    assert edit_slice.gate(before, after, extracted) == []


@needs_dart
def test_outside_refused(trees, extracted):
    before, after = trees
    file = after / "lib/price.dart"
    file.write_bytes(file.read_bytes().replace(b"=> 99", b"=> 100"))
    assert any("lib/price.dart:9:" in v for v in edit_slice.gate(before, after, extracted))


@needs_dart
def test_new_file_refused(trees, extracted):
    before, after = trees
    (after / "lib/new.dart").write_text("int added() => 1;\n")
    assert edit_slice.gate(before, after, extracted) == ["lib/new.dart:1: new file is not listed by the spec"]
    assert edit_slice.gate(before, after, extracted, new_files=["lib/new.dart"]) == []


@pytest.mark.parametrize("text,allowed", [
    ("one\ntwo\nextra\nthree\nfour\n", True),
    ("one\nextra\ntwo\nthree\nfour\n", False),
    ("one\ntwo\nthree\nextra\nfour\n", False),
    ("one\nthree\nfour\n", True),
    ("one\ntwo\nthree\n", False),
    ("one\ntwo\nthree\nfour", False),
    ("one\ntwo\nextra\nthree\nchanged\n", False),
])
def test_baseline_coordinates(tmp_path, text, allowed):
    before, after = tmp_path / "before", tmp_path / "after"
    before.mkdir()
    after.mkdir()
    (before / "file.dart").write_bytes(b"one\ntwo\nthree\nfour\n")
    (after / "file.dart").write_bytes(text.encode())
    spans = [{"file": "file.dart", "first": 2, "last": 3}]
    assert (edit_slice.gate(before, after, spans) == []) is allowed


@needs_dart
def test_missing_symbol_refused(extracted):
    with pytest.raises(RuntimeError, match="symbol must resolve once"):
        edit_slice.slice(FIXTURE, [{"file": "lib/price.dart", "symbol": "absent"}])


def test_path_escape_refused(trees):
    with pytest.raises(ValueError, match="project-relative"):
        edit_slice.gate(*trees, [], new_files=["../escape.dart"])
