# Context containment + living spec deltas (2026-11-26)

Andrew 4:47 AM: "build 1 and 2 and park 3 for after the sunday run for verification". Concepts from research map `research/runs/three-concepts-deep-20261126-20261126-042748/map.md` (routes 1 and 2). **Concepts only: build our own; do not fetch, read or copy context-mode's or OpenSpec's code.** Everything is opt-in, so Sunday's Goblin-Flip vs Fantasy_Blackjack comparison runs exactly as today.

## Part A: context containment (`harness/output_store.py`)
**Measure first.** Rule 2 already keeps logs from the builder (it gets check names only). Before wiring anything, find every place where raw command output (pytest/dart test output, junit XML, git diffs, ifc_check output, stall logs) is put into a model prompt: the tester, reviewer and overseer paths in `harness/rounds.py`, `harness/edit_rounds.py` and `overseer/run.py`. Measure the sizes from real logs under `harness/runs/` (or the newest run folders). Report a table: place, what output, typical and largest size in characters.

**Build:**
- `store(run_dir, role, name, text, exit_code)` writes the full text to `run_dir/evidence/logs/<sha256>.log`, indexes it in `run_dir/evidence/evidence.sqlite` (SQLite FTS5, heading- or line-aware chunks of at most 4,000 characters, BM25), and returns bounded evidence: exit code, test counts, failing test names with file and line, the first failure excerpts, and a pointer `evidence:<sha12>`, all under a budget (default 3,000 characters).
- `search(run_dir, sha, query, k=4)` and `show(run_dir, sha)` read it back; a CLI exposes both.
- pytest and dart JSON/JUnit outputs are parsed for counts and failures; unknown text falls back to the head and tail plus grep-like error lines.
- Wire it in **only** where the measurement shows output over the budget reaching a prompt, behind `GAN_CONTAIN=1` (default off). The reviewer keeps the full logs it has today; containment never hides anything from the reviewer.
- If no place exceeds the budget, wire nothing, say so in the report, and leave the module plus tests for the overseer and research sessions later.

**Proof:** `harness/test_output_store.py`: a 200 kB pytest log with one failure buried in the middle → bounded evidence names that failure, keeps the exit code and is under budget; `show` returns the exact original bytes (sha matches); `search` finds the failure's assertion text; a Dart JSON log works the same; with `GAN_CONTAIN` unset, the prompts are byte-identical to today's.

## Part B: living spec deltas (`harness/spec_delta.py`)
- `harness/living_specs/<codebase>/spec.md`: the codebase's current accepted spec. Every requirement there carries a stable id in its heading or first line, e.g. `R-ladder-01`.
- An edit spec may add `## Baseline` with `- living \`<codebase>\` \`<sha12>\`` (the sha of the living spec it was written against) and `## Delta` with `### Added`, `### Modified`, `### Removed`, each holding requirements by id. Added ids must be new; Modified and Removed ids must exist.
- `spec_check.py`: when `## Baseline` is present, a stale sha is refused (`REFUSED: ## Baseline is stale: living spec is now <sha12>`), and so are bad ids. Specs without `## Baseline` are checked exactly as today.
- `spec_delta.py apply SPEC` prints the new living spec; `spec_delta.py publish SPEC --quest <quest result file>` writes it, only when the quest result shows a pass, and archives the edit spec plus the old living spec to `harness/spec_archive/<codebase>/<UTC stamp>-<spec name>/`. Publishing the same edit spec twice is refused (the archive records its sha).
- Seed no real living spec in this build: the tests use fixtures. (Goblin-Flip's living spec is a later, separate step with Andrew.)

**Proof:** `harness/test_spec_delta.py`: one accepted delta publishes and archives; a stale baseline is refused by spec_check; publish without a passing quest result is refused; a repeat publish is refused; Added with an existing id and Modified with a missing id are refused; a spec without `## Baseline` gives the same spec_check output as before.
