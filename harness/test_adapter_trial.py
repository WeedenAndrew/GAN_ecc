"""Exercise unsigned admission and the feature loop with local subprocess stubs."""
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

import adapter_grade
import adapters
import classify
import mutation
import rounds


COMMAND = """
import json
from pathlib import Path
import sys

job = sys.argv[1]
request = json.load(sys.stdin)
project = Path(request["project"])
impl = project / "lib/feature.fake"
test = project / "tests/feature.spec"
with Path(__file__).with_name("probe-runs").joinpath("jobs").open("a") as log:
    print(job, file=log)
if job == "setup":
    assert impl.read_text() == ""
    assert (project / "project.fake").read_text() == "fixture"
    assert not test.exists()
    answer = {}
elif job in {"compile", "check"}:
    assert request["files"] == ["lib/feature.fake", "tests/feature.spec"]
    errors = []
    for side, file in [("builder", impl), ("tester", test)]:
        if file.read_text().startswith("invalid"):
            errors.append(dict(kind="CONTRACT", blame=side, line=1,
                               file=file.relative_to(project).as_posix(), message=file.read_text()))
    answer = {"errors": errors, "ok": not errors}
elif job == "test":
    assert request["ids"] == ["tests/feature.spec"]
    assert test.read_text().strip() == "private tester source"
    failure = ('<failure type="BEHAVIOUR" message="assertion">private tester source</failure>'
               if impl.read_text().startswith("broken") else "")
    answer = {"junit": '<testsuite><testcase name="common_case"/><testcase name="edge_case">'
              + failure + '</testcase></testsuite>'}
elif job == "mutants":
    assert request["file"] == "lib/feature.fake"
    answer = {"mutants": [{"source": "broken", "what": "expected change"},
                          {"source": "same", "what": "equivalent"},
                          {"source": "invalid", "what": "uncompilable"}]}
else:
    raise AssertionError(job)
print(json.dumps(answer))
"""

SPEC = """# Synthetic feature

## Language
fake

## Resources
none

## Contract
- **Public** feature
"""


@pytest.fixture
def trial(tmp_path, monkeypatch):
    here = tmp_path / "harness"
    root = here / "adapters" / "fake"
    root.mkdir(parents=True)
    (root / "probe-runs").mkdir()
    (root / "command.py").write_text(COMMAND, encoding="utf-8")
    commands = "\n".join(f'{job} = ["{{python}}", "{{adapter}}/command.py", "{job}"]'
                         for job in sorted(adapters.REQUIRED))
    (root / "adapter.toml").write_text(
        f'version = 1\nstatus = "probed, unsigned"\n[commands]\n{commands}\n'
        '[gan]\nname = "Fixture Language"\nimplementation = "lib/feature.fake"\n'
        'test = "tests/feature.spec"\ntest_instruction = "Use fixture assertions."\n'
        '[gan.files]\n"project.fake" = "fixture"\n', encoding="utf-8")
    spec = here / "specs" / "trial-fixture" / "spec.md"
    spec.parent.mkdir(parents=True)
    spec.write_text(SPEC, encoding="utf-8")
    monkeypatch.setattr(adapter_grade, "HERE", here)
    monkeypatch.setattr(adapters, "HERE", root.parent)
    monkeypatch.setenv("GAN_ADAPTER_TRIAL", "1")
    return spec, root


def git_bash():
    if os.name == "nt":
        return str(Path(os.environ["ProgramFiles"]) / "Git" / "bin" / "bash.exe")
    return shutil.which("bash")


def bash_arg(path):
    return '"' + Path(path).as_posix() + '"'


def test_unsigned_stub_rounds_and_quest(trial, tmp_path, monkeypatch, capsys):
    spec, root = trial
    run = spec.parent / "run"
    agent = tmp_path / "stub.py"
    calls = tmp_path / "calls.txt"
    agent.write_text(f"""
from pathlib import Path
import sys
role = sys.argv[1]
run = Path({str(run)!r})
prompt = sys.stdin.read()
assert "Fixture Language" in prompt
assert not any(run.rglob("feature.spec"))
if role == "tester":
    assert "private builder source" not in prompt
    assert "tests/feature.spec" in prompt
    print("private tester source")
else:
    assert "private tester source" not in prompt
    assert "lib/feature.fake" in prompt or "edge_case" in prompt
    print("private builder source" if "edge_case" in prompt else "broken private builder source")
with Path({str(calls)!r}).open("a") as log:
    print(role, file=log)
""", encoding="utf-8")
    for role in ("tester", "builder"):
        monkeypatch.setenv(f"GAN_{role.upper()}_CMD",
                           f"{bash_arg(sys.executable)} {bash_arg(agent)} {role}")
    monkeypatch.setenv("GAN_BASH", git_bash())
    monkeypatch.setenv("GAN_STATE_DIR", str(tmp_path / "state"))
    saved = {}
    monkeypatch.setattr(rounds.STORE, "put", lambda _, rnd, record: saved.update({rnd: record}))
    monkeypatch.delenv("GAN_REVIEWER_CMD", raising=False)
    monkeypatch.delenv("GAN_SCANNERS", raising=False)
    monkeypatch.setattr(sys, "stdin", io.StringIO("y\n"))
    monkeypatch.setattr(rounds, "FEATURE", None)
    monkeypatch.setattr(rounds, "LANG", "python")

    assert rounds.main([str(spec.parent)]) == 0
    sha = adapters.digest(root)
    assert f"TRIAL (unsigned adapter fake {sha})" in capsys.readouterr().out
    assert calls.read_text().splitlines() == ["tester", "builder", "builder"]
    assert (root / "probe-runs" / "jobs").read_text().splitlines() == [
        "setup", "compile", "check", "test", "setup", "compile", "check", "test"]
    for name in ("rounds.json", "preflight.json"):
        record = json.loads((run / name).read_text())
        assert record["trial"] is True
        assert record["adapter_sha256"] == sha
        assert record["adapter_status"] == "probed, unsigned"
        assert record["adapter_language"] == "fake"
    summary = json.loads((run / "rounds.json").read_text())
    assert summary["verdict"] == "PASS"
    assert summary["frozen"] == ["common_case", "edge_case"]
    assert set(saved) == {1}
    assert "private tester source" not in json.dumps(saved)
    measured = mutation.measure(spec, run)
    assert (measured.planted, measured.killed, measured.tests) == (2, 1, 2)
    assert measured.survivors == ["equivalent"]

    monkeypatch.delenv("GAN_ADAPTER_TRIAL")
    quest = subprocess.run([git_bash(), str(rounds.HERE / "quest.sh"),
                            "--run-dir", str(run), "--spec", str(spec),
                            "--dry-run", "--no-selfcheck", "--no-publish"],
                           capture_output=True, text=True, encoding="utf-8")
    assert quest.returncode == 1
    assert "trial runs cannot be published" in quest.stdout


def test_refuses_unsigned_outside_trial_or_without_switch(trial, monkeypatch, capsys):
    spec, root = trial
    for outside in (spec.parent.parent / "regular" / "spec.md",
                    spec.parent / "nested" / "spec.md"):
        outside.parent.mkdir(parents=True)
        outside.write_text(SPEC, encoding="utf-8")
        assert adapter_grade.main(["preflight", str(outside)]) == 2
        assert "requires a spec directly under harness/specs/trial-*" in capsys.readouterr().err
    monkeypatch.delenv("GAN_ADAPTER_TRIAL")
    assert adapter_grade.main(["preflight", str(spec)]) == 2
    assert "unsigned or changed adapter refused" in capsys.readouterr().err
    assert not (spec.parent / "run").exists()
    assert not (root / "probe-runs" / "jobs").exists()


@pytest.mark.parametrize(("tests", "impl", "blame"), [
    ("invalid tests", "good", "tester"),
    ("invalid tests", "invalid impl", "builder"),
])
def test_compile_contract_blame(trial, tmp_path, tests, impl, blame):
    spec, root = trial
    feature = adapter_grade.open_feature(spec)
    report, diagnostics = adapter_grade.grade(feature, tmp_path / "grade", tests, impl)
    assert {row["blame"] for row in diagnostics} == {blame}
    assert classify.classify(report).contract == [(f"{blame}-compile-1", "CompileError")]
    assert (root / "probe-runs" / "jobs").read_text().splitlines() == ["setup", "compile", "check"]
