# Part A measurement (before implementation)

Sources: `harness/runs/` and `overseer/logs/` are absent. Measured UTF-8 decoded
character lengths of the saved real runs under `harness/evidence/`. Typical means
median; maxima are observed unless marked as a code-enforced bound.

| Place | Output | Samples | Typical chars | Largest chars | Reaches prompt |
|---|---|---:|---:|---:|---|
| rounds.grade / edit_rounds.grade | JUnit XML | 8 | 5,662 | 19,592 | No: parsed to outcomes |
| rounds.call_agent / finish | Agent stderr | 12 | 2,249 | 24,395 | No: memory, then end-of-run logs |
| newest Goblin baseline runs | Wrapper logs | 2 | 1,987 | 1,987 | Terminal output, not prompt input |
| rounds tester, including edits | pytest / Dart / IFC / diffs / stall logs | source audit | 0 | 0 | No raw output channel |
| rounds reviewer | same raw outputs | source audit | 0 | 0 | Counts, names, kinds only |
| overseer writer retry | spec/target checker output | no saved overseer runs | unavailable | 240 (bound) | tail() then one_line() |
| overseer split/prune | stall reason and card | source audit | 0 raw | 0 raw | Harness verdict/reason, no stall log |
| overseer GAN path | pytest / Dart / XML / diffs | source audit | 0 raw | 0 raw | withhold(), summary_of(), quest_of() |

Largest JUnit: `vincheck-normalize-20261023-094435/report.xml`; largest agent
stderr: `custom-database-structures-20261024-023025/impl/.err`, both under
`harness/evidence/`. Twenty-one saved round records have median 2,379 and max
8,186 characters on disk; complete records are not prompt inputs. The reviewer's
metadata projection of those records is median 106 and maximum 2,385 characters.

Audit: rounds tester factories and edit_rounds.check_tester reconstruct permitted
prompts; reviewer.rounds_for_reviewer projects metadata; overseer tail caps checker
output at 240, summary_of caps the first reason line at 300, quest_of caps reasons
at 400. Builder IFC feedback is a separate existing gate diagnostic channel;
there is no saved over-budget prompt evidence for it. No measured eligible raw
output exceeds 3,000 characters in a prompt: wire nothing, as Part A directs.
