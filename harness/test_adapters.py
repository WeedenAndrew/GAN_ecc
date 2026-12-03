"""Probe every Dart JSON command against the existing edit fixture; no agents."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import xml.etree.ElementTree as ET

import pytest

import adapters
import anchors
import classify
import dart_grade
import dart_mutate
import edit_cache
import edit_slice

FIXTURE = Path(__file__).parent / "drills/edit-dart/fixture"
DART = os.environ.get("DART_BIN") or shutil.which("dart") or shutil.which("dart.bat")


@pytest.mark.parametrize("language", ["../dart", "", "Dart", "C:/dart"])
def test_loader_refuses_language_paths(language):
    with pytest.raises(ValueError, match="language"):
        adapters.load(language)


def test_loader_requires_complete_contract(tmp_path, monkeypatch):
    monkeypatch.setattr(adapters, "HERE", tmp_path)
    root = tmp_path / "bad"
    root.mkdir()
    (root / "adapter.toml").write_text('version = 1\n[commands]\ndetect = ["echo"]\n')
    with pytest.raises(ValueError, match="every required command"):
        adapters.load("bad")


@pytest.fixture(scope="module")
def project(tmp_path_factory):
    if not DART:
        pytest.skip("Dart SDK required for adapter contract probe")
    root = tmp_path_factory.mktemp("dart-adapter") / "project"
    shutil.copytree(FIXTURE, root, ignore=shutil.ignore_patterns(".dart_tool"))
    adapter = adapters.load("dart")
    adapter.call("setup", project=str(root))
    return root


def call(job, project, **request):
    return adapters.load("dart").call(job, project=str(project), **request)


def test_dart_command_contract(project, tmp_path):
    adapter = adapters.load("dart")
    assert adapters.REQUIRED <= adapter.commands.keys(), "Dart must expose every contract job"
    assert call("detect", project)["detected"], "the fixture's pubspec must detect Dart"
    assert call("detect", os.path.relpath(project))["detected"], "relative projects resolve at the caller"
    assert not call("detect", tmp_path)["detected"], "an empty directory must not detect Dart"
    runner = call("runner", project)["argv"]
    setup = call("setup", project, plan=True)
    assert setup["argv"] == runner + ["pub", "get", "--offline"], "setup must retain offline pub get"
    target = {"file": "lib/price.dart", "symbol": "price"}
    spans = call("slice", project, **target)["spans"]
    direct = subprocess.run([DART, "run", "bin/slice.dart", str(project),
                             target["file"], target["symbol"], "--rings", "1"],
                            cwd=edit_slice.TOOLS, capture_output=True, text=True,
                            shell=os.name == "nt" and DART.lower().endswith(".bat"), timeout=180)
    assert direct.returncode == 0, direct.stdout + direct.stderr
    expected = json.loads(direct.stdout)["spans"]
    assert spans == expected, "the adapter must preserve the existing extractor's span bytes and order"
    assert {"price", "cartTotal", "quote", "doubleValue", "Amount"} <= {s["symbol"] for s in spans}
    entries = call("seams", project, spans=[target])["entries"]
    edit_cache.validate_map(entries)
    assert next(e for e in entries if e["symbol"] == "price")["signature"] == "Amount price(Amount amount)"
    assert "return " not in json.dumps(entries), "seams must contain signatures only"
    rows = call("events", project)["events"]
    report = tmp_path / "report.xml"
    tested = call("test", project, events=rows, report=str(report))
    legacy = tmp_path / "legacy.xml"
    counts = dart_grade.convert([json.dumps(row) for row in rows], legacy)
    assert tested["counts"] == counts == {"passed": 2, "failure": 0, "error": 0}
    assert report.read_bytes() == legacy.read_bytes(), "JUnit must be byte-identical to today's converter"
    assert tested["junit"] == report.read_text(encoding="utf-8")
    relative = tmp_path / "relative.xml"
    call("test", project, events=rows, report=os.path.relpath(relative))
    assert relative.read_bytes() == report.read_bytes(), "relative reports resolve at the caller"
    for job in ("compile", "check"):
        assert call(job, project)["errors"] == [], f"{job} must accept the fixture"
    dialect = call("literals", project, text='f("true", true, null)')
    assert dialect["text"] == 'f("true", True, None)', "conversion must preserve quoted words"
    assert set(dialect["errors"]) == anchors.DART_ERRORS, "core error names must remain identical"
    source = (project / "lib/price.dart").read_text(encoding="utf-8")
    assert call("mutants", project, file="lib/price.dart", limit=5)["mutants"] == dart_mutate.mutants(source, 5)
    assert call("dead", project, file="lib/price.dart")["diagnostics"] == []
    plan = call("cleanup", project, file="lib/price.dart")
    assert plan == {"before": [runner + ["fix", "--apply", "lib/price.dart"]],
                    "again": [runner + ["fix", "--apply", "lib/price.dart"]],
                    "after": [runner + ["format", "lib/price.dart"],
                              runner + ["analyze", "lib/price.dart"]]}, "cleanup must retain today's command order"
    old = "void main() { test('seam_x', () { expect(1, 1); }); }"
    new = "void main() { test('seam_x', () { expect(2, 2); }); test('seam_y', () { expect(3, 3); }); }"
    merged = call("merge", project, old=old, new=new)["text"]
    assert "expect(1, 1)" in merged and "expect(2, 2)" not in merged and "expect(3, 3)" in merged


def test_failure_and_compile_blame(project, tmp_path):
    test = project / "test/fixture_test.dart"
    original = test.read_bytes()
    try:
        test.write_text("import 'package:test/test.dart';\nvoid main() { test('failure', () { expect(1, 2); }); }\n")
        result = call("test", project, ids=["test/fixture_test.dart"], report=str(tmp_path / "failed.xml"))
        assert result["counts"]["failure"] == 1, "a failing assertion must remain a JUnit failure"
        assert ET.fromstring(result["junit"]).find(".//failure") is not None
        test.write_text("void main() { missingName(); }\n")
        errors = call("check", project, files=["test/fixture_test.dart"])["errors"]
        assert errors and all(e["kind"] == "CONTRACT" and e["blame"] == "tester" for e in errors)
        assert all(classify.attribute_contract(e["message"], set())[0] == "tester" for e in errors)
    finally:
        test.write_bytes(original)
    path = project / "lib/price.dart"
    original = path.read_bytes()
    try:
        path.write_bytes(original + b"\nint broken() => missingName();\n")
        errors = call("compile", project, files=["lib/price.dart"])["errors"]
        assert errors and all(e["kind"] == "CONTRACT" and e["blame"] == "builder" for e in errors)
        assert all(classify.attribute_contract(e["message"], set())[0] == "builder" for e in errors)
        loaded = call("test", project, report=str(tmp_path / "compile.xml"))
        assert loaded["counts"]["error"] > 0, "compiler failures must survive conversion to JUnit errors"
    finally:
        path.write_bytes(original)


def test_dead_ranges_and_refusals(project):
    path = project / "lib/price.dart"
    original = path.read_bytes()
    try:
        path.write_bytes(original + b"\nint extra() { return 1; return 0; }\n")
        rows = call("dead", project, file="lib/price.dart")["diagnostics"]
        assert any(row["code"] == "DEAD_CODE" for row in rows), "the analyzer must identify the unreachable range"
        assert call("dead", project, file="lib/price.dart", apply=True)["removed"] == 1
        assert b"return 0;" not in path.read_bytes(), "cleanup must remove the analyzer's exact dead range"
        assert call("compile", project)["errors"] == [], "range removal must leave compilable source"
    finally:
        path.write_bytes(original)
    with pytest.raises(ValueError, match="relative"):
        call("slice", project, file="../escape.dart", symbol="price")
    with pytest.raises(ValueError, match="rings"):
        call("slice", project, file="lib/price.dart", symbol="price", rings=-1)
    with pytest.raises(RuntimeError, match="slice extractor failed"):
        call("slice", project, file="lib/price.dart", symbol="missing")


def test_edit_dialect_and_quest_use_contract(tmp_path, monkeypatch):
    import mutation

    real = adapters.load("dart")
    seen = []

    class Recorder:
        def call(self, job, **request):
            seen.append(job)
            return real.call(job, **request)

    monkeypatch.setattr(adapters, "load", lambda language: Recorder())
    text = ("## Language\ndart\n## Contract\n- **Public:** `price`\n"
            "## Examples\n- `price(null)` → `false`\n"
            "- `price(true)` raises `ArgumentError`\n")
    expected = anchors.examples(text, dart=True)
    assert not seen, "a non-edit Dart spec must keep its existing path"
    edit_text = text + "## Edit\n- project `fixture`\n"
    assert anchors.examples(edit_text, dart=True) == expected, "edit examples must parse identically"
    assert seen and set(seen) == {"literals"}, "edit dialect work must use the adapter"

    run = tmp_path / "run"
    (run / "impl").mkdir(parents=True)
    (run / "tests").mkdir()
    source = "int price(int x) => x < 3 ? x + 1 : 0;\n"
    (run / "impl/feature.dart").write_text(source)
    (run / "tests/feature_test.dart").write_text("void main() {}\n")
    spec = tmp_path / "spec.md"
    spec.write_text(edit_text, encoding="utf-8")
    observed = []

    def kills(suite, original, sources):
        observed.extend(sources)
        return {"tests": 1, "wrong_tests": 0, "kills": [True] * len(sources)}

    monkeypatch.setattr(dart_mutate, "kills", kills)
    result = mutation.measure(spec, run)
    assert "mutants" in seen, "edit Quest mutation generation must use the adapter"
    assert observed == [m["source"] for m in dart_mutate.mutants(source, mutation.DART_LIMIT)]
    assert result.planted == result.killed == len(observed) and not result.problem


@pytest.mark.parametrize(("language", "file", "symbol", "source", "manifest", "config"), [
    ("dart", "lib/hyphen-dir/script.dart", "value", "int value() => 1;\n",
     "pubspec.yaml", "name: standalone_script_fixture\n"),
    ("typescript", "src/hyphen-dir/script.ts", "value", "export function value(): number { return 1; }\n",
     "tsconfig.json", '{"include": ["src/**/*.ts"]}'),
    ("rust", "src/hyphen-dir/script.rs", "value", "pub fn value() -> u32 { 1 }\n",
     "Cargo.toml", '[package]\nname = "standalone_script_fixture"\nversion = "0.1.0"\n'),
    ("csharp", "src/hyphen-dir/Script.cs", "Value", "public class Script { public static int Value() { return 1; } }\n",
     "Fixture.csproj", '<Project Sdk="Microsoft.NET.Sdk" />'),
])
def test_adapter_indexes_source_under_hyphenated_folder(
        tmp_path, language, file, symbol, source, manifest, config):
    if language == "dart" and not DART:
        pytest.skip("Dart SDK required for adapter indexing")
    if language == "typescript":
        from adapters.typescript.command import DEFAULT_TS_SOURCE

        compiler = Path(os.environ.get("GAN_TYPESCRIPT_SOURCE") or DEFAULT_TS_SOURCE)
        if not shutil.which("node") or not (compiler / "package.json").is_file():
            pytest.skip("Node and a local TypeScript compiler required for adapter indexing")
        modules = tmp_path / "node_modules"
        modules.mkdir()
        if os.name == "nt":
            from _winapi import CreateJunction

            CreateJunction(str(compiler.resolve()), str(modules / "typescript"))
        else:
            (modules / "typescript").symlink_to(compiler.resolve(), target_is_directory=True)
    (tmp_path / manifest).write_text(config, encoding="utf-8")
    path = tmp_path / file
    path.parent.mkdir(parents=True)
    path.write_text(source, encoding="utf-8")

    spans = adapters.load(language).call("slice", project=str(tmp_path), file=file,
                                         symbol=symbol, rings=0)["spans"]
    assert [(s["file"], s["symbol"]) for s in spans] == [
        (file, symbol)], "the index retains the hyphenated source path"
