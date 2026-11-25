# Cache proof 7 vs proof 12: same question, before and after the cache cuts

Both runs ask the same question: what does Koijen, Moskowitz, Pedersen and Vrugt's "Carry" report for commodity carry returns?

| run | input tokens (`usage total` in `proofN-run.txt`) |
|---|---|
| proof 7 (2026-11-20), before | 178,224 |
| proof 12 (2026-11-24), after | 64,649 (−64%) |

Between them: the PDF text extraction, BM25 passage search (`cached_chunks`), and a prefetched reader that gets its passages up front instead of fetching them with tools.

**What this does not prove:** it is one question, and the source (the Carry paper) is on the cache allowlist. Pages off the allowlist are read in memory and not cached, so later runs on those pages paid close to full price (about 500k–670k input tokens).

Copied from the gitignored `research/runs/` folders on 2026-11-24.
