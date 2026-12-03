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


def planning_map(root):
    adapter, _ = adapters._read(adapters.HERE / "python")
    return adapter.call("seams", project=str(root), symbol_map=True)["files"]


def import_rows(files, name):
    return {edge["name"]: edge for edge in files[name]["edges"] if edge["kind"] == "import"}


def test_script_profile_follows_entry_and_local_stdlib_shadow(tmp_path):
    root = source(tmp_path, {
        "python_launch_profiles.toml": '[[launch]]\nscripts=["script-tools/cli.py"]\n',
        "script-tools/cli.py": "from universal import H\nimport research_gate\nimport fractions\nimport decimal\n"
                               "try:\n    import optional\nexcept ImportError:\n    import alternate\n",
        "script-tools/universal.py": "H = 1\nimport research_gate\n",
        "script-tools/research_gate.py": "def check(): pass\n",
        "script-tools/fractions.py": "pass\n",
        "other/observer.py": "import missing\n",
    })
    rows = planning_map(root)
    edges = import_rows(rows, "script-tools/cli.py")
    for name, file in (("H", "universal"), ("research_gate", "research_gate"), ("fractions", "fractions")):
        edge = edges[name]
        assert edge["target"] == {"file": f"script-tools/{file}.py"}, "An import can resolve without a declaration"
        assert edge["status"] == "resolved" and edge["profiles"] == ["script:script-tools,<stdlib>"], (
            "The script directory is first, including ahead of a source stdlib module")
    assert edges["decimal"]["status"] == "unknown" and edges["decimal"]["target"] == "unknown", (
        "A standard-library module without a local shadow has no project edge")
    assert all(edges[name]["conditional"] for name in ("optional", "alternate")), "Try and handler imports are conditional"
    inherited = import_rows(rows, "script-tools/universal.py")["research_gate"]
    assert inherited["profiles"] == edges["H"]["profiles"], "An imported module inherits the entry profile"
    fallback = import_rows(rows, "other/observer.py")["missing"]
    assert fallback["profiles"] == ["fallback:other,.,<stdlib>"], "Unreached code has an explicit fallback"


def test_package_module_and_relative_imports(tmp_path):
    root = source(tmp_path, {
        "python_launch_profiles.toml": '[[launch]]\nmodule="pkg.entry"\ncwd="."\n',
        "pkg/__init__.py": "from .leaf import member as public\n__all__ = ['public']\n",
        "pkg/entry.py": "import pkg.leaf\nfrom .leaf import member\nfrom pkg import public\nfrom pkg import *\n",
        "pkg/leaf.py": "def member(): pass\n",
    })
    edges = import_rows(planning_map(root), "pkg/entry.py")
    assert edges["pkg.leaf"]["target"] == {"file": "pkg/leaf.py"}, "A dotted import targets the whole module"
    assert edges["member"]["target"] == {"file": "pkg/leaf.py", "name": "member"}, "Relative imports retain declarations"
    assert edges["public"]["target"] == edges["*"]["target"] == {"file": "pkg/__init__.py"}, (
        "Re-exports and stars retain the package file")
    assert all(edge["profiles"] == ["module:.,<stdlib>"] for edge in edges.values()), "The package base leads a module launch"


def test_disagreement_keeps_both_ordered_candidates(tmp_path):
    root = source(tmp_path, {
        "python_launch_profiles.toml": '[[launch]]\nscripts=["one/main.py"]\n'
                                        'pythonpath=["shared"]\n[[launch]]\nscripts=["two/main.py"]\npythonpath=["shared"]\n',
        "one/main.py": "import bridge\n", "two/main.py": "import bridge\n",
        "one/choice.py": "pass\n", "two/choice.py": "pass\n",
        "shared/bridge.py": "import choice\n",
    })
    edge = import_rows(planning_map(root), "shared/bridge.py")["choice"]
    assert edge["status"] == "ambiguous" and edge["target"] == "unknown", "Disagreement has no confirmed target"
    assert edge["candidates"] == [
        {"target": {"file": "one/choice.py"}, "profiles": ["script:one,shared,<stdlib>"]},
        {"target": {"file": "two/choice.py"}, "profiles": ["script:two,shared,<stdlib>"]},
    ], "Both targets retain their profile provenance"


@pytest.mark.parametrize(("mode", "status", "target"), [
    ("prepend", "resolved", {"file": "test_area/feature.py"}),
    ("append", "resolved", {"file": "test_area/feature.py"}),
    ("importlib", "unknown", "unknown"),
])
def test_pytest_mode_controls_collection_import_path(tmp_path, mode, status, target):
    root = source(tmp_path, {
        "python_launch_profiles.toml": '[[pytest]]\ncwd="."\n',
        "pytest.ini": f"[pytest]\naddopts=--import-mode={mode}\n",
        "test_area/test_feature.py": "import feature\n",
        "test_area/feature.py": "def feature(): pass\n",
    })
    edge = import_rows(planning_map(root), "test_area/test_feature.py")["feature"]
    assert edge["status"] == status and edge["target"] == target, "The test folder is added only in path-based collection"
    assert all(profile.startswith("pytest:") for profile in edge["profiles"]), "An indexed test keeps pytest provenance"


def test_no_launch_manifest_uses_generic_fallback_profiles(tmp_path):
    root = source(tmp_path, {
        "tools/cli.py": "import helper\n",
        "tools/helper.py": "pass\n",
        "src/pkg/__init__.py": "import pkg.leaf\n",
        "src/pkg/leaf.py": "pass\n",
        "tests/test_feature.py": "import test_helper\n",
        "tests/test_helper.py": "pass\n",
    })
    files = planning_map(root)
    for importer, name, target, profile in (
        ("tools/cli.py", "helper", "tools/helper.py", "fallback:tools,.,<stdlib>"),
        ("src/pkg/__init__.py", "pkg.leaf", "src/pkg/leaf.py", "fallback:src,<stdlib>"),
        ("tests/test_feature.py", "test_helper", "tests/test_helper.py", "fallback:tests,.,<stdlib>"),
    ):
        edge = import_rows(files, importer)[name]
        assert edge["target"] == {"file": target}, "Generic import roots resolve local files"
        assert edge["profiles"] == [profile], "Inferred path order is marked as fallback"


def test_repeated_manifest_paths_preserve_profiles(tmp_path):
    manifest = "python_launch_profiles.toml"
    root = source(tmp_path, {
        manifest: '[evidence]\nfiles=["tools/cli.py"]\n'
                  '[[launch]]\nscripts=["tools/cli.py"]\npythonpath=["shared"]\n'
                  '[[pytest]]\ncwd="."\npaths=["tests"]\npythonpath=["shared"]\n',
        "tools/cli.py": "import helper\n",
        "shared/helper.py": "pass\n",
        "tests/test_feature.py": "import helper\n",
    })
    first = planning_map(root)
    path = root / manifest
    text = path.read_text(encoding="utf-8")
    for name in ("tools/cli.py", "shared", "tests"):
        text = text.replace(f'["{name}"]', f'["{name}", "{name}"]')
    path.write_text(text, encoding="utf-8")
    second = planning_map(root)
    for importer in ("tools/cli.py", "tests/test_feature.py"):
        assert import_rows(first, importer) == import_rows(second, importer), "Repeated paths leave import provenance intact"


@pytest.mark.parametrize(("section", "field", "entry"), [
    ("evidence", "files", '[evidence]\nfiles=["absent.py"]\n'),
    ("launch", "scripts", '[[launch]]\nscripts=["absent.py"]\n'),
    ("launch", "cwd", '[[launch]]\nmodule="module"\ncwd="absent.py"\n'),
    ("launch", "pythonpath", '[[launch]]\nscripts=["present.py"]\npythonpath=["absent.py"]\n'),
    ("pytest", "cwd", '[[pytest]]\ncwd="absent.py"\n'),
    ("pytest", "paths", '[[pytest]]\ncwd="."\npaths=["absent.py"]\n'),
    ("pytest", "pythonpath", '[[pytest]]\ncwd="."\npythonpath=["absent.py"]\n'),
])
def test_missing_manifest_path_is_refused(tmp_path, section, field, entry):
    root = source(tmp_path, {"python_launch_profiles.toml": entry, "present.py": "pass\n"})
    with pytest.raises(ValueError, match=rf"python_launch_profiles\.toml: {section}\.{field} .*: absent\.py"):
        planning_map(root)
