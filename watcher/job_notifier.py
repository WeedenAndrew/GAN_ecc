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
from pathlib import Path
import sys
import time

WATCHER = Path(__file__).resolve().parent
sys.path.insert(0, str(WATCHER))
import herdr_overseer as ov  # noqa: E402

HANDOFFS = WATCHER.parent / "research" / "handoffs"
STATE = WATCHER / "state"
SEEN = STATE / "job-events-seen.json"
EVENTS = STATE / "job-events.jsonl"
BEAT = STATE / "job-notifier-alive.txt"
POLL = 10
INBOX = STATE / "overseer-inbox"   # any session drops a one-line .txt here to tell the Overseer something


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


def message(job, status):
    return (f"[watcher] job {job} finished: {status}. Read research/handoffs/{job}/ "
            f"(results.md or the part reports) and follow AGENTS.md § Job events.")


def deliver(text):
    """Type text into the Overseer pane if a chat is open and idle with an empty prompt."""
    active = ov.read_state("overseer-active")
    provider, pane = active.get("provider"), active.get("pane")
    if not provider or not pane:
        return False
    out = ov.herdr("read", "--source", "visible", pane)
    if not ov.empty_prompt(out, provider):
        return False
    ov.herdr("run", pane, text)
    return True


def step(seen, pending, now=time.time):
    for job, (status, mtime) in markers().items():
        key = f"{status}:{mtime:.0f}"
        if seen.get(job) != key:
            seen[job] = key
            event = {"job": job, "status": status, "at": now()}
            with open(EVENTS, "a", encoding="utf-8") as f:
                f.write(json.dumps(event) + "\n")
            pending.append(message(job, status))
    save_seen(seen)
    if INBOX.is_dir():
        done = INBOX / "delivered"
        for note in sorted(INBOX.glob("*.txt")):
            text = " ".join(note.read_text(encoding="utf-8").split())
            done.mkdir(exist_ok=True)
            os.replace(note, done / note.name)
            if text:
                pending.append(text)
    while pending:
        try:
            if not deliver(pending[0]):
                break
        except Exception:
            break
        pending.pop(0)
        time.sleep(2)     # let the chat take one message before the next


def main():
    STATE.mkdir(exist_ok=True)
    try:   # one instance: a heartbeat younger than 3 polls means another notifier runs
        if time.time() - BEAT.stat().st_mtime < 3 * POLL:
            return 0
    except OSError:
        pass
    seen = load_seen()
    if seen is None:   # first start: everything already finished is old news
        seen = {job: f"{s}:{m:.0f}" for job, (s, m) in markers().items()}
        save_seen(seen)
    pending = []
    while True:
        BEAT.write_text(str(os.getpid()), encoding="utf-8")
        try:
            step(seen, pending)
        except Exception as error:
            print(f"job notifier: {error}", flush=True)
        time.sleep(POLL)


if __name__ == "__main__":
    sys.exit(main())
