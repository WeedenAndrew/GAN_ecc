# Intake: blackjack-double-down

Grill-Me interview for the scanner-comparison arm, protocol
`docs/plans/scanner-comparison.md`.

## Transcript

**Gap, stated plainly:** the interview that produced DD-R1 and DD-R2 ran in
an earlier Overseer chat on 2026-11-29, before Andrew's 10:41 PM pause. That
transcript is not available: no copy exists in the repository, and
`watcher/state/overseer-switch.md` (11:46 PM) holds only an empty screen.
The turns below are the only ones on record.

**Andrew (2026-11-29, later chat):** linux should e active keep the spec and move on

**Overseer:** Keeping the double-down spec as it is. [The interview then
moved to blackjack-split; see `../blackjack-split/intake.md`.]

## Notes

- **Approval evidence:** DD-R1 and DD-R2 carry "(approved 2026-11-29)" in
  `spec.md`, written by the earlier chat. That mark and Andrew's "keep the
  spec and move on" are the only evidence; no verdict wording survives.
  Andrew should confirm both approvals before handover.
- **Target:** standalone module inside GAN_ecc (no `## Target`, no
  `## Steward`, no plan needed).
- **Language:** Python.
- **Source evidence:** house rules from the vault note
  `Projects/Fantasy_Blackjack.md` (6 decks, S17, 3:2, DAS on, no resplitting
  aces), as quoted in `spec.md`.
- **Revisions to earlier decisions:** none.

## Checker

Not yet run. Andrew runs it; output and exit code are appended here.

Run 20261130 00:49:22 (America/Denver) on the PC through the watcher checks lane (job `spec-check`, request `spec-dd-1`, folder `checks/runs/spec-dd-1-20261130-004922`), with the repository interpreter:

```
harness/.venv-rounds/Scripts/python.exe harness/spec_check.py --spec harness/specs/blackjack-double-down/spec.md
```

Output: (none: no REFUSED lines)

Exit code: 0
