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

Open the existing Herdr session with `watcher\open-gan-herdr.cmd`. In either
Overseer pane, press Enter on standby to open a fresh native chat. Only one
pane can hold the shared local lock. Use Ctrl+D at an empty Codex prompt or
/exit in Claude Code to switch providers. A provider usage hold blocks only
that provider, and the other pane can be activated as soon as the active
client exits.

The launcher watches the Engineering Journal's `Projects/_Resume.md` WIP and
next action and the `Shipped` section of `Projects/_Board.md`. A new task
opens a fresh chat in the same pane. Shipping the active project returns the
pane to standby. Task transitions wait for the chat to be idle with an empty
prompt. Native transcripts remain in each client's history. The existing
watcher schedule and job approval flow continue independently.

After opening the session, start all three panes with `watcher\start-gan-panes.cmd` (a herdr restart on Windows brings back the layout but not the programs). The single Overseer pane carries both providers: Ctrl+Alt+O switches between Codex and Claude Code, saving the end of the old chat to `state/overseer-switch.md` for the new one.

**Startup (2026-11-29):** double-click `start-gan.cmd` in the repo root. It starts the research cache, syncs the Overseer harness, then the Watcher, Overview and Overseer panes, and attaches. The Overview shows a once-a-minute research cache ping under the watcher line.

### Overseer harness memory

The git files `herdr-overseer/AGENTS.md` and `herdr-overseer/PICKUP.md` are the source of truth. `start-gan.cmd` runs `watcher/sync_overseer_harness.py` into the existing `overseer-harness` cache namespace. After any session edits either file, run `watcher/.venv/Scripts/python.exe watcher/sync_overseer_harness.py` before relying on the live `harness()` MCP result. The read-only `gan-memory` MCP server returns the text, per-file SHA-256, namespace version and sync time; when the cache is empty or unreachable it returns the disk files and explains the fallback.

The same sync also builds the component map from watcher definitions, the checks
command table and permissions, policy role scopes, round gates, model assignments
and overhead tickets. Every entry cites its source path; source excerpts and
SHA-256 values retain the actual rules. Builder reports land in the job's
`results.md` or a named report such as `BUILD-REPORT.md`; never write a builder
report to `part-NN-report.md`, which the watcher owns.

`harness()` now includes `component_map` and `current_jobs`, each with a value,
SHA-256, sync version and UTC sync time. The job snapshot includes staged jobs,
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
this planning map. The Claude launcher permits all three read-only memory tools.
Restart/reconnect `gan-memory`, `gan-watcher`, the checks watcher, and the Claude
Overseer pane as applicable to load the tools/allowances. No process was
restarted by this build.
