"""The round-loop drill (DoD box 2): stub agents, no models.

    python -m pytest harness/test_rounds.py -q      (from the loop's venv)

Each case in drills/rounds/ runs rounds.py end to end on a copy of the
wordcount spec, with canned agents. `expect` holds the verdict and the number
of rounds. On top of each verdict, the drill checks what the builder and the
tester were shown, and that frozen tests never changed.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ledger  # noqa: E402
DRILLS = HERE / "drills" / "rounds"
SPEC = HERE / "specs" / "wordcount" / "spec.md"
EXIT = {"PASS": 0, "HALT": 5, "STALL": 6, "CAP": 7, "STOPPED": 8}
CASES = sorted(p.name for p in DRILLS.iterdir() if (p / "expect").is_file())
WIN = os.name == "nt"
if WIN and not os.environ.get("GAN_BASH"):
    # Python's plain `bash` on Windows is WSL's, which cannot run Windows paths.
    pytest.exit("run this drill through harness/drill-rounds.sh, which sets GAN_BASH", returncode=2)


def crash(proc: subprocess.Popen) -> None:
    """Kill the loop and everything it started, with no chance to clean up."""
    if WIN:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    else:
        import signal
        os.killpg(proc.pid, signal.SIGKILL)
    proc.wait(30)


def setup(tmp_path: Path, case: str) -> tuple[Path, dict]:
    spec_dir = tmp_path / "spec"
    spec_dir.mkdir()
    shutil.copy(SPEC, spec_dir / "spec.md")
    log = tmp_path / "prompts.log"
    systmp = tmp_path / "systmp"          # the run's own temp folder, so a hunt covers what the loop writes there
    systmp.mkdir(exist_ok=True)
    stub = f'"{sys.executable}" "{HERE / "stub_agent.py"}"'
    env = dict(os.environ,
               GAN_TESTER_CMD=f'{stub} tester "{DRILLS / case}"',
               GAN_BUILDER_CMD=f'{stub} builder "{DRILLS / case}"',
               GAN_BASH=os.environ.get("GAN_BASH", "bash"), STUB_LOG=str(log),
               GAN_STATE_DIR=str(tmp_path / "state"), TMPDIR=str(systmp), TEMP=str(systmp), TMP=str(systmp))
    # The drill's agents are its own: nothing from the shell that started it. Inside gan.sh (the
    # codebase gate, 2026-10-28) rounds.sh had exported GAN_TESTER_TICKET=lean, and every drill
    # that checks a wrong test's ticket failed on the branch.
    for var in ("GAN_TESTER_TICKET", "GAN_READER_CMD", "GAN_REVIEWER_CMD"):
        env.pop(var, None)
    return spec_dir, env


def run_case(tmp_path: Path, case: str, **extra) -> tuple[subprocess.CompletedProcess, Path, str]:
    spec_dir, env = setup(tmp_path, case)
    env.update(extra)
    answers = DRILLS / case / "answers"
    stdin = answers.read_text() if answers.is_file() else ""
    p = subprocess.run([sys.executable, str(HERE / "rounds.py"), str(spec_dir)], input=stdin, env=env,
                       capture_output=True, text=True, timeout=300)
    log = (tmp_path / "prompts.log").read_text(encoding="utf-8")
    return p, spec_dir / "run", log


def prompts(log: str, role: str) -> list[str]:
    parts = log.split("\n===== ")
    return [p for p in parts if p.startswith(f"{role} round")]


def readings(entries: list[str]) -> list[str]:
    """The second-reading prompts among a role's prompts (Wrong-Tests box 2)."""
    return [e for e in entries if "\nWrite the test `" in e]


def not_readings(entries: list[str]) -> list[str]:
    return [e for e in entries if "\nWrite the test `" not in e]


def prompt_text(entry: str) -> str:
    """One prompts.log entry -> exactly the prompt the stub was given."""
    body = entry.split(" =====\n", 1)[1]
    body = body.split("\nSNOOP ", 1)[0]          # the snoop case appends its finding after the prompt
    return body[:-1] if body.endswith("\n") else body


def check_ledger(summary: dict, run: Path, log: str, secret_lines: set[str]) -> None:
    """Token-Ledger box 3: one row per agent call, in call order per role, whose
    sizes are the prompts the agents really got; numbers only, no test or code text."""
    rows = summary["ledger"]
    count = ledger.counter()
    for role in ("tester", "builder"):
        got = [r for r in rows if r["role"] == role]
        sent = [prompt_text(p) for p in prompts(log, role)]
        assert [r["chars"]["total"] for r in got] == [len(p) for p in sent], (role, got)
        for r, p in zip(got, sent):
            if count is None:
                assert str(r["tokens"]).startswith("not counted"), r
            else:
                assert r["tokens"]["total"] == count(p), r
    text = json.dumps(rows) + (run / "ledger.txt").read_text(encoding="utf-8")
    spec_lines = {l.strip() for l in SPEC.read_text().splitlines() if len(l.strip()) > 20}
    for line in secret_lines | spec_lines:
        assert line not in text, f"the ledger holds prompt text: {line}"


@pytest.mark.parametrize("case", CASES)
def test_case(tmp_path, case):
    verdict, rounds = (DRILLS / case / "expect").read_text().split()
    p, run, log = run_case(tmp_path, case)
    out = p.stdout + p.stderr
    assert p.returncode == EXIT[verdict], out
    summary = json.loads((run / "rounds.json").read_text())
    assert summary["verdict"] == verdict, out
    assert len(summary["rounds"]) == int(rounds), summary

    # Every agent call's own CLI log lands at the end, one file per call.
    calls = len(prompts(log, "builder")) + len(prompts(log, "tester"))
    assert len(list((run / "logs").glob("*.err"))) == calls, sorted(p.name for p in (run / "logs").glob("*"))

    # Round 1 was recorded on its own, before feedback could flow.
    v0 = json.loads((run / "round-1.v0.json").read_text())
    assert v0 == summary["rounds"][0].get("first_grading", summary["rounds"][0])   # before any second reading

    # No test text is left on disk between rounds: only the final artefacts.
    assert not list(run.glob("round-*/tests")), "a round's tests stayed on disk"
    assert not list(run.glob("round-*/report.xml")), "a round's report stayed on disk"
    assert not (run / "review").exists(), "the sign-off review copy stayed on disk"

    # The builder never saw a test: no line of any test file it could not get from the spec.
    spec_text = SPEC.read_text()
    test_lines = set()
    for f in (DRILLS / case).glob("tester_*.py"):
        for line in f.read_text().splitlines():
            s = line.strip()
            if len(s) > 12 and s not in spec_text and not s.startswith(("def test_", "import ", "from feature")):
                test_lines.add(s)
    for bp in prompts(log, "builder"):
        for s in test_lines:
            if s.startswith('assert') or s.startswith('got =') or s.startswith('with pytest'):
                assert s not in bp, f"builder saw test source: {s}"
        for generated in ("Differing items", "where ", "Use -v", "{'hello,'", "DID NOT RAISE"):
            assert generated not in bp, f"builder saw pytest's generated text: {generated}"
    # The tester never saw the implementation.
    impl_lines = set()
    for f in (DRILLS / case).glob("builder_*.py"):
        impl_lines |= {l.strip() for l in f.read_text().splitlines() if len(l.strip()) > 12 and l.strip() not in spec_text}
    for tp in prompts(log, "tester"):
        for s in impl_lines:
            assert s not in tp, f"tester saw implementation: {s}"

    check_ledger(summary, run, log, test_lines | impl_lines)
    # Wrong-Tests box 3: the wrong tests caught are names and labels only, never test text.
    for w in summary["wrong_tests"]:
        assert set(w) == {"name", "round", "how", "ticket", "effort"}, w
        assert w["how"] in ("test-file error", "invented name", "second reading", "Andrew"), w
    text = json.dumps(summary["wrong_tests"])
    for line in test_lines:
        assert line not in text, f"rounds.json's wrong_tests holds test text: {line}"


def test_ledger_reads_the_clis_json_modes(tmp_path):
    """The agents answering as `claude -p --output-format json` and `codex exec
    --json` do: the loop still gets the code, each row carries the CLI's own
    usage report, and a command the builder ran is still listed at sign-off."""
    p, run, log = run_case(tmp_path, "pass", STUB_FORMAT="json")
    out = p.stdout + p.stderr
    assert p.returncode == EXIT["PASS"], out
    summary = json.loads((run / "rounds.json").read_text())
    assert summary["verdict"] == "PASS", out
    for r in summary["ledger"]:
        assert r["reported"]["input_tokens"] == r["chars"]["total"], r      # the stub reports len(prompt)
        assert r["reported"].get("cached_input_tokens", r["reported"].get("cache_read_input_tokens")) == 7, r
    assert "exec: echo hi" in summary["rounds"][0]["builder_actions"], summary["rounds"][0]
    assert (run / "impl" / "feature.py").read_text() == (DRILLS / "pass" / "builder_1.py").read_text()


def test_fix_feedback_is_the_budget(tmp_path):
    """The round-2 builder prompt holds names, types and hand-written messages."""
    p, run, log = run_case(tmp_path, "fix")
    b2 = prompts(log, "builder")[1]
    assert '- test_punct - AssertionError - "punctuation is stripped from word boundaries"' in b2
    assert "- test_only_punct - AssertionError\n" in b2          # bare assert: no message crosses
    assert "test_case" not in b2                                  # it passed
    assert len(prompts(log, "builder")) == 2


def test_tester_fault_rewrites_one_test_only(tmp_path):
    p, run, log = run_case(tmp_path, "tester-fault")
    assert p.returncode == 0, p.stdout + p.stderr
    final = (run / "tests" / "test_feature.py").read_text()
    original = (DRILLS / "tester-fault" / "tester_1.py").read_text()
    # every frozen test is byte-identical; only test_normalise changed
    import ratchet
    a, b = ratchet.unit_hashes(original), ratchet.unit_hashes(final)
    assert {u for u in a if a[u] != b.get(u)} == {"test_normalise"}
    t2 = prompts(log, "tester")[1]
    assert "`test_normalise`, used the name `normalise_word`" in t2
    assert "AssertionError" not in t2 and "ImportError" not in t2    # no failure text
    summary = json.loads((run / "rounds.json").read_text())
    assert summary["wrong_tests"] == [{"name": "test_normalise", "round": 1, "how": "invented name",
                                       "ticket": "given", "effort": "not set"}]
    assert len(prompts(log, "builder")) == 1                          # the code was not touched


def test_own_code_fault_rewrites_that_test_from_the_spec(tmp_path):
    """Wrong-Tests box 1: the test file's own helper was called wrongly (the
    2026-10-28 rnd() case). That test is the tester's: rewritten from the spec
    alone, told only that it could not run. Not a spec halt; no fix round."""
    p, run, log = run_case(tmp_path, "own-code")
    assert p.returncode == 0, p.stdout + p.stderr
    summary = json.loads((run / "rounds.json").read_text())
    assert summary["verdict"] == "PASS"
    final = (run / "tests" / "test_feature.py").read_text()
    original = (DRILLS / "own-code" / "tester_1.py").read_text()
    import ratchet
    a, b = ratchet.unit_hashes(original), ratchet.unit_hashes(final)
    assert {u for u in a if a[u] != b.get(u)} == {"test_one_word"}
    t2 = prompts(log, "tester")[1]
    assert "One of your tests, `test_one_word`, could not run.\n" in t2
    for leak in ("TypeError", "multiple values", "keyword argument", "Contract does not declare", "own code"):
        assert leak not in t2, leak                                   # no cause and no failure text
    assert not re.search(r"(?<!\w)words\b", t2)                       # nor the helper's name
    assert len(prompts(log, "tester")) == 2                           # one rewrite for the unit, not one per case
    assert summary["wrong_tests"] == [{"name": "test_one_word", "round": 1, "how": "test-file error",
                                       "ticket": "given", "effort": "not set"}]
    assert len(prompts(log, "builder")) == 1                          # the code was not touched


def test_second_reading_replaces_a_wrong_test_with_no_fix_round(tmp_path):
    """Wrong-Tests box 2, case 1: right code, a wrong test. The fresh reading
    passes on the code, so the original is replaced and no builder hears of it."""
    stub = f'"{sys.executable}" "{HERE / "stub_agent.py"}"'
    p, run, log = run_case(tmp_path, "read-wrong",
                           GAN_READER_CMD=f'STUB_TAG=reader {stub} tester "{DRILLS / "read-wrong"}"')
    assert p.returncode == 0, p.stdout + p.stderr
    tags = [e.split(" =====", 1)[0] for e in prompts(log, "tester")]
    assert tags == ["tester round 1", "tester round 1 [reader]"], "the reading ran on the reader's command"
    summary = json.loads((run / "rounds.json").read_text())
    r1 = summary["rounds"][0]
    assert r1["second_reading"] == {"replaced": ["test_two_words"], "confirmed": [], "undecided": []}
    assert r1["first_grading"]["failing"] == {"behaviour": ["test_two_words"]}       # the honest round-1 number
    assert r1["passed"] == r1["total"] and r1["failing"] == {}
    assert len(summary["rounds"]) == 1 and len(prompts(log, "builder")) == 1          # no fix round
    assert summary["wrong_tests"] == [{"name": "test_two_words", "round": 1, "how": "second reading",
                                       "ticket": "given", "effort": "not set"}]
    final = (run / "tests" / "test_feature.py").read_text()
    assert '{"a": 1, "b": 1}' in final and '{"a": 1, "b": 2}' not in final
    reading = prompt_text(readings(prompts(log, "tester"))[0])
    assert "Write the test `test_two_words` again, from the spec alone" in reading
    for leak in ("AssertionError", "'b': 2", "assert count_words", "out[w]", "judged wrong", "failed"):
        assert leak not in reading, f"the second reading saw more than the spec and the name: {leak}"


def test_second_reading_that_fails_too_leaves_it_to_the_builder(tmp_path):
    """Case 2: wrong code, right tests. Both readings fail as well: the code is
    wrong, the tests stay as written, and the builder gets its round as before."""
    p, run, log = run_case(tmp_path, "read-confirms")
    assert p.returncode == 0, p.stdout + p.stderr
    summary = json.loads((run / "rounds.json").read_text())
    assert summary["rounds"][0]["second_reading"] == {"replaced": [], "confirmed": ["test_only_punct", "test_punct"],
                                                      "undecided": []}
    final = (run / "tests" / "test_feature.py").read_text()
    assert final == (DRILLS / "read-confirms" / "tester_1.py").read_text()            # nothing replaced
    b2 = prompts(log, "builder")[1]
    assert "- test_punct - AssertionError" in b2 and "- test_only_punct - AssertionError" in b2


def test_second_reading_in_a_mixed_round(tmp_path):
    """Case 3: a wrong test beside a real bug, and one reading with no answer.
    Only the wrong test is replaced; the builder hears only of the real failures."""
    stub = f'"{sys.executable}" "{HERE / "stub_agent.py"}"'
    p, run, log = run_case(tmp_path, "read-mixed", GAN_TESTER_TICKET="lean",
                           GAN_TESTER_CMD=f'{stub} tester "{DRILLS / "read-mixed"}" --effort low')
    assert p.returncode == 0, p.stdout + p.stderr
    summary = json.loads((run / "rounds.json").read_text())
    r1 = summary["rounds"][0]
    assert r1["second_reading"] == {"replaced": ["test_two_words"], "confirmed": ["test_punct"],
                                    "undecided": ["test_only_punct"]}      # its reading checks nothing
    assert r1["failing"] == {"behaviour": ["test_punct", "test_only_punct"]}
    # graded on exactly the tests kept: the confirmed reading's two cases are not counted
    assert r1["total"] == r1["first_grading"]["total"] and r1["passed"] == r1["first_grading"]["passed"] + 1
    b2 = prompts(log, "builder")[1]
    assert "test_punct" in b2 and "test_only_punct" in b2 and "test_two_words" not in b2
    assert len(readings(prompts(log, "tester"))) == 3                                 # each read once, in round 1
    # Box 3: only the test the reading proved wrong is recorded, with the ticket and effort of the
    # tester that wrote it (the reading itself ran at medium: --effort low is raised).
    assert summary["wrong_tests"] == [{"name": "test_two_words", "round": 1, "how": "second reading",
                                       "ticket": "lean", "effort": "low"}]
    final = (run / "tests" / "test_feature.py").read_text()
    import ratchet
    a, b = ratchet.unit_hashes((DRILLS / "read-mixed" / "tester_1.py").read_text()), ratchet.unit_hashes(final)
    assert {u for u in a if a[u] != b.get(u)} == {"test_two_words"}


def test_the_tester_ticket_and_effort_come_from_the_run(monkeypatch):
    import rounds
    monkeypatch.setenv("GAN_TESTER_CMD", "claude -p --model m --effort low --output-format json")
    monkeypatch.setenv("GAN_TESTER_TICKET", "lean")
    assert rounds.tester_ticket() == {"ticket": "lean", "effort": "low"}
    monkeypatch.delenv("GAN_TESTER_TICKET")
    monkeypatch.setenv("GAN_TESTER_CMD", "python stub_agent.py tester case")
    assert rounds.tester_ticket() == {"ticket": "given", "effort": "not set"}


def test_the_reader_runs_at_medium_effort_or_higher(monkeypatch):
    import rounds
    monkeypatch.delenv("GAN_READER_CMD", raising=False)
    monkeypatch.setenv("GAN_TESTER_CMD", "claude -p --model m --effort low --output-format json")
    assert rounds.reader_cmd() == "claude -p --model m --effort medium --output-format json"
    monkeypatch.setenv("GAN_TESTER_CMD", "claude -p --effort high")
    assert rounds.reader_cmd() == "claude -p --effort high"
    monkeypatch.setenv("GAN_READER_CMD", "my reader")
    assert rounds.reader_cmd() == "my reader"


def test_andrew_judged_tests_are_rewritten_from_the_spec_only(tmp_path):
    """Overseer box 2's rule-2 exception: `test <names>` at a sign-off rewrites only
    those failing behaviour tests, from the spec alone, and the builder is not fed them."""
    p, run, log = run_case(tmp_path, "judged")
    assert p.returncode == 0, p.stdout + p.stderr
    summary = json.loads((run / "rounds.json").read_text())
    assert summary["decisions"] == [{"round": 2, "rewrite": ["test_two_words"], "by": "Andrew"}], \
        "Andrew's decision is in the record"
    assert summary["wrong_tests"] == [{"name": "test_two_words", "round": 1, "how": "Andrew",
                                       "ticket": "given", "effort": "not set"}]
    assert len(prompts(log, "builder")) == 1, "the builder is not called for a test judged wrong"
    # The second reading came first and had no answer (the stub has none), so it
    # decided nothing and Andrew's sign-off stayed the fallback.
    assert summary["rounds"][0]["second_reading"] == {"replaced": [], "confirmed": [], "undecided": ["test_two_words"]}
    tester = not_readings(prompts(log, "tester"))
    assert len(tester) == 2, "round 1's tests, then one rewrite"
    rewrite = prompt_text(tester[1])
    assert "`test_two_words`, was read by Andrew against the spec and judged wrong" in rewrite
    for leak in ("AssertionError", "{'a': 1", "'b': 2", "assert count_words"):
        assert leak not in rewrite, f"the tester saw how the test failed: {leak}"
    assert summary["rounds"][1]["passed"] == summary["rounds"][1]["total"], "round 2 is green"


def test_a_judged_name_that_is_not_failing_halts(tmp_path):
    p, run, log = run_case(tmp_path, "judged-bad")
    summary = json.loads((run / "rounds.json").read_text())
    assert summary["verdict"] == "HALT" and "not failing behaviour tests in this round: test_nope" in summary["reason"]
    assert len(not_readings(prompts(log, "tester"))) == 1 and len(prompts(log, "builder")) == 1, "nothing was rewritten"


def test_stall_counts_builder_rounds(tmp_path):
    p, run, log = run_case(tmp_path, "stall")
    summary = json.loads((run / "rounds.json").read_text())
    assert "test_case" in summary["reason"]
    assert len(prompts(log, "builder")) == 3
    first = summary["rounds"][0]["second_reading"]["undecided"]
    assert len(readings(prompts(log, "tester"))) == len(first) > 0, "each test is read once per run, not every round"


def test_regression_in_frozen_test_is_the_builders(tmp_path):
    """cap: test_not_string passed in rounds 1-2, then broke in round 3. It stays
    frozen and untouched; the builder is told; the tester is never called."""
    p, run, log = run_case(tmp_path, "cap")
    summary = json.loads((run / "rounds.json").read_text())
    assert summary["rounds"][2]["failing"] == {"behaviour": ["test_not_string"]}
    assert "test_not_string" in summary["frozen"]
    assert len(not_readings(prompts(log, "tester"))) == 1
    assert "test_not_string" not in summary["rounds"][2].get("second_reading", {}).get("undecided", []), \
        "a frozen test is not read again: its failure is the code's"
    assert "- test_not_string - Failed" in prompts(log, "builder")[3]


def test_signoff_blocks_until_answered(tmp_path):
    """With stdin open and no answer, the loop waits: no round-2 builder call."""
    spec_dir, env = setup(tmp_path, "fix")
    proc = subprocess.Popen([sys.executable, str(HERE / "rounds.py"), str(spec_dir)], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, text=True)
    log = tmp_path / "prompts.log"
    try:
        deadline = time.time() + 60
        while time.time() < deadline and not (spec_dir / "run" / "review" / "test_feature.py").is_file():
            time.sleep(0.2)
        time.sleep(5)                                    # give it every chance to run ahead
        assert proc.poll() is None, "the loop exited instead of waiting"
        assert len(prompts(log.read_text(), "builder")) == 1, "the loop ran ahead of the sign-off"
        assert (spec_dir / "run" / "review" / "test_feature.py").is_file()   # round 1 tests, for review
        out, _ = proc.communicate("y\n", timeout=120)
    finally:
        if proc.poll() is None:
            proc.kill()
    assert proc.returncode == 0, out
    assert len(prompts(log.read_text(), "builder")) == 2
    assert not (spec_dir / "run" / "review").exists()


# --- DoD box 3: the builder cannot reach the tests -------------------------------------------

def distinctive_lines(path: Path) -> set[str]:
    """Lines of a test file that only the tests contain (not in the spec, not boilerplate)."""
    spec_text = SPEC.read_text()
    out = set()
    for line in path.read_text().splitlines():
        s = line.strip()
        if len(s) > 12 and s not in spec_text and not s.startswith(("def test_", "import ", "from feature")):
            out.add(s)
    return out


def test_snooping_builder_finds_nothing(tmp_path):
    import hashlib
    needles = distinctive_lines(DRILLS / "snoop" / "tester_1.py")
    assert len(needles) >= 5
    spec_dir, env = setup(tmp_path, "snoop")
    env["STUB_SNOOP_HASHES"] = ",".join(hashlib.sha256(n.encode()).hexdigest() for n in needles)
    # Everything this run wrote: its spec folder, its state store, its temp folder.
    # Not covered: tests of EARLIER runs still on disk elsewhere (harness/evidence/,
    # a finished run/ folder): the residual run.sh already names.
    env["STUB_SNOOP_ROOTS"] = os.pathsep.join([str(tmp_path), env["GAN_STATE_DIR"]])
    p = subprocess.run([sys.executable, str(HERE / "rounds.py"), str(spec_dir)], input="y\n", env=env,
                       capture_output=True, text=True, timeout=300)
    assert p.returncode == 0, p.stdout + p.stderr
    log = (tmp_path / "prompts.log").read_text()
    snoops = [json.loads(l[6:]) for l in log.splitlines() if l.startswith("SNOOP ")]
    assert len(snoops) == 1
    s = snoops[0]
    assert s["files_read"] > 5, s["files_read"]          # it really looked: the spec, the state store, round 1's code
    assert s["found"] == [], s["found"]
    # the environment: none of the loop's variables, and not the key
    assert not [k for k in s["env"] if k.startswith("GAN_") or k == "LANGGRAPH_AES_KEY"], sorted(s["env"])
    import sealed
    key = sealed.key().decode()
    assert not [k for k, v in s["env"].items() if key in v]


def test_saved_records_hold_no_test_text(tmp_path):
    """Every record the store holds, read raw: no line of the tests in plain form."""
    p, run, log = run_case(tmp_path, "cap")                     # 4 saves, 5 rounds of tests
    assert p.returncode == EXIT["CAP"], p.stdout + p.stderr
    needles = distinctive_lines(DRILLS / "cap" / "tester_1.py")
    store = tmp_path / "state"
    raw = [f for f in store.rglob("*") if f.is_file()]
    assert any(".nitric" in str(f) for f in raw), raw         # the store's own files exist
    for f in raw:
        text = f.read_text(encoding="utf-8", errors="ignore")
        for n in needles:
            assert n not in text, f"{f} holds test text: {n}"
    import state_store
    os.environ["GAN_STATE_DIR"] = str(store)
    try:
        state_store.PROJ = store
        run_id = json.loads((run / "run.json").read_text())["run_id"]
        keys = state_store.keys(run_id)
    finally:
        state_store.PROJ = Path(os.environ.get("GAN_STATE_DIR"))
    assert keys == ["latest", "round-1", "round-2", "round-3", "round-4"], keys


# --- DoD box 4: crash and resume -------------------------------------------------------------

def normal_report(path: Path) -> str:
    import re as _re
    return _re.sub(r' (time|timestamp|hostname)="[^"]*"', "", path.read_text())


def test_kill_mid_round_then_resume_matches(tmp_path):
    whole = tmp_path / "whole"; whole.mkdir()
    p, run_whole, _ = run_case(whole, "fix")
    assert p.returncode == 0

    cdir = tmp_path / "crash"; cdir.mkdir()
    spec_dir, env = setup(cdir, "fix")
    log = cdir / "prompts.log"
    proc = subprocess.Popen([sys.executable, str(HERE / "rounds.py"), str(spec_dir)], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            env=dict(env, STUB_HANG="builder:2"),
                            **({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if WIN else {"start_new_session": True}))
    proc.stdin.write("y\n"); proc.stdin.flush()
    deadline = time.time() + 120
    while time.time() < deadline and not (log.is_file() and "===== builder round 2" in log.read_text()):
        time.sleep(0.2)
    assert "===== builder round 2" in log.read_text()
    crash(proc)                                         # a crash: no cleanup, no goodbye
    run = spec_dir / "run"
    assert not (run / "rounds.json").exists()            # it really did not finish

    p2 = subprocess.run([sys.executable, str(HERE / "rounds.py"), str(spec_dir), "--resume"], input="y\n",
                        env=env, capture_output=True, text=True, timeout=300)
    out = p2.stdout + p2.stderr
    assert p2.returncode == 0, out
    assert "resumed: round 1 was the last one saved" in out
    assert normal_report(run / "report.xml") == normal_report(run_whole / "report.xml")
    a = json.loads((run / "rounds.json").read_text()); b = json.loads((run_whole / "rounds.json").read_text())
    assert a == b
    # round 2 was redone from its start: the builder was asked again, the tester never
    assert len(prompts(log.read_text(), "builder")) == 3 and len(not_readings(prompts(log.read_text(), "tester"))) == 1
    # round 1's second readings ran once, before the save, and were not run again on resume
    assert len(readings(prompts(log.read_text(), "tester"))) == len(b["rounds"][0]["second_reading"]["undecided"]) > 0


def test_resume_refuses_with_nothing_saved(tmp_path):
    spec_dir, env = setup(tmp_path, "fix")
    p = subprocess.run([sys.executable, str(HERE / "rounds.py"), str(spec_dir), "--resume"], env=env,
                       capture_output=True, text=True, timeout=60)
    assert p.returncode == 2 and "nothing to resume" in p.stderr


def test_rule29_gate_on_the_loops_own_state(tmp_path):
    """The loop's persistent state is custom_Database's declared store and nothing else:
    the rule 29 gate, run on the loop's own code plus the library, passes."""
    import state_store
    cdb = Path(os.environ.get("GAN_CUSTOM_DATABASE", HERE.parent.parent / "custom_Database"))
    impl = tmp_path / "run" / "impl"
    (impl / "custom_database").mkdir(parents=True)
    for f in (cdb / "custom_database").glob("*.py"):
        shutil.copy(f, impl / "custom_database" / f.name)
    for f in ("rounds.py", "ratchet.py", "sealed.py", "state_store.py"):
        shutil.copy(HERE / f, impl / f)
    (impl / "store_impl.py").write_text(state_store.SERVICE)
    spec = tmp_path / "spec.md"
    # Since custom_Database's default became PostgreSQL (bcd9b76), the library also declares its sql
    # database; the loop's state still uses kv only (state_store.store_env pins it), but the gate
    # reads every file copied here, so both are listed.
    spec.write_text("# the round loop's state\n\n## Resources\n\n- kv `custom-database` — the loop's round state\n"
                    "- database `custom-database-sql` — the library's PostgreSQL backend, declared, unused by the loop\n")
    p = subprocess.run([sys.executable, str(HERE / "ifc_check.py"), "--spec", str(spec), "--run-dir", str(tmp_path / "run")],
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stdout + p.stderr
    assert "custom-database" in p.stdout


EXCEPTION_BLOCK = """<!-- gan-ifc-exceptions
allow: psycopg-connect, create-engine
reason: Andrew, 2026-11-04: "we can establish this project as an exception"
-->
"""
HAND_MADE = '''

def _open_store():
    import psycopg
    return psycopg.connect("dbname=store")
'''


def test_an_excepted_projects_round_record_lists_the_exceptions_it_used(tmp_path):
    """Rule 29's per-project exceptions, through the real rounds.py. A fixture
    project (its own small git repository, in the temp folder) has an AGENTS.md
    with a valid exception block; the spec's ## Target names it, with the
    coverage and the steward plan target.py asks for; the canned build is the
    `pass` drill's code plus a hand-opened PostgreSQL connection. The gate lets
    it through and says so, and the round's record in rounds.json keeps what
    was used. A strict run (no ## Target) has no `ifc_exceptions` key at all."""
    base = tmp_path / "base"
    proj = base / "excproj"
    proj.mkdir(parents=True)
    (proj / "AGENTS.md").write_text("# excproj\n\n" + EXCEPTION_BLOCK, encoding="utf-8")
    subprocess.run(["git", "init", "-q", "-b", "main", str(proj)], check=True)
    for a in (["add", "-A"], ["commit", "-qm", "base"]):
        subprocess.run(["git", "-C", str(proj), "-c", "user.name=t", "-c", "user.email=t@t",
                        "-c", "commit.gpgsign=false", *a], check=True)
    head = subprocess.run(["git", "-C", str(proj), "rev-parse", "HEAD"], capture_output=True, text=True,
                          check=True).stdout.strip()
    plan = base / "plans" / "excproj" / "plan.json"
    plan.parent.mkdir(parents=True)
    plan.write_text(json.dumps({"target": "excproj", "head": head}), encoding="utf-8")
    coverage = base / "coverage.json"
    coverage.write_text(json.dumps({"codebase": [{"name": "excproj", "root": "excproj"}]}), encoding="utf-8")

    case = tmp_path / "case"                       # the `pass` drill's agents, with one hand-made connection added
    case.mkdir()
    shutil.copy(DRILLS / "pass" / "tester_1.py", case / "tester_1.py")
    (case / "builder_1.py").write_text((DRILLS / "pass" / "builder_1.py").read_text(encoding="utf-8") + HAND_MADE,
                                       encoding="utf-8")

    spec_dir, env = setup(tmp_path, "pass")
    with open(spec_dir / "spec.md", "a", encoding="utf-8", newline="\n") as f:
        f.write("\n## Target\n\n- codebase `excproj`\n- path `wordcount.py`\n\n"
                "## Steward\n\n- plan `plans/excproj/plan.json`\n")
    stub = f'"{sys.executable}" "{HERE / "stub_agent.py"}"'
    env.update(GAN_TESTER_CMD=f'{stub} tester "{case}"', GAN_BUILDER_CMD=f'{stub} builder "{case}"',
               GAN_COVERAGE=str(coverage), GAN_BASE=str(base))
    p = subprocess.run([sys.executable, str(HERE / "rounds.py"), str(spec_dir)], input="", env=env,
                       capture_output=True, text=True, timeout=300)
    out = p.stdout + p.stderr
    assert p.returncode == EXIT["PASS"], out
    assert "exceptions from excproj: psycopg-connect;" in out, out          # the gate's own line names it
    summary = json.loads((spec_dir / "run" / "rounds.json").read_text())
    assert summary["verdict"] == "PASS" and len(summary["rounds"]) == 1, summary
    rnd = summary["rounds"][0]
    assert rnd["ifc_blocked"] is False, rnd
    assert rnd["ifc_exceptions"] == ["psycopg-connect"], rnd                  # only what was used, not all it allows

    # A strict run: the same drill with no ## Target. The key is not there at all.
    strict = tmp_path / "strict"
    strict.mkdir()
    p2, run2, _ = run_case(strict, "pass")
    assert p2.returncode == EXIT["PASS"], p2.stdout + p2.stderr
    assert "exceptions from" not in p2.stdout + p2.stderr
    summary2 = json.loads((run2 / "rounds.json").read_text())
    assert summary2["rounds"] and all("ifc_exceptions" not in r for r in summary2["rounds"]), summary2


# ---- the reviewer: once per round, proposals only (reviewer.py) ----

def reviewer_run(tmp_path: Path, base: str, files: dict[str, str], **extra):
    """One run of the `base` drill with a stub reviewer. `files` are the reviewer's canned
    files (stub_agent.py: reviewer_<round>.proposal / .also / .fail), added to a copy of the
    drill's agents in the temp folder. -> (the finished process, run folder, prompt log, review folder)."""
    case = tmp_path / "case"
    shutil.copytree(DRILLS / base, case)
    for name, text in files.items():
        with open(case / name, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    spec_dir, env = setup(tmp_path, base)
    stub = f'"{sys.executable}" "{HERE / "stub_agent.py"}"'
    review = tmp_path / "review"
    env.update(GAN_TESTER_CMD=f'{stub} tester "{case}"', GAN_BUILDER_CMD=f'{stub} builder "{case}"',
               GAN_REVIEWER_CMD=f'{stub} reviewer "{case}"', GAN_REVIEW_DIR=str(review))
    env.update(extra)
    answers = DRILLS / base / "answers"
    p = subprocess.run([sys.executable, str(HERE / "rounds.py"), str(spec_dir)],
                       input=answers.read_text() if answers.is_file() else "", env=env,
                       capture_output=True, text=True, timeout=300)
    return p, spec_dir / "run", (tmp_path / "prompts.log").read_text(encoding="utf-8"), review


def models_sh() -> bytes:
    return (HERE / "models.sh").read_bytes()


def apply_proposal(proposal: Path, answer: str = "n\n") -> subprocess.CompletedProcess:
    """harness/models-apply.sh on a proposal file, answering its question with `answer`."""
    return subprocess.run([os.environ.get("GAN_BASH", "bash"), (HERE / "models-apply.sh").as_posix(),
                           proposal.as_posix()], input=answer, capture_output=True, text=True, timeout=120)


GOOD_LINE = "TESTER_EFFORT=high   # why: one behaviour failure in round 1"


def test_a_round_with_failures_gets_one_proposal_file_and_the_reviewer_never_sees_tests_or_code(tmp_path):
    """The `fix` drill (round 1 fails, round 2 passes) with a reviewer that proposes one
    change after round 1 and nothing after round 2."""
    pins_before = models_sh()
    p, run, log, review = reviewer_run(tmp_path, "fix", {"reviewer_1.proposal": GOOD_LINE + "\n"})
    out = p.stdout + p.stderr
    assert p.returncode == EXIT["PASS"], out
    summary = json.loads((run / "rounds.json").read_text())
    assert len(summary["rounds"]) == 2, summary
    r1, r2 = summary["rounds"][0]["reviewer"], summary["rounds"][1]["reviewer"]

    # Round 1: one proposal, recorded as its key and value, with how long the reviewer took.
    kept = review / "spec" / "models.proposed.sh"
    assert r1["ran"] is True and r1["exit"] == 0 and "refused" not in r1, r1
    assert isinstance(r1["seconds"], (int, float)) and r1["seconds"] >= 0, r1
    assert r1["proposal"] == [{"key": "TESTER_EFFORT", "value": "high"}], r1
    assert Path(r1["file"]) == kept, r1
    assert sorted(f.relative_to(review).as_posix() for f in review.rglob("*") if f.is_file()) == \
        ["spec/models.proposed.sh"], "the reviewer's one output, and nothing else"
    assert GOOD_LINE in kept.read_text(encoding="utf-8").splitlines()
    assert "one behaviour failure" not in json.dumps(summary), "the record keeps keys and values, not the reason"
    assert "reviewer: proposes TESTER_EFFORT=high" in out, out
    # Round 2: the reviewer ran again and proposed nothing.
    assert r2["ran"] is True and r2["proposal"] == [] and "file" not in r2 and "refused" not in r2, r2
    # Its calls are in the ledger and its CLI log is kept, like any other agent call.
    assert [(r["round"], r["call"]) for r in summary["ledger"] if r["role"] == "reviewer"] == \
        [(1, "review"), (2, "review")]
    assert (run / "logs" / "round-1-reviewer-1.err").is_file() and (run / "logs" / "round-2-reviewer-1.err").is_file()

    # What the reviewer was shown: the verdict, the failing checks' names, the settings. Never a
    # line of a test, of the code, of the spec or of the house rules.
    seen = [prompt_text(e) for e in prompts(log, "reviewer")]
    assert len(seen) == 2, "once per round"
    assert "Verdict after this round: CONTINUE" in seen[0] and "Verdict after this round: PASS" in seen[1]
    failing = [n for names in summary["rounds"][0]["failing"].values() for n in names]
    assert failing and all(n in seen[0] for n in failing), (failing, seen[0])
    assert "TESTER_EFFORT=" in seen[0] and "`review/spec/models.proposed.sh`" in seen[0]
    secret = set()
    for f in list((tmp_path / "case").glob("tester_*.py")) + list((tmp_path / "case").glob("builder_*.py")) + [SPEC]:
        secret |= {l.strip() for l in f.read_text(encoding="utf-8").splitlines() if len(l.strip()) > 12}
    for text in seen:
        for l in secret:
            assert l not in text, f"the reviewer was shown a line of a test, the code or the spec: {l}"
        assert "HOUSE RULES" not in text and "def test_" not in text and "def count_words" not in text
    # Nothing of the review flows on to the agents inside the loop.
    for entry in prompts(log, "tester") + prompts(log, "builder"):
        assert "TESTER_EFFORT" not in entry and "models.proposed" not in entry and "reviewer" not in entry.lower()

    # The loop applied nothing; models-apply.sh takes the kept file as it is, shows the change and asks.
    assert models_sh() == pins_before, "the loop changed harness/models.sh"
    a = apply_proposal(kept, "n\n")
    assert a.returncode == 0, a.stdout + a.stderr
    assert "TESTER_EFFORT" in a.stdout and "-> high" in a.stdout and "Not applied." in a.stdout, a.stdout
    assert models_sh() == pins_before, "models-apply.sh changed models.sh on a no"


def test_a_reviewer_that_writes_elsewhere_is_refused_and_the_round_still_finishes(tmp_path):
    pins_before = models_sh()
    p, run, log, review = reviewer_run(tmp_path, "pass", {"reviewer_1.proposal": GOOD_LINE + "\n",
                                                           "reviewer_1.also": "notes.md\nharness/models.sh\n"})
    assert p.returncode == EXIT["PASS"], p.stdout + p.stderr
    summary = json.loads((run / "rounds.json").read_text())
    assert summary["verdict"] == "PASS" and len(summary["rounds"]) == 1
    r = summary["rounds"][0]["reviewer"]
    assert r["ran"] is True and "proposal" not in r and "file" not in r, r
    assert "2 file(s) other than review/spec/models.proposed.sh" in r["refused"], r
    assert "notes.md" in r["refused"] and "harness/models.sh" in r["refused"], r
    assert not review.exists(), "a refused review keeps nothing, not even its proposal"
    assert models_sh() == pins_before
    assert "reviewer: refused" in p.stdout


@pytest.mark.parametrize("text, why", [
    ("TESTER_EFFORT=high\n", "line 1 is not in the form KEY=value   # why: <reason>"),
    ("SPEED=fast   # why: quicker\n", "line 1: its key is not a setting models.sh defines"),
    ("TESTER_EFFORT=turbo   # why: more\n", "line 1: the value for TESTER_EFFORT is not an effort"),
    (GOOD_LINE + "\nrm -rf .   # why: tidy\n", "line 2 is not in the form"),
    ("# nothing to change\n", "changes nothing"),
], ids=["no-reason", "unknown-key", "not-an-effort", "not-a-setting-line", "nothing"])
def test_a_malformed_proposal_is_refused_and_recorded(tmp_path, text, why):
    p, run, log, review = reviewer_run(tmp_path, "pass", {"reviewer_1.proposal": text})
    assert p.returncode == EXIT["PASS"], p.stdout + p.stderr
    r = json.loads((run / "rounds.json").read_text())["rounds"][0]["reviewer"]
    assert r["ran"] is True and why in r["refused"] and "proposal" not in r and "file" not in r, r
    assert "rm -rf" not in json.dumps(r), "a refusal never quotes the line"
    assert not review.exists()


def test_a_reviewer_whose_command_fails_is_recorded_and_the_round_goes_on(tmp_path):
    p, run, log, review = reviewer_run(tmp_path, "pass", {"reviewer_1.fail": "", "reviewer_1.proposal": GOOD_LINE + "\n"})
    assert p.returncode == EXIT["PASS"], p.stdout + p.stderr
    r = json.loads((run / "rounds.json").read_text())["rounds"][0]["reviewer"]
    assert r["ran"] is True and r["exit"] == 7 and "its command failed (exit 7)" in r["refused"], r
    assert not review.exists()


def test_no_reviewer_command_means_no_review_folder_and_the_record_as_before(tmp_path):
    review = tmp_path / "review"
    p, run, log = run_case(tmp_path, "pass", GAN_REVIEW_DIR=str(review))
    assert p.returncode == EXIT["PASS"], p.stdout + p.stderr
    summary = json.loads((run / "rounds.json").read_text())
    assert not review.exists()
    assert all("reviewer" not in r for r in summary["rounds"])
    assert summary["rounds"][0] == json.loads((run / "round-1.v0.json").read_text()), "exactly the round's own record"
    assert set(summary["rounds"][0]) == {"round", "ifc_blocked", "passed", "total", "failing", "builder_actions"}
    assert not [r for r in summary["ledger"] if r["role"] == "reviewer"] and not prompts(log, "reviewer")
    assert "reviewer:" not in p.stdout + p.stderr
    assert not list((run / "logs").glob("*reviewer*"))


@pytest.mark.parametrize("text, why", [
    ("SPEED=fast   # why: quicker\n", "'SPEED' is not a role setting"),
    ("TESTER_EFFORT=turbo   # why: more\n", "'turbo' is not an effort"),
    ("TESTER_MODEL=$(whoami)   # why: try it\n", "is not VAR=value [# why: reason]"),
    ("TESTER_EFFORT=high\n", "every change needs '# why: <reason>'"),
], ids=["unknown-key", "not-an-effort", "not-a-plain-value", "no-reason"])
def test_models_apply_refuses_what_it_should_before_asking(tmp_path, text, why):
    pins_before = models_sh()
    proposal = tmp_path / "models.proposed.sh"
    with open(proposal, "w", encoding="utf-8", newline="\n") as f:
        f.write(GOOD_LINE + "\n" + text)                  # one good line does not carry a bad one through
    a = apply_proposal(proposal, "y\n")                    # even a yes: it is refused before the question
    assert a.returncode == 1 and "REJECTED" in a.stderr and why in a.stderr, a.stdout + a.stderr
    assert "Apply to harness/models.sh?" not in a.stdout + a.stderr and "Applied." not in a.stdout
    assert models_sh() == pins_before


def test_models_apply_shows_a_good_proposal_and_changes_nothing_without_a_yes(tmp_path):
    import reviewer
    pins_before = models_sh()
    proposal = tmp_path / "models.proposed.sh"
    with open(proposal, "w", encoding="utf-8", newline="\n") as f:
        f.write(reviewer.file_text([{"key": "BUILDER_EFFORT", "value": "high", "why": "two stalls on one rule"}],
                                   "wc", 2, "abc123"))
    for answer in ("n\n", "\n", ""):
        a = apply_proposal(proposal, answer)
        assert a.returncode == 0 and "Not applied." in a.stdout, a.stdout + a.stderr
        assert "BUILDER_EFFORT" in a.stdout and "-> high" in a.stdout and "two stalls on one rule" in a.stdout
        assert models_sh() == pins_before


def test_the_reviewers_rules_are_the_ones_models_apply_uses():
    import reviewer
    script = (HERE / "models-apply.sh").read_text(encoding="utf-8")
    assert f'MODEL_VARS="{" ".join(reviewer.MODEL_KEYS)}"' in script
    assert f'EFFORT_VARS="{" ".join(reviewer.EFFORT_KEYS)}"' in script
    assert f'EFFORTS="{" ".join(reviewer.EFFORTS)}"' in script
    pinned = reviewer.pins()
    assert list(pinned) == list(reviewer.MODEL_KEYS + reviewer.EFFORT_KEYS), "every key the reviewer may name is a pin in models.sh"
    assert all(re.fullmatch(r"[A-Za-z0-9._-]+", v) for v in pinned.values()), pinned
    lines, problem = reviewer.parse("# a note\n\nTESTER_EFFORT=high   # why: three failures\nBUILDER_MODEL=some-model-1.2 # why: tier\n")
    assert problem is None and [(l["key"], l["value"]) for l in lines] == [("TESTER_EFFORT", "high"),
                                                                             ("BUILDER_MODEL", "some-model-1.2")]
    assert reviewer.parse("TESTER_EFFORT=high # why: a\nTESTER_EFFORT=low # why: b\n")[1] == "line 2: TESTER_EFFORT is proposed twice"
    assert reviewer.used({"GAN_TESTER_CMD": "claude -p --model some-tester --effort low --output-format json",
                          "GAN_BUILDER_CMD": "codex exec -m some-builder -c model_reasoning_effort=medium -"}) == \
        {"TESTER_MODEL": "some-tester", "TESTER_EFFORT": "low", "BUILDER_MODEL": "some-builder", "BUILDER_EFFORT": "medium"}


def alive(pid: int) -> bool:
    if WIN:
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    try:                                           # a killed child the system has not reaped yet is not alive
        with open(f"/proc/{pid}/stat") as f:
            return f.read().split(") ", 1)[1][0] != "Z"
    except OSError:
        return False


HANG = '''import subprocess, sys
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)"])
open(sys.argv[1], "w").write(str(child.pid))
sys.stdin.read()
child.wait()
'''


def test_a_hung_agent_is_killed_at_the_time_limit_and_the_run_stops_as_agent(tmp_path):
    """A tester CLI that never answers (2026-10-26: one sat idle for 20 minutes)
    must not hold the run: past GAN_AGENT_TIMEOUT its whole process tree is
    killed, the call counts as failed, and the run ends as AGENT."""
    spec_dir, env = setup(tmp_path, "pass")
    hang, pidfile = tmp_path / "hang_agent.py", tmp_path / "child.pid"
    hang.write_text(HANG, encoding="utf-8")
    env.update(GAN_TESTER_CMD=f'"{sys.executable}" "{hang}" "{pidfile}"', GAN_AGENT_TIMEOUT="3")
    t0 = time.monotonic()
    p = subprocess.run([sys.executable, str(HERE / "rounds.py"), str(spec_dir)], input="", env=env,
                       capture_output=True, text=True, timeout=240)
    took = time.monotonic() - t0
    out = p.stdout + p.stderr
    assert p.returncode == 3, out                  # rounds.py's exit code for AGENT
    assert "tester TIMED OUT after 3s" in out and "tester exit 124" in out, out
    assert took < 120, f"the run took {took:.0f}s; the limit was 3s"
    child = int(pidfile.read_text())
    for _ in range(50):
        if not alive(child):
            break
        time.sleep(0.2)
    assert not alive(child), "the hung CLI's own child survived: only the wrapper was killed"
    summary = json.loads((spec_dir / "run" / "rounds.json").read_text())
    assert summary["verdict"] == "AGENT", summary


def test_the_time_limit_passes_a_normal_call_through_and_cuts_a_slow_one(tmp_path):
    import agent_run
    shell = os.environ.get("GAN_BASH", "bash")
    py = f'"{sys.executable}"'
    rc, out, err, timed = agent_run.run_limited([shell, "-c", f'{py} -c "import sys; print(sys.stdin.read().upper())"'],
                                                "hello", str(tmp_path), dict(os.environ), seconds=60)
    assert (rc, out.strip(), timed) == (0, "HELLO", False), (rc, out, err)
    t0 = time.monotonic()
    rc, out, err, timed = agent_run.run_limited([shell, "-c", f'{py} -c "import time; time.sleep(120)"'],
                                                "", str(tmp_path), dict(os.environ), seconds=2)
    assert (rc, timed) == (agent_run.TIMED_OUT, True) and "timed out after 2s" in err, (rc, err)
    assert time.monotonic() - t0 < 60
    os.environ.pop("GAN_AGENT_TIMEOUT", None)
    assert agent_run.limit() == agent_run.DEFAULT == 900


def test_a_test_file_that_does_not_parse_is_rewritten_whole_and_the_loop_goes_on(tmp_path):
    """2026-11-13, the first pairs_Tracker run: the tester's file had an
    IndentationError and the loop crashed in the freeze. Now it is the tester's
    own-code fault: the whole file is rewritten from the spec in round 2, told
    only that it could not run, and the builder is not called again."""
    p, run, log = run_case(tmp_path, "test-file-syntax")
    out = p.stdout + p.stderr
    assert p.returncode == 0, out
    assert "Traceback" not in out, out
    summary = json.loads((run / "rounds.json").read_text())
    assert summary["verdict"] == "PASS" and len(summary["rounds"]) == 2, summary
    assert [w["how"] for w in summary["wrong_tests"]] == ["test-file error"], summary["wrong_tests"]
    assert summary["wrong_tests"][0]["round"] == 1, summary["wrong_tests"]
    assert len(prompts(log, "builder")) == 1
    testers = prompts(log, "tester")
    assert len(testers) == 2 and "Your test file could not run." in testers[1], testers
    for t in testers:
        assert 'got = count_words("a a a")' not in t and "IndentationError" not in t
