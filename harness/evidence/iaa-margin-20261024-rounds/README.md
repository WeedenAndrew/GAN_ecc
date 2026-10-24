# iaa-margin — the first real v1 run, 2026-10-24

LangGraph-Link DoD box 4, the real run. Run by Andrew on Windows:

    & "C:\Program Files\Git\bin\bash.exe" harness/rounds.sh harness/specs/iaa-margin --allow-prior-tests

**Result:** PASS in round 1. 29 of 29 tests passed; IFC PASS; 20 test
functions frozen. `rounds.json` is the summary, `round-1.v0.json` the round-1
record written before any feedback, `round-1.classify.txt` the classifier.

**What it shows:**
- the loop runs end to end with the real agents, through `rounds.sh` and
  LangGraph, and stops honestly;
- round 1 is a v0 run.

**What it does not show:** rounds 2 and later with real agents. The first
round passed, so no feedback flowed, no sign-off was asked and no state was
saved. Those paths are proven only by the drill (`../rounds-drill-20261024/`),
with stub agents on real Nitric.

**Prior tests on disk** (why `--allow-prior-tests` was passed): two earlier
runs' tests for this spec are in `evidence/`, and `run.json` lists them. The
builder ran **no commands** (`builder_actions: []` in `rounds.json`). Codex
reads files only through commands, so it read neither.

**Three runs of the same spec:** 65 tests (2026-10-23), 33 (today's v0
baseline) and 29 (this one), all clean. The tester's test count varies run
to run.

This run's raw CLI logs were not kept: `rounds.py` saved logs only from the
next commit on (`run/logs/`).
