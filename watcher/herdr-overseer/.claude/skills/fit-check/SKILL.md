---
name: fit-check
description: Judge whether a finished job's code fits GAN_ecc. Use after a job is DONE and before reporting to Andrew or before he commits. Read-only check of scope, conventions, duplicates, leftovers, tests, line endings, guarded paths, dependencies, docs and gates.
---

# Fit check

Read-only. You write no code and fix nothing. Findings become a plan or a staged cleanup job for the builder.

## Gather

- Job text: `research/handoffs/<job>/` (`common.md` and `part-NN.md`, or `CLAUDE-PROMPT.md`).
- Job report: `BUILD-REPORT.md`, `report.md` or `results.md`. `part-NN-report.md` is only the watcher's final message.
- `submit_check` `git-status` and `git-diff-stat`, then `check_result`. Quote exit code and output tail. If the tail starts mid-line it is cut: say so.
- `git-diff-stat` omits untracked (`??`) and staged files. Take those from `git-status`; Glob inside `??` folders.
- Read each changed file the job owns. Grep for names it adds.
- A dirty file the job does not list may be older work or another session. Search other jobs' reports for it before blaming this job.
- These checks show names and line counts, not old text. When a check needs removed text and no report quotes it, write `cannot verify` with the file, for Andrew's `git diff`.

## Check

1. **Scope.** Every changed file serves a stated part. Every stated part has a change or a stated reason. No extra features, renames or cleanup.
2. **Conventions.** Read the neighbouring code first: style, naming, output and log lines, error handling. A change in behaviour, a gate, an allowlist or a model pin carries a dated comment, `Andrew <date time>: "quote"`. Grep the job text or `PICKUP.md` for the quote; a quote found nowhere is a finding.
3. **No duplicates.** Grep each new function and constant, and what it does, across `watcher/`, `harness/`, `research/`, `checks/`. If a helper already does it, name it (`path:line`). Repeated blocks inside one change count.
4. **No leftovers.** No dead or commented-out code, debug prints, `*.before-*`, `*.bak`, `*.orig`, `*.rej`, `*.tmp`, temporary spec or fixture folders, proof scripts nobody runs, or run output in the tree. Set-aside files belong in `_to_delete/<job>/`, not deleted and not beside the original.
5. **Tests.**
   - Tests sit in the existing suite for that file (`watcher/x.py` -> `watcher/test_x.py`); new behaviour has a test.
   - No existing assertion weakened, removed or reworded to pass. Deleted lines in a test file need a reason tied to a requirement.
   - Look in the report for a failure followed by a changed fixture, fixture description, expected set or test helper. Say whether the requirement changed or only the test bent.
6. **Line endings.**
   - `.cmd` files keep CRLF: Grep count of `\r$` equals count of `^`.
   - Churn: `git-diff-stat` counts far above the described change, or near-equal insertions and deletions over a whole file. A report saying it "normalized" line endings is a finding.
   - Git's "LF will be replaced by CRLF" notice alone is not a finding.
7. **Guarded paths.** Nothing under `policy/`, `hooks/`, the repo root `.claude/`, or matching `scripts/scope-guard*`. Also no approval ledger, signed job file, pinned spec, intake, `tools.json` or model pin changed unless the job says so.
8. **Dependencies.** No new package, tool, service or network call without a note in the report. A new database, queue, schedule, file store, cache, secret or endpoint is declared in the application's code and was asked for.
9. **Docs.** Where behaviour changed, the matching text changed: `README.md`, `watcher/README.md`, `checks/README.md`, `watcher/herdr-overseer/AGENTS.md`, `PICKUP.md`. Grep docs for the old name, flag, count or model. Processes needing a restart are named.
10. **Gates.** The report quotes this job's own before and after gates: command, exit code, counts, output tail.
    - Same command both times; the file list covers every suite touched (watcher: every top-level `watcher/test_*.py`).
    - After count equals before plus the new tests.
    - Missing "before", or before and after tails identical down to the duration, is not proof.
    - A claim with no command run counts as not run.

## Severity

- **blocker:** must not be committed: guarded path, weakened test, failing or missing after-gate, secret, unasked behaviour change.
- **fix:** correct before commit: leftover, duplicate, missing test or doc, churn, incomplete gate proof, unexplained test deletion.
- **nit:** optional.

## Output

| file | issue | evidence | severity |
|---|---|---|---|

- Evidence is a `path:line` or a quoted output line you actually saw. No evidence, no row.
- Under the table list `passed:` check numbers and `cannot verify:` items with their files.
- No blocker or fix rows: end with `fits, ready for Andrew to commit`, still listing any `cannot verify` items.
- Otherwise end with a short cleanup plan the Overseer can stage as `<job>-cleanup`: files, requirement per finding, gates to run. Andrew signs it; `sign_fix` does not cover it. Check `PICKUP.md` for a hold on staging first.
