"""A stub spec_check.py / target.py for the run.py drills.

    check_stub.py <name> --spec <spec.md>

Exits 2 with a REFUSED line for the first STUB_CHECK_FAIL_TIMES calls (default: every
call) when <name> is in STUB_CHECK_FAIL; otherwise 0. Each call appends one line to
STUB_RECORD/check-calls.txt.
STUB_CHECK_HEAD=1: target_check refuses a spec whose plan's head is not STUB_REPO's HEAD, as target.py does.
"""
import os
import sys
from pathlib import Path

name, rest = sys.argv[1], sys.argv[2:]
rec = Path(os.environ["STUB_RECORD"])
with (rec / "check-calls.txt").open("a", encoding="utf-8") as f:
    f.write(f"{name} {' '.join(rest)}\n")
if name in os.environ.get("STUB_CHECK_FAIL", "").split(","):
    counter = rec / f"fail-{name}.count"
    n = int(counter.read_text()) if counter.exists() else 0
    counter.write_text(str(n + 1))
    if n < int(os.environ.get("STUB_CHECK_FAIL_TIMES", "999")):
        print(f"REFUSED: {name}: ## Errors section is missing")
        sys.exit(2)
if os.environ.get("STUB_CHECK_HEAD") == "1" and name == "target_check":   # target.py's stale-plan check
    import json, re, subprocess
    spec = Path(rest[rest.index("--spec") + 1]).read_text(encoding="utf-8")
    plan = re.search(r"^\s*- plan `([^`]+)`", spec, re.M).group(1)
    p = Path(plan) if Path(plan).is_absolute() else Path(os.environ["STUB_REPO"]) / plan
    made = json.loads(p.read_text(encoding="utf-8"))["head"]
    now = subprocess.run(["git", "-C", os.environ["STUB_REPO"], "rev-parse", "HEAD"],
                         capture_output=True, text=True).stdout.strip()
    if made != now:
        print(f"REFUSED: the plan is stale: it was made at GAN_ecc {made[:10]}, which is now at {now[:10]}",
              file=sys.stderr)
        sys.exit(2)
print(f"{name}: ok")
