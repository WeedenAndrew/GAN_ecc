"""Wake the Overseer when a watcher job finishes, so it can react at once instead of waiting.

Andrew 2026-11-30 3:51 AM: "is there a cheap way to toss a token its way upon completion of a job
through the watcher this way it can immediately ping back for a fix loop and then after two failures
it tosses back to me". Started in the background by start_gan_panes.py; one instance (heartbeat).

Every 10 s it looks for new DONE / STOPPED markers in research/handoffs/*. For each new one it writes
an event to state/job-events.jsonl and types ONE line into the Overseer pane, as a chat message:
    [watcher] job <job> finished: DONE|STOPPED. Read research/handoffs/<job>/ and follow AGENTS.md § Job events.
It only types when an Overseer chat is open and its prompt is empty (never into a half-typed message);
otherwise the event waits and is delivered at the next idle moment. Costs nothing until a job ends.
"""
import json
import os
import subprocess
from pathlib import Path
import sys
import time

WATCHER = Path(__file__).resolve().parent
sys.path.insert(0, str(WATCHER))
import fsdag_drift_jobs as drift
import herdr_overseer as ov  # noqa: E402

HANDOFFS = WATCHER.parent / "research" / "handoffs"
STATE = WATCHER / "state"
SEEN = STATE / "job-events-seen.json"
EVENTS = STATE / "job-events.jsonl"
BEAT = STATE / "job-notifier-alive.txt"
POLL = 10
INBOX = STATE / "overseer-inbox"   # any session drops a one-line .txt here to tell the Overseer something
LOG = STATE / "job-notifier.log"          # every delivery decision that changed, with the reason
PENDING = STATE / "job-notifier-pending.json"   # undelivered lines survive a restart
SELF = Path(__file__).resolve()
_last = {"reason": None}


def log(text):
    """Append one line, but only when the reason differs from the last one (no spam every 10 s)."""
    if text == _last["reason"]:
        return
    _last["reason"] = text
    stamp = time.strftime("%Y-%m-%d %I:%M:%S %p")
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{stamp} {text}\n")


def load_pending():
    try:
        return list(json.loads(PENDING.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return []


def save_pending(pending):
    tmp = PENDING.with_suffix(".tmp")
    tmp.write_text(json.dumps(pending), encoding="utf-8")
    os.replace(tmp, PENDING)


def markers():
    """{job: (status, mtime)} for every job folder with a DONE or STOPPED marker."""
    out = {}
    for d in HANDOFFS.iterdir() if HANDOFFS.is_dir() else []:
        if not d.is_dir() or d.name.startswith(("_", ".")):
            continue
        for status in ("STOPPED", "DONE"):
            m = d / status
            if m.is_file():
                out[d.name] = (status, m.stat().st_mtime)
                break
    return out


def load_seen():
    try:
        return json.loads(SEEN.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def save_seen(seen):
    tmp = SEEN.with_suffix(".tmp")
    tmp.write_text(json.dumps(seen), encoding="utf-8")
    os.replace(tmp, SEEN)


def drift_summary(job, mtime, current_time):
    # Andrew 2026-12-03 12:03 PM: "implement B2 and B3 as a dry run and gurantee A4 as a finalized check"
    path = HANDOFFS / job / drift.REPORT
    try:
        if path.stat().st_mtime >= mtime:
            with path.open(encoding="utf-8") as stream:
                summary = stream.readline().strip()
            if summary.startswith("drift: "):
                return summary
    except OSError:
        pass
    if (STATE / drift.DIRECTORY / (job + drift.RELEASED)).is_file():
        if current_time < mtime + drift.NOTIFY_LIMIT:
            return None  # Let the drift report arrive before delivering the job event.
        return "drift: unavailable — report was not ready by the notification deadline"
    return ""


def message(job, status, summary=""):
    suffix = f"\n{summary} (research/handoffs/{job}/{drift.REPORT})" if summary else ""
    return (f"[watcher] job {job} finished: {status}. Read research/handoffs/{job}/ "
            f"(results.md or the part reports) and follow AGENTS.md § Job events.{suffix}")


def deliver(text):
    """Type text into the Overseer pane if a chat is open and idle with an empty prompt.
    Returns (delivered, reason)."""
    active = ov.read_state("overseer-active")
    provider, pane = active.get("provider"), active.get("pane")
    if not provider or not pane:
        return False, "waiting: no Overseer chat open (overseer-active has no provider/pane)"
    out = ov.herdr("read", "--source", "visible", pane)
    if not ov.empty_prompt(out, provider):
        tail = " / ".join(l.strip() for l in out.splitlines() if l.strip())[-240:]
        return False, f"waiting: {provider} prompt in {pane} not empty or not recognised; screen ends: {tail}"
    ov.herdr("run", pane, text)
    return True, f"delivered to {provider} {pane}: {text[:100]}"


def step(seen, pending, now=time.time):
    for job, (status, mtime) in markers().items():
        key = f"{status}:{mtime:.0f}"
        if seen.get(job) != key:
            current_time = now()
            summary = drift_summary(job, mtime, current_time)
            if summary is None:
                continue
            seen[job] = key
            event = {"job": job, "status": status, "at": current_time}
            with open(EVENTS, "a", encoding="utf-8") as f:
                f.write(json.dumps(event) + "\n")
            pending.append(message(job, status, summary))
            log(f"event: {job} {status}")
    save_seen(seen)
    if INBOX.is_dir():
        done = INBOX / "delivered"
        for note in sorted(INBOX.glob("*.txt")):
            text = " ".join(note.read_text(encoding="utf-8").split())
            done.mkdir(exist_ok=True)
            if text:
                pending.append(text)
            save_pending(pending)          # held in the pending file before the note leaves the inbox
            os.replace(note, done / note.name)
            log(f"inbox: {note.name} queued")
    save_pending(pending)
    while pending:
        try:
            ok, reason = deliver(pending[0])
        except Exception as error:
            ok, reason = False, f"error: {type(error).__name__}: {str(error)[:200]}"
        log(reason)
        if not ok:
            break
        pending.pop(0)
        save_pending(pending)
        time.sleep(2)     # let the chat take one message before the next


def probe():
    """--probe: write what the notifier sees right now, type nothing."""
    lines = [f"active: {ov.read_state('overseer-active')}", f"pending: {load_pending()}"]
    try:
        active = ov.read_state("overseer-active")
        out = ov.herdr("read", "--source", "visible", active.get("pane", ""))
        lines += [f"empty_prompt: {ov.empty_prompt(out, active.get('provider'))}", "screen (last 12 lines):"]
        lines += [repr(l) for l in out.splitlines()[-12:]]
    except Exception as error:
        lines.append(f"read failed: {type(error).__name__}: {error}")
    (STATE / "job-notifier-probe.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0


def main():
    STATE.mkdir(exist_ok=True)
    if "--probe" in sys.argv:
        return probe()
    try:   # one instance: a heartbeat younger than 3 polls means another notifier runs
        if time.time() - BEAT.stat().st_mtime < 3 * POLL:
            return 0
    except OSError:
        pass
    seen = load_seen()
    if seen is None:   # first start: everything already finished is old news
        seen = {job: f"{s}:{m:.0f}" for job, (s, m) in markers().items()}
        save_seen(seen)
    pending = load_pending()
    code = SELF.stat().st_mtime
    log(f"started pid {os.getpid()} with {len(pending)} pending")
    while True:
        BEAT.write_text(str(os.getpid()), encoding="utf-8")
        try:
            step(seen, pending)
        except Exception as error:
            log(f"step error: {type(error).__name__}: {str(error)[:200]}")
        if SELF.stat().st_mtime != code:   # edited: hand over to a fresh copy of the new code
            save_pending(pending)
            os.utime(BEAT, (0, 0))
            subprocess.Popen([sys.executable, str(SELF)], close_fds=True,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
                             | getattr(subprocess, "DETACHED_PROCESS", 0))
            log("code changed: restarted")
            return 0
        time.sleep(POLL)


if __name__ == "__main__":
    sys.exit(main())
