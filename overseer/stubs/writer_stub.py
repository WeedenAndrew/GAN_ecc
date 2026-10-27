"""A stub spec writer for the run.py drills: reads the prompt on stdin, prints canned blocks.

STUB_WRITER picks the reply: good (default) | existing | noblocks | wrongplan | fail.
STUB_RECORD is a folder; the prompt is saved there as writer-prompt.md.
"""
import os
import re
import sys
from pathlib import Path

prompt = sys.stdin.read()
rec = os.environ.get("STUB_RECORD")
if rec:
    Path(rec, "writer-prompt.md").write_text(prompt, encoding="utf-8")
mode = os.environ.get("STUB_WRITER", "good")
if mode == "fail":
    print("the model is unavailable", file=sys.stderr)
    sys.exit(3)
if mode == "noblocks":
    print("Here is your spec! It counts words.")
    sys.exit(0)

plan = re.search(r"^\s*- plan `([^`]+)`", prompt, re.M).group(1)
codebase = re.search(r"^\s*- codebase `([^`]+)`", prompt, re.M).group(1)
if mode == "wrongplan":
    plan = "harness/plans/GAN_ecc/19990101-000000/plan.json"
path = "harness/ratchet.py" if mode == "existing" else "harness/wordcount_helper.py"

print(f"""===SPEC NAME===
word-count-helper
===SPEC===
# word-count-helper

## What it must do
- R1: count the words in a string. Done when `count("a b") == 2`.

## Errors
- A non-string raises `TypeError`.

## Edge cases
- `count("") == 0`.

## Non-functional
- Pure function, no I/O.

## Resources
none — pure calculation; no infrastructure.

## Contract
- **Module:** wordcount_helper
- **Public:** count
- **Signature:** count(text: str) -> int
- **Returns:** the number of whitespace-separated words
- **Raises:** TypeError when text is not a str
- **Side effects:** none
- **Frozen:** yes (assumed)

## Do Not
- Do not read files.

## Target
- codebase `{codebase}`
- path `{path}`

## Steward
- plan `{plan}`
===INTAKE===
Card: GAN_ecc: add a helper that counts words
Q1: what counts as a word? Assumed: whitespace-separated.
R1: approved by the overseer on assumption, not by Andrew.
===END===""")
