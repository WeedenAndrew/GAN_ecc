# gan.sh --drill with the REAL agents — 2026-10-25

Steward-Installed, DoD box 4: ONE real run. Andrew ran it on Windows:

    & "C:\Program Files\Git\bin\bash.exe" harness/gan.sh --drill

The planted target (`harness/drills/gan/target/`) was copied into a temporary
git repo. Then:

1. **The plan, with a scan, before any spec** (`plan.md`, `plan.json`):
   cryptography 46.0.7 → 50.0.2 (7 vulnerabilities), and one deprecated
   call, `clock.py:6`, `datetime.datetime.utcnow()`.
2. **One spec written against it:** wordcount, with `## Target` and
   `## Steward`.
3. **ONE run onto ONE branch,** `gan/drill-target-20261025-032344`
   (`branch.txt`, `run.md`):
   - **the pin move;**
   - **the fix round:** real codex (gpt-6.1-sol) fixed it in one attempt,
     with a one-line change (`the-fix-and-the-pin.diff`). The target's own
     test passed, and the warning was gone;
   - **the spec:** real tester (claude-sonnet-5-5) and builder; 32/32 in
     round 1; placed at `wordcount.py`;
   - **the gate:** PASSED.

**A bug this run found** (`branch.txt`): the branch also carried two
`__pycache__/*.pyc` files. Running the target's tests inside the worktree
left them, and `git add -A` committed them. Fixed: each step now commits only
the files it changed. `test_gan.py` checks the branch holds exactly
`clock.py`, `requirements.txt` and `wordcount.py`; with the old `git add -A`
put back, that check fails.
