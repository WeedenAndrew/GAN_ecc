# Wrong-Tests box 4 — lean vs baseline tester ticket, measured 2026-10-28

Run by Andrew, 11:01 to about 11:32 (1869 s of runs), with `harness/overhead/wrong_tests.sh` at commit
`a2166f1`: prompt-compression-experiment and iaa-margin, 5 runs each with the lean ticket (`GAN_LEAN=1`)
and the baseline (`GAN_LEAN=0`), alternating, tester effort medium for both, each run stopped at round 1's
sign-off. `table.txt` and `results.json` are the script's own output, unedited; each run's rounds.json is
here too (names and counts only, no test text).

## Read with the table

- **Two runs halted before anything could be counted.** prompt-compression-experiment lean run 3 (36 tests)
  and baseline run 5 (42 tests) stopped on a spec-fault contract failure in round 1. A round that halts on a
  spec fault gets no second reading (box 2), so their wrong tests, if any, are not in the count. The table
  still lists them among the 5 runs, so its per-run column (0.80) divides by 5, not by the 4 runs measured.
  What the contract failure was is not recorded: round-1.classify.txt was overwritten by the next run.
- **Wrong tests caught, round 1:** prompt-compression-experiment lean 4 (runs 1, 4, 4, 5), baseline 4 (runs
  1, 1, 1, 4); iaa-margin 0 and 0. All 8 were caught by the second reading; none by a test-file error or an
  invented name.
- **The second reading** replaced 8 tests and confirmed 1 (baseline run 4: `test_shorten_protected_partial_overlap_not_replaced`,
  which then stopped at the sign-off as a code failure). After the readings, 8 of the 10
  prompt-compression-experiment runs passed round 1 (before them: 3).
- **Tester cost reported by the CLI** (total_cost_usd): prompt-compression-experiment lean 0.199, 0.121,
  0.136, 0.193, 0.162; baseline 0.489, 0.221, 0.216, 0.361, 0.191. iaa-margin lean about 0.02 each, baseline
  about 0.083 each. Total for the 20 runs: 2.82.

No conclusion was decided in advance (DoD box 4). Small samples: 8 measured runs on the spec where wrong
tests happen, 4 per ticket.
