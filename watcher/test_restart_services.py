"""Tests for restart_services.py (the Overseer's restart-cache / restart-vm checks). No real restart runs."""
import json
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import restart_services as rs  # noqa: E402


def test_busy_running_marker(tmp_path):
    (tmp_path / "job-a").mkdir()
    (tmp_path / "job-a" / ".running").touch()
    assert "job-a" in rs.busy(fetch=lambda: {"lanes": {}}, handoffs=tmp_path)


def test_busy_other_lane_but_not_checks(tmp_path):
    lanes = {"checks": {"current_job": "restart-cache"}, "claude": {"current_job": None}}
    assert rs.busy(fetch=lambda: {"lanes": lanes}, handoffs=tmp_path) == ""
    lanes["research"] = {"current_job": "q1"}
    assert "research: q1" in rs.busy(fetch=lambda: {"lanes": lanes}, handoffs=tmp_path)


def test_busy_refuses_blind_when_watcher_unreadable(tmp_path):
    def down():
        raise OSError("refused")
    assert "not restarting blind" in rs.busy(fetch=down, handoffs=tmp_path)


def test_busy_allows_only_exact_handoff_job(tmp_path):
    lanes = {"handoff": {"busy": True, "current_job": "job-a"}}
    (tmp_path / "job-a").mkdir()
    (tmp_path / "job-a" / ".running").touch()

    def busy():
        return rs.busy(fetch=lambda: {"lanes": lanes}, handoffs=tmp_path, allow_job="job-a")

    assert busy() == ""
    lanes["checks"] = {"busy": True}
    assert busy() == "lane busy: checks: busy"
    lanes["checks"] = {"current_job": "job-a"}
    assert busy() == "lane busy: checks: job-a"
    (tmp_path / "job-a-extra").mkdir()
    (tmp_path / "job-a-extra" / ".running").touch()
    assert busy() == "job running: job-a-extra"


def test_cooldown(tmp_path):
    last = tmp_path / "last.json"
    assert rs.cooling("cache", now=1000, last=last) == 0
    rs.mark("cache", now=1000, last=last)
    assert rs.cooling("cache", now=1000 + 60, last=last) == rs.COOLDOWN - 60
    assert rs.cooling("vm", now=1060, last=last) == 0
    assert rs.cooling("cache", now=1000 + rs.COOLDOWN + 1, last=last) == 0
    assert json.loads(last.read_text())["cache"] == 1000


def test_vm_never_shuts_down_all_of_wsl(monkeypatch):
    calls = []

    class R:
        def __init__(self, out="", rc=0):
            self.stdout, self.stderr, self.returncode = out, "", rc

    def fake(args, timeout=60):
        calls.append(args)
        if args[:2] == ["wsl", "-l"]:
            return R("U\x00b\x00u\x00\ngan-lab\n")
        return R("ready\n")
    monkeypatch.setattr(rs, "run", fake)
    rc, msg = rs.restart_vm()
    assert rc == 0 and "ready" in msg
    assert ["wsl", "--terminate", "gan-lab"] in calls
    assert not any("--shutdown" in a for c in calls for a in c)


def test_vm_missing_distro(monkeypatch):
    monkeypatch.setattr(rs, "run", lambda a, timeout=60: types.SimpleNamespace(stdout="Ubuntu\n", stderr="", returncode=0))
    rc, msg = rs.restart_vm()
    assert rc == 1 and "setup-gan-lab-wsl" in msg


def test_cache_refuses_without_docker(monkeypatch):
    monkeypatch.setitem(sys.modules, "start_gan_panes", types.SimpleNamespace(cache_up=lambda: True))
    monkeypatch.setattr(rs, "docker_up", lambda: False)
    rc, msg = rs.restart_cache()
    assert rc == 2 and "recover-wsl" in msg


def test_cache_dry_run_touches_nothing(monkeypatch):
    monkeypatch.setitem(sys.modules, "start_gan_panes", types.SimpleNamespace(cache_up=lambda: True))
    monkeypatch.setattr(rs, "docker_up", lambda: True)
    monkeypatch.setattr(rs, "run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("ran a command")))
    rc, msg = rs.restart_cache(dry_run=True)
    assert rc == 0 and "dry run" in msg


@pytest.mark.parametrize("container", ["running", "exited", "auto-remove", "absent", "inspect-error", "volume-lost"])
def test_cache_restart_sequence(monkeypatch, container):
    actions = []
    inspect_count = 0

    def start_cache(wait):
        assert wait == 300
        actions.append("start")
        return "started"

    sgp = types.SimpleNamespace(cache_up=lambda: False, start_cache=start_cache)
    monkeypatch.setitem(sys.modules, "start_gan_panes", sgp)
    monkeypatch.setattr(rs, "docker_up", lambda: True)

    def ok(out=""):
        return types.SimpleNamespace(stdout=out, stderr="", returncode=0)

    def error(message):
        return types.SimpleNamespace(stdout="", stderr=message, returncode=1)

    def run(args, timeout=60):
        nonlocal inspect_count
        if args[0] == "taskkill":
            assert "/T" in args
            actions.append("kill")
        elif args[1:3] == ["volume", "inspect"]:
            assert args[-1] == rs.CACHE_VOLUME
            if container == "volume-lost" and actions:
                return error("volume missing")
            actions.append("volume")
        elif args[1:3] == ["container", "inspect"]:
            assert args[-1] == rs.CACHE_CONTAINER
            inspect_count += 1
            if container == "inspect-error":
                return error("daemon unavailable")
            removed = "rm" in actions and (container != "auto-remove" or inspect_count > 3)
            if container == "absent" or removed:
                return error(f"Error response from daemon: No such container: {rs.CACHE_CONTAINER}")
            return ok("exited" if container == "exited" or "stop" in actions else "running")
        else:
            assert args in (["docker", "stop", rs.CACHE_CONTAINER], ["docker", "rm", rs.CACHE_CONTAINER])
            actions.append(args[1])
            if args[1] == "rm" and container == "auto-remove":
                return error("removal of container is already in progress")
        return ok()

    monkeypatch.setattr(rs, "run", run)
    spawned = []
    monkeypatch.setattr(rs.subprocess, "Popen", lambda args, **k: spawned.append(args))
    rc, msg = rs.restart_cache(sleep=lambda s: None, warm=container != "auto-remove")
    if container in {"inspect-error", "volume-lost"}:
        assert rc == 1 and "cleanup failed" in msg
        assert "start" not in actions and not spawned
        return
    cleanup = {"running": ["stop", "rm"], "auto-remove": ["stop", "rm"], "exited": ["rm"], "absent": []}
    assert actions == ["volume", "kill", *cleanup[container], "volume", "start"]
    assert rc == 0
    if container == "auto-remove":
        assert not spawned
    else:
        assert spawned[0][-1] == "--sweep"


def test_main_refuses_when_busy(monkeypatch, tmp_path):
    monkeypatch.setattr(rs, "LOG", tmp_path / "log")
    monkeypatch.setattr(rs, "STATE", tmp_path)
    monkeypatch.setattr(rs, "busy", lambda allow_job: "job running: x")
    monkeypatch.setattr(rs, "notify", lambda *a: None)
    assert rs.main(["cache"]) == 2
    assert "REFUSED" in (tmp_path / "log").read_text()


def test_main_cooldown_refuses_second_restart(monkeypatch, tmp_path):
    monkeypatch.setattr(rs, "LOG", tmp_path / "log")
    monkeypatch.setattr(rs, "LAST", tmp_path / "last.json")
    monkeypatch.setattr(rs, "STATE", tmp_path)
    monkeypatch.setattr(rs, "busy", lambda allow_job: "")
    monkeypatch.setattr(rs, "notify", lambda *a: None)
    monkeypatch.setattr(rs, "restart_vm", lambda dry_run=False: (0, "ok"))
    assert rs.main(["vm"]) == 0
    assert rs.main(["vm"]) == 2
    assert rs.main(["vm", "--dry-run"]) == 0   # a dry run is never held back


def test_main_passes_exact_allowed_job(monkeypatch):
    def busy(allow_job):
        assert allow_job == "job-a"
        return ""

    def restart(dry_run, *, warm):
        assert dry_run and not warm
        return 0, "ok"

    monkeypatch.setattr(rs, "busy", busy)
    monkeypatch.setattr(rs, "restart_cache", restart)
    monkeypatch.setattr(rs, "log", lambda *a: None)
    monkeypatch.setattr(rs, "notify", lambda *a: None)
    assert rs.main(["cache", "--dry-run", "--allow-job", "job-a"]) == 0
