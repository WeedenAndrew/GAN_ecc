# Scanner comparison: Goblin-Flip (without) vs Fantasy_Blackjack (with)

Andrew, 2026-11-25 6:48 PM: "ensure taht we utilize the goblin flip run without the skills and write ins while fantasy blackjack does that way we can get a proper comparison for the readme off of pervious versions and through brunt codex usage".

## The two arms
| arm | project | GAN_SCANNERS | tools notes in prompts | when |
|---|---|---|---|---|
| baseline | Goblin-Flip: `goblin-stage-ladder`, `goblin-dwarf-dice` (Dart, new files) | unset | none | 2026-11-25 3:31–3:35 AM, already run |
| with scanners | Fantasy_Blackjack: specs from Sunday's /grill-me interview (Python) | `1` | skills-scanner + mcp-scanner notes per role, chunker symbols for the builder | after the full usage reset, 2026-11-29 10 PM or later |

**Same loop and same pins.**
- Both arms run `harness/rounds.sh` with `harness/models.sh` as it was for the baseline: builder `gpt-6.1-sol` (Codex), tester `claude-sonnet-5-5`, reviewer `claude-opus-5-5`.
- The builder is Codex in both arms, so its token use is compared like for like.
- Set the builder model override to GPT-6.1 Sol for the Fantasy_Blackjack arm. The routine GAN builder default moved to GPT-6.2 Sol on 2026-11-27. The explicit override retains the original CLI selection and comparison pins.

## Recorded per spec (same fields as the baseline)
- verdict and rounds to a clean verdict (`run/rounds.json`);
- input and output tokens per role (`run/ledger.txt`);
- the scanners' picks and note sizes (`run/preflight.json`, with-scanners arm only);
- tools found or installed mid-run;
- Andrew's sign-offs needed.

## Baseline numbers
- **goblin-stage-ladder:** PASS in round 1, 43/43 tests. Agent input 37,718 tokens (tester 6,304, builder 9,715, reviewer 21,699); output 3,033. 0 sign-offs.
- **goblin-dwarf-dice:** PASS in round 1, 53/53 tests. Agent input 38,391 (tester 6,636, builder 10,054, reviewer 21,701); output 4,215. 0 sign-offs.

## Honest limits, for the README
- **Two projects in two languages** (Dart new files vs Python), so the comparison is indicative, not controlled. Report per spec, with spec size, not one headline number.
- **The baseline already passed in round 1,** so rounds can't improve. Tokens per spec and first-round pass rate are the measures that can move.
- **The scanners add prompt text** (up to about 3.4k characters per role on the Goblin specs). The ledger shows whether what they add pays for itself.
