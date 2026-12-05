# Shared handoff scheduler

Start the universal watcher with `start-universal-watcher.cmd`. The `gan-watcher`
MCP server exposes the same schedules to Codex and Claude Code. If the server
hasn't been registered, use `register-watcher-tools.cmd` once.

1. Stage a job under `research/handoffs/<job>` without a `READY` file. For Codex,
   use `common.md` and `part-NN.md`. For Claude Code, use `CLAUDE-PROMPT.md`.
   Set any model or sandbox attributes through the existing handoff files.
2. In either client, call `save_schedule` with the job folder name, a description,
   and a `run_at` timestamp with its UTC offset, such as
   `2026-11-29T22:00:00-07:00`. Run `list_schedules` to inspect it.
3. To reschedule or pause, save the same job with the updated fields. Set
   `paused` to `true` to hold it or `false` to resume. After editing a prompt or
   model file, save the schedule again and obtain approval for the new job hash.
4. At or after the due time, the watcher creates `READY` when the selected lane
   is available and the saved hash has been signed. The existing runner then
   handles execution and writes the usual completion or stop markers.

Schedules are one-time and survive watcher restarts. The watcher must be
running to release a due job. `list_schedules` shows any block encountered
during release. A released schedule stays in history. Stage a fresh job
folder to schedule another run.

## Watcher pane dry run

`GAN_WATCHER_PANE` defaults to `shell`. The `explorer` mode plans a keyboard
explorer in the Watcher pane and a hidden universal watcher. Pass `--dry-run`
to `start-gan.cmd`, `Gan_Herd_restart.cmd`, `start_gan_panes.py`, or
`restart_gan.py` to inspect the commands and layout. The live explorer switch
requires a separate signed job.

`start-watcher-hidden.cmd --dry-run` shows the hidden worker command and checks
for an existing instance. Explorer mode and the hidden launcher share the host
mutex. The host also checks the heartbeat owner and port 8765 for existing
watchers. Host output goes to `state/watcher-host.log` with a 2 MiB cap and five
backups. Restart waits for a fresh heartbeat and live status before preparing
the explorer pane. CLI updates still check lane state, attached windows, and
CLI processes.

### Guided Explorer restart

For an authorized live activation, use a separate interactive Windows PowerShell
console at the repo root with access to the existing `gan-ecc` Herdr session.
Set Explorer mode and preview the guarded restart.

```powershell
$env:GAN_WATCHER_PANE = 'explorer'
.\Gan_Herd_restart.cmd --dry-run --guided-explorer
```

An idle preview exits 0 with `SUMMARY: DRY RUN; nothing stopped`. A preview
with busy lanes exits 2 and lists the blockers. Once handoff, research, checks,
Claude, and Overseer are all idle, capture the immediate pre-activation
baseline and run `.\Gan_Herd_restart.cmd --guided-explorer` from the same
console with its input and output attached to the console. The live restart
checks the lanes again before stopping the watchers.

The guide runs during pane startup, after teardown and hidden watcher
readiness. It keeps a confirmed running Explorer. If a verified sole
foreground PowerShell in Directory (or legacy Watcher) still shows
`Watcher idle` as its last visible line, the restart prints the pane and
PowerShell PID and offers one 60-second recheck. In the existing Herdr
window, take sole control of that pane's input. Confirm a visible bare primary
PowerShell prompt with no selection, search, pending edit, or continuation.
Avoid Enter while input is hidden or uncertain. Use a known cancel-line binding
only when it is safe to discard the edit. If a bare prompt cannot be established
safely, press **C** in the restart console or let the prompt time out. The
prompt reveal was modeled in an isolated test and remains to be verified on
the activation machine.

When the bare prompt is visible, press **R** once in the restart console within
60 seconds and leave Directory input untouched until the restart finishes. The
guard rechecks pane identity, the same foreground PowerShell, and the visible
bare primary prompt before launching Explorer. Success exits 0 with
`SUMMARY: DONE; GAN herd restarted`. Cancellation, timeout, or a failed
recheck refuses Explorer launch. The starter reports
`GAN_ecc startup incomplete` for partial startup and the wrapper exits 1 with
`SUMMARY: FAILED at ...` and the cause. Earlier restart steps can already have
taken effect.

For the existing guarded shell rollback, verify idle lanes again, set
`$env:GAN_WATCHER_PANE = 'shell'`, and run `.\Gan_Herd_restart.cmd` from the
operator console without the guide flag.

## Terminal workflow

Use `watcher\gan-schedule.cmd` with `status`, `schedules`, or
`schedule JOB RUN_AT DESCRIPTION [--paused]`. `status` includes the last
observed limit and any active hold. Holds survive watcher restarts. This is
observed throttling state, not a live provider balance or usage percentage.
Use `hold LANE --until TIMESTAMP` to enter a known reset time or
`hold LANE --minutes 0` to clear a hold.

- `grill "idea"` opens an interactive Claude Code interview using the repository's
  Grill-Me skill. Requirement approvals go in the terminal.
- `cards` lists Inbox fingerprints and the current Needs you questions and line numbers.
  Use `stage-overseer JOB FINGERPRINT` to stage a card without queuing it.
  Save its schedule and add the returned handoff hash to your local
  `research/handoffs/approved-jobs.txt` through the normal approval process. Card text or
  author-note edits change the fingerprint. The Overseer job waits for known
  Codex and Claude holds to expire before it starts.
- The watcher invokes the fixed Overseer CLI for that one card. The Overseer's
  headless writer uses the existing Grill-Me rules, saves its intake, and leaves
  unresolved decisions in **Needs you**. Use `answer LINE WORDS...` to reply
  from the terminal. The scheduler records the dispatch separately from the
  board's final card status.

The default Overseer model is Claude Opus at high effort for spec writing,
split review, and interactive Grill-Me. Set `OVERSEER_MODEL` and
`OVERSEER_EFFORT` to change the default without repinning the builder or
discriminator. Explicit writer and pruner commands still take precedence.

Choose GPT-6.2 Sol with `stage-overseer JOB FINGERPRINT --model gpt-6.2-sol`
for a scheduled card or `grill "idea" --model gpt-6.2-sol` for an interview.
The scheduled choice is included in the approval hash and stays with the
card when it resumes. Sol uses Codex CLI's ChatGPT login. Unattended Sol
gets read-only access to the same temporary source snapshot through MCP
for drafting, with shell and web search disabled. Its split-review call
has no snapshot tools.

For the future AI Lab rollout, plan one AMD Ryzen AI Halo Developer Platform
(Ryzen AI Max+ PRO 495, 192 GB unified memory) for the builder and a separate
one for the discriminator. Validate Qwen3.8-Flash-Next through Basal on ROCm
before repinning either runner. Evaluate a suitable open-weight Qwen4 MoE
checkpoint when weights and compatible serving support are available.
Keep the Overseer on its own configuration and the scheduler's approval
and routing logic in code.

## Hermes overview and remote Grill-Me

Run the Hermes gateway on the machine that can reach the watcher on loopback.
Register the stdio bridge in Hermes with the watcher venv's Python. On the
current Windows host the entry in the Hermes `config.yaml` is:

```yaml
mcp_servers:
  gan-watcher:
    command: C:/Users/andre/Desktop/projects/GAN_ecc/watcher/.venv/Scripts/python.exe
    args: [C:/Users/andre/Desktop/projects/GAN_ecc/watcher/mcp_server.py, --read-only]
    tools:
      include: [watcher_status, list_schedules]
```

For a standing view, point a script-only Hermes job at `watcher/overview.py`
through a wrapper saved under the Hermes profile's `scripts/` directory,
which is where Hermes requires its cron scripts. On the Windows gateway use
this wrapper:

```python
import subprocess

raise SystemExit(subprocess.call([
    "C:/Users/andre/Desktop/projects/GAN_ecc/watcher/.venv/Scripts/python.exe",
    "C:/Users/andre/Desktop/projects/GAN_ecc/watcher/overview.py",
]))
```

The script reads the current journal action, queued jobs,
holds, and schedules, and refreshes `watcher/state/overview.md`. It prints
only when that snapshot changes, so Hermes can deliver updates without
running a model. Use the MCP tools for follow-up questions. Keep the watcher
on loopback and use the authenticated Hermes client for remote viewing.

Open `http://127.0.0.1:8765/overview` in Hermes Desktop's Preview next to chat.
It polls watcher status and the current job name every ten seconds. The
existing five-minute Hermes script updates the ChatGPT/Codex and Claude Code
account windows through Hermes's built-in `usage` command. The page only
shows provider-reported values and labels a retained reading as last known
when a provider cannot be reached. Hermes displays the local watcher while
the watcher runs independently of a chat session.

### Manually reviewed intake

An interactive Codex or Opus session can act as the spec writer instead of
using the unattended Overseer card intake:

1. Use Grill-Me in the session and get Andrew's verdicts on each requirement.
   Save the finished `spec.md` and `intake.md`. Check the spec and its real
   steward plan from the workstation that owns the repo.
2. Stage a signed Codex or Claude handoff for that spec rather than staging
   an `OVERSEER-CARD`, which would go through unattended drafting. The handoff
   should name the target and spec directory, pin the verified spec, intake,
   and `tools.json` SHA-256 hashes, and stop if a hash, the steward plan, or either preflight check
   fails. Its only execution step is the existing GAN CLI for that target
   and spec.
3. Save the schedule and obtain Andrew's explicit approval for the resulting
   handoff hash. The same watcher releases it when due and its lane is
   available. Follow the job via status and its local report files. A remote
   session without workspace access hands the two files to the workstation
   session for staging.

This route skips unattended drafting. It retains the user's approval, the
watcher's signed-hash check, and the existing runner's checks.


## Interactive Overseers in Herdr

Open the existing Herdr session with `start-gan.cmd` in the repo root. In the
Overseer pane, press Enter on standby to open a fresh native chat. Only one
Overseer chat can hold the shared local lock. Use Ctrl+D at an empty Codex prompt or
/exit in Claude Code to close it. A provider usage hold blocks only
that provider, and the other provider can be opened as soon as the active
client exits.

The launcher watches the Engineering Journal's `Projects/_Resume.md` WIP and
next action and the `Shipped` section of `Projects/_Board.md`. A new task
opens a fresh chat in the same pane. Shipping the active project returns the
pane to standby. Task transitions wait for the chat to be idle with an empty
prompt. Native transcripts remain in each client's history. The existing
watcher schedule and job approval flow continue independently.

`start-gan.cmd` also starts all three panes through `watcher/start_gan_panes.py` (a herdr restart on Windows brings back the layout but not the programs). The single Overseer pane carries both providers: Ctrl+Alt+O switches between Codex and Claude Code, saving the end of the old chat to `state/overseer-switch.md` for the new one.

`watcher\restart-overseer.cmd` is the established Overseer-only restart (same provider, idle chat at an empty prompt only, `--dry-run` to preview), and a signed Claude-lane job may run it.

**Startup:** double-click `start-gan.cmd` in the repo root. It attempts the standalone Claude Code and Codex updates in that order, then starts the research cache, syncs the Overseer harness, starts the Watcher, Overview and Overseer panes, and attaches. The Overview shows a once-a-minute research cache ping under the watcher line. The launcher sets the console title to `Gan_Herd` before attaching. Herdr can replace that title using its server-side `window_title` setting. Use `start-gan.cmd --dry-run` to preview the steps without attaching.

`Gan_Herd_restart.cmd` attempts the same updates after stopping the watchers and Overseer chat and before restoring the panes. Both launchers skip updates while any watcher lane has a job, a Claude Code or Codex process is running, or the gan-ecc window is attached. Each updater has 120 seconds and startup continues after a failure. See `watcher/state/cli-update.log` for both outcomes and versions. The pinned Codex Overseer binary stays on its existing launch path.

### Overseer harness memory

The git files `herdr-overseer/AGENTS.md` and `herdr-overseer/PICKUP.md` are the source of truth. `start-gan.cmd` runs `watcher/sync_overseer_harness.py` into the existing `overseer-harness` cache namespace. After any session edits either file, run `watcher/.venv/Scripts/python.exe watcher/sync_overseer_harness.py` before relying on the live `harness()` MCP result. The read-only `gan-memory` MCP server returns per-file SHA-256, namespace version and sync time from `harness()` and the file text from `harness_section("files")`; when the cache is empty or unreachable it builds the answer from disk and explains the fallback.

The same sync also builds the component map from watcher definitions, the checks
command table and permissions, policy role scopes, round gates, model assignments
and overhead tickets. Every entry cites its source path; source excerpts and
SHA-256 values retain the actual rules. Builder reports land in the job's
`results.md` or a named report such as `BUILD-REPORT.md`; never write a builder
report to `part-NN-report.md`, which the watcher owns.

`harness()` is an index of at most 8,000 characters: per component a summary,
size, SHA-256 and `path:line` sources; the `AGENTS.md` / `PICKUP.md` SHA-256 and
version (no text); the scheduled, released, running and stopped jobs (not a stop
that a later `-fix-N` replaces) and the last five done, each with name, lane,
state, a 12-character hash and time; and the version and sync time.
`harness_section(name, offset)` pages one full component, `jobs` or `files`,
8,000 characters at a time by default (follow `next_offset`; an unknown name
returns the valid ones). The `jobs` section includes staged jobs,
schedule history and the watcher's lane state, with hashes, lane, run time and
release state. `taken_at` is the snapshot time; `lane_state_at` is the heartbeat's
own time. Saved schedule hashes and freshly computed hashes are separate fields.
No approval record is needed or read to construct the map. A missing or older
cache entry causes a full disk fallback, with `fallback: true` and a reason.

Job freshness limitation: sync currently runs at startup and on explicit request,
not automatically on schedule mutation or completion. Run
`watcher/.venv/Scripts/python.exe watcher/sync_overseer_harness.py` after either
event and after changing any map source. The map is advisory and can become stale
between syncs. A reliable automatic hook would require more than one line:
schedule writes occur under `schedule_lock`, completion spans multiple lanes,
and cache HTTP calls must be dispatched outside those locks with bounded failure
handling. This part leaves that watcher behavior unchanged, as allowed by A4.
Restart/reconnect the `gan-memory` MCP process to load the extended reader.
Restart the checks watcher and `gan-watcher` MCP process for Part 1's
`pins-refresh` / `spec-hashes` allowlist; `symbols-index` is added in Part 3 and
will need those same restarts before it can be queued from the Overseer pane.

Part 3 adds `symbols(repo, query)` to that same read-only `gan-memory` server.
Queue `symbols-index` through `submit_check` with the allowed target's repo
folder name as its required filter. Allowed roots come from
`steward/coverage.toml`; the check only reads source files and writes
`gan-symbols`. Query a name for definitions/callers/callees, or pass
`{"changes": [{"file": "src/example.py", "first": 10, "last": 12}]}` for
overlapping symbols and their direct callers. Coordinates refer to the indexed
snapshot. Missing/unreachable cache results include `fallback: true`, a reason
and a disk source inventory; the reader never indexes or writes. The format,
incremental counts and worked example are in `checks/README.md`.
Runtime edit slices and job hash gates remain authoritative and do not consume
this planning map. The Claude launcher (`start-herdr-claude.ps1` `--allowedTools`)
pre-allows these `gan-memory` tools: `harness`, `harness_section`, `pins`,
`symbols`, `skills`, `skill`, `lookup_stats`, `cold_index`, `cold_get` and
`find_solution`, plus `gan-approvals`' `sign_fix`.
Restart/reconnect `gan-memory`, `gan-watcher`, the checks watcher, and the Claude
Overseer pane as applicable to load the tools/allowances. No process was
restarted by this build.

**Skills and the lookup cache (2026-12-01).** `skills()` lists the Overseer's
skills (name, description, source folder, SHA-256, lines; at most 6,000 chars)
from `herdr-overseer/.claude/skills`, `herdr-overseer/.agents/skills`, `skills/`
and, for `grill-me` only, `.claude/skills`; the first folder holding a name wins.
`skill(name, offset)` pages one `SKILL.md`: text only, nothing executes.
`harness`, `harness_section`, `pins`, `symbols`, `skills` and `skill` read through
a cascade (this process, then the `gan-lookup` namespace with a 7-day sliding
window, then disk) and take `if_sha`, answering `{"unchanged": true}` when it
matches. `lookup_stats()` reports hits per tier, evictions, and bytes served and
avoided.

**fit-check.** The `fit-check` skill judges a finished job's changes before the
DONE report. Its two copies, `herdr-overseer/.agents/skills/fit-check/SKILL.md`
and `herdr-overseer/.claude/skills/fit-check/SKILL.md`, are identical; keep them
so. `--restricted` hides project skills from the Claude pane's `Skill` tool, so
the pane reads the file's text instead: `AGENTS.md` says to load it with
gan-memory's `skill("fit-check")`, which returns the `.claude` copy.

**PICKUP rotation.** `watcher/pickup_rotate.py` moves each `## ` section of
`herdr-overseer/PICKUP.md` that has a `Status: done` line to `PICKUP-archive.md`
and cold-saves it. Run it by hand (`py watcher\pickup_rotate.py`, `--dry-run` to
preview), then run the sync; the sync never rotates.

**Remote check.** `watcher/remote_check.py` prints `ALERT` lines (broken, or
waiting on Andrew), `NEWS` lines (new since the last run), one `STATUS` line and a
`SUMMARY` count, and exits 0. It reads `watcher/state` and `research/handoffs`,
uses no network, and writes only `state/remote-check-seen.json` (by way of a
`.tmp` file it renames). Tests: `watcher/test_remote_check.py`.

**Cold save, affirmed tools, research on failure (2026-12-01).** When the sweep in
`sync_overseer_harness.py` (or a read) evicts a `gan-lookup` entry from the 7-day
window, `lookup_cache.ColdStore` first writes it to the `gan-lookup-cold` namespace
(no TTL, one record per content sha256): the harness files and component index,
`skills()`, pins, day counters and rotated PICKUP sections keep their value
(gzip+base64); other pages keep a pointer (path, sha256, git HEAD). The native TTL
is now the window plus `GAN_COLD_GRACE_DAYS` (7), so the cold-saving pass evicts
first. Cache down: records go to `state/cold/cold-YYYY-MM.jsonl.gz` and the next
sweep uploads them (sent shas listed in `<file>.uploaded`). Past `GAN_COLD_MAX_MB`
(200) the oldest values become pointers and `lookup_stats()["cold"]` says so. The
Overseer reads them with gan-memory's read-only `cold_index()` / `cold_get()`.
`tools-scan` now writes `tools.candidates.json`; the Overseer's gan-staging
`affirm_tools` writes `tools.json` (affirmed subset, `affirmed_by`, `affirmed_at`,
candidates sha256, optional per-role research note), and `rounds.py` refuses a
non-empty table that is not affirmed against the current candidates
(`harness/tools_affirm.py`). `mcp_server.py --planner` allows `submit_research`
only as `fail-<job>-<1|2>` for a STOPPED job or a non-PASS run, and refuses test
bodies (`research_gate.py`).

**Solution memory, the second-run rule, the limit wait (2026-12-01, job
overseer-cold-save-restart-2).** gan-staging's `save_solution(job, problem,
solution, sources)` is refused unless the job or a `<job>-fix-N` has a DONE marker
and refuses test bodies (the `research_gate.py` check). It cuts the solution into
~800-char chunks (sha256 each, reassembling exactly), indexed by failure category,
exception types, spec name and libraries, into the `gan-solutions` namespace: the
same 7-day sliding window, and the sweep cold-saves them by value into
`gan-lookup-cold` before evicting (`watcher/solution_memory.py`). gan-memory's
read-only `find_solution(query, k=3)` ranks them with `research/chunk_search.py`
BM25, L2 then cold, at most 4,000 chars. The second run's path forward is written
with gan-staging's `write_path_forward(job, text)`: `path-forward.md` in that
existing job folder only, at most 6,000 chars, never a job file. AGENTS.md's Job
events give the order: a clear fix now, else `find_solution`, else `fail-<job>-1`;
on `<job>-fix-1` STOPPED the same, then `fail-<job>-2` and `path-forward.md`; after
fix-2 hand back to Andrew; `save_solution` on any DONE that followed a fix.
`universal.py` now reads "You've hit your 5-hour limit · resets 1:50am" as a wait
until that local time (today or tomorrow) and retries the same job instead of
parking it; it takes effect at the next herd restart.

**Cache snapshot (2026-12-01).** `watcher/cache_snapshot.py` copies the cache, reads only, into `state/cache-snapshot/` (it may be stale; `index.json` has the time and up/down): after each sync, after `save_solution` or a fresh `gan-memory` build (once those MCP processes restart), or by hand with `py watcher\cache_snapshot.py`.

**3-day prefill, Overseer reopen, Watcher refresh (2026-12-01, job prefill-and-reopen).**
`watcher/cache_prefill.py` warms L2 (`gan-lookup`, and `gan-solutions`) with the last `GAN_PREFILL_DAYS` (3)
days: always `harness()` and `skills()`; every entry read in the window; `pins(spec)` for specs named by jobs
staged or run there (handoff files and markers, `approved-jobs.txt` dates); solutions saved or found there; cold
records evicted and used there (rebuilt from source; solution chunks restored by value). Order: always, then job
pins, then (1 + that day's reads in `stats/<day>`) x recency; capped at `GAN_PREFILL_MAX_KB` (512). An entry
whose source sha changed is rebuilt from source; one still current is left alone. Prefill writes keep each
entry's real `last_used` and move no hit counter; rebuilds add to that day's `l3_builds` (field `prefill`). The
summary is `stats/prefill`, shown as `lookup_stats()["prefill"]` (when, keys, bytes). `sync_overseer_harness.py`
launches it in its own process after the sweep, and that process takes the snapshot when it is done
(`start_gan_panes` allows the sync 45 s; with the cache answering in ~6 s per call a prefill takes about a minute).
gan-memory fills L1 from those keys when it starts. By hand: `py watcher\cache_prefill.py`.

Reopening the Overseer: Ctrl+Alt+O with no chat open now reopens `last` (or the other provider if `last` is out
of usage) instead of flipping, and the standby prompt offers a provider that has usage. Panes are found by their
herdr label (Overseer, Overview, Watcher), not a remembered id; `start-gan.cmd` creates and labels an Overview
pane if none exists. After a chat ends, `herdr_overseer.py` restores the pane's console (line input, echo) and
switches off the key encodings a killed client leaves on (a Claude chat killed at a usage limit left the standby
prompt ignoring Enter). That fix loads the next time the Overseer launcher starts in its pane.

The Claude lane also files DONE when the job's `report.md` ends with the line `PART RESULT: DONE` (unless its
final message says `RESULT: STOPPED`). `watcher\refresh-watcher.cmd [--dry-run] [--after JOB]` restarts only the
Watcher pane's universal watcher, the way `start_gan_panes.py` starts it; it refuses while a lane is busy or a
READY job is open, and logs to `state/refresh-watcher.log`. A job may launch `--after <itself>` detached as its
last step (it waits up to 30 min for the job's DONE/STOPPED and an idle Claude lane).

**Journal tools, Memory line, backend (2026-12-01, job journal-cache-persistence).** gan-memory's read-only
`journal_index()` (each note's path, title, mtime, 12-char sha and first heading, newest first, at most 4,000
chars) and `journal(path, offset, max_chars)` (paged) read the Engineering Journal through the same cascade
(`gan-lookup`, 7-day window, `if_sha`, cold pointer on offload). They are on whenever a journal root exists:
`GAN_JOURNAL_DIR`, else `herdr_overseer.JOURNAL` (the journal's `Projects` folder); the variable may name the
whole vault, and an empty value turns them off (they then say so). `watcher/journal_map.py` never lists, reads or
hashes anything under a `Daily/` or `Feelings/` folder and refuses those paths, `..`, absolute paths, links and
non-`.md` files. The 3-day prefill also warms `journal_index()`, `_Resume.md`, `_Board.md` and `Projects/*.md`
changed in the window (read ones come in as "used"), inside the 512 KB cap. `lookup_stats()` and the snapshot's
`index.json` carry `backend` (`postgres` / `memory` / `unknown`, from config: `CUSTOM_DATABASE_BACKEND` and the
service's `nitric.yaml`). gan-memory writes `state/lookup-stats.json` (today's UTC-day totals, backend) at most
once a minute; the Overview's `Memory` line, under the cache line, reads it or the snapshot index, whichever is newer.
