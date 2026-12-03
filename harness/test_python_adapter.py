"""AST adapter contracts; no model calls, and installs stay in fixture venvs."""
import ast
import json
from pathlib import Path
import shutil

import pytest

import adapters
import edit_cache
import edit_rounds
import edit_slice
import edit_spec
from adapters.python.index import Index

FIXTURE = Path(__file__).parent / "drills/edit-python/fixture"


def source(tmp_path, files):
    for name, text in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return tmp_path


def test_project_imports_types_and_unknown_calls(tmp_path):
    root = source(tmp_path, {
        "src/p/__init__.py": "from .a import seed as exported\n",
        "src/p/a.py": "class Value:\n    pass\n\ndef seed(v: 'Value', *, key='SECRET') -> 'Value':\n    return v\n",
        "src/p/b.py": "from . import exported as run\nfrom .a import Value\n"
                      "def caller(x: Value):\n    return run(x)\n"
                      "def dynamic(obj):\n    return obj.seed()\n"
                      "def shadow(run):\n    return run()\n",
        "tests/test_hidden.py": "hidden test syntax need not parse !!!\n"})
    index = Index(root)
    spans = index.slices([{"file": "src/p/a.py", "symbol": "seed"}])
    assert {(s["file"], s["symbol"]) for s in spans} == {
        ("src/p/a.py", "seed"), ("src/p/a.py", "Value"), ("src/p/b.py", "caller")}
    entries = edit_cache.validate_map(index.seams([{"file": "src/p/a.py", "symbol": "seed"}]))
    assert "SECRET" not in json.dumps(entries)
    assert any(c["caller"] == "caller" and c["callee"] == "seed" for e in entries for c in e["calls"])
    assert {c["caller"] for c in index.unknown} == {"dynamic", "shadow"}
    with pytest.raises(ValueError, match="unresolved"):
        index.slices([{"file": "src/p/a.py", "symbol": "missing"}])


def test_signature_sanitizes_literals_defaults_and_decorators(tmp_path):
    root = source(tmp_path, {"x.py": "from typing import Literal\n"
                  "@decorate('DECORATOR_SECRET')\n"
                  "async def x(a: Literal['TYPE_SECRET'], /, b=42, *args, flag=True, **kwargs) -> list[int]:\n"
                  "    return ['BODY_SECRET']\n"})
    index = Index(root)
    span = index.slices([{"file": "x.py", "symbol": "x"}], 0)[0]
    assert span["first"] == 2 and span["last"] == 4
    entries = index.seams([span])
    assert all(word not in json.dumps(entries) for word in ("DECORATOR_SECRET", "TYPE_SECRET", "BODY_SECRET", "42", "True"))
    edit_cache.validate_map(entries)
    prompt = edit_rounds.seam_prompt("the spec", 1, entries, language="python")
    edit_rounds.check_tester(prompt, "the spec", "", 1, lambda _: [], language="python")
    with pytest.raises(ValueError):
        edit_rounds.check_tester(prompt + "\nsecret", "the spec", "", 1, lambda _: [], language="python")


def test_dynamic_scopes_and_rebinding_never_guess(tmp_path):
    root = source(tmp_path, {"x.py": "def seed():\n    return 1\n"
        "def run(seed):\n    return seed()\n"
        "def comp(xs):\n    return [seed() for seed in xs]\n"
        "def rebind():\n    seed = lambda: 0\n    return seed()\n"})
    index = Index(root)
    assert [s["symbol"] for s in index.slices([{"file": "x.py", "symbol": "seed"}])] == ["seed"]
    assert len(index.unknown) == 3


def test_class_spans_do_not_overlap_methods(tmp_path):
    root = source(tmp_path, {"x.py": "class C:\n    def method(self):\n        return 1\n"
                          "def caller():\n    return C.method(None)\n"})
    spans = Index(root).slices([{"file": "x.py", "symbol": "C"}], 2)
    for a in spans:
        for b in spans:
            if a != b:
                assert a["last"] < b["first"] or b["last"] < a["first"]


def test_new_file_marker_expands_declarations_without_module_values(tmp_path):
    root = source(tmp_path, {"new.py": "SECRET = 'hidden'\ndef helper():\n    return SECRET\n",
                             "values.py": "SECRET = 'hidden'\n"})
    adapter = adapters.load("python")
    entries = adapter.call("seams", project=str(root), spans=[{"file": "new.py", "symbol": "*"}])["entries"]
    assert [e["symbol"] for e in entries] == ["helper"]
    assert "hidden" not in json.dumps(edit_cache.validate_map(entries))
    assert adapter.call("seams", project=str(root), spans=[{"file": "values.py", "symbol": "*"}])["entries"] == []


def test_python_cache_tracks_other_source_files(tmp_path, monkeypatch):
    root = source(tmp_path, {"x.py": "def x():\n    return 1\n",
                            "y.py": "from x import x\ndef y():\n    return x()\n"})
    monkeypatch.setattr(edit_cache, "_offline", True)
    seed = [{"file": "x.py", "symbol": "x"}]
    first = edit_cache.seam_map(root, seed, language="python")
    (root / "y.py").write_text("from x import x\ndef renamed():\n    return x()\n")
    second = edit_cache.seam_map(root, seed, language="python")
    assert any(e["symbol"] == "y" for e in first)
    assert any(e["symbol"] == "renamed" for e in second)


@pytest.mark.parametrize("language", ["python", ""])
def test_python_edit_opt_in(tmp_path, language):
    root = source(tmp_path / "project", {"pyproject.toml": "[project]\nname='p'\nversion='0'\n",
                                        "x.py": "def x():\n    return 1\n"})
    spec = tmp_path / "spec.md"
    heading = "## Language\n" + language + "\n" if language else ""
    spec.write_text(heading + f"## Edit\n- project {chr(96)}{root.as_posix()}{chr(96)}\n"
                    "- symbol " + chr(96) + "x.py" + chr(96) + " " + chr(96) + "x" + chr(96) +
                    "\n## Resources\nnone\n")
    config = edit_spec.read(spec)
    assert config["language"] == "python"
    spec.write_text("## Language\npython\n")
    assert edit_spec.read(spec) is None


@pytest.mark.parametrize("file", ["tests/test_x.py", ".venv/x.py", "../x.py", "x.txt"])
def test_python_spec_rejects_non_source_paths(tmp_path, file):
    spec = tmp_path / "spec.md"
    spec.write_text("## Edit\n- project " + chr(96) + "." + chr(96) + "\n- symbol " +
                    chr(96) + file + chr(96) + " " + chr(96) + "x" + chr(96) + "\n")
    with pytest.raises(ValueError):
        edit_spec.read(spec)


def test_mutants_reuse_python_rules():
    import mutation
    original = "def f(x):\n    return x + 1\n"
    expected = mutation.M.mutants(original, 5)
    actual = adapters.load("python").call("mutants", source=original, limit=5)["mutants"]
    assert actual == expected
    for mutant in actual:
        compile(mutant["source"], "mutant", "exec")
    assert adapters.load("python").call("literals", text="True")["text"] == "True"


def test_python_edit_examples_keep_python_error_dialect(tmp_path):
    import spec_check
    root = source(tmp_path / "project", {"pyproject.toml": "[project]\nname='p'\nversion='0'\n",
                                        "x.py": "def x():\n    raise RuntimeError()\n"})
    spec = tmp_path / "spec.md"
    tick = chr(96)
    spec.write_text(f"## Edit\n- project {tick}{root.as_posix()}{tick}\n"
                    f"- symbol {tick}x.py{tick} {tick}x{tick}\n"
                    "## Contract\n- **Module:** `x`\n- **Public:** `x`\n- **Signature:** `x()`\n"
                    "## What it must do\nRaise RuntimeError.\n## Errors\nRuntimeError.\n"
                    "## Edge cases\nEvery call.\n## Non-functional\nStandard library.\n"
                    "## Examples\n- `x()` raises `RuntimeError`\n## Resources\nnone\n")
    assert spec_check.problems(spec) == []


def test_dead_removes_unreachable_but_preserves_public_names(tmp_path):
    source(tmp_path, {"x.py": "def public():\n    return 1\n    return 'DEAD'\n"
                             "def unused():\n    return 2\n"})
    adapter = adapters.load("python")
    diagnostics = adapter.call("dead", project=str(tmp_path), file="x.py")["diagnostics"]
    assert any(d["code"] == "UNUSED_CANDIDATE" for d in diagnostics)
    assert adapter.call("dead", project=str(tmp_path), file="x.py", apply=True)["removed"] == 1
    text = (tmp_path / "x.py").read_text()
    assert "DEAD" not in text and "def unused" in text
    ast.parse(text)


def test_merge_preserves_frozen_bytes_and_refuses_rebinding():
    old = "from p import x\n\ndef test_behavior():\n    assert x() == 1\n"
    new = "from p import y\n\ndef test_seam_y():\n    assert y() == 2\n"
    adapter = adapters.load("python")
    merged = adapter.call("merge", old=old, new=new)["text"]
    assert merged.startswith(old) and "test_seam_y" in merged
    assert adapter.call("merge", old=merged, new=new)["text"].count("def test_seam_y") == 1
    with pytest.raises(ValueError, match="rebind"):
        adapter.call("merge", old=old, new=new.replace("import y", "import y as x"))
    with pytest.raises(ValueError, match="rebind"):
        adapter.call("merge", old=old, new=new.replace("import y", "import y as test_behavior"))
    for import_line in ("from p import *", "from __future__ import annotations"):
        with pytest.raises(ValueError, match="semantics"):
            adapter.call("merge", old=old, new=new.replace("from p import y", import_line))


def test_gate_ignores_python_environment_only_when_opted_in(tmp_path):
    before = source(tmp_path / "before", {"x.py": "def x():\n    return 1\n"})
    after = source(tmp_path / "after", {"x.py": "def x():\n    return 1\n", ".venv/generated": "env"})
    assert edit_slice.gate(before, after, [], language="python") == []
    assert edit_slice.gate(before, after, [])
    (after / "x.py").write_text("def x():\n    return 2\n")
    assert edit_slice.gate(before, after, [], language="python")


def test_real_setup_junit_and_compile_import(tmp_path):
    root = tmp_path / "project"
    shutil.copytree(FIXTURE, root)
    adapter = adapters.load("python")
    adapter.call("setup", project=str(root))
    report = tmp_path / "report.xml"
    passed = adapter.call("test", project=str(root), report=str(report))
    assert passed["counts"] == {"passed": 2, "failed": 0, "total": 2}
    assert adapter.call("check", project=str(root), files=["src/pricing/price.py"])["errors"] == []
    price = root / "src/pricing/price.py"
    price.write_text(price.read_text().replace("return value * 2", "return value"))
    failed = adapter.call("test", project=str(root), report=str(report))
    assert failed["counts"]["failed"] == 2
    price.write_text("def bad(:\n")
    errors = adapter.call("compile", project=str(root), files=["src/pricing/price.py"])["errors"]
    assert errors[0]["kind"] == "CONTRACT" and errors[0]["blame"] == "builder"
    assert errors[0]["code"] == "SyntaxError" and "def bad" not in json.dumps(errors)
    price.write_text("import missing_gan_fixture_dependency\n")
    errors = adapter.call("check", project=str(root), files=["src/pricing/price.py"])["errors"]
    assert errors[0]["code"] == "ModuleNotFoundError"


@pytest.mark.parametrize("file", ["src/demo-gif/verify.py", "2run.py", "site-packages/tool.py"])
def test_standalone_script_uses_the_project_relative_path(tmp_path, file):
    root = source(tmp_path, {file: "def helper(): pass\ndef run(): helper()\n"})
    adapter, _ = adapters._read(adapters.HERE / "python")
    seed = {"file": file, "symbol": "run"}
    records = adapter.call("index", project=str(root))["symbols"]
    assert {r["module"] for r in records} == {file}, "script keys are full POSIX paths"
    spans = adapter.call("slice", project=str(root), **seed)["spans"]
    assert {(s["file"], s["symbol"]) for s in spans} == {
        (file, "helper"), (file, "run")}, "same-file calls connect script declarations"
    entries = adapter.call("seams", project=str(root), spans=[seed])["entries"]
    assert {e["signature"] for e in entries} == {
        "def helper()", "def run()"}, "script seams expose the usual signatures"


def test_standalone_script_does_not_claim_a_package(tmp_path):
    target = "src/pkg/verify.py"
    script = "src/pkg/demo-gif/__init__.py"
    index = Index(source(tmp_path, {
        target: "def check(): pass\n",
        script: "from ..verify import check\n"
                "from pkg.verify import check as absolute\n"
                "def relative_call(): check()\n"
                "def absolute_call(): absolute()\n",
    }))
    assert index.modules == {"pkg.verify": target}, "scripts are absent from the module namespace"
    assert index.exported(script + ".relative_call") is None, "a script key cannot resolve as an import"
    assert {r["module"] for r in index.records() if r["file"] == target} == {
        "pkg.verify"}, "identifier paths retain their dotted module names"
    assert [(c["caller"], c["target_file"]) for c in index.calls] == [
        ("absolute_call", target)], "only absolute imports resolve across files from a script"
    assert [c["caller"] for c in index.unknown] == [
        "relative_call"], "a standalone initializer has no relative import base"


def test_standalone_scripts_leave_duplicate_module_refusals_intact(tmp_path):
    root = source(tmp_path, {"pkg.py": "def first(): pass\n",
                             "src/pkg/__init__.py": "def second(): pass\n"})
    with pytest.raises(ValueError, match=r"^ambiguous Python module: pkg$"):
        Index(root)


def test_standalone_script_key_cannot_collide_with_a_module_name(tmp_path):
    root = source(tmp_path, {"__init__.py": "def first(): pass\n",
                             "__init__/py.py": "def second(): pass\n"})
    with pytest.raises(ValueError, match=r"^ambiguous Python (module|script): __init__\.py$"):
        Index(root)


def test_standalone_script_parse_error_still_refuses_indexing(tmp_path):
    root = source(tmp_path, {"bad-dir/verify.py": "def bad(:\n"})
    with pytest.raises(SyntaxError) as exc:
        Index(root)
    assert exc.value.filename == "bad-dir/verify.py", "a script still has to parse"


def test_script_check_compiles_without_importing(tmp_path, monkeypatch):
    import sys
    from adapters.python import command

    script = "site-packages/check.py"
    module = "src/pkg/__init__.py"
    root = source(tmp_path, {script: "raise RuntimeError('script executed')\n",
                             module: "import missing_gan_fixture_dependency\n"})
    (root / ".venv").mkdir()
    monkeypatch.setattr(command, "runner", lambda _: sys.executable)
    errors = command.check(root, [script, module])["errors"]
    assert [(e["file"], e["code"]) for e in errors] == [
        (module, "ModuleNotFoundError")], "check imports modules and only compiles scripts"
    (root / script).write_text("def bad(:\n", encoding="utf-8")
    errors = command.check(root, [script])["errors"]
    assert [(e["file"], e["code"]) for e in errors] == [
        (script, "SyntaxError")], "check reports syntax errors in standalone scripts"
