"""packages / assets / migrate jobs, their spec sections, and the toolchain step (plan items 2-3).

No models, no GAN rounds, no installs: toolchain tests use stub runners; the one real Dart run
migrates copies of the Goblin save fixture in a throwaway project.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tomllib

import pytest

import adapters
from adapters import contract_jobs as cj, toolchain
import change_spec
import spec_check

HERE = Path(__file__).resolve().parent
GOBLIN = HERE / "fixtures/goblin-save-v7-v8"
DART = os.environ.get("DART_BIN") or shutil.which("dart") or shutil.which("dart.bat")


def unsigned(language):
    return adapters._read(HERE / "adapters" / language)[0]  # contract only; no admission needed


# --- packages ---------------------------------------------------------------------------------

PUBSPEC = """name: probe
environment:
  sdk: ^3.5.0
dependencies:
  meta: ^1.9.0
  local:
    path: ../local

dev_dependencies:
  test: ^1.25.0
"""


def test_pubspec_adds_replaces_and_quotes():
    out = cj.pubspec(PUBSPEC, cj.packages_list([
        {"name": "http", "version": "^1.2.0"}, {"name": "meta", "version": "^1.11.0"},
        {"name": "lints", "version": ">=4.0.0 <5.0.0", "dev": True}], r"[a-z_][a-z0-9_]*"))
    assert "  meta: ^1.11.0\n" in out and "  http: ^1.2.0\n" in out
    assert "  lints: '>=4.0.0 <5.0.0'\n" in out and out.index("lints") > out.index("dev_dependencies")
    assert "  local:\n    path: ../local\n" in out, "other entries are kept byte for byte"
    assert out.index("http") < out.index("dev_dependencies"), "runtime packages stay in dependencies"
    with pytest.raises(ValueError, match="non-version entry"):
        cj.pubspec(PUBSPEC, [{"name": "local", "version": "^1.0.0", "dev": False}])
    assert "\ndependencies:\n  http: any\n" in cj.pubspec("name: x\n", [{"name": "http", "version": "", "dev": False}])


def test_package_names_and_versions_are_validated():
    for bad in ([], [{"name": "../x", "version": "1"}], [{"name": "x", "version": "1\n2"}],
                [{"name": "x", "version": "1; rm"}], [{"name": "x", "extra": 1}]):
        with pytest.raises(ValueError):
            cj.packages_list(bad, r"[a-z_][a-z0-9_]*")


PYPROJECT = """[build-system]
requires = ["setuptools"]

[project]
name = "probe"
version = "0.0.0"
dependencies = [
    "requests[socks]>=2.0",  # a comment ] with a bracket
    "attrs",
]

[tool.x]
y = 1
"""


def test_pyproject_round_trips_with_brackets_comments_and_dev():
    pk = cj.packages_list([{"name": "requests", "version": ">=2.31"}, {"name": "rich", "version": ""},
                           {"name": "pytest", "version": ">=8", "dev": True}], cj.re.compile(r".+").pattern)
    data = tomllib.loads(cj.pyproject(PYPROJECT, pk))
    assert data["project"]["dependencies"] == ["requests>=2.31", "attrs", "rich"]
    assert data["project"]["optional-dependencies"]["dev"] == ["pytest>=8"]
    assert data["tool"]["x"] == {"y": 1}
    bare = tomllib.loads(cj.pyproject('[project]\nname = "p"\n', pk[:1]))
    assert bare["project"]["dependencies"] == ["requests>=2.31"]
    assert cj.requirements("attrs\n# c\nRequests==1\n", pk[:2]) == "attrs\n# c\nrequests>=2.31\nrich\n"


def test_python_and_dart_packages_jobs_edit_the_manifest(tmp_path):
    (tmp_path / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")
    result = unsigned("python").call("packages", project=str(tmp_path),
                                     packages=[{"name": "rich", "version": ">=13"}])
    assert result["manifest"] == "pyproject.toml" and result["changed"]
    assert "rich>=13" in tomllib.loads((tmp_path / "pyproject.toml").read_text())["project"]["dependencies"]
    planned = unsigned("python").call("packages", project=str(tmp_path), apply=False,
                                      packages=[{"name": "attrs", "version": "==23.1"}])
    assert planned["changed"] and not planned["applied"]
    assert "attrs==23.1" not in (tmp_path / "pyproject.toml").read_text(), "apply=false plans only"
    dart = tmp_path / "dart"
    dart.mkdir()
    (dart / "pubspec.yaml").write_text(PUBSPEC, encoding="utf-8")
    unsigned("dart").call("packages", project=str(dart), packages=[{"name": "http", "version": "^1.2.0"}])
    assert "  http: ^1.2.0\n" in (dart / "pubspec.yaml").read_text()


def test_detect_reports_the_optional_jobs(tmp_path):
    (tmp_path / "pubspec.yaml").write_text("name: x\n")
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "x"\n')
    for language in ("dart", "python"):
        result = unsigned(language).call("detect", project=str(tmp_path))
        assert result["detected"] and set(result["jobs"]) == set(adapters.OPTIONAL)


# --- assets -----------------------------------------------------------------------------------

def test_assets_place_verify_and_refuse(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    source = tmp_path / "flip.wav"
    source.write_bytes(b"RIFF fake audio")
    sha = hashlib.sha256(source.read_bytes()).hexdigest()
    item = {"path": "assets/sounds/flip.wav", "source": str(source), "sha256": sha}
    first = unsigned("python").call("assets", project=str(project), assets=[item])
    assert first["assets"] == [{"path": item["path"], "sha256": sha, "placed": True, "verified": True}]
    assert (project / item["path"]).read_bytes() == source.read_bytes()
    again = unsigned("dart").call("assets", project=str(project), assets=[item])
    assert again["assets"][0]["placed"] is False, "an identical file is verified, not rewritten"
    with pytest.raises(ValueError, match="does not match"):
        cj.assets(project, [dict(item, sha256="0" * 64)])
    with pytest.raises(ValueError, match="relative"):
        cj.assets(project, [dict(item, path="../escape.wav")])
    assert not (tmp_path / "escape.wav").exists()


# --- migrate ----------------------------------------------------------------------------------

MIGRATE_PY = """import json, sys
save = json.load(open(sys.argv[1], encoding="utf-8"))
assert save["schemaVersion"] == 7
save["schemaVersion"] = 8
save["migratedFrom"] = 7
print(json.dumps(save))
"""


def saves():
    return sorted(str(p) for p in (GOBLIN / "saves").iterdir())


def fixture_hashes():
    return {p: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in saves()}


def test_migrate_returns_before_and_after_and_keeps_old_fixtures(tmp_path):
    (tmp_path / "tool").mkdir()
    (tmp_path / "tool/migrate.py").write_text(MIGRATE_PY)
    before = fixture_hashes()
    result = cj.migrate(tmp_path, {"from": 7, "to": 8, "runner": "tool/migrate.py", "fixtures": saves()},
                        lambda runner, path: [sys.executable, "-B", runner, path])
    assert [c["exit"] for c in result["cases"]] == [0, 0]
    for case in result["cases"]:
        assert case["before_json"]["schemaVersion"] == 7 and case["after_json"]["schemaVersion"] == 8
        assert {k: v for k, v in case["after_json"].items() if k not in {"schemaVersion", "migratedFrom"}} == \
               {k: v for k, v in case["before_json"].items() if k != "schemaVersion"}
    assert fixture_hashes() == before, "old fixtures are never modified"
    with pytest.raises(ValueError, match="differ"):
        cj.migrate(tmp_path, {"from": 7, "to": 7, "runner": "tool/migrate.py", "fixtures": saves()}, None)
    with pytest.raises(ValueError, match="runner not found"):
        cj.migrate(tmp_path, {"from": 7, "to": 8, "runner": "tool/none.py", "fixtures": saves()}, None)


def test_dart_adapter_migrates_the_goblin_saves(tmp_path):
    if not DART:
        pytest.skip("Dart SDK required")
    project = tmp_path / "goblin_copy"
    (project / "tool").mkdir(parents=True)
    (project / "pubspec.yaml").write_text("name: goblin_copy\npublish_to: none\nenvironment:\n  sdk: ^3.5.0\n")
    (project / "tool/migrate_save.dart").write_text(
        "import 'dart:convert';\nimport 'dart:io';\n"
        "void main(List<String> args) {\n"
        "  final save = jsonDecode(File(args.single).readAsStringSync()) as Map<String, dynamic>;\n"
        "  if (save['schemaVersion'] != 7) { stderr.writeln('not v7'); exit(3); }\n"
        "  save['schemaVersion'] = 8;\n  stdout.write(jsonEncode(save));\n}\n")
    dart = unsigned("dart")
    dart.call("setup", project=str(project))
    before = fixture_hashes()
    jobs, problems = change_spec.read((GOBLIN / "migration.md").read_text(), GOBLIN)
    assert not problems, problems
    request = jobs["migrate"]
    result = dart.call("migrate", project=str(project), **request)
    assert len(result["cases"]) == 2 and all(c["exit"] == 0 for c in result["cases"]), result
    assert all(c["after_json"]["schemaVersion"] == 8 for c in result["cases"])
    assert result["cases"][1]["after_json"]["pendingWager"] == result["cases"][1]["before_json"]["pendingWager"]
    assert fixture_hashes() == before


# --- spec sections ----------------------------------------------------------------------------

def test_spec_sections_read_and_refuse(tmp_path):
    (tmp_path / "files").mkdir()
    (tmp_path / "files/a.png").write_bytes(b"png")
    sha = hashlib.sha256(b"png").hexdigest()
    shutil.copytree(GOBLIN / "saves", tmp_path / "saves")
    text = ("## Packages\n- `http` `^1.2.0`\n- `test` `^1.25.0` dev\n\n"
            f"## Assets\n- `assets/a.png` from `files/a.png` sha256 `{sha}`\n\n"
            "## Migration\n- from `7`\n- to `8`\n- fixtures `saves`\n- runner `tool/migrate_save.dart`\n")
    jobs, problems = change_spec.read(text, tmp_path)
    assert problems == []
    assert jobs["packages"]["packages"][1] == {"name": "test", "version": "^1.25.0", "dev": True}
    assert jobs["assets"]["assets"][0]["path"] == "assets/a.png"
    assert len(jobs["migrate"]["fixtures"]) == 2 and jobs["migrate"]["from"] == "7"
    bad = ("## Packages\n- http ^1\n\n## Assets\n- `../x` from `files/a.png` sha256 `" + "0" * 64 + "`\n"
           f"- `a.png` from `files/a.png` sha256 `{'1' * 64}`\n\n"
           "## Migration\n- from `7`\n- to `7`\n- fixtures `missing`\n")
    found = change_spec.problems(bad, tmp_path)
    for expected in ("## Packages line 2", "## Assets line 5", "does not match its sha256",
                     "missing - runner", "from and to must differ", "fixtures missing not found"):
        assert any(expected in p for p in found), (expected, found)
    assert change_spec.problems("## Contract\n- x\n", tmp_path) == [], "specs without the sections are unchanged"


def test_spec_check_reports_section_problems(tmp_path):
    spec = tmp_path / "spec.md"
    spec.write_text("# x\n\n## Migration\n- from `7`\n", encoding="utf-8")
    found = spec_check.problems(spec)
    assert "## Migration is missing - to `...`" in found and "## Migration names no old fixtures" in found


# --- toolchain (item 2) -----------------------------------------------------------------------

class Stub:
    def __init__(self, missing=()):
        self.calls, self.missing = [], set(missing)

    def __call__(self, argv, **kwargs):
        self.calls.append(list(argv))
        code = 1 if any(Path(argv[0]).stem in self.missing or a in self.missing for a in argv[:5]) else 0
        if argv[0] == "wsl.exe" and "--version" not in argv:
            code = 0  # the install itself
        return subprocess.CompletedProcess(argv, code, "stub out", "")


def manifest(tmp_path, extra=""):
    root = tmp_path / "lang"
    root.mkdir(exist_ok=True)
    (root / "adapter.toml").write_text(
        'version = 1\n[commands]\n[toolchain]\ntool = "dotnet"\nversion = "8.0"\n'
        'check = ["dotnet", "--version"]\ncache_dir = ".nuget"\n' + extra, encoding="utf-8")
    return root


def test_bundled_toolchain_tables_are_valid():
    for language in ("dart", "python"):
        table = toolchain.read(HERE / "adapters" / language)
        assert table["tool"] and table["version"] and set(table["install"]) == {"gan-lab"}


def test_windows_reports_missing_and_never_installs(tmp_path):
    root = manifest(tmp_path, '[toolchain.install]\ngan-lab = ["bash", "-lc", "install dotnet"]\n')
    stub = Stub(missing={"dotnet"})
    out = toolchain.provision(root, platform="windows", runner=stub, install=True,
                              isolation=lambda: pytest.fail("Windows never reaches an install"))
    assert out["missing"] == ["dotnet"] and not out["installed"]
    assert "nothing was installed" in out["message"] and "wsl.exe -d gan-lab --exec bash" in out["message"]
    assert stub.calls == [[stub.calls[0][0], "--version"]], "only the check ran"


def test_gan_lab_installs_only_after_isolation(tmp_path):
    root = manifest(tmp_path, '[toolchain.install]\ngan-lab = ["bash", "-lc", "install dotnet"]\n')
    stub = Stub(missing={"dotnet"})
    with pytest.raises(RuntimeError, match="not isolated"):
        toolchain.provision(root, platform="gan-lab", runner=stub, install=True, isolation=lambda: "interop on")
    assert all("install dotnet" not in c for c in stub.calls)
    stub = Stub(missing={"dotnet"})
    out = toolchain.provision(root, platform="gan-lab", runner=stub, install=True, isolation=lambda: "")
    assert stub.calls[0] == ["wsl.exe", "-d", "gan-lab", "--exec", "dotnet", "--version"]
    assert stub.calls[1] == ["wsl.exe", "-d", "gan-lab", "--exec", "bash", "-lc", "install dotnet"]
    assert out["installed"]
    planned = toolchain.provision(root, platform="gan-lab", runner=Stub(missing={"dotnet"}))
    assert not planned["installed"], "install=False only plans"


def test_windows_install_keys_and_bad_tables_are_refused(tmp_path):
    with pytest.raises(ValueError, match="only gan-lab"):
        toolchain.read(manifest(tmp_path, '[toolchain.install]\nwindows = ["winget", "install", "dotnet"]\n'))
    root = tmp_path / "bad"
    root.mkdir()
    (root / "adapter.toml").write_text('[toolchain]\ntool = "x"\nversion = "1"\ncheck = ["x"]\ncache_dir = "../up"\n')
    with pytest.raises(ValueError, match="project-relative"):
        toolchain.read(root)


def test_setup_runs_project_setup_only_when_toolchain_present(tmp_path):
    root = manifest(tmp_path)
    seen = []

    class Fake:
        def __init__(self):
            self.root = root

        def call(self, job, **request):
            seen.append(job)
            return {"argv": ["x"], "output": "local"}

    missing = toolchain.setup(Fake(), tmp_path, platform="windows", runner=Stub(missing={"dotnet"}))
    assert missing["setup"] is None and not seen
    present = toolchain.setup(Fake(), tmp_path, platform="windows", runner=Stub())
    assert present["setup"]["output"] == "local" and seen == ["setup"]


def test_gan_toolchain_step_reports_on_windows_and_sets_up_only_on_yes(tmp_path):
    """gan.sh <target>'s toolchain step: admitted adapters only, Python left to the venv step,
    a missing toolchain only reported, project-local setup only on a yes."""
    import io
    import gan
    coverage = {"codebase": [{"name": "t", "root": str(tmp_path)}]}
    seen = []

    class Fake:
        def __init__(self, language, detected):
            self.root, self.language, self.detected = tmp_path / language, language, detected

        def call(self, job, **request):
            seen.append((self.language, job))
            return {"detected": self.detected} if job == "detect" else {"output": "local"}

    def load(language):
        if language == "rust":
            raise ValueError("unsigned or changed adapter refused for real runs")
        return Fake(language, language != "typescript")

    def provision(root, missing=False):
        return {"message": "stub", "missing": ["dotnet"] if root.name == "csharp" else [], "installed": False}

    out = gan.toolchain_step("t", coverage, stdin=io.StringIO("y\n"), load=load, provision=provision,
                             languages=["python", "rust", "typescript", "csharp", "dart"])
    assert set(out) == {"csharp", "dart"}, "python skipped, rust unsigned, typescript not detected"
    assert out["csharp"]["setup"] is None, "missing toolchain: reported, no setup"
    assert out["dart"]["setup"] == {"output": "local"}
    assert ("csharp", "setup") not in seen and ("python", "detect") not in seen
    seen.clear()
    out = gan.toolchain_step("t", coverage, stdin=io.StringIO("n\n"), load=load, provision=provision,
                             languages=["dart"])
    assert out["dart"]["setup"] is None and seen == [("dart", "detect")]
