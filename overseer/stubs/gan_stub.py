"""A stub gan.sh for the run.py drills. Records every call and what its stdin held.

    gan_stub.py <target> --scan                    install prompt, reads stdin, prints `plan: <STUB_PLAN>`
    gan_stub.py <target> <spec> [--resume <b>]     sign-off prompt, reads stdin, writes <spec>/run/rounds.json,
                                                   prints the verdict banner

STUB_PLAN_SEQ: ok | fail per plan call (default ok).
STUB_GAN_SEQ: one outcome per spec call (default passed): passed, wrong, stopped, stopped1, agent,
  specfault, badanswer, halt, stall, cap, refused, fixround, gate.
Each call appends one JSON line to STUB_RECORD/gan-calls.jsonl.
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _seq import nth  # noqa: E402

args = sys.argv[1:]
scan = args[1:] == ["--scan"]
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
    print("not run: the plan reads the venvs as they are now")
    print(f"plan: {os.environ['STUB_PLAN']}")
    sys.exit(0)

target, spec = args[0], Path(args[1])
runs = len((rec / "gan-calls.jsonl").read_text().splitlines())
branch = args[args.index("--resume") + 1] if "--resume" in args else f"gan/{target}-20261027-0000{runs:02d}"
mode = nth("gan", "STUB_GAN_SEQ", "passed")


def rounds(verdict, reason, history):
    (spec / "run").mkdir(parents=True, exist_ok=True)
    (spec / "run" / "rounds.json").write_text(json.dumps({"verdict": verdict, "reason": reason, "rounds": history}))


r1 = lambda failing: [{"round": 1, "ifc_blocked": False, "passed": 4, "total": 5, "failing": failing}]  # noqa: E731
r2 = [{"round": 1, "ifc_blocked": False, "passed": 4, "total": 5, "failing": {"behaviour": ["test_x"]}},
      {"round": 2, "ifc_blocked": False, "passed": 4, "total": 5, "failing": {"behaviour": ["test_x"]}}]
done = {"passed": ("PASS", "every test green in round 1", r1({})),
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
        "gate": ("PASS", "every test green in round 1", r1({}))}
if mode == "refused":
    print("REFUSED wc: its ## Steward plan is not this run's plan", file=sys.stderr)
    sys.exit(2)
if mode == "fixround":
    print(f"fix round clock.py: NOT fixed\n=== STOPPED: branch {branch} ===")
    sys.exit(1)
verdict, reason, history = done[mode]
rounds(verdict, reason, history)
if mode == "passed":
    print(f"=== PASSED: branch {branch} ===")
    sys.exit(0)
print(f"== {verdict}  {reason} ==\n=== STOPPED: branch {branch} ===")
sys.exit(1)
