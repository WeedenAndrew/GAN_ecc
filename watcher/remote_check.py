"""Remote check: what Andrew needs to know while he is away from the Overseer pane.

Andrew 2026-11-30 11:25 PM: "establish checks because I'm going semi remote not looking at the overseer".
Reads only files under watcher/state and research/handoffs (no network, no writes outside
state/remote-check-seen.json), so a scheduled Claude session can run it through the device bridge.

Prints ALERT lines (something is broken or waits on Andrew), NEWS lines (new since the last run),
then one STATUS line. Exit 0 always; the caller decides whether to notify.
"""
import json
import os
from pathlib import Path
import time

WATCHER = Path(__file__).resolve().parent
STATE = WATCHER / "state"
H = WATCHER.parent / "research" / "handoffs"
SEEN = STATE / "remote-check-seen.json"
NOW = time.time()
JOB_FILES = ("common.md", "CLAUDE-PROMPT.md", "OVERSEER-CARD")


def age(p):
    try:
        return NOW - p.stat().st_mtime
    except OSError:
        return None


def mins(s):
    return "never" if s is None else f"{s / 60:.0f} min"


def read(p, default=""):
    try:
        return p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return default


def main():
    seen = {}
    try:
        seen = json.loads(SEEN.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    alerts, news, status = [], [], []

    a = age(STATE / "_alive.json")
    if a is None or a > 300:
        alerts.append(f"universal watcher heartbeat is {mins(a)} old: the watcher is down (restart: Gan_Herd_restart.cmd)")
    try:
        alive = json.loads(read(STATE / "_alive.json", "{}"))
    except ValueError:
        alive = {}
    for name, lane in (alive.get("lanes") or {}).items():
        if lane.get("busy"):
            status.append(f"{name} running {lane.get('current_job') or '?'}")
        if lane.get("waiting_until"):
            status.append(f"{name} waits until {lane['waiting_until']}")
        if lane.get("held"):
            alerts.append(f"{name} lane held: {lane['held']}")

    n = age(STATE / "job-notifier-alive.txt")
    if n is None or n > 120:
        alerts.append(f"job notifier heartbeat is {mins(n)} old: the Overseer will not hear about finished jobs (run watcher\\restart-notifier.cmd)")
    try:
        pending = json.loads(read(STATE / "job-notifier-pending.json", "[]"))
    except ValueError:
        pending = []
    if pending:
        since = seen.get("pending_since") or NOW
        seen["pending_since"] = since
        if NOW - since > 1800:
            alerts.append(f"{len(pending)} message(s) not delivered to the Overseer for {mins(NOW - since)}: its chat is closed, busy or has a half-typed prompt")
    else:
        seen.pop("pending_since", None)
    inbox = STATE / "overseer-inbox"
    for note in sorted(inbox.glob("*.txt")) if inbox.is_dir() else []:
        if (age(note) or 0) > 1800:
            alerts.append(f"inbox note {note.name} undelivered for {mins(age(note))}")

    vm = read(STATE / "gan-lab-last-check.txt").strip().splitlines()
    va = age(STATE / "gan-lab-last-check.txt")
    if not vm or va is None or va > 900:
        alerts.append(f"gan-lab VM not checked for {mins(va)} (Overview pane closed?)")
    elif " ready" not in vm[0]:
        alerts.append(f"gan-lab VM: {vm[0][:160]}")
    cache = read(STATE / "cache-last-check.txt").strip()
    ca = age(STATE / "cache-last-check.txt")
    if not cache:
        status.append("cache: not recorded yet (reopen the Overview pane once)")
    elif "DOWN" in cache:
        alerts.append(f"research cache: {cache[:160]}")
    elif ca is not None and ca > 900:
        alerts.append(f"research cache not checked for {mins(ca)} (Overview pane closed?)")

    # New job events since the last run.
    lines = read(STATE / "job-events.jsonl").splitlines()
    start = seen.get("events_offset", len(lines))
    for raw in lines[start:]:
        try:
            ev = json.loads(raw)
        except ValueError:
            continue
        job, st = ev.get("job", "?"), ev.get("status", "?")
        when = time.strftime("%I:%M %p", time.localtime(ev.get("at", NOW))).lstrip("0")
        if st == "STOPPED" and job.endswith("-fix-2"):
            alerts.append(f"{job} STOPPED at {when}: two fixes failed, the Overseer hands this back to you")
        elif st == "STOPPED":
            fix = H / (job.rsplit("-fix-", 1)[0] + "-fix-" + ("2" if job.endswith("-fix-1") else "1"))
            news.append(f"{job} STOPPED at {when}" + ("; fix staged" if fix.is_dir() else "; no fix staged yet"))
        else:
            news.append(f"{job} {st} at {when}")
    seen["events_offset"] = len(lines)

    # Staged jobs waiting for Andrew's signature (staged >10 min, no READY/DONE/STOPPED).
    told = set(seen.get("awaiting_told", []))
    waiting = []
    for d in sorted(H.iterdir()) if H.is_dir() else []:
        if not d.is_dir() or d.name.startswith(("_", ".")) or not any((d / f).is_file() for f in JOB_FILES):
            continue
        if any((d / m).exists() for m in ("READY", "DONE", "STOPPED", ".running")):
            continue
        if (age(d) or 0) > 600:
            waiting.append(d.name)
            if d.name not in told:
                news.append(f"{d.name} is staged and waits for your signature (watcher\\approve-job.cmd {d.name})")
    seen["awaiting_told"] = sorted(told.union(waiting).intersection(waiting))

    try:
        quotas = json.loads(read(STATE / "overview-data.json", "{}")).get("quotas") or []
    except ValueError:
        quotas = []
    for q in quotas:
        parts = [f"{w.get('label')} {w.get('used_percent'):.0f}%" for w in q.get("windows", []) if w.get("used_percent") is not None]
        if parts:
            status.append(f"{q.get('label')}: {', '.join(parts)}")

    for x in alerts:
        print("ALERT", x)
    for x in news:
        print("NEWS", x)
    print("STATUS", " | ".join(status) or "idle")
    print(f"SUMMARY alerts={len(alerts)} news={len(news)}")
    tmp = SEEN.with_suffix(".tmp")
    tmp.write_text(json.dumps(seen), encoding="utf-8")
    os.replace(tmp, SEEN)


if __name__ == "__main__":
    main()
