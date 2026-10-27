"""A stub gan.sh for the run.py drills. Records every call and what its stdin held.

    gan_stub.py <target> --scan        prints the install prompt, reads stdin, prints `plan: <STUB_PLAN>`
    gan_stub.py <target> <spec>        prints the sign-off prompt, reads stdin, prints the verdict banner

STUB_GAN_PLAN=fail makes the plan step fail. STUB_GAN_RUN = passed (default) | stopped.
Each call appends one JSON line to STUB_RECORD/gan-calls.jsonl.
"""
import json
import os
import sys
from pathlib import Path

args = sys.argv[1:]
print("   run these commands? [y/N] " if args[1:] == ["--scan"] else "   Continue to the next round? [y/N] ",
      end="", flush=True)
answer = sys.stdin.readline()
print(answer.strip())
rec = os.environ.get("STUB_RECORD")
if rec:
    with Path(rec, "gan-calls.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"argv": args, "stdin": answer}) + "\n")

if args[1:] == ["--scan"]:
    if os.environ.get("STUB_GAN_PLAN") == "fail":
        print("the steward could not reach PyPI", file=sys.stderr)
        sys.exit(1)
    print("not run: the plan reads the venvs as they are now")
    print(f"plan: {os.environ['STUB_PLAN']}")
    sys.exit(0)

if os.environ.get("STUB_GAN_RUN", "passed") == "stopped":
    print(f"=== STOPPED: branch gan/{args[0]}-20261027-000000 ===")
    sys.exit(1)
print(f"=== PASSED: branch gan/{args[0]}-20261027-000000 ===")
sys.exit(0)
