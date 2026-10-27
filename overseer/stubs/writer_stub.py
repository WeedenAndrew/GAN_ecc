"""A stub spec writer (and split proposer, prune checker, spec-edit proposer) for the run.py drills.

Reads the prompt on stdin. By its first line:
  PROPOSE A SPLIT     prints STUB_SPLIT, or five canned pieces, three of which the code prune must drop
  PRUNE THE SPLIT     prints STUB_PRUNE, or "KEEP 1 / KEEP 2 / COVERS: yes"
  PROPOSE A SPEC EDIT prints one canned sentence
  anything else       a spec: STUB_WRITER_SEQ gives one reply per call (default good):
                      good | existing | noblocks | wrongplan | module | fail
Each call's working folder is appended to STUB_RECORD/writer-cwd.txt, and whether a
.git folder or a harness folder is visible from it.
Every prompt is saved as STUB_RECORD/writer-prompt-<n>.md.
"""
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _seq import nth  # noqa: E402

prompt = sys.stdin.read()
rec = Path(os.environ["STUB_RECORD"])
n = len(list(rec.glob("writer-prompt-*.md"))) + 1
(rec / f"writer-prompt-{n}.md").write_text(prompt, encoding="utf-8")
with (rec / "writer-cwd.txt").open("a", encoding="utf-8") as f:
    here = Path.cwd()
    f.write(f"{here}|{sorted(p.name for p in here.iterdir())}\n")
if os.environ.get("STUB_HANG") == f"writer:{n}":          # box 4: hang so a drill can kill the overseer
    import time
    (rec / "hanging.txt").write_text(f"writer call {n}")
    time.sleep(600)

if prompt.startswith("PROPOSE A SPLIT"):
    print(os.environ.get("STUB_SPLIT") or "\n".join([
        "Here is a split:",
        "- GAN_ecc: count the words in one line",
        "- GAN_ecc: count the words in one line",
        "- network_Basilisk: something the board refuses",
        "- GAN_ecc: read the lines of a file one by one",
        "- GAN_ecc: add a helper that counts words"]))
    sys.exit(0)
if prompt.startswith("PRUNE THE SPLIT"):
    print((os.environ.get("STUB_PRUNE") or "KEEP 1\nKEEP 2\nCOVERS: yes").replace("\\n", "\n"))
    sys.exit(0)
if prompt.startswith("PROPOSE A SPEC EDIT"):
    print("Say that an empty string returns an empty dict.")
    sys.exit(0)

mode = nth("writer", "STUB_WRITER_SEQ", "good")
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
- **Module:** {"wordcount_helper" if mode == "module" else "feature"}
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
