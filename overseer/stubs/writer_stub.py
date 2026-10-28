"""A stub spec writer (and split proposer, prune checker, spec-edit proposer) for the run.py drills.

Reads the prompt on stdin. By its first line:
  PROPOSE A SPLIT     prints STUB_SPLIT, or five canned pieces, three of which the code prune must drop
  PRUNE THE SPLIT     prints STUB_PRUNE, or "KEEP 1 / KEEP 2 / COVERS: yes"
  PROPOSE A SPEC EDIT prints one canned sentence
  anything else       a spec: STUB_WRITER_SEQ gives one reply per call (default good):
                      good | existing | noblocks | wrongplan | module | fail
                      | cannot (===CANNOT===) | badsource (a source line that misquotes its file)
                      | uncited (names rounds.json, sources none) | nosources (no ===SOURCES===)
                      | twouncited (a misquoted source, and rounds.json and quest.json uncited)
                      | metaremark (the intake says spec_check.py was not run, as the real writer did)
                      | fixture / nofixture (an edge case names a made-up path, listed as a fixture or not)
                      | realfixture (calls a real file of the copy a fixture)
                      | andrew / noandrew / fakeandrew / andrewcode (the intake names Vault-Note.md from the
                        card's note: cited as Andrew's words, not cited, misquoted, or his words standing in
                        for harness/ratchet.py) | andrewrun (names run.txt, a file only under evidence/,
                        from Andrew's words)
Each call's working folder is appended to STUB_RECORD/writer-cwd.txt, with every file in it
(relative paths, recursively).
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
    f.write(f"{here}|{sorted(p.relative_to(here).as_posix() for p in here.rglob('*') if p.is_file())}\n")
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
if mode == "cannot":
    print("I looked.\n===CANNOT===\n- Where is rounds.json written, and which fields does it hold?\n===END===")
    sys.exit(0)

plan = re.search(r"^\s*- plan `([^`]+)`", prompt, re.M).group(1)
codebase = re.search(r"^\s*- codebase `([^`]+)`", prompt, re.M).group(1)
if mode == "wrongplan":
    plan = "harness/plans/GAN_ecc/19990101-000000/plan.json"
path = "harness/ratchet.py" if mode == "existing" else "harness/wordcount_helper.py"
sources = {"badsource": "harness/ratchet.py:1: # a line that is not there",
           "uncited": "none",
           "twouncited": "harness/ratchet.py:1: # not that line",
           "fixture": "- `harness/ratchet.py:1: # an existing file`\n- fixture: `evidence/a/b/run.txt`",
           "nofixture": "- `harness/ratchet.py:1: # an existing file`",
           "realfixture": "- fixture: `harness/ratchet.py`",
           "andrew": "- `harness/ratchet.py:1: # an existing file`\n- andrew: from Vault-Note.md:12 (known gaps)",
           "noandrew": "- `harness/ratchet.py:1: # an existing file`",
           "fakeandrew": "- `harness/ratchet.py:1: # an existing file`\n- andrew: from Vault-Note.md:99",
           "andrewrun": "- `harness/ratchet.py:1: # an existing file`\n- andrew: each folder names its spec in run.txt",
           "andrewcode": "- andrew: from Vault-Note.md:12 (known gaps); the check is harness/ratchet.py:1"}.get(mode, "- `harness/ratchet.py:1: # an existing file`")

print(f"""===SPEC NAME===
word-count-helper
===SPEC===
# word-count-helper

## What it must do
- R1: count the words in a string. Done when `count("a b") == 2`.

## Errors
- A non-string raises `TypeError`.

## Edge cases
- `count("") == 0`.{chr(10) + "- A file deeper down, such as `evidence/a/b/run.txt`, is not read." if mode in ("fixture", "nofixture") else ""}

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

## Examples
- `count("a b")` → `2`
- `count(3)` raises `TypeError`

## Do Not
- Do not read files.{chr(10) + "- Read the run's `rounds.json`." if mode in ("uncited", "twouncited") else ""}{chr(10) + "- Read `quest.json` too." if mode == "twouncited" else ""}

## Target
- codebase `{codebase}`
- path `{path}`

## Steward
- plan `{plan}`
===INTAKE===
Card: GAN_ecc: add a helper that counts words
Q1: what counts as a word? Assumed: whitespace-separated.
R1: approved by the overseer on assumption, not by Andrew.{chr(10) + "The card comes from Vault-Note.md, line 12." if mode in ("andrew", "noandrew", "fakeandrew", "andrewcode") else ""}{" The check it means is in harness/ratchet.py." if mode == "andrewcode" else ""}{chr(10) + "Each evidence folder names its spec in run.txt." if mode == "andrewrun" else ""}
{"- `spec_check.py` was not run here. The overseer runs it." if mode == "metaremark" else ""}
{"" if mode == "nosources" else "===SOURCES===" + chr(10) + sources}
===END===""")
