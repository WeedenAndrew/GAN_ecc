# Research quality set (2026-11-26)

Andrew 4:31–4:32 AM, after the UltraRAG review ("review this one personally ... ok launch the build through codex"): take UltraRAG's idea of a fixed benchmark with built-in metrics, build our own, copy nothing.

## Why
Tonight the research pins changed four times and each change was measured only in tokens. Nothing measured whether maps got worse. The 4:10 AM Luna run read listing pages instead of repositories and nothing flagged it.

## What to build (all under `research/quality/`)
1. `cases/<name>/` — one folder per case:
   - `question.md`: the question, exactly as a run's asked.md (copied, never edited by the scorer).
   - `facts.tsv`: `id<TAB>kind<TAB>pattern<TAB>note`. kind is `fact` (a case-insensitive regex the map must contain), `read` (a URL or URL prefix that sources.tsv must show opened or fetched: kinds `open`, or `mcp` with `[completed]`), or `ban` (a regex the map must not contain).
   - `baseline.json`: the last accepted score, written only by `score.py --accept`.
2. `score.py RUN_FOLDER CASE` → prints one line and writes `RUN_FOLDER/quality.json`:
   - facts found / total; reads found / total; bans hit;
   - questions answered: rows of map.md's COVERAGE question table whose "answered by" is non-empty;
   - `[unverified]` count per 1,000 map characters;
   - cost: each `usage stage=` line in run.log priced from `quality/prices.tsv` (model, input, cached input, output per million tokens) using the stage's model from the `stage=... model=...` log line; unknown model → cost unknown, never guessed.
   - `--against baseline` (default): prints REGRESSION lines when facts or reads or questions drop, or bans rise. Exit 0 clean, 1 regression, 2 bad input.
   - `--accept`: writes the score as the case's baseline.
3. `prices.tsv` seeded with: gpt-6-astra 10 / 1 / 50; gpt-6.1-sol 2 / 0.2 / 10; gpt-6-luna 0.10 / 0.01 / 0.50 (USD per million: input, cached input, output; source: the developersdigest GPT-6 tier table read 2026-11-26). Claude rows left out until read from Anthropic's pricing page.
4. `run-set.sh [--reuse-plan] [CASE...]` drops each case's question into `research/runs/_inbox/` (name `<case>-quality-<stamp>`; with --reuse-plan add `reuse-plan: auto`), waits for the research watcher's `_watch.log` line for it, then runs score.py. It spends Codex usage, so it prints the case list and stops unless `--yes` is given. **Never run it during this build.**
5. Two seed cases, from tonight's real runs (facts below are given by Claude; do not invent others):
   - `setb-docs-pass`: question = `research/runs/setb-docs-pass-codex-cheap-20261126-20261126-035215/asked.md` minus its `reuse-plan:` line. facts: `w717`; `deflated.sharpe|DSR`; `MinTRL`; `Databento`; `0\.41`. reads: `down.aefweb.net/WorkingPapers/w717.pdf`; `davidhbailey.com/dhbpapers/deflated-sharpe.pdf`; `databento.com/docs`.
   - `mcpmarket-review`: question = `research/runs/mcpmarket-servers-review-20261126-20261126-041031/asked.md`. facts: `tree-sitter`; `sandbox`; `FTS5`; `delta`; `Weibo|Douyin|Bilibili`. reads: `github.com/deusdata/codebase-memory-mcp`; `github.com/mksglu/context-mode`; `github.com/fission-ai/openspec`. (Tonight's run read none of the three repos: its score must show that.)
6. `research/test/test_quality_score.py`: small fixture run folders (map.md, run.log, sources.tsv) covering every metric, the regression exit, --accept, an unknown model's cost, and the bad-input exit. Add it to `research/test/gate.sh` beside cache-unit-tests.

## Proof
Score both real runs above (no new research runs) and quote the two lines. Expected: setb-docs-pass high on facts and reads; mcpmarket-review 0/3 reads.
