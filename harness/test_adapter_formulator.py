"""Real contract probes and canned research/writer calls; no model calls."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

import adapters
from adapters import formulate, probe

HERE = Path(__file__).resolve().parent
FAILURE = "FAIL slice: rings=1 must include exact known seed and caller spans"


@pytest.fixture(scope="module", params=["dart", "python"])
def real_probe(request, tmp_path_factory):
    root = tmp_path_factory.mktemp("formulator-" + request.param)
    result = subprocess.run([sys.executable, str(HERE / "adapters/probe.py"),
                             str(HERE / "adapters" / request.param), "--work", str(root / "probe")],
                            capture_output=True, text=True, encoding="utf-8", timeout=1200)
    assert result.returncode == 0, result.stdout + result.stderr
    lines = result.stdout.splitlines()
    return request.param, lines, root / "probe"


def test_bundled_adapter_probe(real_probe):
    language, lines, work = real_probe
    assert len(lines) == len(probe.JOBS), "every contract job gets a verdict"
    assert all(line.startswith("PASS ") for line in lines), language + "\n" + "\n".join(lines)
    assert (work / "probe.txt").read_text().splitlines() == lines, "probe evidence is retained"
    assert "PASS mutants: 2 distinct mutants compile" in lines, "two changed sources compile"


def test_broken_copy_names_the_failed_command(tmp_path):
    root = tmp_path / "broken"
    root.mkdir()
    original = HERE / "adapters/python"
    manifest = (original / "adapter.toml").read_text().replace(
        "{adapter}/command.py", (original / "command.py").as_posix())
    old = next(line for line in manifest.splitlines() if line.startswith("slice ="))
    manifest = manifest.replace(old, "slice = " + json.dumps(
        ["{python}", "-c", 'print(\'{"spans": []}\')']))
    (root / "adapter.toml").write_text(manifest)
    (root / "probe.json").write_bytes((original / "probe.json").read_bytes())
    result = subprocess.run([sys.executable, str(HERE / "adapters/probe.py"),
                             str(root), "--work", str(tmp_path / "probe")],
                            capture_output=True, text=True, encoding="utf-8", timeout=1200)
    assert result.returncode == 1, "a broken adapter must fail the CLI gate: " + result.stderr
    lines = result.stdout.splitlines()
    assert sum(line.startswith("FAIL ") for line in lines) == 1, "\n".join(lines)
    assert next(line for line in lines if line.startswith("FAIL ")) == (
        "FAIL slice: rings=0 must include the exact seed span without its caller"
    ), "a broken command has a clear tooling failure"


def test_fixture_escape_is_refused_before_commands(tmp_path, monkeypatch):
    root = tmp_path / "broken"
    root.mkdir()
    shutil.copyfile(HERE / "adapters/python/adapter.toml", root / "adapter.toml")
    value = json.loads((HERE / "adapters/python/probe.json").read_text())
    value["files"]["../escape"] = "outside"
    (root / "probe.json").write_text(json.dumps(value))
    monkeypatch.setattr(adapters.Adapter, "call", lambda *a, **k: pytest.fail("no command may run"))
    lines = probe.run(root, work=tmp_path / "probe")
    assert all(line.startswith("FAIL ") and "relative file path" in line for line in lines), "invalid fixture paths fail before execution"
    assert not (tmp_path / "escape").exists(), "fixture paths cannot escape"


@pytest.fixture
def writer(tmp_path, monkeypatch):
    home = tmp_path / "adapters"
    home.mkdir()
    for name in ("README.md", "research-question.md"):
        shutil.copyfile(HERE / "adapters" / name, home / name)
    existing = home / "existing"
    existing.mkdir()
    (existing / "sentinel").write_text("unchanged")
    monkeypatch.setattr(formulate, "HERE", home)
    research = tmp_path / "map.md"
    research.write_text("# Canned public-doc ledger\n"
                        "[Python docs](https://docs.python.org/3/library/ast.html)\n"
                        "Canned adapter facts, independent of any project.\n")
    cases = tmp_path / "canned"
    cases.mkdir()
    log = tmp_path / "prompts.log"
    monkeypatch.setenv("STUB_LOG", str(log))
    monkeypatch.delenv("STUB_FORMAT", raising=False)
    monkeypatch.setattr(formulate.sealed, "agent_env", lambda: dict(os.environ))
    manifest = "version = 1\n[commands]\n" + "\n".join(
        job + " = " + json.dumps(["{python}", "{adapter}/command.py", job])
        for job in probe.JOBS) + "\n"
    draft = {"files": {"adapter.toml": manifest, "command.py": "# canned writer\n",
                       "probe.json": (HERE / "adapters/python/probe.json").read_text()}}
    for number in (1, 2, 3):
        (cases / f"builder_{number}.py").write_text(json.dumps(draft))
    command = [sys.executable, str(HERE / "stub_agent.py"), "builder", str(cases)]
    return home, research, cases, log, command, draft


def test_question_is_local_and_lists_every_contract_job(writer):
    home, _, _, _, _, _ = writer
    assert formulate.main(["example"]) == 8, "research pending is explicit"
    path = home / "example/research-question.md"
    question = path.read_text()
    assert all("- " + job + ":" in question for job in probe.JOBS), "research covers the contract"
    assert "Context7" in question and "research/run.sh" in question and "trail: no" in question, "question uses the research runner"
    assert "@LANG@" not in question and "@CONTRACT@" not in question, "question is rendered"
    assert formulate.prepare("example") == path.parent, "a prepared question can resume"
    assert not (home / "example/adapter.toml").exists(), "a question cannot publish an adapter"


def test_one_retry_has_exact_failure_and_publishes_unsigned(writer, monkeypatch):
    home, research, _, log, command, draft = writer
    seen = []
    def gate(root, *, work):
        seen.append(root)
        assert adapters._read(root)[0].commands, "candidate has the full JSON contract"
        text = (root / "adapter.toml").read_text()
        assert text.startswith('status = "draft, unsigned"\n'), "draft is never signed"
        return [FAILURE if job == "slice" and len(seen) == 1 else "PASS " + job
                for job in probe.JOBS]
    monkeypatch.setattr(probe, "run", gate)
    root = formulate.generate("example", research, command)
    assert len(seen) == 2, "exactly one retry is permitted"
    prompt = (root / "attempt-2/prompt.txt").read_text()
    assert "\nEXACT PREVIOUS PROBE FAILURE:\n" + FAILURE in prompt, "failure crosses unchanged"
    assert research.read_text() in prompt, "writer receives the returned map"
    assert log.read_text().count("===== builder round") == 2, "only canned agents ran"
    assert (root / "adapter.toml").read_text().startswith('status = "probed, unsigned"\n'), "successful probes stay unsigned"
    assert "signature" not in (root / "adapter.toml").read_text(), "tooling never signs"
    assert (root / "command.py").read_text() == draft["files"]["command.py"], "publication retains the draft bytes"
    assert (home / "existing/sentinel").read_text() == "unchanged", "other adapters stay untouched"
    monkeypatch.setattr(adapters, "HERE", home)
    with pytest.raises(ValueError, match="unsigned"):
        adapters.load("example")


def test_second_failure_stops_without_publishing_or_restarting(writer, monkeypatch):
    home, research, _, log, command, _ = writer
    monkeypatch.setattr(probe, "run", lambda *a, **k: [
        FAILURE if job == "slice" else "PASS " + job for job in probe.JOBS])
    with pytest.raises(ValueError, match="both drafts"):
        formulate.generate("example", research, command)
    root = home / "example"
    assert not (root / "adapter.toml").exists(), "a failed gate cannot publish"
    assert log.read_text().count("===== builder round") == 2, "there is no third call"
    assert not (root / "attempt-3").exists(), "there is no third attempt"
    with pytest.raises(ValueError, match="already contains"):
        formulate.generate("example", research, command)
    assert log.read_text().count("===== builder round") == 2, "restart cannot bypass the retry bound"


@pytest.mark.parametrize("name", ["../escape", "/escape", "C:/escape", "a\\escape",
                                  "attempt-1/escape", "research-map.md"])
def test_writer_paths_cannot_escape_or_replace_evidence(writer, name):
    _, _, _, _, _, draft = writer
    draft["files"][name] = "not allowed"
    with pytest.raises(ValueError):
        formulate.bundle(json.dumps(draft))


def test_writer_cannot_sign_and_unsigned_cannot_load(writer, monkeypatch):
    home, _, _, _, _, draft = writer
    draft["files"]["adapter.toml"] = 'signature = "invented"\n' + draft["files"]["adapter.toml"]
    with pytest.raises(ValueError, match="cannot sign"):
        formulate.bundle(json.dumps(draft))
    root = home / "custom"
    root.mkdir()
    for text in ('status = "probed, unsigned"\n', 'signature = "invented"\n', ""):
        (root / "adapter.toml").write_text(text + draft["files"]["adapter.toml"].split("\n", 1)[1])
        monkeypatch.setattr(adapters, "HERE", home)
        with pytest.raises(ValueError, match="unsigned"):
            adapters.load("custom")


def test_research_sources_required_before_writer_or_files(writer):
    home, research, _, log, command, _ = writer
    research.write_text("No cited language facts.")
    with pytest.raises(ValueError, match="source links"):
        formulate.generate("example", research, command)
    assert not log.exists() and not (home / "example").exists(), "missing evidence starts nothing"


def test_existing_adapter_and_bad_language_are_never_changed(writer):
    home, _, _, _, _, _ = writer
    with pytest.raises(ValueError, match="already contains"):
        formulate.prepare("existing")
    with pytest.raises(ValueError, match="language"):
        formulate.prepare("../escape")
    assert (home / "existing/sentinel").read_text() == "unchanged", "preexisting files remain unchanged"


def test_json_agent_output_works_without_retry(writer, monkeypatch):
    home, research, _, log, command, _ = writer
    monkeypatch.setenv("STUB_FORMAT", "json")
    command.append("")  # Tool-disabled writers use an empty argv value.
    monkeypatch.setattr(probe, "run", lambda *a, **k: ["PASS " + job for job in probe.JOBS])
    root = formulate.generate("example", research, command)
    assert root == home / "example", "CLI JSON envelopes are unwrapped"
    assert not (root / "attempt-2").exists(), "a passing first probe needs no retry"
    assert json.loads((root / "attempt-1/usage.json").read_text())["output_tokens"] > 0, "writer usage is retained"


def test_canned_draft_passes_the_real_probe_before_publication(writer):
    home, research, cases, log, command, draft = writer
    # Reuse the bundled implementation so this tests the complete writer/gate
    # boundary without inventing a fake compiler or calling a model.
    implementation = (HERE / "adapters/python/command.py").as_posix()
    draft["files"]["command.py"] = (
        "import runpy\nrunpy.run_path(" + repr(implementation) + ", run_name='__main__')\n")
    (cases / "builder_1.py").write_text(json.dumps(draft))
    root = formulate.generate("example", research, command)
    lines = (root / "attempt-1/probe.txt").read_text().splitlines()
    assert all(line.startswith("PASS ") for line in lines), "the real gate accepts the canned draft"
    assert root == home / "example", "publication stays within the new language"
    assert (root / "adapter.toml").read_text().startswith('status = "probed, unsigned"\n'), "publication remains unsigned"
    assert log.read_text().count("===== builder round") == 1, "one successful canned call suffices"
