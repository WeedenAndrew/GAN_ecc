"""A stub overseer/feedback.py: prints STUB_FEEDBACK (JSON) or one canned entry; records the call."""
import json
import os
import sys
from pathlib import Path

with Path(os.environ["STUB_RECORD"], "feedback-calls.txt").open("a", encoding="utf-8") as f:
    f.write(" ".join(sys.argv[1:]) + "\n")
print(os.environ.get("STUB_FEEDBACK") or json.dumps(
    [{"name": "test_two_words", "type": "AssertionError", "message": "each distinct word is counted"}]))
