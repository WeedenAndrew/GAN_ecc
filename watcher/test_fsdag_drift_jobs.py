import gzip
import json
import subprocess
import threading

import pytest

import fsdag_drift_jobs as drift
import universal as watcher


def graph(files=()):
    return {"files": list(files), "references": [], "cycles": [],
            "isolated": list(files), "no_incoming": list(files)}


@pytest.fixture
def lane(tmp_path, monkeypatch):
    handoffs = tmp_path / "handoffs"
    handoffs.mkdir()
    monkeypatch.setattr(watcher, "PROJECTS", tmp_path)
    monkeypatch.setattr(watcher, "H", handoffs)
    monkeypatch.setattr(watcher, "STATE", tmp_path / "state")
    monkeypatch.setattr(watcher, "approval_line", lambda _: "signed fixture")
    monkeypatch.setattr(watcher, "log", lambda _: None)
    return watcher.Universal()


def ready(name):
    folder = watcher.H / name
    folder.mkdir()
    (folder / "CLAUDE-PROMPT.md").write_text("fixture", encoding="utf-8")
    (folder / "READY").write_bytes(b"ready\r\n")
    return folder


def markers(folder):
    return {name: (folder / name).read_bytes() for name in ("READY", "DONE", "STOPPED")
            if (folder / name).exists()}


@pytest.mark.parametrize("status", ["DONE", "STOPPED"])
@pytest.mark.parametrize("failure", [None, RuntimeError("cannot read source"), TimeoutError("snapshot timed out")])
def test_claude_report_keeps_original_markers(lane, monkeypatch, status, failure):
    folder = ready("claude_job")
    snapshots = iter((graph(), graph(["new.txt"])))

    def snapshot(_):
        data = next(snapshots)
        if failure and data["files"]:
            raise failure
        return data

    jobs = drift.DriftJobs(watcher.REPO, watcher.H, watcher.STATE, watcher.log, snapshot=snapshot)

    def model(*args, **kwargs):
        assert (folder / ".running").is_dir()
        jobs.tick()
        jobs.workers[folder.name].join(5)
        return subprocess.CompletedProcess([], 0, f"RESULT: {status}", "")

    monkeypatch.setattr(watcher.subprocess, "run", model)
    assert lane.pass_once("claude")
    original = markers(folder)
    assert set(original) == {"READY", status}
    jobs.tick()
    jobs.workers[folder.name].join(5)
    report = (folder / drift.REPORT).read_text(encoding="utf-8")
    if failure:
        assert report == f"drift: unavailable — {failure}\n"
    else:
        assert report.startswith("drift: 0 broken, 0 cycles, 1 orphans\n")
        assert "- new.txt\n" in report
    assert markers(folder) == original
    assert not (folder / ".running").exists()
    assert drift.read_baseline(jobs.directory / (folder.name + drift.BEFORE)) == graph()


def test_slow_baseline_does_not_hold_next_job(lane, monkeypatch):
    first, second = ready("first"), ready("second")
    entered, unblock = threading.Event(), threading.Event()

    def slow(_):
        entered.set()
        assert unblock.wait(10)
        return graph()

    jobs = drift.DriftJobs(watcher.REPO, watcher.H, watcher.STATE, watcher.log, snapshot=slow)

    def model(*args, **kwargs):
        if not entered.is_set():
            jobs.tick()
            assert entered.wait(5)
        return subprocess.CompletedProcess([], 0, "RESULT: DONE", "")

    monkeypatch.setattr(watcher.subprocess, "run", model)
    try:
        assert lane.pass_once("claude")
        assert lane.pass_once("claude")
        assert (first / "DONE").is_file() and (second / "DONE").is_file()
        assert jobs.workers[first.name].is_alive()
        assert not (first / drift.REPORT).exists()
    finally:
        unblock.set()
        for worker in jobs.workers.values():
            worker.join(5)


def test_handoff_signals_release_before_running_stub(lane, tmp_path, monkeypatch):
    folder = watcher.H / "handoff_job"
    folder.mkdir()
    (folder / "READY").touch()
    (folder / "common.md").write_text("fixture", encoding="utf-8")
    (folder / "part-01.md").write_text("fixture", encoding="utf-8")
    approvals = tmp_path / "fixture_approvals"
    approvals.write_text(f"{watcher.job_sha(folder)} fixture\n", encoding="ascii")
    stub = tmp_path / "codex_stub"
    stub.write_bytes(b"#!/usr/bin/env bash\n"
                     b"[ -f \"$UNIVERSAL_DRIFT_DIR/handoff_job.released\" ] || exit 1\n"
                     b"while [ \"$1\" != -o ]; do shift; done\n"
                     b"printf 'PART RESULT: DONE\\n' > \"$2\"\n")
    stub.chmod(0o755)
    monkeypatch.setenv("HANDOFF_DIR", watcher.H.as_posix())
    monkeypatch.setenv("HANDOFF_APPROVED", approvals.as_posix())
    monkeypatch.setenv("CODEX_BIN", stub.as_posix())
    assert lane.pass_once("handoff")
    assert (folder / "DONE").is_file()
    assert (watcher.STATE / drift.DIRECTORY / (folder.name + drift.RELEASED)).is_file()


def test_expired_baseline_moves_and_remains_usable_for_running_job(tmp_path):
    state = tmp_path / "state"
    folder = tmp_path / "handoffs" / "job"
    folder.mkdir(parents=True)
    drift.release(state, folder.name)
    baseline = state / drift.DIRECTORY / (folder.name + drift.BEFORE)
    baseline.write_bytes(gzip.compress(json.dumps(graph()).encode("utf-8")))
    timestamp = baseline.stat().st_mtime
    clock = [timestamp + drift.RETENTION - 1]
    jobs = drift.DriftJobs(tmp_path, folder.parent, state, pytest.fail,
                           clock=lambda: clock[0], snapshot=lambda _: graph())
    jobs.tick()
    assert baseline.is_file()
    clock[0] += 1
    jobs.tick()
    assert not baseline.exists()
    archived, = jobs.archive.glob(f"*/{baseline.name}")
    assert drift.read_baseline(archived) == graph()
    (folder / "DONE").touch()
    jobs.tick()
    jobs.workers[folder.name].join(5)
    assert (folder / drift.REPORT).read_text(encoding="utf-8").startswith("drift: 0 broken, 0 cycles, 0 orphans")


def test_snapshot_process_has_hard_deadline(monkeypatch, tmp_path):
    def expire(cmd, *, capture_output, timeout):
        assert capture_output and 1 <= timeout <= 120
        raise subprocess.TimeoutExpired(cmd, timeout)

    monkeypatch.setattr(drift.subprocess, "run", expire)
    with pytest.raises(TimeoutError, match="snapshot timed out"):
        drift.capture(tmp_path)
