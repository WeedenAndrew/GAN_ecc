# Overseer pickup — written 2026-11-29 11:06 PM, planning-only since 11:54 PM (Andrew: "establish a repickup with declaration that it has access to the wsl")

Read this at the start of every chat, before anything else, then continue.

## Planning only, with WSL status
- You are planning and structure only (AGENTS.md § Role): no code written, edited or run.
- `linux_status` tells you whether the isolated `gan-lab` WSL distro (Ubuntu 24.04, user `gan`, no Windows drives, no interop) is ready, so plans can rely on it. You cannot run commands there; Linux work goes into handoffs for the GAN loop.
- First call `linux_status`. If NOT READY, tell Andrew to run `watcher\setup-gan-lab-wsl.cmd`, and plan without it.

## Update 2026-11-30
- Andrew kept the double-down spec ("keep the spec and move on"). Spec 2 is `blackjack-split`: SP-R1 `can_split` and SP-R2 `split_result` approved, scope complete.
- Saved: `harness/specs/blackjack-split/spec.md`, `blackjack-split/intake.md`, `blackjack-double-down/intake.md`. Double-down intake has no transcript (the earlier chat was lost); Andrew to confirm DD-R1 and DD-R2.
- Next: Andrew runs `spec_check.py` on both; append output and exit code to each intake. Handover only after both exit 0.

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


## Showcase cleanup (Andrew, 30 Nov 9:32 AM; added 9:33 AM)

Andrew's words: "do a complete scan of gan_ecc clearing and deleting everything unncessessary to showcase and removing all of the useless artefacts it has".
The commits d65bdfd and e52fe10 landed, so the working tree is clean.

Plan and stage one Codex job, `showcase-cleanup` (gpt-6.1-sol), in two parts. You write no code, only the job:

- **Part 1, scan only, no moves.** Walk every tracked and untracked file. Write `research/handoffs/showcase-cleanup/CLEANUP-MANIFEST.md` as a table: path, size, tracked?, last commit, why it is unnecessary, and what references it (grep the README, docs, scripts, tests, checks/watch.sh, watcher/ and .cmd files). Group the rows: stale backups and `.before-*` copies, dead or superseded scripts and .cmd files, run output and logs, duplicate docs, and empty folders. Then end with PART RESULT.
- **Part 2, after Andrew approves the manifest rows.** Move only the approved rows into `_to_delete/showcase-<date>/` with the same relative path. `_to_delete/` is gitignored, so tracked files drop out of the repo but can still be recovered. Andrew empties it himself. Never use rm, and never use git rm or commit.
- **Keep, never list:**
  - anything the README links to or names;
  - `harness/evidence/`, `research/evidence/` and `research/scanner-comparison/`;
  - `harness/specs/*/spec.md`, `intake.md` and `tools.json`;
  - LICENSE, NOTICE.md, AGENTS.md and CLAUDE.md;
  - live watcher state (`watcher/state/`) and `research/handoffs/approved-jobs.txt`.
- **List them, but don't move them without Andrew naming them:** `policy/`, `scripts/scope-guard*`, `.claude/` and `hooks/`.
- **Gates:**
  - before and after Part 2, run the scanner drill (24), `ifc-unit` (159) and the watcher tests (49);
  - run `start-gan.cmd --dry-run` if it exists, or else confirm every path the .cmd files reference still exists.
  - If anything fails, move the files back and end with STOPPED.
- **Write details to `CLEANUP-MANIFEST.md` and `BUILD-REPORT.md`, never to `part-NN-report.md`.** The watcher starts only signed jobs, so the job must not look for an approval record.

## Sol 6.2 and the slim plan (added 10:55 AM)

- Andrew 10:51 AM: "switch all applicable sol applications to 6.2 Sol". Codex jobs now use `model` gpt-6.2-sol (it is on the handoff allowlist and runs on the newer CLI). The "use gpt-6.1-sol" lesson above now reads gpt-6.2-sol. A fix keeps its parent's model (sign_fix).
- Research planner and overview are on gpt-6.2-sol in research/models.sh. models.local.sh has been moved to _to_delete/sol-62-20261130/.
- Plan docs/plans/overseer-slim-2026-11-30.md was signed and built by job `overseer-slim` (DONE 2026-11-30).

- Andrew 30 Nov 1:26 PM: "no more Gan runs for now until the 3rd". No staging or signing before Dec 3 unless he asks.

## Update 2026-12-01
- `overseer-skills-kv-cache` DONE: skills()/skill()/lookup_stats() and the L1/L2/L3 lookup cache.
- `overseer-cold-save-restart-2`: Parts 1-3, 5, 6 done (cold store, affirm_tools, submit_research gate, solution memory, find_solution, write_path_forward, sign_fix order, 5-hour-limit wait). Part 4 (restart) refused: no Overseer chat was open.
- `cache-snapshot`: work done (report `PART RESULT: DONE`, exit 0), but the watcher parked it STOPPED: its final chat message lacked the `PART RESULT` line.
- `overseer-find-and-fit`: fit-check skill added; `--plugin-dir` left for Andrew.
- `overseer-slim-cleanup`: fixed the fit-check rows; see research/handoffs/overseer-slim-cleanup/report.md.
- Job-writing lesson (`cache-snapshot`): a job's last chat message must end with the `PART RESULT:` line, not only report.md.

## Runs ungated (Andrew 2 Dec 3:40 AM)

Andrew: "Codex usage has reset and now I'm ungating gan runs and research exclusively through codex, your usage has reset so I'm allowing the runs that weren't able to be finished to be operated through gan_ecc now". The Dec 3 pause is lifted: GAN runs and research may be staged again. Research runs on Codex only (research/models.sh; no Claude reader pass). Every job still needs Andrew's signature. language-adapter-universal (Claude lane) resumed at 3:40 AM after a Claude limit; language-adapter-affirm is signed and waits for it.

## Research back on Codex (Andrew 2 Dec 3:58 PM)

Andrew: "I'm not swapping everything its simply codex is utilizing no usage while the research runs are supposed to strictly live off of it". No research run had been submitted since Nov 26: the Dec 3 wait in AGENTS.md was stale, and research was being folded into Claude-lane job prompts. Now: submit_research (Codex) first for anything needing outside information, then stage the job with the map as its source. Claude-lane jobs run with WebFetch and WebSearch disallowed (universal.py claude_cmd). GAN builders stay on gpt-6.2-sol; nothing else was swapped.
