"""Exercise the host with an isolated mutex and no watcher process."""

import json
import os
import subprocess
from unittest.mock import Mock
from uuid import uuid4

import pytest

import watcher_host as host


@pytest.fixture(autouse=True)
def isolated_host(tmp_path, monkeypatch):
    monkeypatch.setattr(host, "STATE", tmp_path)
    monkeypatch.setattr(host, "MUTEX", rf"Local\GAN_ecc_test_{uuid4().hex}")
    monkeypatch.setattr(host, "port_in_use", lambda: False)
    monkeypatch.setattr(host, "run_universal", Mock(side_effect=AssertionError("live watcher")))
    monkeypatch.setattr(subprocess, "Popen", Mock(side_effect=AssertionError("live subprocess")))


@pytest.mark.skipif(os.name != "nt", reason="Windows host")
def test_mutex_refuses_second_worker_during_startup(monkeypatch):
    output = []
    monkeypatch.setenv("UNIVERSAL_STATE", "test")
    monkeypatch.setenv("UNIVERSAL_PORT", "1234")

    def first_worker(acknowledge):
        assert host.worker(output.append) == 0
        assert output == ["already running (watcher host)"]
        return 0

    monkeypatch.setattr(host, "run_universal", first_worker)
    assert host.worker(output.append) == 0
    assert host.host_mutex(create=False) is None


@pytest.mark.skipif(os.name != "nt", reason="Windows host")
def test_second_start_with_legacy_heartbeat_exits_successfully(monkeypatch):
    heartbeat = host.STATE / "_alive.json"
    heartbeat.write_text(json.dumps({"pid": 42}), encoding="utf-8")
    monkeypatch.setattr(host, "pid_alive", lambda pid: pid == 42)
    port = Mock(return_value=True)
    monkeypatch.setattr(host, "port_in_use", port)
    output = []
    assert host.worker(output.append) == 0
    assert output == ["already running (watcher heartbeat PID 42)"]
    assert heartbeat.exists()
    port.assert_called_once_with()
    host.run_universal.assert_not_called()


def test_port_with_unverified_owner_blocks_launch(monkeypatch):
    monkeypatch.setattr(host, "port_in_use", lambda: True)
    with pytest.raises(RuntimeError, match="occupied without a live heartbeat owner"):
        host.existing_watcher(host.STATE / "_alive.json")


@pytest.mark.skipif(os.name != "nt", reason="Windows host")
def test_dry_run_reports_both_mutex_states_without_launch(capsys):
    assert host.main(["--dry-run"]) == 0
    assert "no instance detected" in capsys.readouterr().out
    handle = host.host_mutex(create=True)
    assert handle
    try:
        assert host.main(["--dry-run"]) == 0
        output = capsys.readouterr().out
        assert "already running (watcher host)" in output
        assert "universal.py" in output
    finally:
        host.close_handle(handle)
    subprocess.Popen.assert_not_called()
    host.run_universal.assert_not_called()
    assert list(host.STATE.iterdir()) == []


def test_log_rotates_by_utf8_bytes_and_keeps_five_backups(tmp_path):
    path = tmp_path / "watcher-host.log"
    handler = host.ByteRotatingHandler(
        path, maxBytes=35, backupCount=host.LOG_BACKUPS, encoding="utf-8")
    try:
        stream = host.LogStream(handler)
        for index in range(9):
            stream.write(f"{index} " + "界" * 8)
        stream.write("9 " + "界" * 100)
    finally:
        handler.close()
    assert host.LOG_BACKUPS == 5
    for offset in range(6):
        log = path if offset == 0 else path.with_suffix(f".log.{offset}")
        assert log.stat().st_size <= 35
        assert log.read_text(encoding="utf-8").startswith(f"{9 - offset} ")
    assert not path.with_suffix(".log.6").exists()
