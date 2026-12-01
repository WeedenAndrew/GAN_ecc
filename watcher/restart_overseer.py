"""Restart only the Overseer chat pane, on the same provider: the established Overseer-only restart.

Andrew 2026-12-01 12:45 AM: "auth a restart through claude code running an established cmd".
Run through watcher\\restart-overseer.cmd. A signed Claude-lane job may run it. It:

1. refuses (exit 2, with a Herdr notification) when no Overseer chat is open, when the pane's
   agent is not idle, or when the prompt is not empty: a half-typed message is never touched;
2. saves the chat's last lines to state/overseer-switch.md (herdr_switch.capture_chat), so the
   new chat continues from there;
3. ends the chat (/exit for Claude, Ctrl+D for Codex), waits for overseer-active.json to clear,
   then presses Enter at the pane's standby prompt: herdr_overseer.py's normal start path, which
   rebuilds the MCP config (start-herdr-claude.ps1 -LaunchSpec) and reloads AGENTS.md;
4. waits for overseer-active.json to show the same provider with a new `since`.

It never touches the watcher, the notifier, the cache, the Overview or Watcher panes, or
restart_gan.py (whose rule "Never run a real restart from a watcher job" still holds for it).
--dry-run checks the same refusals and prints what it would do.
"""
import argparse
import sys
import time

import herdr_overseer as ov
import herdr_switch as sw

RELEASE_WAIT = 20      # seconds for the old chat's lock to clear
START_WAIT = 90        # seconds for the new chat to register (the Claude launch spec signs in first)


def refuse(body):
    sw.notify("Overseer restart refused", body)
    return 2


def restart(dry_run=False, now=time.time, sleep=time.sleep):
    active = ov.read_state("overseer-active")
    provider = active.get("provider")
    if provider not in ov.PANE_LABELS:
        last = active.get("last") if active.get("last") in ov.PANE_LABELS else "claude"
        return refuse(f"No Overseer chat is open; nothing to restart. Ctrl+Alt+O reopens it "
                      f"({ov.PANE_LABELS[ov.pick_provider(last) or last]}).")
    panes = ov.read_state("overseer-panes")
    pane = active.get("pane") or panes.get(provider) or panes.get("auto")
    if not pane:
        return refuse("The Overseer pane has not registered.")
    try:
        info = ov.pane_info(pane)
    except ov.PaneUnreadable as exc:
        return refuse(f"{exc}. Run start-gan.cmd, then try again.")
    status = info.get("agent_status")
    if status != "idle":
        return refuse(f"The {ov.PANE_LABELS[provider]} is {status or 'not idle'}; try again when it is idle.")
    if not ov.empty_prompt(ov.herdr("read", "--source", "visible", pane), provider):
        return refuse("Finish or clear the message being typed first.")
    old_since = active.get("since")
    end = "/exit" if provider == "claude" else "Ctrl+D"
    plan = [f"pane {pane}: {ov.PANE_LABELS[provider]}, agent idle, prompt empty, since {old_since}",
            f"save the last {sw.HANDOFF_LINES} lines to state/overseer-switch.md",
            f"end the chat with {end}; wait up to {RELEASE_WAIT}s for overseer-active.json to clear",
            f"press Enter at the standby prompt: herdr_overseer.py relaunches {provider} "
            "(rebuilds the MCP config and reloads AGENTS.md)",
            f"wait up to {START_WAIT}s for overseer-active.json to show {provider} with a new since",
            "nothing else: not the watcher, notifier, cache, Overview or Watcher panes, or restart_gan.py"]
    if dry_run:
        print("Would restart the Overseer chat only:")
        print(*(f"  {n}. {step}" for n, step in enumerate(plan, 1)), sep="\n")
        return 0

    sw.capture_chat(provider, provider, pane)
    if panes.get("auto") == pane:
        ov.write_state("overseer-next", {"provider": provider})   # the shared pane reopens the same provider
    if provider == "claude":
        ov.herdr("run", pane, "/exit")
    else:
        ov.herdr("send-keys", pane, "ctrl+d")
    deadline = now() + RELEASE_WAIT
    while ov.read_state("overseer-active").get("provider") == provider:
        if now() > deadline:
            sw.notify("Overseer restart stopped", f"{ov.PANE_LABELS[provider]} did not close; nothing else changed.")
            return 1
        sleep(0.5)

    ov.herdr("send-keys", pane, "enter")
    deadline = now() + START_WAIT
    while True:
        current = ov.read_state("overseer-active")
        if current.get("provider") == provider and current.get("since") != old_since:
            break
        if now() > deadline:
            sw.notify("Overseer restart stopped", f"{ov.PANE_LABELS[provider]} closed but did not reopen; "
                      "press Enter in the Overseer pane.")
            return 1
        sleep(1)
    sw.notify("Overseer restarted", f"{ov.PANE_LABELS[provider]}, new chat since {current['since']} (handoff saved)")
    print(f"since {current['since']}")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="check the refusals and print the plan only")
    args = parser.parse_args(argv)
    try:
        return restart(dry_run=args.dry_run)
    except (OSError, ValueError, KeyError, ov.subprocess.SubprocessError) as error:
        return refuse(f"Herdr could not be read: {error}")


if __name__ == "__main__":
    sys.exit(main())
