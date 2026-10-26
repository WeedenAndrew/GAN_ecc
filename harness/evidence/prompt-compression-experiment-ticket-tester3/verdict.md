# Lottery-Ticket — the verdict, 2026-10-25

The smallest CLI setup whose work matches the baseline's, found by pruning one
cut at a time (the lottery ticket method) and judging the work by **mutation
testing**: 80 single-bug copies of the known-good code
(`prompt-compression-experiment`), and how many each set of tests catches.
Searches run by Andrew on Windows; evidence in
`harness/evidence/prompt-compression-experiment-ticket-{tester,tester2,tester3,builder,regrade}/`.

## Tester (Claude) — the winning ticket

```
claude -p --disable-slash-commands --safe-mode --system-prompt '<3 lines>' \
  --model claude-sonnet-5-5 --effort low --output-format json --strict-mcp-config \
  --disallowedTools Read Write Edit Bash Glob Grep NotebookEdit WebFetch WebSearch Agent Task
```

Against the loop's own command, these are the same calls, judged warm (after one
unjudged warm-up call):

| | cost per call (Claude's report) | output tokens | bugs caught of 80 | wrong tests | tests written |
|---|---:|---:|---|---|---|
| baseline (3 runs) | $0.177 | 9,623 | 71, 70, 71 | 0, 0, 0 | 114, 102, 129 |
| **ticket** (2 runs) | **$0.044 (−75%)** | **4,082 (−58%)** | **73, 72** | **0, 0** | 65, 58 |

Each step of the search, all 2 judged runs plus 1 warm-up:

| step | cost (mean) | bugs caught | wrong tests | decision |
|---|---:|---|---|---|
| start: slash commands off + safe mode + short system prompt | $0.052 | 72, 70 | 0, 0 | kept |
| + `--tools ''` | $0.089 | 72, 71 | 1, 0 | rejected: costs more |
| + `--effort low` | **$0.044** | **73, 72** | 0, 0 | **kept** |
| + "fewest tests" instruction | $0.040 | 71, **57** | **2, 2** | rejected: mutation score 0.865 against a bar of 0.941 |
| + `--tools ''` (again, on top) | $0.051 | 72, 71 | 0, 0 | rejected: costs more |

The bar: the baseline's mutation score 0.955 minus its own spread 0.014.
Wrong tests at most 1, the most in the baseline's record (1 in 5 runs, including
the CLI-Overhead probe).

## Builder (Codex) — the winning ticket

```
codex exec -c 'model_instructions_file="<3 lines>"' --disable shell_tool --disable multi_agent \
  --disable apps -c 'web_search="disabled"' --ignore-user-config \
  -m gpt-6.1-sol -c model_reasoning_effort=medium --sandbox read-only --skip-git-repo-check --ephemeral --json -
```

Input 19,470 → 10,188 tokens (−48%); output unchanged (~2.6k). Every saved
builder answer (the baseline and every cut, 9 in all) passes all 14 test suites
(the known 166 tests and the 13 tester answers). No run executed a command.
Codex reports no cost; the saving is mostly in cached input.

## What the searches showed

1. **Asking for fewer tests backfires.** The "fewest tests" instruction cut
   output only a little, then one run caught 57 bugs instead of 72, and both
   wrote 2 wrong tests. `--effort low` cut output more *and* kept quality.
2. **`--tools ''` makes Claude write more** in every run: 113 and 116 tests
   on top of the start setup (against 95 and 63 without it), and 73 and 85 on
   top of `--effort low` (against 65 and 58). It was rejected three times, for
   cost.
3. **The cache decides what a first call costs.** A new setup's first call
   writes its whole prefix to the cache (~9.3k tokens, $0.07–0.09); after that,
   each call writes ~560 and reads ~8.8k, at $0.04–0.06. The three-flag ticket
   measured −57% judged cold, and −65% to −71% warm; adding `--effort low`
   brings it to −75%.
4. **The baseline is not perfect either:** 1 wrong test in 5 runs. A bar of
   "zero wrong tests" from three clean runs stopped the first follow-up for
   nothing.

## Limits

- **One spec, round 1 only.** Fix rounds were not measured, and `--effort low`
  may matter more on a harder spec. Mutation testing covers 80 planted bugs, 74
  of them catchable by some suite.
- **Two judged runs per setup** show noise, not a reliable average: the
  ticket's start runs caught 70–73 across the two follow-ups.

## Verdict

Adopt both tickets, through the separate adoption project the DoD keeps them
in. Check there what this search could not: a second spec, fix rounds, and the
loop's full drill and one real run, compared against the Token-Ledger baseline.

For running several GAN_ecc instances in tandem: the tester side costs about a
quarter of what it did, so about four times the runs for the same budget. The
known blocker for running them *at once* is unchanged: the round-state store
assumes one `nitric start` at a time (`harness/state_store.py:12-14`).

Spent on the real searches: the follow-up runs cost $0.22 (stopped) and $0.87
(15 calls) by Claude's report. The first tester search and the probe are in
their own evidence.
