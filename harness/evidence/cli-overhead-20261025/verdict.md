# CLI-Overhead — the verdict, 2026-10-25

Probe: `harness/overhead/probe.sh` on `prompt-compression-experiment`, run by
Andrew on Windows, 15:11–15:31 (America/Denver). Each variant ran twice on the
same real round-1 prompt (2,818 / 2,816 tokens by o200k). Graded against the
known pair from the Token-Ledger run (166 tests that pass against their code).
Every one of the 22 calls exited 0, and no agent ran a command. The raw rows are
in `results.json` and `table.txt` beside this file, and the variants and their
`--help` sources are in `harness/overhead/variants.toml`.

How to read "passed": for a **tester** variant, its own tests run against the
known-good code. A failing test there is a wrong test. The count shows the
tests are not wrong; it does **not** show they are thorough (that needs mutation
testing, Quest step 4, not built). For a **builder** variant, its code runs
against the 166 known tests.

## Tester (Claude) — means of 2 runs

| variant | input (all) | vs baseline | output | cost (Claude's report) | tests written | wrong tests |
|---|---:|---:|---:|---:|---|---|
| baseline | 24,704 | — | 10,291 | $0.182 | 146, 107 | 1, 0 |
| `--tools ''` | 9,564 | −61% | 19,572 (+90%) | $0.231 (**+27%**) | 223, 204 | 1, 1 |
| `--safe-mode` | 13,740 | −44% | 6,938 (−33%) | $0.093 (−49%) | 88, 89 | 2, 0 |
| `--disable-slash-commands` | 13,562 | −45% | 10,616 (+3%) | $0.143 (−21%) | 120, 163 | 2, 0 |
| `--system-prompt` (short) | 22,495 | −9% | 7,680 (−25%) | $0.148 (−18%) | 91, 107 | 0, 0 |
| **all three lean** | **5,330** | **−78%** | 8,557 (−17%) | **$0.097 (−47%)** | 110, 118 | **0, 0** |

All three lean = `--tools '' --safe-mode --system-prompt '<3 lines>'`. For
Claude, all but 2 input tokens are served through its cache in every row, so the
cost column is the fair comparison.

## Builder (Codex) — means of 2 runs

| variant | input (all) | vs baseline | not cached | output | passed |
|---|---:|---:|---:|---:|---|
| baseline | 20,640 | — | 7,200 | 2,531 | 166/166, 166/166 |
| `--ignore-user-config` | 18,954 | −8% | 6,538 | 2,652 | 166/166, 166/166 |
| tools off | 15,982 | −23% | 8,622 | 2,690 | 166/166, 166/166 |
| `model_instructions_file` (short) | 15,655 | −24% | 6,887 | 2,586 | 166/166, 166/166 |
| **all three lean** | **10,187** | **−51%** | 7,755 | 2,679 | **166/166, 166/166** |

Codex reports no cost.

## Findings

1. **Claude, all three lean is the clear win.** Its input is 78% lower, its
   cost by Claude's own report is 47% lower, and it wrote no wrong test in
   either run. That beats the baseline, which wrote one. It wrote 110 and 118
   tests; the baseline wrote 146 and 107.
2. **`--tools ''` alone is a trap.** It cuts input by 61%, but Claude then
   writes nearly twice as much output (about 200+ tests), so the call costs 27%
   *more*. In the combination, `--safe-mode` and the short system prompt keep
   the output down.
3. **About 11k of Claude's overhead is customizations.** `--safe-mode` and
   `--disable-slash-commands` each cut about 11k, so most of it is likely the
   catalog of skills and plugins installed on this machine. A machine with
   fewer plugins would see less. (This is an inference from the two equal
   drops; the probe does not list what was in the prompt.)
4. **Codex, all three lean halves the input, with identical work:** 166/166
   both times. But the saving is almost all in *cached* tokens. The uncached
   part stayed about the same (7,755 against 7,200), partly because the first
   lean call had no cache yet (0 cached). Cached input is billed cheaper.
   How cached tokens count against a ChatGPT plan's limits is not known here.
5. **Tools off also stops the builder from running commands at all.** That
   matches what the loop already wants: the builder prints code, nothing else.

## Verdict

- **Adopt for the tester:** `--tools '' --safe-mode --system-prompt '<3 lines>'`.
- **Adopt for the builder:** `--ignore-user-config --disable shell_tool
  --disable multi_agent --disable apps -c web_search="disabled"
  -c model_instructions_file=<3 lines>`.
- **Do not adopt** `--tools ''` on its own.

Adopting them into `rounds.sh` is a separate project, as the DoD says. It
should check what this probe could not:
- **More than two runs and more than one spec.** Two runs show noise, not a
  reliable average.
- **Fix rounds,** which this probe did not send.
- **The loop's full drill and one real run,** compared against the
  Token-Ledger baseline.
- **Whether a test count of 110–118 instead of 107–146 changes what the
  ratchet catches.** Without mutation testing, that stays unknown.
