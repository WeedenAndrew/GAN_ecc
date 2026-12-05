"""Restart proofs: all lane state, processes, panes and effects are stubs."""
import argparse
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import restart_gan as r


def state(job=None):
    return {'pid': 42, 'lanes': {'handoff': {'busy': bool(job), 'current_job': job}}}


class StubMachine:
    def __init__(self, fail=None):
        self.calls = []
        self.fail = fail

    def describe(self):
        print('Stub processes: checks PID 11, universal PID 42; Overseer w1:p1; cache answers')

    def preflight(self, value):
        pass

    def effect(self, name):
        self.calls.append(name)
        if self.fail == name:
            raise RuntimeError('stub failure')

    def stop_watchers(self): self.effect('watchers')
    def capture(self): self.effect('capture')
    def close_chat(self): self.effect('chat')
    def restart_cache(self): self.effect('cache')
    def sync(self): self.effect('sync')
    def start(self): self.effect('start')


def invoke(machine, job=None, force=False, cache=False, dry=False, answer='no'):
    args = argparse.Namespace(force=force, cache=cache, dry_run=dry)
    return r.restart(args, lambda: machine, lambda: state(job), lambda _: answer)


def test_idle_exact_order_and_cache_left_running():
    machine = StubMachine()
    assert invoke(machine) == 0
    assert machine.calls == ['watchers', 'capture', 'chat', 'sync', 'start']


def test_busy_refuses_without_any_effect(capsys):
    machine = StubMachine()
    assert invoke(machine, job='pickup-and-herd-restart') != 0
    assert machine.calls == []
    assert 'handoff: pickup-and-herd-restart' in capsys.readouterr().out


@pytest.mark.parametrize('answer', ['no', '', 'YES'])
def test_force_without_typed_yes_refuses(answer):
    machine = StubMachine()
    assert invoke(machine, job='running', force=True, answer=answer) != 0
    assert machine.calls == []


def test_force_yes_warns_and_proceeds(capsys):
    machine = StubMachine()
    assert invoke(machine, job='running', force=True, answer='yes') == 0
    assert 'will be killed' in capsys.readouterr().out


def test_cache_only_when_requested():
    machine = StubMachine()
    assert invoke(machine, cache=True) == 0
    assert machine.calls == ['watchers', 'capture', 'chat', 'cache', 'sync', 'start']


@pytest.mark.parametrize('failed', ['watchers', 'capture', 'chat', 'cache', 'sync', 'start'])
def test_failure_summary_names_failed_step(failed, capsys):
    machine = StubMachine(fail=failed)
    assert invoke(machine, cache=True) != 0
    assert machine.calls[-1] == failed
    summary = capsys.readouterr().out.splitlines()[-1]
    assert 'SUMMARY: FAILED' in summary and 'stub failure' in summary
    labels = {'watchers': 'stop checks', 'capture': 'save Overseer', 'chat': 'end Overseer',
              'cache': 'restart research cache', 'sync': 'sync Overseer', 'start': 'start via'}
    assert labels[failed] in summary


@pytest.mark.parametrize('job', [None, 'pickup-and-herd-restart'])
def test_dry_run_never_changes_anything(job):
    machine = StubMachine()
    assert invoke(machine, job=job, dry=True) == (2 if job else 0)
    assert machine.calls == []


def test_real_capture_reuses_switch_before_chat_exit(tmp_path, monkeypatch):
    monkeypatch.setenv('GAN_WATCHER_PANE', 'explorer')
    monkeypatch.setattr(r.ov, 'STATE', tmp_path)
    events = []
    monkeypatch.setattr(r, 'processes', lambda: [])
    monkeypatch.setattr(r.starter, 'cache_up', lambda: True)
    monkeypatch.setattr(r.ov, 'read_state', lambda name: {'provider': 'codex', 'pane': 'w1:p1'}
                        if name == 'overseer-active' else {})
    monkeypatch.setattr(r.REPO.__class__, 'exists', lambda self: False)
    def herdr(*args):
        events.append(args)
        if args[0] == 'send-keys':
            assert 'last chat tail' in (tmp_path / 'overseer-switch.md').read_text()
        return 'last chat tail'
    monkeypatch.setattr(r.ov, 'herdr', herdr)
    monkeypatch.setattr(r, 'wait_until', lambda *args: None)
    machine = r.Machine()
    machine.capture()
    machine.close_chat()
    assert events[0][:3] == ('read', '--source', 'recent')
    assert events[1] == ('send-keys', 'w1:p1', 'ctrl+d')


def test_lane_change_stops_before_first_effect():
    machine = StubMachine()
    values = iter([state(), state('arrived')])
    args = argparse.Namespace(force=False, cache=False, dry_run=False)
    assert r.restart(args, lambda: machine, lambda: next(values)) != 0
    assert machine.calls == []


def test_queued_and_scheduled_are_not_running():
    assert r.busy_jobs({'lanes': {'handoff': {'busy': False, 'current_job': None}},
                        'pending': ['queued'], 'schedules': ['tomorrow']}) == []


def test_process_tree_stopped_once_and_herdr_left_alone(monkeypatch):
    machine = object.__new__(r.Machine)
    machine.checks_pid = '55'
    machine.universal = [
        {'ProcessId': 10, 'ParentProcessId': 9, 'CommandLine': 'universal.py'},
        {'ProcessId': 11, 'ParentProcessId': 10, 'CommandLine': 'universal.py'}]
    calls = []
    monkeypatch.setattr(r, 'processes', lambda: machine.universal)
    monkeypatch.setattr(r, 'run', lambda args, **kw: calls.append(args) or '')
    monkeypatch.setattr(r, 'wait_until', lambda *a: None)
    machine.stop_watchers()
    assert calls[0][0] == r.BASH and 'kill -TERM' in calls[0][2]
    assert calls[1:] == [['taskkill.exe', '/PID', '10', '/T', '/F']]


def test_starter_errors_propagate(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(r.starter, 'wait_for_session', lambda: True)
    monkeypatch.setattr(r.starter, 'notify', lambda *a: None)
    monkeypatch.setattr(r.starter, 'start_cache', lambda: 'already up')
    monkeypatch.setattr(r.starter.subprocess, 'run', lambda *a, **k:
                        SimpleNamespace(returncode=3, stdout='', stderr='sync stub failed'))
    assert r.starter.main() != 0


def test_start_uses_existing_path_without_second_attached_window(monkeypatch):
    machine = object.__new__(r.Machine)
    machine.mode = 'shell'
    machine.pane = 'w1:p1'
    machine.universal = [{'ProcessId': 42}]
    machine.shell_panes = {'Watcher': 'w1:p3', 'Overview': 'w1:p2', 'Overseer': 'w1:p1'}
    calls = []
    monkeypatch.setattr(r, 'wait_until', lambda *a: None)
    monkeypatch.setattr(r.starter, 'pane_list', lambda: [
        {'pane_id': pane, 'label': label} for label, pane in machine.shell_panes.items()])
    monkeypatch.setattr(r.starter, 'watcher_pane_state', lambda pane: 'shell')
    monkeypatch.setattr(r.starter, 'main', lambda **kw: calls.append(kw) or 0)
    monkeypatch.setattr(r.ov, 'herdr', lambda *a: calls.append(a))
    monkeypatch.setattr(r, 'processes', lambda: [
        {'Name': 'herdr.exe', 'CommandLine': 'herdr.exe session attach gan-ecc'}])
    monkeypatch.setattr(r.subprocess, 'Popen', lambda *a, **kw: pytest.fail('second window'))
    machine.start()
    assert calls == [{'shell_panes': machine.shell_panes, 'raise_on_failure': True},
                     ('send-keys', 'w1:p1', 'enter')]


def test_cache_restart_targets_only_verified_cache_process(monkeypatch):
    machine = object.__new__(r.Machine)
    machine.cache_ok = True
    machine.cache = [{'ProcessId': 77}]
    calls = []
    monkeypatch.setattr(r, 'run', lambda args: calls.append(args))
    monkeypatch.setattr(r, 'wait_until', lambda *a: None)
    monkeypatch.setattr(r.starter, 'start_cache', lambda: calls.append('start cache') or 'started')
    machine.restart_cache()
    assert calls == [['taskkill.exe', '/PID', '77', '/T', '/F'], 'start cache']
