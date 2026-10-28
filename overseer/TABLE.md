# What the overseer does when a run ends (Overseer, DoD box 2)

One card gets at most `OVERSEER_TRIES` tries (default 3). A try is one go at a
step that can fail: making the plan, writing the spec, or one `gan.sh` run.
When the tries are used up, the card goes to Parked with the last reason, and
the next card starts. A question for Andrew does not use a try.

| How it ended | Row | What the overseer does |
|---|---|---|
| `gan.sh` PASSED | `PASSED` | Done, with the branch. Not merged: merging is Andrew's. |
| an agent call failed or timed out (`AGENT`) | `AGENT` | Run the spec again, on a new branch. |
| stopped after round 1, and every failure is a behaviour failure that its second reading did not confirm as the code's ([[Wrong-Tests]] box 2) | `STOPPED-wrong-test` | Needs you, about those failures only. May be a wrong test, not wrong code: no fix round. Asks Andrew with the failing names, their hand-written messages and the test file's path. He answers `code`, `test <names>` or `park`. |
| stopped at any other sign-off (nobody answers, so it stops), including after round 1 when the second reading confirmed every failure as the code's | `STOPPED` | Continue the stopped run with `y` (`gan.sh --resume`): a fix round. |
| the spec needs a technical decision (`HALT`, spec-fault) | `HALT-spec-fault` | Needs you. The spec is not edited. Asks Andrew with the decision and a proposed edit. He answers `yes`, `edit <his decision>` or `park`. |
| Andrew's `test <names>` named tests that are not failing (`HALT`) | `HALT-answer` | Needs you again, with the same question and what was wrong with the answer. |
| any other `HALT` (a harness fault, or a tester fault a human must decide) | `HALT` | Parked, with the reason. |
| the same behaviour failure survived builder rounds (`STALL`) | `STALL` | Parked, with a proposed split into smaller cards on a status line, after a light prune (below). The overseer never writes cards itself ([[Feature-Board]] box 3); Andrew adds them. |
| the round limit (`CAP`) | `CAP` | Parked, with a pruned split, as for `STALL`. |
| `spec_check.py` or `target.py` refused the spec, or the writer's spec broke the overseer's own rules (a source line that does not match its file, or a file named with no source) | `SPEC-REFUSED` | Write the spec again, with the reasons. |
| the writer could not find a fact the card needs in the codebase, and would not guess (`===CANNOT===`) | `WRITER-CANNOT` | Needs you, with the writer's questions. He answers `edit <the facts>` or `park`. |
| the spec writer failed or printed no spec | `WRITER-FAILED` | Ask the writer again. |
| `gan.sh <codebase> --scan` made no plan | `NO-PLAN` | Make the plan again. |
| `gan.sh` refused the run before starting (exit 2) | `GAN-REFUSED` | Parked, with gan.sh's reason. |
| the plan's own deprecated-call fix round failed, before the spec ran | `FIX-ROUND-FAILED` | Parked, with the reason. |
| the spec passed but the codebase's gate failed on the branch | `GATE-FAILED` | Parked, with the reason. |
| the round passed but the code failed one of the spec's own `## Examples`, so gan.py did not place it (`ANCHOR`, [[Quest-Checks]] box 2) | `ANCHOR` | Run the spec again, on a new branch. |
| the round passed but the tester's tests caught too few planted bugs, so gan.py did not place it (`WEAK-TESTS`, [[Quest-Checks]] box 3) | `WEAK-TESTS` | Run the spec again, on a new branch. |

The code holds the same rows (`overseer/run.py`, `TABLE`), and a drill checks
that this file and the code list the same rows, and runs every one.

## The light prune (Andrew, 2026-10-27 01:19)

A proposed split is checked before it goes on the card:
1. Code drops any piece that is not `- <project>: <what>`, whose project has no
   codebase in `steward/coverage.toml` (board.py's own rule), that repeats
   another piece, or that is the original card again. At most four are kept.
2. A separate call (`OVERSEER_PRUNER`; not the call that proposed the split)
   keeps or drops each remaining piece and says whether the kept pieces still
   cover the card.
3. Two or more kept pieces that cover the card: the status line reads
   `proposed split (pruned; add them yourself): ...`. Otherwise:
   `no clean split found: <why>`.

