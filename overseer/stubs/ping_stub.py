"""A stub Windows ping: appends $OVERSEER_PING_TEXT to STUB_RECORD/pings.txt; STUB_PING_FAIL=1 fails."""
import os
import sys
from pathlib import Path

with Path(os.environ["STUB_RECORD"], "pings.txt").open("a", encoding="utf-8") as f:
    f.write(os.environ.get("OVERSEER_PING_TEXT", "") + "\n")
sys.exit(1 if os.environ.get("STUB_PING_FAIL") else 0)
