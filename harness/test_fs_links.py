"""Fixture checks for the report-only file-link extractors."""

import hashlib
import json
import shutil

import pytest

import fs_links


@pytest.fixture
def project(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    cached = {"repo": root.name, "root": str(root), "language": "python", "files": {}}
    monkeypatch.setattr(fs_links.symbol_map, "cached", lambda repo: cached)

    def write(name, content=""):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    return root, cached, write


def edge_outcomes(report, kind):
    return [(row["line"], row["raw"], row["target"], row["reason"])
            for row in report["edges"] if row["kind"] == kind]


def test_cached_python_imports(project):
    root, cached, write = project
    source = write("caller.py", "from callee import work\nimport no_binding\n")
    target = write("callee.py", "def work(): pass\n")
    fixture_edges = [
        {"kind": "import", "source": {"file": "caller.py", "name": ""},
         "target": {"file": "callee.py", "name": "work"}, "module": "callee",
         "name": "work", "line": 1},
        {"kind": "import", "source": {"file": "caller.py", "name": ""},
         "target": "unknown", "module": "", "name": "no_binding", "line": 2},
        {"kind": "call", "source": {"file": "caller.py", "name": ""},
         "target": "unknown", "line": 2},
    ]
    for file, edges in ((source, fixture_edges), (target, [])):
        cached["files"][file.name] = {
            "sha256": hashlib.sha256(file.read_bytes()).hexdigest(), "edges": edges,
        }
    assert edge_outcomes(fs_links.extract(root), "import") == [
        (1, "callee:work", "callee.py", None),
        (2, "no_binding", None, "unresolved_symbol"),
    ], "Only cached import references become file edges"
    source.write_text("import different\n", encoding="utf-8")
    with pytest.raises(fs_links.SymbolIndexUnavailable, match="modified 1"):
        fs_links.extract(root)


def test_stale_and_missing_snapshot(project, monkeypatch):
    root, _, write = project
    write("new.py")
    with pytest.raises(fs_links.SymbolIndexUnavailable, match=r"added 1 \(new\.py\)"):
        fs_links.extract(root)
    monkeypatch.setattr(fs_links.symbol_map, "cached", lambda repo: None)
    with pytest.raises(fs_links.SymbolIndexUnavailable, match="no readable"):
        fs_links.extract(root)


def test_cached_dart_import_uris(project):
    root, cached, write = project
    write("pubspec.yaml", "name: sample\n")
    cached["language"] = "dart"
    for file, content in (
        ("lib/source.dart", "import 'target.dart';\nimport 'dart:io';\n"),
        ("lib/target.dart", ""),
    ):
        path = write(file, content)
        cached["files"][file] = {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                                 "edges": []}
    cached["files"]["lib/source.dart"]["edges"] = [
        {"kind": "import", "source": {"file": "lib/source.dart"}, "target": "unknown",
         "module": module, "line": line}
        for line, module in enumerate(("target.dart", "dart:io"), 1)
    ]
    assert edge_outcomes(fs_links.extract(root), "import") == [
        (1, "target.dart", "lib/target.dart", None), (2, "dart:io", None, "external"),
    ], "Dart relative URIs resolve from the indexed source directory"


def test_markdown_links_and_diagnostics(project):
    root, _, write = project
    write("docs/guide.md", "\n".join((
        "[page](other.md?mode=full#section) and [self](#top)",
        "[ref]: <../space%20name.md> 'Title'",
        "[info](mailto:someone@example.test) [else](custom:hello)",
        "[missing](gone.md) [outside](../../gone.md) [directory](../docs)",
        "[excluded](../state/config.json)",
        chr(96) * 3 + "md",
        "[skip](gone.md)",
        chr(96) * 3,
        chr(96) + "[skip](gone.md)" + chr(96),
        "[code " + chr(96) + "label" + chr(96) + "](other.md)",
    )))
    write("docs/other.md")
    write("space name.md")
    write("state/config.json")
    assert edge_outcomes(fs_links.extract(root), "markdown_link") == [
        (1, "#top", "docs/guide.md", None),
        (1, "other.md?mode=full#section", "docs/other.md", None),
        (2, "../space%20name.md", "space name.md", None),
        (3, "custom:hello", None, "external"),
        (3, "mailto:someone@example.test", None, "external"),
        (4, "../../gone.md", None, "outside_repo"),
        (4, "../docs", None, "directory"),
        (4, "gone.md", None, "missing"),
        (5, "../state/config.json", None, "excluded"),
        (10, "other.md", "docs/other.md", None),
    ], "Destinations retain their raw text, and code contributes no references"


def test_reference_links_and_empty_destination(project):
    root, _, write = project
    write("docs/source.md", "[use][ DOC ] and [doc][] and [doc] and [self]()\n"
          "[doc]: target.md\n[missing]: gone.md\n[use][missing]\n")
    write("docs/target.md")
    assert edge_outcomes(fs_links.extract(root), "markdown_link") == [
        (1, "", "docs/source.md", None),
        (1, "target.md", "docs/target.md", None),
        (1, "target.md", "docs/target.md", None),
        (1, "target.md", "docs/target.md", None),
        (2, "target.md", "docs/target.md", None),
        (3, "gone.md", None, "missing"),
        (4, "gone.md", None, "missing"),
    ]


def test_literal_and_computed_script_arguments(project):
    root, _, write = project
    write("scripts/start.cmd",
          'rem call skipped.cmd\ncall "%~dp0sibling.cmd"\ncall "%X%\\generated.cmd"\n')
    write("scripts/sibling.cmd")
    write("scripts/start.sh",
          'bash "$(dirname "$0")/sibling.sh"\nbash "$X/generated.sh"\n# bash skipped.sh\n')
    write("scripts/sibling.sh")
    write("checks/watch.sh",
          'check) CMD=(bash "$ROOT/scripts/sibling.sh") ;;\nbash scripts/sibling.sh\n')
    outcomes = edge_outcomes(fs_links.extract(root), "script_call")
    assert outcomes == [
        (1, "$ROOT/scripts/sibling.sh", "scripts/sibling.sh", None),
        (2, "scripts/sibling.sh", "scripts/sibling.sh", None),
        (2, "%~dp0sibling.cmd", "scripts/sibling.cmd", None),
        (3, "%X%\\generated.cmd", None, "computed"),
        (1, '$(dirname "$0")/sibling.sh', "scripts/sibling.sh", None),
        (2, "$X/generated.sh", None, "computed"),
    ], "Anchored scripts resolve, while expanded paths retain a computed reason"


def test_script_delimiters_respect_quoted_text(project):
    root, _, write = project
    write("scripts/start.sh", 'echo "example; bash target.sh" && bash "$(dirname "$0")/one;two.sh"\n'
          "bash '$(dirname \"$0\")/target.sh'\n")
    write("scripts/one;two.sh")
    write("scripts/target.sh")
    assert edge_outcomes(fs_links.extract(root), "script_call") == [
        (1, '$(dirname "$0")/one;two.sh', "scripts/one;two.sh", None),
        (2, '$(dirname "$0")/target.sh', None, "missing"),
    ]


def test_gan_files_paths_are_keys_relative_to_project(project):
    root, _, write = project
    write("nested/project.toml", '[gan.files]\n"folder/data.json" = "fixed text"\n'
          '"missing.md" = "content.md"\n[elsewhere]\n"skip.txt" = "text"\n')
    write("nested/folder/data.json")
    assert edge_outcomes(fs_links.extract(root), "config_path") == [
        (2, "folder/data.json", "nested/folder/data.json", None),
        (3, "missing.md", None, "missing"),
    ], "The project folder supplies the base and scaffolding content supplies no path"


def test_inventory_preserves_casefold_collisions(project):
    root, _, write = project
    for name in (
        "Straße.md", "STRASSE.md", ".git/config", ".venv-rounds/installed.py",
        "node_modules/pkg/index.js", "__pycache__/module.pyc", "state/heartbeat.json",
        "_to_delete/trash.md", "_reference/vendor.md", "harness/specs/example/run/result.md",
        "research/runs/example/map.md", "harness/drills/fixture.md",
    ):
        write(name)
    result = fs_links.extract(root)
    assert result["files"] == ["STRASSE.md", "Straße.md"], "Only in-scope names are preserved"
    assert result["collisions"] == [["STRASSE.md", "Straße.md"]], "Casefold collisions are reported"
    rules = {row["pattern"]: row["reason"] for row in result["excluded"]}
    for name in (".git/", "state/", "harness/specs/*/run/", "harness/drills/", "research/runs/"):
        assert rules[name], "Each exclusion explains its purpose"


def test_powershell_missing_has_explicit_diagnostic(project, monkeypatch):
    root, _, write = project
    write("start.ps1", "& './target.ps1'\n")
    monkeypatch.setattr(fs_links.shutil, "which", lambda executable: None)
    assert edge_outcomes(fs_links.extract(root), "script_call") == [
        (None, "", None, "pwsh_unavailable"),
    ], "A missing parser must be observable without guessing PowerShell syntax"


@pytest.mark.skipif(shutil.which("pwsh") is None, reason="pwsh parser unavailable")
def test_powershell_uses_parser_without_executing_files(project):
    root, _, write = project
    write("start.ps1", "# & './skip.ps1'\n& './target.psm1'\n"
          '& "$folder/target.psm1"\n. ./missing.ps1\nthrow "must stay inert"\n')
    write("target.psm1")
    assert edge_outcomes(fs_links.extract(root), "script_call") == [
        (2, "./target.psm1", "target.psm1", None),
        (3, "$folder/target.psm1", None, "computed"),
        (4, "./missing.ps1", None, "missing"),
    ], "The AST provides line numbers, literal paths and expandable expressions"


@pytest.mark.skipif(shutil.which("pwsh") is None, reason="pwsh parser unavailable")
def test_powershell_script_root_anchors(project):
    root, _, write = project
    write("scripts/start.ps1", '& "$PSScriptRoot/target.ps1"\n'
          "$path = Join-Path $PSScriptRoot 'target.ps1'\n"
          "$path = Join-Path $unknown 'target.ps1'\n")
    write("scripts/target.ps1")
    assert edge_outcomes(fs_links.extract(root), "script_call") == [
        (1, "$PSScriptRoot/target.ps1", "scripts/target.ps1", None),
        (2, "target.ps1", "scripts/target.ps1", None),
        (3, "target.ps1", None, "computed"),
    ]


def test_cli_success_and_stale_refusal(project, monkeypatch, capsys):
    root, _, write = project
    monkeypatch.setattr(fs_links.symbol_map, "repo_folder", lambda repo: root)
    report = root.parent / (root.name + "_report.json")
    args = [root.name, "--report", str(report)]
    assert fs_links.main(args) == 0
    previous = report.read_bytes()
    assert json.loads(previous)["files"] == []
    write("new.py")
    assert fs_links.main(args) == 2
    assert capsys.readouterr().err.strip() == (
        "PART RESULT: STOPPED — symbol index unavailable: stale snapshot, added 1 (new.py)"
    )
    assert report.read_bytes() == previous


def test_cli_invalid_repository_and_usage(project, capsys):
    root, _, _ = project
    report = root / "report.json"
    assert fs_links.main(["../invalid", "--report", str(report)]) == 2
    assert "allowed target repo folder name" in capsys.readouterr().err
    assert not report.exists()
    with pytest.raises(SystemExit) as error:
        fs_links.main([root.name])
    assert error.value.code == 2
