"""Drill for wrong_tests.py (Wrong-Tests box 4's measurement), with stub agents, no models.

The real loop (rounds.py) runs each spec; only the agents are canned. It checks
the plumbing the measurement rests on: each run gets its own ticket, stops at
round 1's sign-off, and its wrong tests are counted by how they were caught.
"""
from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
HARNESS = HERE.parent
CASE = HARNESS / "drills" / "rounds" / "read-mixed"     # one wrong test caught by its second reading

LOOP = '''import os, subprocess, sys
# A stand-in for rounds.sh: the ticket from GAN_LEAN, canned agents, the real loop.
os.environ["GAN_TESTER_TICKET"] = "lean" if os.environ["GAN_LEAN"] == "1" else "baseline"
stub = f'"{sys.executable}" "{os.environ["WT_STUB"]}"'
os.environ["GAN_TESTER_CMD"] = f'{stub} tester "{os.environ["WT_CASE"]}" --effort ' + os.environ["TESTER_EFFORT"]
os.environ["GAN_BUILDER_CMD"] = f'{stub} builder "{os.environ["WT_CASE"]}"'
with open(os.environ["WT_SEEN"], "a") as f:
    f.write(os.environ["GAN_LEAN"] + " " + os.path.basename(sys.argv[1]) + "\\n")
sys.exit(subprocess.run([sys.executable, os.environ["WT_ROUNDS_PY"], sys.argv[1]]).returncode)
'''


def setup(tmp_path: Path) -> tuple[Path, dict]:
    specs = tmp_path / "specs"
    for name in ("spec-a", "spec-b"):
        (specs / name).mkdir(parents=True)
        shutil.copy(HARNESS / "specs" / "wordcount" / "spec.md", specs / name / "spec.md")
    loop = tmp_path / "loop.py"
    loop.write_text(LOOP)
    env = dict(os.environ, WT_ROUNDS=f"{shlex.quote(sys.executable)} {shlex.quote(str(loop))}",
               WT_STUB=str(HARNESS / "stub_agent.py"), WT_CASE=str(CASE), WT_SEEN=str(tmp_path / "seen.txt"),
               WT_ROUNDS_PY=str(HARNESS / "rounds.py"), TESTER_EFFORT="medium",
               GAN_BASH=os.environ.get("GAN_BASH", "bash"), GAN_STATE_DIR=str(tmp_path / "state"))
    env.pop("GAN_READER_CMD", None)          # the drill's agents only, never the shell's
    return specs, env


def test_each_run_gets_its_ticket_stops_at_round_1_and_is_counted(tmp_path):
    specs, env = setup(tmp_path)
    out = tmp_path / "out"
    p = subprocess.run([sys.executable, str(HERE / "wrong_tests.py"), "--runs", "1", "--specs", "spec-a", "spec-b",
                        "--specs-dir", str(specs), "--out", str(out)], env=env, capture_output=True, text=True,
                       timeout=900)
    assert p.returncode == 0, p.stdout + p.stderr
    # lean and baseline alternate, spec by spec
    assert (tmp_path / "seen.txt").read_text().split("\n")[:4] == ["1 spec-a", "0 spec-a", "1 spec-b", "0 spec-b"]
    rows = json.loads((out / "results.json").read_text())
    assert [(r["spec"], r["ticket"]) for r in rows] == [("spec-a", "lean"), ("spec-a", "baseline"),
                                                        ("spec-b", "lean"), ("spec-b", "baseline")]
    for r in rows:
        assert r["verdict"] == "STOPPED", r                       # answered n at round 1's sign-off
        assert r["wrong"] == 1 and r["by_how"]["second reading"] == 1 and r["wrong_names"] == ["test_two_words"]
        assert r["tester_effort"] == ["medium"]
        saved = json.loads((out / f"{r['spec']}-{r['ticket']}-1.rounds.json").read_text())
        assert {w["ticket"] for w in saved["wrong_tests"]} == {r["ticket"]}, "the run carried its own ticket"
        assert len(saved["rounds"]) == 1, "no round 2: the run stopped at round 1's sign-off"
    table = (out / "table.txt").read_text()
    assert "spec-a                           lean         1            0      1          0        1         0     1.00" in table
    assert "conclusion" not in table.lower() and "better" not in table.lower()


def test_a_run_that_leaves_no_record_is_counted_as_lost(tmp_path):
    specs, env = setup(tmp_path)
    env["WT_ROUNDS"] = f"{shlex.quote(sys.executable)} -c \"import sys; sys.exit(3)\""
    (specs / "spec-a" / "run").mkdir()
    (specs / "spec-a" / "run" / "rounds.json").write_text('{"verdict": "PASS", "rounds": []}')   # an old run's
    out = tmp_path / "out"
    p = subprocess.run([sys.executable, str(HERE / "wrong_tests.py"), "--runs", "1", "--specs", "spec-a",
                        "--specs-dir", str(specs), "--out", str(out)], env=env, capture_output=True, text=True)
    assert p.returncode == 1, p.stdout + p.stderr
    rows = json.loads((out / "results.json").read_text())
    assert [r["verdict"] for r in rows] == ["NO RECORD", "NO RECORD"] and rows[0]["exit"] == 3
    assert "(1 run(s) left no record)" in (out / "table.txt").read_text()


def test_dry_run_calls_nothing(tmp_path):
    specs, env = setup(tmp_path)
    p = subprocess.run([sys.executable, str(HERE / "wrong_tests.py"), "--specs", "spec-a", "spec-b",
                        "--specs-dir", str(specs), "--dry-run"], env=env, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    assert "20 runs" in p.stdout and p.stdout.count("GAN_LEAN=") == 20
    assert not (tmp_path / "seen.txt").exists()


def test_the_real_runs_get_the_tickets_not_a_given_command(monkeypatch):
    sys.path.insert(0, str(HERE))
    import wrong_tests as W
    monkeypatch.delenv("WT_ROUNDS", raising=False)
    monkeypatch.setenv("GAN_TESTER_CMD", "something given")
    monkeypatch.setenv("GAN_BUILDER_CMD", "something given")
    monkeypatch.delenv("TESTER_EFFORT", raising=False)
    for ticket, lean in (("lean", "1"), ("baseline", "0")):
        env = W.run_env(ticket)
        assert env["GAN_LEAN"] == lean and env["TESTER_EFFORT"] == "medium"
        assert "GAN_TESTER_CMD" not in env and "GAN_BUILDER_CMD" not in env
    cmd = W.rounds_cmd(Path("specs/x"))
    assert cmd[1].endswith("/rounds.sh") and cmd[-1] == "--allow-prior-tests"
    assert "\\" not in cmd[1] + cmd[2], "rounds.sh's dirname needs forward slashes"


def test_lean_and_baseline_alternate_run_by_run(tmp_path):
    specs, env = setup(tmp_path)
    p = subprocess.run([sys.executable, str(HERE / "wrong_tests.py"), "--runs", "2", "--specs", "spec-a",
                        "--specs-dir", str(specs), "--dry-run"], env=env, capture_output=True, text=True)
    order = [l.split(":")[0].strip() for l in p.stdout.splitlines() if "GAN_LEAN=" in l]
    assert order == ["spec-a run 1 lean", "spec-a run 1 baseline", "spec-a run 2 lean", "spec-a run 2 baseline"]
