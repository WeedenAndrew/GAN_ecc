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
   should name the target and spec directory, pin the verified spec and intake
   hashes, and stop if a hash, the steward plan, or either preflight check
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

**Startup (2026-11-29):** double-click `start-gan.cmd` in the repo root. It starts the research cache, then the Watcher, Overview and Overseer panes, and attaches. The Overview shows a once-a-minute research cache ping under the watcher line.
