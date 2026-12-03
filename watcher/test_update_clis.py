"""All updates and process probes are stubbed."""
import io
import json
import subprocess
from types import SimpleNamespace
from urllib.error import URLError

import pytest

import update_clis as updater


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(updater, 'LOG', tmp_path / 'cli-update.log')
    monkeypatch.setattr(updater, 'installed_clis', lambda: (
        ('Claude Code', tmp_path / 'claude.exe'), ('Codex', tmp_path / 'codex.exe')))
    monkeypatch.setattr(updater.restart_gan, 'lane_state', lambda **kw: {'lanes': {}})
    monkeypatch.setattr(updater.restart_gan, 'processes', lambda **kw: [])
    notifications = []
    monkeypatch.setattr(updater, 'notify', notifications.append)
    return notifications


@pytest.mark.parametrize(('lane', 'rows', 'reason'), [
    ({'busy': True, 'current_job': None}, [], 'lane busy'),
    ({'busy': False, 'current_job': 'job'}, [], 'lane busy'),
    (None, [{'Name': 'herdr.exe', 'CommandLine': 'herdr.exe session attach gan-ecc'}],
     'gan-ecc window already attached'),
    (None, [{'Name': 'herdr.exe', 'CommandLine': 'herdr.exe --session "gan-ecc"'}],
     'gan-ecc window already attached'),
    (None, [{'Name': 'claude.exe'}], 'claude.exe process running'),
    (None, [{'Name': 'codex.exe'}], 'codex.exe process running'),
])
def test_skip_logs_both_without_running_a_cli(env, monkeypatch, lane, rows, reason):
    if lane:
        monkeypatch.setattr(updater.restart_gan, 'lane_state', lambda **kw: {'lanes': {'handoff': lane}})
    monkeypatch.setattr(updater.restart_gan, 'processes', lambda **kw: rows)
    monkeypatch.setattr(updater.subprocess, 'run', lambda *a, **k: pytest.fail('CLI invoked'))
    updater.run()
    lines = updater.LOG.read_text(encoding='utf-8').splitlines()
    assert len(lines) == 2
    for line, name in zip(lines, ('Claude Code', 'Codex')):
        assert f'{name} before=- after=- result=skipped: {reason}' in line
        assert ' seconds=' in line
    assert len(env) == 1


def test_watcher_heartbeat_fallback_only_for_unavailable_status(tmp_path, monkeypatch):
    restart = updater.restart_gan
    monkeypatch.setattr(restart.ov, 'STATE', tmp_path)
    heartbeat = {name: {'busy': False, 'current_job': None}
                 for name in ('handoff', 'checks', 'research', 'claude', 'overseer')}
    (tmp_path / '_alive.json').write_text(json.dumps({'lanes': heartbeat}), encoding='utf-8')

    def offline(*args, **kwargs):
        raise URLError('watcher offline')

    monkeypatch.setattr(restart, 'urlopen', offline)
    assert restart.lane_state(heartbeat_fallback=True)['lanes'] == heartbeat
    with pytest.raises(URLError):
        restart.lane_state()
    live = dict(heartbeat, handoff={'busy': True, 'current_job': 'job'})
    monkeypatch.setattr(restart, 'urlopen', lambda *a, **k: io.StringIO(json.dumps({'lanes': live})))
    assert restart.lane_state(heartbeat_fallback=True)['lanes'] == live


def test_probe_failure_skips(env, monkeypatch):
    def unavailable(**kwargs):
        raise subprocess.TimeoutExpired('Get-CimInstance', 10)

    monkeypatch.setattr(updater.restart_gan, 'processes', unavailable)
    assert updater.skip_reason() == 'idle state unavailable (TimeoutExpired)'


@pytest.mark.parametrize('busy', [False, True])
def test_dry_run_changes_nothing(env, monkeypatch, capsys, busy):
    if busy:
        monkeypatch.setattr(updater, 'skip_reason', lambda: 'lane busy')
    monkeypatch.setattr(updater.subprocess, 'run', lambda *a, **k: pytest.fail('CLI invoked'))
    updater.run(dry_run=True)
    assert not updater.LOG.exists()
    assert not env
    output = capsys.readouterr().out
    if busy:
        assert output == 'skipped: lane busy\n'
    else:
        assert output.index('Claude Code:') < output.index('Codex:')
        assert output.count('update (timeout 120 s)') == 2


@pytest.mark.parametrize(('failure', 'expected'), [
    (None, 'ok'),
    ('timeout', 'timeout (120 s)'),
    ('offline', 'failed (exit 7)'),
])
def test_updates_in_order_with_version_and_timing_even_on_failure(env, monkeypatch, failure, expected):
    calls = []

    def command(args, **options):
        name = updater.Path(args[0]).name
        operation = args[1]
        calls.append((name, operation))
        if operation == '--version':
            return SimpleNamespace(returncode=0, stdout='v1\n')
        assert options['timeout'] == 120
        if name == 'claude.exe' and failure == 'timeout':
            raise subprocess.TimeoutExpired(args, 120)
        return SimpleNamespace(returncode=7 if name == 'claude.exe' and failure == 'offline' else 0)

    monkeypatch.setattr(updater.subprocess, 'run', command)
    updater.run()
    assert calls == [(name, operation) for name in ('claude.exe', 'codex.exe')
                     for operation in ('--version', 'update', '--version')]
    lines = updater.LOG.read_text(encoding='utf-8').splitlines()
    assert len(lines) == 2
    assert f'Claude Code before=v1 after=v1 result={expected} seconds=' in lines[0]
    assert 'Codex before=v1 after=v1 result=ok seconds=' in lines[1]
    assert env == [f'Claude Code: {expected}\nCodex: ok']


def test_job_arriving_during_version_probe_skips_both(env, monkeypatch):
    reasons = iter([None, 'lane busy'])
    monkeypatch.setattr(updater, 'skip_reason', lambda: next(reasons))
    monkeypatch.setattr(updater, 'version', lambda _: 'v1')
    monkeypatch.setattr(updater, 'update', lambda _: pytest.fail('CLI updated during job'))
    updater.run()
    assert updater.LOG.read_text(encoding='utf-8').count('skipped: lane busy') == 2


def test_failed_updater_does_not_block_restart_sync(monkeypatch):
    restart = updater.restart_gan
    calls = []

    def subprocess_run(args, **options):
        calls.append(updater.Path(args[-1]).name)
        raise subprocess.CalledProcessError(1, args)

    def sync(args):
        calls.append(updater.Path(args[-1]).name)
        return 'synced'

    monkeypatch.setattr(restart.subprocess, 'run', subprocess_run)
    monkeypatch.setattr(restart, 'run', sync)
    object.__new__(restart.Machine).sync()
    assert calls == ['update_clis.py', 'sync_overseer_harness.py']
