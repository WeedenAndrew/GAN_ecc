# drill-rounds — v1's drill on Andrew's machine, 2026-10-24

LangGraph-Link DoD boxes 2–4. Stub agents, but the REAL custom_Database store
under `nitric start` (Docker Desktop) and the REAL Windows Credential Manager.

    & "C:\Program Files\Git\bin\bash.exe" harness/drill-rounds.sh

**Run 1 (`drill-rounds-console.txt`): 27 passed, 2 errors, in 806s.**
- Every round-loop test passed on real Nitric: the 10 drill cases, the
  snooping builder, the raw read of every saved record, and kill-then-resume
  parity.
- **The 2 errors were the drill's own bug, not the loop's.** The
  `test_ratchet.py` fixture started pytest with a stripped-down environment
  (`PATH=/usr/bin:/bin`), and on Windows Python cannot start without
  `SYSTEMROOT`. So no report was written. Fixed by passing the full
  environment, with an assertion that names the cause if it happens again.
- **Run 2, those two after the fix (`rerun-console.txt`): 11/11 passed**
  (test_ratchet.py, which now holds two more tests).
