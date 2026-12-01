"""remote_check.py run as a script against temporary state and handoffs folders."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import pytest

SCRIPT = Path(__file__).resolve().parent / "remote_check.py"
SEEN = "watcher/state/remote-check-seen.json"


class World:
    """A copy of the script under tmp_path, so STATE and H (derived from its path) are temporary."""

    def __init__(self, root):
        self.root = root
        self.state = root / "watcher" / "state"
        self.handoffs = root / "research" / "handoffs"
        self.state.mkdir(parents=True)
        self.handoffs.mkdir(parents=True)
        self.script = root / "watcher" / "remote_check.py"
        shutil.copyfile(SCRIPT, self.script)

    def put(self, name, text="", age=0):
        path = self.state / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        when = time.time() - age
        os.utime(path, (when, when))
        return path

    def job(self, name, *files, age=0):
        folder = self.handoffs / name
        folder.mkdir()
        for file in files:
            (folder / file).write_text("x", encoding="utf-8")
        when = time.time() - age
        os.utime(folder, (when, when))

    def healthy(self, lanes=None):
        self.put("_alive.json", json.dumps({"lanes": lanes or {}}))
        self.put("job-notifier-alive.txt", "x")
        self.put("gan-lab-last-check.txt", "2026-12-01 10:00:00 1.0s ready\n")
        self.put("cache-last-check.txt", "2026-12-01 10:00:00 Research cache | up | checked 10:00 AM\n")

    def events(self, *rows):
        self.put("job-events.jsonl", "".join(
            json.dumps({"job": job, "status": status, "at": time.time()}) + "\n" for job, status in rows))

    def files(self):
        """Every path but the seen file: (bytes, mtime) for files, None for folders."""
        return {p.relative_to(self.root).as_posix():
                (p.read_bytes(), p.stat().st_mtime_ns) if p.is_file() else None
                for p in self.root.rglob("*") if p.relative_to(self.root).as_posix() != SEEN}

    def check(self):
        """Run once; assert exit 0, the line order and no write but the seen file. {kind: [text]}."""
        before = self.files()
        done = subprocess.run([sys.executable, str(self.script)], capture_output=True, text=True, timeout=60)
        assert done.returncode == 0, done.stderr
        assert done.stderr == ""
        assert self.files() == before
        assert (self.root / SEEN).is_file()
        lines = done.stdout.splitlines()
        kinds = [line.split(" ", 1)[0] for line in lines]
        order = ["ALERT", "NEWS", "STATUS", "SUMMARY"]
        assert kinds == sorted(kinds, key=order.index)
        assert kinds.count("STATUS") == 1 and kinds.count("SUMMARY") == 1
        out = {kind: [line.split(" ", 1)[1] for line in lines if line.split(" ", 1)[0] == kind] for kind in order}
        assert out["SUMMARY"] == [f"alerts={len(out['ALERT'])} news={len(out['NEWS'])}"]
        return out


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


def test_healthy_prints_only_status(world):
    world.healthy({"claude": {"busy": True, "current_job": "j1"},
                   "handoff": {"busy": False, "waiting_until": "2026-12-01T13:00:00-07:00"}})
    world.put("overview-data.json", json.dumps({"quotas": [
        {"label": "Claude Code", "windows": [{"label": "session", "used_percent": 12.4},
                                             {"label": "week", "used_percent": None}]}]}))
    out = world.check()
    assert out["ALERT"] == [] and out["NEWS"] == []
    assert out["STATUS"] == ["claude running j1 | handoff waits until 2026-12-01T13:00:00-07:00 | Claude Code: session 12%"]


def test_empty_folders_alert_and_exit_zero(world):
    out = world.check()
    assert len(out["ALERT"]) == 3 and out["NEWS"] == []
    assert "watcher heartbeat is never old" in out["ALERT"][0]
    assert "job notifier heartbeat is never old" in out["ALERT"][1]
    assert "gan-lab VM not checked for never" in out["ALERT"][2]
    assert out["STATUS"] == ["cache: not recorded yet (reopen the Overview pane once)"]


def test_broken_or_waiting_things_are_alerts(world):
    world.healthy()
    world.put("_alive.json", json.dumps({"lanes": {"research": {"held": "needs a look"}}}), age=600)
    world.put("job-notifier-alive.txt", "x", age=600)
    world.put("gan-lab-last-check.txt", "2026-12-01 10:00:00 1.0s NOT READY: interop is on\n")
    world.put("cache-last-check.txt", "2026-12-01 10:00:00 Research cache | DOWN | checked 10:00 AM\n")
    world.put("job-notifier-pending.json", json.dumps(["one message"]))
    world.put("remote-check-seen.json", json.dumps({"pending_since": time.time() - 3600}))
    world.put("overseer-inbox/old.txt", "hello", age=3600)
    world.put("overseer-inbox/new.txt", "hello")
    alerts = "\n".join(world.check()["ALERT"])
    for expected in ("watcher heartbeat is 10 min old", "research lane held: needs a look",
                     "job notifier heartbeat is 10 min old", "1 message(s) not delivered",
                     "inbox note old.txt undelivered", "NOT READY: interop is on", "research cache:"):
        assert expected in alerts
    assert "new.txt" not in alerts and len(alerts.splitlines()) == 7


def test_second_run_repeats_no_news(world):
    world.healthy()
    world.events(("earlier", "DONE"))
    first = world.check()          # the first run only records where the event log ends
    assert first["ALERT"] == [] and first["NEWS"] == []

    world.job("fixed-fix-1", "common.md", "READY")
    world.events(("earlier", "DONE"), ("good", "DONE"), ("fixed", "STOPPED"), ("alone", "STOPPED"),
                 ("lost-fix-2", "STOPPED"))
    world.job("unsigned", "CLAUDE-PROMPT.md", age=1200)
    world.job("just-staged", "common.md")
    world.job("_private", "common.md", age=1200)
    world.job("finished", "common.md", "DONE", age=1200)

    second = world.check()
    news = second["NEWS"]
    assert len(news) == 4
    assert news[0].startswith("good DONE at ")
    assert news[1].startswith("fixed STOPPED at ") and news[1].endswith("; fix staged")
    assert news[2].startswith("alone STOPPED at ") and news[2].endswith("; no fix staged yet")
    assert news[3] == "unsigned is staged and waits for your signature (watcher\\approve-job.cmd unsigned)"
    assert len(second["ALERT"]) == 1 and second["ALERT"][0].startswith("lost-fix-2 STOPPED at ")

    third = world.check()
    assert third["NEWS"] == [] and third["ALERT"] == []
