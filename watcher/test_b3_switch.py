"""B3 shell parity and explorer plans, with herdr and subprocesses blocked."""

import io
import json
import re
import subprocess
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import restart_gan as restart
import start_gan_panes as starter
import update_clis
import watcher_host as host


BASELINE = (starter.REPO / "research/handoffs/explorer_b3_dryrun_1203/baseline.txt")
BASELINE_ROOT = "C:/Users/andre/Desktop/projects/GAN_ecc"


@pytest.fixture(autouse=True)
def no_live_calls(monkeypatch):
    blocked_calls = []
    for module, names in (
        (subprocess, ("run", "Popen", "call", "check_call", "check_output")),
        (starter, ("herdr",)),
        (restart.ov, ("herdr",)),
        (restart, ("urlopen",)),
    ):
        for name in names:
            blocked = Mock(side_effect=AssertionError(f"unexpected {name}"))
            monkeypatch.setattr(module, name, blocked)
            blocked_calls.append(blocked)
    yield
    for call in blocked_calls:
        call.assert_not_called()


@pytest.mark.parametrize("setting", [None, "shell", "1", "invalid"])
def test_shell_plan_matches_baseline_pane_commands_and_layout(monkeypatch, capsys, setting):
    if setting is None:
        monkeypatch.delenv("GAN_WATCHER_PANE", raising=False)
    else:
        monkeypatch.setenv("GAN_WATCHER_PANE", setting)
    assert host.pane_mode() == "shell"
    assert starter.main(dry_run=True, from_start_cmd=True) == 0
    output = capsys.readouterr().out
    actual = re.findall(r"^  (Watcher|Overview|Overseer) (w1:\w+): (.*)$", output, re.M)
    normalized = [(label, pane, cmd.replace("\\", "/").replace(
        str(starter.REPO).replace("\\", "/"), BASELINE_ROOT)) for label, pane, cmd in actual]
    watcher = f"{BASELINE_ROOT}/watcher"
    expected = [
        ("Watcher", "w1:p3", f"pwsh -NoProfile -File '{watcher}/run-watcher-in-herdr.ps1'"),
        ("Overview", "w1:p2", f"pwsh -NoProfile -File '{watcher}/show-herdr-overview.ps1'"),
        ("Overseer", "w1:p1", f"& '{watcher}/.venv/Scripts/python.exe' '{watcher}/herdr_overseer.py' auto w1:p1"),
    ]
    assert normalized == expected
    assert "Launch watcher host" not in output
    if not BASELINE.exists():  # The handoff evidence is local to the signed job.
        return
    baseline = BASELINE.read_text(encoding="utf-8")
    recorded = re.findall(r"^(Watcher|Overview|Overseer) \| (w1:\w+) \| (.*)$", baseline, re.M)
    assert normalized == [(label, pane, cmd.replace("\\", "/")) for label, pane, cmd in recorded]
    for cmd in baseline.splitlines():
        if cmd.startswith(("  \"%W%.venv", '  start "GAN_ecc', '  powershell -NoProfile',
                           '  "%HERDR%" session', '  "%~dp0watcher')):
            filename = "Gan_Herd_restart.cmd" if "%~dp0watcher" in cmd else "start-gan.cmd"
            assert cmd.strip() in (starter.REPO / filename).read_text(encoding="utf-8").splitlines()


@pytest.mark.parametrize("mode", ["shell", "explorer"])
def test_restart_dry_run_prints_readiness_with_only_shell_identity_reads(monkeypatch, capsys, mode):
    monkeypatch.setenv("GAN_WATCHER_PANE", mode)
    panes = Mock(return_value=[{"pane_id": pane, "label": label} for pane, label, _ in starter.PANES])
    monkeypatch.setattr(starter, "pane_list", panes)
    monkeypatch.setattr(restart.ov, "read_state", lambda name: {})
    args = SimpleNamespace(dry_run=True, cache=True, force=False)
    assert restart.restart(args, read_lanes=lambda: {"lanes": {}}) == 0
    output = capsys.readouterr().out
    assert ("Watcher shell prompt" in output) == (mode == "shell")
    assert "Watcher ready: new PID" in output
    assert panes.call_count == (mode == "shell")
    assert ("Launch watcher host" in output) == (mode == "explorer")
    if mode == "explorer":
        assert output.index("Watcher ready: new PID") < output.index("Watcher foreground check")
        assert "The Explorer footer cannot verify an empty prompt." in output
    assert "notify GAN_ecc startup incomplete and exit 1" in output
    assert "include its component and cause in SUMMARY" in output
    assert "nothing stopped" in output


def test_explorer_plan_uses_keyboard_mode_and_hidden_host(monkeypatch, capsys):
    monkeypatch.setenv("GAN_WATCHER_PANE", "explorer")
    assert starter.main(dry_run=True) == 0
    output = capsys.readouterr().out
    watcher = next(line for line in output.splitlines() if line.startswith("  Watcher "))
    assert watcher == f"  Watcher w1:p3: & '{starter.PYTHON}' -B '{starter.EXPLORER}'"
    assert "Hidden worker" in output and "watcher_host.py" in output and "universal.py" in output
    assert "run-watcher-in-herdr.ps1" not in output
    assert "process-info" in output


def test_readiness_needs_fresh_new_heartbeat_and_live_status(monkeypatch, tmp_path):
    monkeypatch.setattr(restart.ov, "STATE", tmp_path)
    heartbeat = tmp_path / "_alive.json"
    lanes = {name: {"busy": False, "current_job": None}
             for name in ("handoff", "checks", "research", "claude", "overseer")}
    heartbeat.write_text(json.dumps({"pid": 7, "lanes": lanes}), encoding="utf-8")
    last_seen = heartbeat.stat().st_mtime
    monkeypatch.setattr(restart.time, "time", lambda: last_seen + 1)
    monkeypatch.setattr(restart, "urlopen", Mock(side_effect=OSError("offline")))
    assert not restart.watcher_ready({6})
    monkeypatch.setattr(restart, "urlopen", Mock(side_effect=lambda *a, **k:
                                               io.StringIO(json.dumps({"lanes": lanes}))))
    assert not restart.watcher_ready({7})
    assert restart.watcher_ready({6})
    monkeypatch.setattr(restart.time, "time", lambda: last_seen + 31)
    assert not restart.watcher_ready({6})


@pytest.mark.parametrize(("status", "complete", "listeners", "ready"), [
    (200, True, "127.0.0.1 7\n", True),
    (200, True, "", False),
    (200, True, "127.0.0.1 9\n", False),
    (200, True, "127.0.0.1 7\n:: 9\n", False),
    (200, True, "0.0.0.0 7\n", False),
    (200, False, "127.0.0.1 7\n", False),
    (202, True, "127.0.0.1 7\n", False),
])
def test_shell_readiness_requires_http_200_all_lanes_and_one_matching_listener(
        monkeypatch, tmp_path, status, complete, listeners, ready):
    monkeypatch.setattr(restart.ov, "STATE", tmp_path)
    heartbeat = tmp_path / "_alive.json"
    heartbeat.write_text('{"pid": 7}', encoding="utf-8")
    last_seen = heartbeat.stat().st_mtime
    monkeypatch.setattr(restart.time, "time", lambda: last_seen + 1)
    lanes = {name: {"busy": False, "current_job": None}
             for name in ("handoff", "checks", "research", "claude", "overseer")}
    if not complete:
        del lanes["overseer"]

    def response(*args, **kwargs):
        body = io.StringIO(json.dumps({"lanes": lanes}))
        body.status = status
        return body

    monkeypatch.setattr(restart, "urlopen", response)
    probe = Mock(return_value=listeners)
    monkeypatch.setattr(restart, "run", probe)
    assert restart.watcher_ready({6}, require_listener=True) is ready
    assert not restart.watcher_ready({7}, require_listener=True)
    monkeypatch.setattr(restart.time, "time", lambda: last_seen + 31)
    assert not restart.watcher_ready({6}, require_listener=True)
    assert probe.call_count == (status == 200 and complete)


def test_existing_explorer_is_never_checked_as_a_shell_prompt(monkeypatch):
    foreground = {"shell_pid": 1, "foreground_processes": [
        {"pid": 2, "argv": [str(starter.PYTHON), "-B", str(starter.EXPLORER)]}]}
    reply = {"result": {"process_info": foreground}}
    herdr = Mock(return_value=SimpleNamespace(returncode=0, stdout=json.dumps(reply)))
    monkeypatch.setattr(starter, "herdr", herdr)
    assert starter.watcher_pane_idle("w1:p9") is False
    herdr.assert_called_once_with("pane", "process-info", "--pane", "w1:p9")


def test_explorer_restart_waits_for_new_watcher_before_pane_readiness(monkeypatch):
    monkeypatch.setenv("GAN_WATCHER_PANE", "explorer")
    machine = object.__new__(restart.Machine)
    machine.mode = "explorer"
    machine.pane = "w1:p7"
    machine.universal = [{"ProcessId": 8}]
    events = []
    monkeypatch.setattr(restart, "watcher_ready", lambda pids: events.append(("heartbeat", pids)) or True)

    def starter_main(*, watcher_readiness, resolved_panes, raise_on_failure):
        assert raise_on_failure
        events.append("host launch")
        watcher_readiness()
        events.append("prepare explorer")
        resolved_panes.update(Overview="w1:p6", Overseer=machine.pane)
        return 0

    monkeypatch.setattr(starter, "main", starter_main)
    pane_list = Mock(side_effect=AssertionError("restart must reuse the pane IDs from the starter"))
    monkeypatch.setattr(starter, "pane_list", pane_list)
    monkeypatch.setattr(starter, "idle", lambda pane: events.append(pane) or False)
    monkeypatch.setattr(restart.ov, "herdr", lambda *args: "or Q to leave standby:")
    monkeypatch.setattr(restart.ov, "read_state", lambda name: {"provider": "codex"})
    monkeypatch.setattr(restart, "processes", lambda: [
        {"Name": "herdr.exe", "CommandLine": "herdr.exe session attach gan-ecc"}])
    machine.start()
    pane_list.assert_not_called()
    assert events == ["host launch", ("heartbeat", {8}), "prepare explorer", "w1:p6", "w1:p7"]


@pytest.mark.parametrize("attached", [False, True])
def test_cli_idle_gate_uses_window_and_lane_state_even_with_explorer(monkeypatch, attached):
    monkeypatch.setattr(restart, "lane_state", lambda **kwargs: {"lanes": {}})
    rows = [{"Name": "python.exe", "CommandLine": str(starter.EXPLORER)}]
    if attached:
        rows.append({"Name": "herdr.exe", "CommandLine": "herdr.exe session attach gan-ecc"})
    monkeypatch.setattr(restart, "processes", lambda **kwargs: rows)
    assert update_clis.skip_reason() == ("gan-ecc window already attached" if attached else None)
