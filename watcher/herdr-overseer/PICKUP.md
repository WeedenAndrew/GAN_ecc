# Overseer pickup — written 2026-11-29 11:06 PM (Andrew: "establish a repickup with declaration that it has access to the wsl")

Read this at the start of every chat, before anything else, then continue.

## You have WSL access
- Tools: `linux-vm` MCP server, `linux_status` and `linux_run`.
- Target: the isolated WSL distro `gan-lab` (Ubuntu 24.04, user `gan`, work folder `~/work`).
- Isolation: no Windows drives (`/mnt/c` absent) and no Windows interop. The tools refuse to run if either is back on. Windows files stay read-only to you, as before.
- First call `linux_status`. If it says NOT READY, tell Andrew to run `watcher\setup-gan-lab-wsl.cmd`, and carry on without Linux.
- Use it for Linux-only work: tools, builds and tests that need Linux. Never use it to reach, copy or change Windows files.
- Claude Code asks Andrew before each call.

## Where we left off
- Grill-Me for Monday's scanner-comparison arm was paused by Andrew at 10:41 PM, until this wiring was in. Wait for his go before resuming.
- The task: two small Python specs for Fantasy_Blackjack's game rules, as new standalone modules (like the Goblin baseline's new-file specs), so the arms stay comparable. Protocol: `docs/plans/scanner-comparison.md`.
- Sources: `Fantasy_Blackjack/backend/app` and `rules/`. Interview one requirement at a time; finish with both specs passing `spec_check.py`.
- Already started before the pause: `harness/specs/blackjack-double-down/spec.md` (untracked, double-down rules as a pure module). Show Andrew its state and ask whether to continue it or start over.
- Monday 2026-11-30 10 AM: the comparison kickoff checks these specs are ready. No model run starts without Andrew's go.
