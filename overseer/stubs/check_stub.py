"""A stub spec_check.py / target.py for the run.py drills.

    check_stub.py <name> --spec <spec.md>

Exits 2 with a REFUSED line when <name> is in STUB_CHECK_FAIL; otherwise 0.
Each call appends one line to STUB_RECORD/check-calls.txt.
"""
import os
import sys
from pathlib import Path

name, rest = sys.argv[1], sys.argv[2:]
rec = os.environ.get("STUB_RECORD")
if rec:
    with Path(rec, "check-calls.txt").open("a", encoding="utf-8") as f:
        f.write(f"{name} {' '.join(rest)}\n")
if name in os.environ.get("STUB_CHECK_FAIL", "").split(","):
    print(f"REFUSED: {name}: ## Errors section is missing")
    sys.exit(2)
print(f"{name}: ok")
