"""Tests for restart_services.py (the Overseer's restart-cache / restart-vm checks). No real restart runs."""
import json
import sys
import types
from pathlib import Path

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


def test_cache_restart_sequence(monkeypatch):
    state = {"up": True, "started": False}
    sgp = types.SimpleNamespace(cache_up=lambda: state["up"],
                                start_cache=lambda: state.update(started=True) or "started")
    monkeypatch.setitem(sys.modules, "start_gan_panes", sgp)
    monkeypatch.setattr(rs, "docker_up", lambda: True)

    def kill(args, timeout=60):
        assert args[0] == "taskkill" and "/T" in args
        state["up"] = False
        return types.SimpleNamespace(stdout="", stderr="", returncode=0)
    monkeypatch.setattr(rs, "run", kill)
    spawned = []
    monkeypatch.setattr(rs.subprocess, "Popen", lambda args, **k: spawned.append(args))
    rc, msg = rs.restart_cache(sleep=lambda s: None)
    assert rc == 0 and state["started"]
    assert spawned and spawned[0][-1] == "--sweep"


def test_main_refuses_when_busy(monkeypatch, tmp_path):
    monkeypatch.setattr(rs, "LOG", tmp_path / "log")
    monkeypatch.setattr(rs, "STATE", tmp_path)
    monkeypatch.setattr(rs, "busy", lambda: "job running: x")
    monkeypatch.setattr(rs, "notify", lambda *a: None)
    assert rs.main(["cache"]) == 2
    assert "REFUSED" in (tmp_path / "log").read_text()


def test_main_cooldown_refuses_second_restart(monkeypatch, tmp_path):
    monkeypatch.setattr(rs, "LOG", tmp_path / "log")
    monkeypatch.setattr(rs, "LAST", tmp_path / "last.json")
    monkeypatch.setattr(rs, "STATE", tmp_path)
    monkeypatch.setattr(rs, "busy", lambda: "")
    monkeypatch.setattr(rs, "notify", lambda *a: None)
    monkeypatch.setattr(rs, "restart_vm", lambda dry_run=False: (0, "ok"))
    assert rs.main(["vm"]) == 0
    assert rs.main(["vm"]) == 2
    assert rs.main(["vm", "--dry-run"]) == 0   # a dry run is never held back
