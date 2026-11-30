# Intake: blackjack-split

Grill-Me interview, Claude Code Overseer (Opus 5.5), 2026-11-29 into
2026-11-30. Scanner-comparison arm, protocol `docs/plans/scanner-comparison.md`.

## Transcript

Turns are verbatim. Where an assistant turn repeated the whole working
draft in a code block, the block is marked `[working draft, as then]`; the
final draft is `spec.md`.

**Andrew:** linux should e active keep the spec and move on

**Overseer:** Keeping the double-down spec as it is. Before spec 2 starts,
two problems:

1. Linux is still off. I checked `linux_status` again just now and it still
   says `NOT READY: isolation not in force (interop)`. [...] To fix it, run
   `watcher\setup-gan-lab-wsl.cmd` again. If that doesn't clear it, run
   `watcher\recover-wsl.cmd`.
2. I can't save files in this chat. [...] I can't read `Fantasy_Blackjack/`
   either, because it's outside my allowed folders. I'm working from the
   vault note: 6 decks, S17, 3:2, double after split on, no resplitting aces,
   and a roadmap step to "add double down and split".

Spec 2, question 1 of the interview. The roadmap item that pairs with double
down is split. I propose spec 2 be **`blackjack-split`**: the split rules as
a pure standalone module, built the same way as double-down. [...] Is split
the second spec, or do you want something else, such as canonical
settlement? *If you don't answer, I'll assume `blackjack-split` and draft its
first requirement, SP-R1 `can_split(...)`, for your verdict.*

**Andrew:** split is fine go ahead

**Overseer:** SP-R1 (proposed): `can_split(ranks, hands=1, split_aces=False)`.
Goal: say whether a hand may be split right now. Behavior: exactly two cards
of the same rank → `True`; two different ten-value cards → `False`
(**Assumption A: only matching ranks split**); three or more cards → `False`;
`split_aces` true → `False`; `hands == 4` → `False` (**Assumption B: at most
4 hands**, which allows 3 splits). Errors, Contract, the 12 examples and the
Do Not list as recorded in `spec.md`. **Do you approve SP-R1 as written, want
edits (especially to Assumption A or B), or reject it?** *Until you give a
verdict, SP-R1 stays proposed and I won't propose SP-R2.*

**Andrew:** approved

**Overseer:** SP-R1 is approved and recorded. `[working draft, as then]`
SP-R2 (proposed): `split_result(bet, outcome)`, the net chip change for one
split hand. Goal: settle a single split hand correctly; the rules contract
once caught `is_blackjack()` returning true for a split 21. `"win"` → `bet`,
`"push"` → `0`, `"lose"` → `-bet`; `"blackjack"` refused; chips `int` only.
Errors, Contract, the 8 examples and the Do Not list as recorded in
`spec.md`. **Do you approve SP-R2, want edits, or reject it?** *Until you
give a verdict, it stays proposed. If you reject it, the spec stops at
SP-R1.*

**Andrew:** approved

**Overseer:** SP-R2 is approved and recorded. `[working draft, as then]`
**Is the split scope complete at SP-R1 and SP-R2?** [...] *If you don't
answer, I'll treat it as complete.*

**Andrew:** yes but pause for right now until I drop .

**Overseer:** Paused. [...]

**Andrew (2026-11-30):** Continue from PICKUP.md. [...] Then resume the
paused Grill-Me [...] finish with both specs passing spec_check.py. Planning
and structure only.

## Notes

- **Target:** standalone module inside GAN_ecc (no `## Target`, no
  `## Steward`, no plan needed), matching the Goblin baseline's new-file specs.
- **Language:** Python (default; not asked separately, set by the comparison protocol).
- **Source evidence:** the vault note `Projects/Fantasy_Blackjack.md` (house
  rules, roadmap). `Fantasy_Blackjack/backend/app` and `rules/` were outside
  the Overseer's readable folders and were not read.
- **Stated defaults, accepted with the approvals:** Assumption A (only
  matching ranks split, not any two ten-value cards); Assumption B (at most
  4 hands); Frozen: yes; Resources none.
- **Verdicts:** SP-R1 approved; SP-R2 approved; scope complete at SP-R1 and
  SP-R2 ("yes but pause for right now until I drop .").
- **Revisions to earlier decisions:** none.
- **Rejected proposals:** none.

## Checker

Not yet run. Andrew runs it; output and exit code are appended here.

Run 20261130 00:49:24 (America/Denver) on the PC through the watcher checks lane (job `spec-check`, request `spec-split-1`, folder `checks/runs/spec-split-1-20261130-004924`), with the repository interpreter:

```
harness/.venv-rounds/Scripts/python.exe harness/spec_check.py --spec harness/specs/blackjack-split/spec.md
```

Output: (none: no REFUSED lines)

Exit code: 0
