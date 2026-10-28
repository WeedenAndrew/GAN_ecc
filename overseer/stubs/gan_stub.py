"""A stub gan.sh for the run.py drills. Records every call and what its stdin held.
It prints the way the real harness/gan.py does: say() puts three spaces before every line
(gan.py:84-86) and banner() prints `== text ==` in bold (gan.py:89-90), so the drills read
the same shapes a real run prints (found 2026-10-27: an unindented stub hid a real bug).

    gan_stub.py <target> --scan                    install prompt, reads stdin, prints `plan: <STUB_PLAN>`
    gan_stub.py <target> <spec> [--resume <b>]     sign-off prompt, reads stdin, writes <spec>/run/rounds.json,
                                                   prints the verdict banner

STUB_LEAK=1 (box 3's drill) makes every spec call leak on purpose: it prints test source, pytest's
generated comparison, the builder's commands and a traceback, all carrying STUB_MARK_TESTS or
STUB_MARK_CODE; puts a marker on a second line of the rounds.json reason; and leaves a real stopped
round on disk (stubs/stopped-run, with the tests' expected value replaced by the marker) plus code
holding the code marker. Everything it offered is also saved raw in STUB_RECORD/gan-raw.txt.
STUB_PLAN_SEQ: ok | fail per plan call (default ok).
STUB_FRESH_PLAN=1 makes each plan call write a new plan at STUB_REPO's HEAD (fresh-<n>/plan.json).
STUB_GAN_SEQ: one outcome per spec call (default passed): passed, wrong, stopped, stopped1, agent,
  specfault, badanswer, halt, stall, cap, refused, fixround, gate, anchor, weak.
  anchor / weak: the round passes, then gan.py's spec anchors or mutation score keep the module
  off the branch (run/quest.json, as gan.py writes it; weak also leaves run/mutation.json).
Each call appends one JSON line to STUB_RECORD/gan-calls.jsonl.
Box 4: STUB_GIT=1 makes a spec call do what gan.py does in git (in the repo STUB_REPO): a new
branch and worktree in the system temp folder (or, with --resume, a worktree on the given branch,
failing as gan.py does if that branch is still checked out), removed when the call ends.
STUB_HANG=gan:<n> makes the n-th call (counting every call) hang after that, writing
STUB_RECORD/hanging.txt, so a drill can kill the overseer mid-run.
"""
import subprocess
import tempfile
import time
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _seq import nth  # noqa: E402

args = sys.argv[1:]
scan = args[1:] == ["--scan"]
def say(text):
    for line in text.splitlines():
        print("   " + line, flush=True)


def banner(text):
    print(f"\n\033[1m== {text} ==\033[0m", flush=True)


print("   run these commands? [y/N] " if scan else "   Continue to the next round? [y/N] ", end="", flush=True)
answer = sys.stdin.read()
print(answer.strip())
rec = Path(os.environ["STUB_RECORD"])
with (rec / "gan-calls.jsonl").open("a", encoding="utf-8") as f:
    f.write(json.dumps({"argv": args, "stdin": answer}) + "\n")

if scan:
    if nth("plan", "STUB_PLAN_SEQ", "ok") == "fail":
        print("the steward could not reach PyPI", file=sys.stderr)
        sys.exit(1)
    say("not run: the plan reads the venvs as they are now")
    banner("the steward on GAN_ecc and its target, before any spec is written")
    say("# GAN_ecc plan\nNone.")
    plan = os.environ["STUB_PLAN"]
    if os.environ.get("STUB_FRESH_PLAN") == "1":             # a new plan at the repo's HEAD, as gan.py makes
        head = subprocess.run(["git", "-C", os.environ["STUB_REPO"], "rev-parse", "HEAD"],
                              capture_output=True, text=True).stdout.strip()
        n = len([x for x in (rec / "gan-calls.jsonl").read_text().splitlines() if '"--scan"' in x])
        fresh = Path(plan).parent.parent / f"fresh-{n}" / "plan.json"
        fresh.parent.mkdir(parents=True, exist_ok=True)
        fresh.write_text(json.dumps({"target": args[0], "head": head}), encoding="utf-8")
        plan = str(fresh)
    say(f"plan: {plan}")
    sys.exit(0)

target, spec = args[0], Path(args[1])
runs = len((rec / "gan-calls.jsonl").read_text().splitlines())
branch = args[args.index("--resume") + 1] if "--resume" in args else f"gan/{target}-20261027-0000{runs:02d}"
mode = nth("gan", "STUB_GAN_SEQ", "passed")
tree = None
if os.environ.get("STUB_GIT") == "1":
    repo = os.environ["STUB_REPO"]
    tree = tempfile.mkdtemp(prefix="gan-run-") + "/repo"
    add = ["worktree", "add", "-q", tree, branch] if "--resume" in args else \
          ["worktree", "add", "-q", "-b", branch, tree, "main"]
    g = subprocess.run(["git", "-C", repo, *add], capture_output=True, text=True)
    if g.returncode != 0:
        print(f"could not make the worktree: {g.stderr.strip()}", file=sys.stderr)
        sys.exit(2)
if os.environ.get("STUB_HANG") == f"gan:{runs}":
    (rec / "hanging.txt").write_text(f"gan call {runs}")
    time.sleep(600)
if tree:
    subprocess.run(["git", "-C", os.environ["STUB_REPO"], "worktree", "remove", "--force", tree], capture_output=True)


LEAK = os.environ.get("STUB_LEAK") == "1"
MT, MC = os.environ.get("STUB_MARK_TESTS", "MT"), os.environ.get("STUB_MARK_CODE", "MC")


def rounds(verdict, reason, history):
    (spec / "run").mkdir(parents=True, exist_ok=True)
    if LEAK:
        reason += f"\n  round 1 classify: tests/test_feature.py::test_two_words {MT}"
        fixture = Path(__file__).resolve().parent / "stopped-run" / "run"
        (spec / "run" / "tests").mkdir(exist_ok=True)
        (spec / "run" / "impl").mkdir(exist_ok=True)
        src = (fixture / "tests" / "test_feature.py").read_text(encoding="utf-8")
        (spec / "run" / "tests" / "test_feature.py").write_text(src.replace('"b": 2', f'"{MT}": 2'), encoding="utf-8")
        rep = (fixture / "report.xml").read_text(encoding="utf-8")
        (spec / "run" / "report.xml").write_text(rep.replace("'b': 2", f"'{MT}': 2"), encoding="utf-8")
        (spec / "run" / "impl" / "feature.py").write_text(f"def count_words(text):\n    return {{}}  # {MC}\n")
    rj = {"verdict": verdict, "reason": reason, "rounds": history}
    if mode == "caught":   # Wrong-Tests box 3: the loop caught a wrong test on its own (plus a field it never writes)
        rj["wrong_tests"] = [{"name": "test_two_words", "round": 1, "how": "second reading", "ticket": "lean",
                              "effort": "low", "source": f"assert count_words('a b') == 2  # {MT}"}]
    (spec / "run" / "rounds.json").write_text(json.dumps(rj))


def leak():
    if not LEAK:
        return
    lines = [f"   FAILED tests/test_feature.py::test_two_words - AssertionError: each distinct word is counted",
             f"E       assert {{'a': 1, 'b': 1}} == {{'a': 1, '{MT}': 2}}",
             f"    assert count_words(\"a b\") == {{\"a\": 1, \"{MT}\": 2}}, \"each distinct word is counted\"",
             f"   the builder ran: cat feature.py   # {MC}",
             f"def count_words(text):  # {MC}"]
    print("\n".join(lines))
    print(f"Traceback (most recent call last):\n  File \"feature.py\", line 2\n    return {{}}  # {MC}", file=sys.stderr)
    with (rec / "gan-raw.txt").open("a", encoding="utf-8") as f:
        f.write("\n".join(lines) + f"\n{MT}\n{MC}\n")


r1 = lambda failing: [{"round": 1, "ifc_blocked": False, "passed": 4, "total": 5, "failing": failing}]  # noqa: E731
r2 = [{"round": 1, "ifc_blocked": False, "passed": 4, "total": 5, "failing": {"behaviour": ["test_x"]}},
      {"round": 2, "ifc_blocked": False, "passed": 4, "total": 5, "failing": {"behaviour": ["test_x"]}}]
done = {"passed": ("PASS", "every test green in round 1", r1({})),
        "caught": ("PASS", "every test green in round 1", r1({})),
        "confirmed": ("STOPPED", "Andrew stopped the run after round 1",
                      [dict(r1({"behaviour": ["test_x"]})[0],
                            second_reading={"replaced": [], "confirmed": ["test_x"], "undecided": []})]),
        "halfread": ("STOPPED", "Andrew stopped the run after round 1",
                     [dict(r1({"behaviour": ["test_two_words", "test_x"]})[0],
                           second_reading={"replaced": [], "confirmed": ["test_x"], "undecided": ["test_two_words"]})]),
        "wrong": ("STOPPED", "Andrew stopped the run after round 1", r1({"behaviour": ["test_two_words"]})),
        "stopped": ("STOPPED", "Andrew stopped the run after round 2", r2),
        "stopped1": ("STOPPED", "Andrew stopped the run after round 1",
                     r1({"behaviour": ["test_two_words"], "contract-builder": ["test_name"]})),
        "agent": ("AGENT", "builder exit 124 in round 1", []),
        "specfault": ("HALT", "spec-fault contract failure: tests.test_feature::test_x - a human edits spec.md",
                      r1({"contract-spec": ["test_x"]})),
        "badanswer": ("HALT", "Andrew's answer `test test_two_words` after round 1: not failing behaviour tests "
                              "in this round: test_two_words", r1({"behaviour": ["test_two_words"]})),
        "halt": ("HALT", "harness bug: frozen tests changed: ['test_a']", r2),
        "stall": ("STALL", "survived 2 consecutive builder rounds: test_x", r2),
        "cap": ("CAP", "5 rounds without a pass", r2),
        "gate": ("PASS", "every test green in round 1", r1({})),
        "anchor": ("PASS", "every test green in round 1", r1({})),
        "weak": ("PASS", "every test green in round 1", r1({}))}
if mode == "refused":
    print("REFUSED wc: its ## Steward plan is not this run's plan", file=sys.stderr)
    sys.exit(2)
if mode == "fixround":
    say("fix round clock.py: NOT fixed")
    banner(f"STOPPED: branch {branch}")
    sys.exit(1)
verdict, reason, history = done[mode]
leak()
rounds(verdict, reason, history)
if mode in ("anchor", "weak"):
    run = spec / "run"
    if mode == "anchor":
        q = {"verdict": "ANCHOR", "anchors": "anchors: 2 of 3 passed",
             "why": 'line 41: `count("a b")` -> its expected value'}
        banner(f"ANCHOR  {spec.name}: anchors: 2 of 3 passed; not placed")
    else:
        q = {"verdict": "WEAK-TESTS", "mutation": "mutation score 0.40: 4 of 10 planted bugs caught (bar 0.60)"}
        (run / "mutation.json").write_text(json.dumps({"score": 0.4, "survivors": ["line 3: STUB_SURVIVOR Lt -> LtE"]}))
        banner(f"WEAK-TESTS  {spec.name}: {q['mutation']}; not placed")
    (run / "quest.json").write_text(json.dumps(q))
    banner(f"STOPPED: branch {branch}")
    sys.exit(1)
if mode in ("passed", "caught"):
    banner(f"PASSED: branch {branch}")
    say("run record: C:/x/harness/plans/GAN_ecc/1/run-1.md")
    sys.exit(0)
banner(f"{verdict}  {reason}")
banner(f"STOPPED: branch {branch}")
sys.exit(1)
