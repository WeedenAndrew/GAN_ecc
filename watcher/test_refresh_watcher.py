"""refresh_watcher.py with stand-in lanes, processes, herdr pane and heartbeat: nothing real is stopped."""
import pytest

import refresh_watcher as rw

IDLE = {name: {"busy": False, "current_job": None} for name in rw.LANES}
OLD = [{"ProcessId": 10, "ParentProcessId": 1, "Name": "python.exe",
        "CommandLine": f'"{rw.WATCHER}\\.venv\\Scripts\\python.exe" watcher/universal.py'},
       {"ProcessId": 11, "ParentProcessId": 10, "Name": "python.exe",
        "CommandLine": f'"{rw.WATCHER}\\.venv\\Scripts\\python.exe" watcher/universal.py'},
       {"ProcessId": 12, "ParentProcessId": 1, "Name": "pythonw.exe",
        "CommandLine": f'"{rw.WATCHER}\\.venv\\Scripts\\pythonw.exe" "{rw.WATCHER}\\job_notifier.py"'}]


class Pane:
    def __init__(self):
        self.runs, self.label = [], "w1:p3"

    def pane(self):
        return self.label

    def command(self):
        return "pwsh -NoProfile -File 'run-watcher-in-herdr.ps1'"

    def at_prompt(self, pane):
        return True

    def run(self, pane, command):
        self.runs.append((pane, command))


class World:
    def __init__(self, tmp_path):
        self.handoffs = tmp_path / "handoffs"
        self.handoffs.mkdir()
        self.lanes = {k: dict(v) for k, v in IDLE.items()}
        self.procs = [dict(p) for p in OLD]
        self.killed, self.beat, self.t = [], (11, 0.0), 1000.0
        self.pane = Pane()

    def stop(self, pid):
        self.killed.append(pid)
        self.procs = [p for p in self.procs if p["ProcessId"] not in (10, 11)]   # the tree

    def run(self, **kw):
        def clock():
            return self.t

        def sleep(s):
            self.t += s
            if self.pane.runs:
                self.beat = (77, self.t)          # the new watcher writes its heartbeat
        return rw.refresh(handoffs=self.handoffs, read_lanes=lambda: self.lanes, list_processes=lambda: self.procs,
                          stop=self.stop, pane_ops=self.pane, read_heartbeat=lambda: self.beat, now=clock,
                          clock=clock, sleep=sleep, **kw)


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setattr(rw, "LOG", tmp_path / "refresh-watcher.log")
    return World(tmp_path)


def test_refresh_ends_only_the_watcher_tree_and_starts_it_in_the_watcher_pane(world, capsys):
    assert world.run() == 0
    assert world.killed == [10]                          # the venv launcher's tree once; never the notifier (12)
    assert world.pane.runs == [("w1:p3", world.pane.command())]
    assert "watcher running: pid 77" in capsys.readouterr().out


def test_busy_lane_is_refused(world):
    world.lanes["claude"] = {"busy": True, "current_job": "prefill-and-reopen"}
    assert world.run() == 2
    assert world.killed == [] and world.pane.runs == []


def test_open_ready_job_is_refused(world):
    (world.handoffs / "j1").mkdir()
    (world.handoffs / "j1" / "READY").touch()
    assert world.run() == 2
    assert world.killed == []


def test_dry_run_changes_nothing(world, capsys):
    assert world.run(dry_run=True) == 0
    out = capsys.readouterr().out
    assert world.killed == [] and world.pane.runs == []
    assert "taskkill /PID 10 /T /F" in out and "w1:p3" in out and "not the cache" in out


def test_after_waits_for_the_job_and_an_idle_claude_lane(world):
    job = world.handoffs / "prefill-and-reopen"
    job.mkdir()
    (job / "READY").touch()
    world.lanes["claude"] = {"busy": True, "current_job": "prefill-and-reopen"}
    calls = {"n": 0}

    def lanes():
        calls["n"] += 1
        if calls["n"] == 3:                               # the job ends; the lane frees
            (job / "DONE").write_text("done\n")
            world.lanes["claude"] = {"busy": False, "current_job": None}
        return world.lanes
    result = rw.refresh(after="prefill-and-reopen", handoffs=world.handoffs, read_lanes=lanes,
                        list_processes=lambda: world.procs, stop=world.stop, pane_ops=world.pane,
                        read_heartbeat=lambda: (77, 2000.0) if world.pane.runs else (11, 0.0),
                        now=lambda: 0, clock=lambda: 1000.0,
                        sleep=lambda s: None)
    assert result == 0 and calls["n"] >= 3 and world.killed == [10]


def test_after_gives_up_after_30_minutes(world):
    job = world.handoffs / "slow"
    job.mkdir()
    (job / "READY").touch()
    t = iter(range(0, 10_000, 60))
    assert rw.refresh(after="slow", handoffs=world.handoffs, read_lanes=lambda: world.lanes,
                      list_processes=lambda: world.procs, stop=world.stop, pane_ops=world.pane,
                      read_heartbeat=lambda: (11, 0.0), now=lambda: next(t), sleep=lambda s: None) == 1
    assert world.killed == []


def test_no_watcher_pane_is_refused(world):
    world.pane.label = None
    assert world.run() == 2 and world.killed == []
