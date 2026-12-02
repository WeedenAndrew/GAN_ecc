"""Adapter admission by signature (universal-language-adapter plan, item 1); no models, no GAN rounds."""
from pathlib import Path
import shutil

import pytest

import adapters
from adapters import probe

HERE = Path(__file__).resolve().parent


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A private adapters home holding a copy of the Python adapter and an empty ledger."""
    root = tmp_path / "adapters"
    shutil.copytree(HERE / "adapters/python", root / "copy",
                    ignore=shutil.ignore_patterns("__pycache__", "probe-runs"))
    monkeypatch.setattr(adapters, "HERE", root)
    return root


def sign(home, language):
    sha = adapters.digest(home / language)
    with open(home / adapters.LEDGER, "a", encoding="utf-8") as f:
        f.write(f"{sha}  {language}  2026-12-01 23:00 (test)\n")
    return sha


def test_unsigned_adapter_is_refused_for_real_runs(home):
    with pytest.raises(ValueError, match="unsigned or changed adapter refused"):
        adapters.load("copy")


def test_signed_adapter_loads_and_ledger_is_per_language(home):
    sha = sign(home, "copy")
    assert adapters.load("copy").root == (home / "copy").resolve()
    shutil.copytree(home / "copy", home / "other")
    assert adapters.digest(home / "other") == sha, "the hash covers contents, not the directory name"
    with pytest.raises(ValueError, match="unsigned"):
        adapters.load("other")  # a hash signed for one language does not admit another


@pytest.mark.parametrize("name", ["index.py", "adapter.toml", "command.py", "__init__.py"])
def test_one_byte_change_un_admits(home, name):
    sign(home, "copy")
    adapters.load("copy")
    path = home / "copy" / name
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="unsigned or changed"):
        adapters.load("copy")


def test_evidence_and_fixture_are_not_hashed(home):
    sha = sign(home, "copy")
    (home / "copy/probe.json").write_text("{}", encoding="utf-8")
    (home / "copy/probe-runs/x").mkdir(parents=True)
    (home / "copy/probe-runs/x/probe.txt").write_text("PASS detect\n")
    (home / "copy/attempt-1").mkdir()
    (home / "copy/attempt-1/prompt.txt").write_text("evidence")
    assert adapters.digest(home / "copy") == sha
    adapters.load("copy")


def test_new_code_file_and_named_outside_file_are_hashed(home, tmp_path):
    sha = sign(home, "copy")
    (home / "copy/helper.cjs").write_text("// new code\n")
    assert adapters.digest(home / "copy") != sha, "a new file a command could run changes the hash"
    (home / "copy/helper.cjs").unlink()
    outside = tmp_path / "outside.py"
    outside.write_text("print('{}')\n")
    manifest = home / "copy/adapter.toml"
    manifest.write_text(manifest.read_text().replace(
        '"{adapter}/command.py", "literals"]', '"' + outside.as_posix() + '", "literals"]'))
    names = [n for n, _ in adapters._hashed(home / "copy", adapters._read(home / "copy")[0].commands)]
    assert outside.resolve().as_posix() in names
    before = adapters.digest(home / "copy")
    outside.write_text("print('{ }')\n")
    assert adapters.digest(home / "copy") != before


def test_probe_admits_an_unsigned_candidate(home, tmp_path, monkeypatch):
    monkeypatch.setattr(adapters, "load", lambda *a, **k: pytest.fail("probe must not use the real loader"))
    def command(self, job, **request):
        raise RuntimeError("reached command " + job)
    monkeypatch.setattr(adapters.Adapter, "call", command)
    lines = probe.run(home / "copy", work=tmp_path / "probe")
    assert lines[0] == "FAIL detect: reached command detect", "the unsigned candidate's commands ran"
    assert not any("unsigned" in line for line in lines)


def test_bundled_adapters_are_admitted_grandfathered():
    for language in ("dart", "python"):
        line = adapters.admission(language, adapters.digest(adapters.HERE / language))
        assert line and "grandfathered at universal-adapter build, Andrew 2026-12-01 10:49 PM" in line
        adapters.load(language)
    for language in ("typescript", "rust", "csharp"):
        if (adapters.HERE / language / "adapter.toml").is_file():
            with pytest.raises(ValueError, match="unsigned"):
                adapters.load(language)


def test_only_the_bundled_grandfathered_lines_are_in_the_ledger():
    lines = [line for line in (adapters.HERE / adapters.LEDGER).read_text(encoding="utf-8").splitlines()
             if line.strip() and not line.startswith("#")]
    assert sorted(line.split()[1] for line in lines) == ["dart", "python"]
