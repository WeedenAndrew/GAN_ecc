"""Small offline runs exercise the scorer without research or model calls."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "quality" / "score.py"
spec = importlib.util.spec_from_file_location("quality_score", SCRIPT)
scorer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scorer)


@pytest.fixture
def fixture(tmp_path):
    run, case = tmp_path / "run", tmp_path / "case"
    run.mkdir()
    case.mkdir()
    (case / "question.md").write_text("Original question\n", encoding="utf-8")
    (case / "facts.tsv").write_text(
        "id\tkind\tpattern\tnote\n"
        "f1\tfact\tALPHA|beta\tcase insensitive regex\n"
        "f2\tfact\tmissing\tabsent\n"
        "r1\tread\texample.org/docs\tprefix\n"
        "r2\tread\thttps://example.org/paper\tcompleted MCP\n"
        "r3\tread\texample.org/no\tno successful read\n"
        "b1\tban\tFORBIDDEN\tcase insensitive ban\n", encoding="utf-8")
    (run / "map.md").write_text(
        "alpha forbidden [unverified] [UNVERIFIED]\n"
        "| question | asks | answered by |\n| 9 | outside | fake |\n"
        "## COVERAGE\n| section | file | heading | chars | read by |\n"
        "| F1 | file | heading | 2 | worker |\n"
        "| question | asks | answered by |\n|---:|---|---|\n"
        "| 1 | first | Worker A |\n| 2 | second |  |\n"
        "## YOUR CALL\n| 3 | outside | fake |\n", encoding="utf-8")
    (run / "sources.tsv").write_text(
        "stage\tkind\tquery or url\n"
        "a\topen\thttps://www.example.org/docs/start\n"
        "a\tmcp\tfetch [completed] https://example.org/paper\n"
        "a\tmcp\tfetch [failed] https://example.org/no\n"
        "a\tsearch\thttps://example.org/no\n"
        "shared\tgroup=url:123\thttps://example.org/no\n"
        "a\tfind\thttps://example.org/no\n"
        "a\topen\thttps://example.org.evil/no\n", encoding="utf-8")
    (run / "run.log").write_text(
        "01:00:00 usage stage=a in=1000000 cached=200000 out=100000\n"
        "01:00:01 usage stage=b in=100000 cached=0 out=10000\n"
        "01:00:02 stage=b cli=codex model=gpt-6.1-sol effort=high rc=0\n"
        "01:00:03 stage=a cli=codex model=gpt-6-astra effort=low rc=0\n"
        "01:00:04 usage total stages=2 in=1100000 cached=200000 out=110000\n",
        encoding="utf-8")
    return run, case


def invoke(fixture, *args):
    run, case = fixture
    return subprocess.run([sys.executable, "-B", str(SCRIPT), str(run), str(case), *args],
                          capture_output=True, text=True)


def test_metrics(fixture):
    run, case = fixture
    original = (case / "question.md").read_bytes()
    proc = invoke(fixture)
    assert proc.returncode == 0, proc.stderr
    assert len(proc.stdout.splitlines()) == 1
    result = json.loads((run / "quality.json").read_text())
    assert result["facts"] == {"found": 1, "total": 2, "ids": ["f1"]}
    assert result["reads"] == {"found": 2, "total": 3, "ids": ["r1", "r2"]}
    assert result["bans"] == {"hit": 1, "total": 1, "ids": ["b1"]}
    assert result["questions"] == {"found": 1, "total": 2}
    assert result["unverified"]["count"] == 2
    assert result["unverified"]["per_1000_chars"] == pytest.approx(
        2000 / len((run / "map.md").read_text()))
    assert result["cost"]["usd"] == pytest.approx(13.5)
    assert result["cost"]["usage_lines"] == 2
    assert (case / "question.md").read_bytes() == original
    assert not (case / "baseline.json").exists()


def test_accept_and_regression(fixture):
    run, case = fixture
    assert invoke(fixture, "--accept").returncode == 0
    baseline = case / "baseline.json"
    assert baseline.read_bytes() == (run / "quality.json").read_bytes()
    old = baseline.read_bytes()
    assert invoke(fixture).returncode == 0
    (run / "map.md").write_text("forbidden\n", encoding="utf-8")
    (run / "sources.tsv").write_text("stage\tkind\tquery or url\n", encoding="utf-8")
    proc = invoke(fixture)
    assert proc.returncode == 1
    for metric in ("facts", "reads", "questions"):
        assert f"REGRESSION {metric}:" in proc.stdout
    assert baseline.read_bytes() == old
    assert invoke(fixture, "--against", str(baseline)).returncode == 1
    assert invoke(fixture, "--accept").returncode == 0
    assert invoke(fixture).returncode == 0


def test_bans_rising(fixture):
    run, _ = fixture
    path = run / "map.md"
    text = path.read_text()
    path.write_text(text.replace("forbidden", "allowed"))
    assert invoke(fixture, "--accept").returncode == 0
    path.write_text(text)
    proc = invoke(fixture)
    assert proc.returncode == 1
    assert "REGRESSION bans: 0 -> 1" in proc.stdout


@pytest.mark.parametrize("replacement", ["unknown-model", "gpt-6-astra-2026-11-26"])
def test_unknown_model(fixture, replacement):
    run, _ = fixture
    path = run / "run.log"
    path.write_text(path.read_text().replace("gpt-6-astra", replacement))
    assert invoke(fixture).returncode == 0
    result = json.loads((run / "quality.json").read_text())
    assert result["cost"]["usd"] is None
    assert result["cost"]["unknown_models"] == [replacement]


@pytest.mark.parametrize("file,content", [
    ("map.md", ""),
    ("run.log", "01:00:00 usage stage=a in=-1 cached=0 out=0\n"),
    ("run.log", "01:00:00 usage stage=a in=1 cached=2 out=0\n"),
    ("sources.tsv", "wrong header\n"),
    ("facts.tsv", "id\tkind\tpattern\tnote\nf\tfact\t[\tbad regex\n"),
    ("facts.tsv", "id\tkind\tpattern\tnote\nf\tother\tx\tbad kind\n"),
    ("baseline.json", "{}"),
])
def test_bad_input(fixture, file, content):
    run, case = fixture
    target = case if file in ("facts.tsv", "baseline.json") else run
    if file == "map.md":
        # Moving simulates missing input without deleting any fixture file.
        (run / file).rename(run / "map.saved")
    else:
        (target / file).write_text(content, encoding="utf-8")
    proc = invoke(fixture)
    assert proc.returncode == 2
    assert "bad input:" in proc.stderr
    assert not (run / "quality.json").exists()


def test_empty_metrics_and_missing_usage(fixture):
    run, _ = fixture
    (run / "map.md").write_text("")
    (run / "run.log").write_text("")
    assert invoke(fixture).returncode == 0
    result = json.loads((run / "quality.json").read_text())
    assert result["questions"] == {"found": 0, "total": 0}
    assert result["unverified"]["per_1000_chars"] == 0
    assert result["cost"]["usd"] is None


def test_repeated_stage_models(fixture):
    run, _ = fixture
    (run / "run.log").write_text(
        "usage stage=a in=1000000 cached=0 out=0\n"
        "stage=a model=gpt-6-luna\n"
        "usage stage=a in=1000000 cached=0 out=0\n"
        "stage=a model=gpt-6.1-sol\n")
    assert invoke(fixture).returncode == 0
    assert json.loads((run / "quality.json").read_text())["cost"]["usd"] == pytest.approx(2.1)


def test_missing_stage_model(fixture):
    run, _ = fixture
    (run / "run.log").write_text("usage stage=a in=1 cached=0 out=0\n")
    assert invoke(fixture).returncode == 0
    result = json.loads((run / "quality.json").read_text())
    assert result["cost"]["usd"] is None
    assert result["cost"]["unknown_models"] == ["<missing>"]


def test_cli_bad_arguments(fixture):
    assert invoke(fixture, "--unknown").returncode == 2
    assert invoke(fixture, "--against", "absent.json").returncode == 2


def test_price_seed():
    assert scorer.cost("usage stage=a in=1000000 cached=100000 out=1000000\n"
                       "stage=a model=gpt-6-luna\n", SCRIPT.parent / "prices.tsv")["usd"] == pytest.approx(0.591)


def test_output_outside_run(fixture):
    run, case = fixture
    before = {p.name: p.read_bytes() for p in run.iterdir()}
    output = case / "proof.json"
    assert invoke(fixture, "--output", str(output), "--accept").returncode == 0
    assert output.read_bytes() == (case / "baseline.json").read_bytes()
    assert {p.name: p.read_bytes() for p in run.iterdir()} == before


@pytest.mark.parametrize("args,expected", [
    ([], ["mcpmarket-review", "setb-docs-pass"]),
    (["--reuse-plan", "setb-docs-pass"], ["setb-docs-pass"]),
])
def test_run_set_refuses_without_yes(tmp_path, args, expected):
    bash = Path("C:/Program Files/Git/bin/bash.exe") if sys.platform == "win32" else Path("/bin/bash")
    runs = tmp_path / "never-created"
    proc = subprocess.run(
        [str(bash), str(SCRIPT.with_name("run-set.sh")), *args],
        env={**os.environ, "RESEARCH_RUNS": str(runs), "RESEARCH_PY": "must-not-run"},
        capture_output=True, text=True, timeout=10)
    assert proc.returncode == 2
    assert "spends Codex usage; pass --yes" in proc.stderr
    assert proc.stdout.splitlines()[1:] == [f"  {name}" for name in expected]
    assert not runs.exists()
