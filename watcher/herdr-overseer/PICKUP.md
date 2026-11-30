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
