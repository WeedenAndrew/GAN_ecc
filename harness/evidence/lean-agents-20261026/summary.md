# Lean-Agents box 5 — one real lean run, 2026-10-26

Run: `harness/rounds.sh harness/specs/prompt-compression-experiment`, on
Andrew's PC (driven by ChatGPT), with the four tester search folders moved
off the projects folder and back (all 31 test files restored, `git status`
clean of deletions). Agents: lean (`overhead/tickets.toml`), as
`print-agents.txt` beside this file shows. Drills first: `test-probe.txt` 24
passed, `drill-rounds.txt` 61 passed.

**Verdict: round 1 did not pass.** 96 of 98 tests passed. The run then
stopped at the sign-off prompt (`Continue to the next round? [y/N]`): the
prompt read no answer through the pipe, and an empty answer counts as no, so
`rounds.json` says `STOPPED` "Andrew stopped the run after round 1". Andrew
made no decision there. No fix round ran.

## The two failures are wrong tests, not wrong code

Checked in Claude's workspace, outside the loop, with the known pair kept in
`evidence/token-ledger-20261025/known-pair/`:

| tests | code | result |
|---|---|---|
| this run's 98 | this run's builder code | 2 failed, 96 passed |
| this run's 98 | the known-good code | **the same 2 failed**, 96 passed |
| the baseline's 166 | this run's builder code | **166 passed** |

- `test_decode_length_and_padding` expects `"babababab"` from the 9 bits
  `10101010 0` (bytes `0xAA 0x00`). Those bits decode to `"babababaa"`. The
  test's own arithmetic is wrong.
- `test_shorten_fence_indent_limit` expects the phrase after a 4-space-indented
  ```` ``` ```` to be shortened. The spec protects it: an indented run is not
  a fence, and "Protect an unmatched opening run through the end of the
  prompt" (`spec.md:112-113`).

So the tester wrote 2 wrong tests out of 98. Under the loop's rules a
behaviour failure regenerates the code, never the test, so a fix round would
have asked the builder to satisfy two tests that the spec contradicts. The
Lottery-Ticket search allowed at most 1 wrong test per answer and saw 0 and 1
for this ticket on this spec. Both failures are boundary tests, which is what
the `boundary-tests` cut asks for. That this cut caused them is a guess: one
run is too few to tell.

## Tokens and cost per call, against the Token-Ledger baseline

| call | measure | baseline (2026-10-25) | lean (this run) | change |
|---|---|---:|---:|---:|
| tester | our prompt tokens | 2,818 | 2,818 | 0% |
| tester | agent input (all) | 24,709 | 9,370 | −62.1% |
| tester | of it cached | 24,707 | 9,368 | |
| tester | output | 11,693 | 7,222 | −38.2% |
| tester | reported cost | $0.196 | $0.110 | −44.1% |
| tester | tests written | 166 | 98 | |
| builder | our prompt tokens | 2,816 | 2,816 | 0% |
| builder | agent input (all) | 20,636 | 11,060 | −46.4% |
| builder | of it cached | 13,440 | 4,864 | |
| builder | not cached | 7,196 | 6,196 | −13.9% |
| builder | output | 2,633 (+345 reasoning) | 2,767 (+445 reasoning) | +5.1% |
| builder | reported cost | none | none | |

Both tester calls were cold: each wrote its whole prefix to Claude's cache
(19,670 then, 9,368 now). The search's warm figure for this ticket was $0.093
a call. The builder reports no cost.

## What the numbers say

The tickets cut what each CLI reads by about half or more, as the searches
found: the tester's input by 62% and its cost by 44%, the builder's input by
46%. The tester also wrote fewer, shorter tests (98 against 166). The work did
not hold up: the baseline passed round 1 with 166 of 166; this run had 2 wrong
tests, one more than the search's bar allowed.

## Not verified

- Whether the two wrong tests come from the `boundary-tests` cut, from the
  lean set as a whole, or from chance. One run cannot say.
- How a fix round would have gone. None ran (the stop at the prompt).
- The tester's cost is Claude's own report; the builder's cost is not reported.
