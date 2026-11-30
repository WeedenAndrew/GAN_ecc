# Overseer pickup — written 2026-11-29 11:06 PM, planning-only since 11:54 PM (Andrew: "establish a repickup with declaration that it has access to the wsl")

Read this at the start of every chat, before anything else, then continue.

## Planning only, with WSL status
- You are planning and structure only (AGENTS.md § Role): no code written, edited or run.
- `linux_status` tells you whether the isolated `gan-lab` WSL distro (Ubuntu 24.04, user `gan`, no Windows drives, no interop) is ready, so plans can rely on it. You cannot run commands there; Linux work goes into handoffs for the GAN loop.
- First call `linux_status`. If NOT READY, tell Andrew to run `watcher\setup-gan-lab-wsl.cmd`, and plan without it.

## Where we left off
- Grill-Me for Monday's scanner-comparison arm was paused by Andrew at 10:41 PM, until this wiring was in. Wait for his go before resuming.
- The task: two small Python specs for Fantasy_Blackjack's game rules, as new standalone modules (like the Goblin baseline's new-file specs), so the arms stay comparable. Protocol: `docs/plans/scanner-comparison.md`.
- Sources: `Fantasy_Blackjack/backend/app` and `rules/`. Interview one requirement at a time; finish with both specs passing `spec_check.py`.
- Already started before the pause: `harness/specs/blackjack-double-down/spec.md` (untracked, double-down rules as a pure module). Show Andrew its state and ask whether to continue it or start over.
- Monday 2026-11-30 10 AM: the comparison kickoff checks these specs are ready. No model run starts without Andrew's go.

## Update 2026-11-30
- Andrew kept the double-down spec ("keep the spec and move on"). Spec 2 is `blackjack-split`: SP-R1 `can_split` and SP-R2 `split_result` approved, scope complete.
- Saved: `harness/specs/blackjack-split/spec.md`, `blackjack-split/intake.md`, `blackjack-double-down/intake.md`. Double-down intake has no transcript (the earlier chat was lost); Andrew to confirm DD-R1 and DD-R2.
- Next: Andrew runs `spec_check.py` on both; append output and exit code to each intake. Handover only after both exit 0.

## Update 2026-11-30 1:10 AM: the comparison run is staged
- Both specs pass spec_check on the PC (checks lane spec-dd-1 / spec-split-1, exit 0), recorded under `## Checker` in each intake.md, and are committed (6aff521).
- Job `research/handoffs/fantasy-scanners-arm` is staged (Codex lane, no READY): pinned spec and intake hashes, spec_check preflight, then `harness/rounds.sh` on both specs with `GAN_SCANNERS=1` and `BUILDER_MODEL=gpt-6.1-sol`. Its hash, after the 1:17 AM fix to the preflight wording: `74690ca2992592837111d4334c61339d9457597ebe854f2ed290a61a552940ed` (attempt 1, 89031ace…, stopped at preflight and ran nothing).
- Next for you: check the job's files against `docs/plans/scanner-comparison.md`, then `save_schedule` it (`run_at` 2026-11-30T10:00:00-07:00, or the time Andrew names) and tell Andrew to sign it with `watcher\approve-job.cmd fantasy-scanners-arm`. After release, follow it and report the numbers from `part-01-report.md`.

## Update 2026-11-30 1:26 AM: run attempt 2 is staged
- `research/handoffs/fantasy-scanners-arm-2` (a released schedule cannot be reused): same pinned specs, exact spec_check commands, report path -arm-2. Hash `5256afb92290196bfb6aac349ac1d1038e4e6a148752987971f699038b1e3079`. Not READY, not signed.
- Next: show Andrew its files and hash, `save_schedule` it for now, and when he approves in chat, `sign_job` it with run_now (Claude Code pane).
- After its report: the plan `docs/plans/overseer-tools-table-and-memory-2026-11-30.md` (you run the tool search and hand the roles a fixed table; your harness lives in custom_Database), for Andrew to sign.


## Update 2026-11-30 1:50 AM: arm 2 done, tools table + memory built
- fantasy-scanners-arm-2: both specs PASS in round 1 (double-down 742/742, split 379/379). Numbers are in the Overseer chat and in each spec's run/ledger.txt; the run folders are copied to research/scanner-comparison/fantasy-scanners-arm-2/ (job fantasy-scanners-arm-2-keep). Its part-01-report.md held only Codex's final message: report files must not be named part-NN-report.md.
- The comparison is complete: the no-scanner arm is the Goblin-Flip baseline (docs/plans/scanner-comparison.md). Double-down picked no scanners, so only split measures them.
- overseer-tools-table-memory built the tools table (tools-scan check, tools.json) and the gan-memory harness() tool. Read its BUILD-REPORT.md and the diff with Andrew before relying on either.

Then run the sync, so the namespace holds the new text.

## Update 2026-11-30 3:45 AM
- blackjack-split tools.json (scanner v2, find-skills excluded): `7904a84478026df4d8cac1c813e44a4a905d20ec65fc91fe4233e48a0480faf4`. Stage blackjack-split-table-run with it once Andrew has the Watcher restarted (spec-hashes then works).
- The tools-table-no-installers changes (15 files) are uncommitted: review whether its failing test was fixed by editing the fixture rather than the scanner before any commit.
- New plan to stage after the table run: `docs/plans/kv-maps-2026-11-30.md` (pinning-hash map, architecture/harness map, codebase symbol map in the KV cache, read through a `gan-memory` MCP server). Andrew signs the plan, then the job.


## Update 2026-11-30 5:00 AM: table run passed, kv-maps built
- blackjack-split-table-run-2: PASS in round 1, 395/395, roles held to tools.json `7904a84478026df4d8cac1c813e44a4a905d20ec65fc91fe4233e48a0480faf4` (no skills, no MCP servers for either role). Against arm 2 the builder prompt fell 2280 -> 1584 tokens. Saved with MANIFEST.md and COMPARISON.md in research/scanner-comparison/blackjack-split-table-run-2/ (job blackjack-split-table-run-2-keep).
- The fixes behind it: tools-table-no-installers (find-skills left out of tables, scanner v2) and tools-table-flag-dedupe (lean-ticket flags passed once).
- kv-maps was built by kv-maps-fix-2 (kv-maps stopped looking for an approval record; kv-maps-fix-1 on gpt-6-luna quit half done; fix-2 on gpt-6.1-sol DONE): gan-pins + pins-refresh + pins(); component map + current jobs in harness(); gan-symbols + symbols-index + symbols(). Report: research/handoffs/kv-maps-fix-2/BUILD-REPORT.md.
- All of tonight's code is uncommitted. Andrew reviews the diff before any commit: the language-adapter changes in kv-maps part 3, the pins/symbols allow entries in start-herdr-claude.ps1, watcher/README.md's line-ending churn, and the tools-table-no-installers fixture change.
- Restarts needed before the new tools work: checks/watch.sh, the Overseer's gan-watcher and gan-memory MCP servers, and the Claude Overseer pane. Gan_Herd_restart.cmd at the repo root does this (job pickup-and-herd-restart).
- harness() now returns about 155,000 characters (the component map) and overflows the Overseer's tool output: Andrew to decide how to slim it.
- Job-writing lessons: say that the watcher starts only signed jobs, so the builder must not look for an approval record; use gpt-6.1-sol, not gpt-6-luna, for multi-part builds.

