"""A stub spec_check.py / target.py for the run.py drills.

    check_stub.py <name> --spec <spec.md>

Exits 2 with a REFUSED line for the first STUB_CHECK_FAIL_TIMES calls (default: every
call) when <name> is in STUB_CHECK_FAIL; otherwise 0. Each call appends one line to
STUB_RECORD/check-calls.txt.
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
print(f"{name}: ok")
