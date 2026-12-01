"""Hotkey: switch the GAN_ecc Overseer between Codex and Claude Code.

Bound in %APPDATA%\\herdr\\config.toml as a `shell` command. It never approves,
releases or edits anything; it only moves Andrew's chat from one Overseer pane
to the other, with the same rules the panes already follow:

1. The active chat is closed only from an empty prompt (a half-typed message
   is never thrown away), the same way herdr_overseer.end_chat closes it.
2. The tail of that chat is saved to state/overseer-switch.md, which the next
   Overseer reads first (herdr-overseer/AGENTS.md), so it starts where the
   other one stopped, in the same folder, with the same gan-watcher tools.
3. The other pane gets Enter at its standby prompt, which opens a fresh chat
   there. A provider whose usage meter says it is out is not switched to.

Every outcome is shown as a Herdr notification.
"""
import sys
import time

import herdr_overseer as ov

HANDOFF_LINES = 120
RELEASE_WAIT = 20      # seconds for the old pane's lock to clear


def capture_chat(current, target, pane):
    """Shared switch/restart handoff capture; a failed read must prevent closing."""
    tail = ov.herdr("read", "--source", "recent", "--lines", str(HANDOFF_LINES), pane)
    stamp = ov.datetime.now().astimezone().strftime("%Y-%m-%d %I:%M %p")
    (ov.STATE / "overseer-switch.md").write_text(
        f"# Overseer switch {stamp}: {ov.PANE_LABELS[current]} -> {ov.PANE_LABELS[target]}\n\n"
        f"The last {HANDOFF_LINES} lines of the previous chat follow. Continue from here.\n\n"
        "```text\n" + tail.rstrip() + "\n```\n", encoding="utf-8")


def notify(title, body=""):
    try:
        ov.local_output([str(ov.HERDR), "--session", "gan-ecc", "notification", "show", title,
                         "--body", body, "--position", "top-right"])
    except Exception:
        pass
    print(f"{title}: {body}".rstrip(": "))


def other(provider):
    return "claude" if provider == "codex" else "codex"


def switch(now=time.time, sleep=time.sleep):
    panes = ov.read_state("overseer-panes")
    active = ov.read_state("overseer-active")
    current = active.get("provider")
    shared = panes.get("auto")      # one "Overseer" pane carrying both providers
    if shared:
        # A herdr restart can renumber panes: follow the "Overseer" label, not a remembered id.
        shared = ov.resolve_pane(shared, ov.SHARED_LABEL)
        if not shared:
            notify("Overseer switch refused", "No pane is labelled Overseer; run start-gan.cmd.")
            return 2
        panes = {"codex": shared, "claude": shared}
    if current:
        target = other(current)
    else:
        # Nothing open: this is a reopen, not a switch. Andrew 2026-12-01 2:55 AM: "establish a claude code run
        # to refresh the watcher window and fix the failure upon reopening the overseer window". Open the last provider if it has
        # usage, else the other; never flip blindly onto one that is out.
        preferred = active.get("last") or ov.read_state("overseer-next").get("provider") or "claude"
        target = ov.pick_provider(preferred if preferred in ov.PANE_LABELS else "claude")
        if target is None:
            notify("Overseer reopen refused", "Codex and Claude Code are both out of usage.")
            return 2
    if target not in panes:
        notify("Overseer switch refused", f"No {ov.PANE_LABELS[target]} pane has registered; open it once.")
        return 2
    reset = ov.quota_reset(ov.STATE / "overview-data.json", ov.QUOTA_PROVIDERS[target],
                           ov.datetime.now().astimezone())
    if reset:
        notify("Overseer switch refused", f"{ov.PANE_LABELS[target]} is out of usage until {reset:%a %H:%M}.")
        return 2

    if shared:
        ov.write_state("overseer-next", {"provider": target})
    if current:
        pane = active.get("pane") or panes.get(current)
        output = ov.herdr("read", "--source", "visible", pane)
        if not ov.empty_prompt(output, current):
            notify("Overseer switch refused", "Finish or clear the message you are typing first.")
            return 2
        capture_chat(current, target, pane)
        if current == "claude":
            ov.herdr("run", pane, "/exit")
        else:
            ov.herdr("send-keys", pane, "ctrl+d")
        deadline = now() + RELEASE_WAIT
        while ov.read_state("overseer-active").get("provider") == current:
            if now() > deadline:
                notify("Overseer switch stopped", f"{ov.PANE_LABELS[current]} did not close; nothing else changed.")
                return 1
            sleep(0.5)

    ov.herdr("send-keys", panes[target], "enter")
    try:
        ov.herdr("focus", panes[target])
    except Exception:
        pass   # focusing is a convenience; the notification names the pane
    notify("Overseer switched", f"Now on {ov.PANE_LABELS[target]}" + (" (handoff saved)" if current else ""))
    return 0


if __name__ == "__main__":
    sys.exit(switch())
