"""Execute the startup and restart control flow against a scripted Windows session."""

from datetime import datetime
import io
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
from types import ModuleType, SimpleNamespace

import pytest

import herdr_overseer as overseer
import watcher_host


ROOT = Path(__file__).resolve().parents[1]
WATCHER = ROOT / 'watcher'
START = 'watcher/start_gan_panes.py'
RESTART = 'watcher/restart_gan.py'
START_CMD = 'start-gan.cmd'
RESTART_CMD = 'Gan_Herd_restart.cmd'
LAUNCHERS = (START, RESTART, START_CMD, RESTART_CMD)
STANDBY = 'Press Enter or Q to leave standby:'
PROMPT = 'PS C:\\GAN_ecc>'
SCRATCH = ROOT / '_to_delete' / 'explorer_b3_callparity_1203-fix-1'
TRANSCRIPTS = WATCHER / 'testdata' / 'b3_calls'


@pytest.fixture(scope='module')
def head_sources():
    # Git is only used to fetch source, before entering the recording context.
    version = 'HEAD'
    introduction = subprocess.check_output(
        ['git', 'log', '-1', '--diff-filter=A', '--format=%H', 'HEAD', '--',
         Path(__file__).relative_to(ROOT).as_posix()], cwd=ROOT, text=True).strip()
    if introduction:
        # After B3 is committed, compare against the same pre-B3 launchers.
        version = introduction + '^'
    result = subprocess.run(['git', 'diff', '--quiet', 'cfc339f', version, '--', *LAUNCHERS], cwd=ROOT)
    assert result.returncode == 0, 'pre-B3 launcher sources changed since cfc339f'
    SCRATCH.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix='head_', dir=SCRATCH))
    sources = {}
    for path in LAUNCHERS:
        data = subprocess.check_output(['git', 'show', f'{version}:{path}'], cwd=ROOT)
        target = directory / Path(path).name
        target.write_bytes(data)
        sources[path] = target.read_text(encoding='utf-8')
    return sources


@pytest.fixture(scope='module')
def worktree_sources():
    return {path: (ROOT / path).read_text(encoding='utf-8') for path in LAUNCHERS}


class Recorder:
    def __init__(self, scenario, restarting):
        self.scenario = scenario
        self.calls = []
        self.elapsed = 0
        self.provider = 'codex' if restarting else None
        self.panes = {'w1:p1': 'Overseer', 'w1:p3': 'Watcher'}
        if scenario != 'missing_overview':
            self.panes['w1:p2'] = 'Overview'
        self.visible = dict.fromkeys(self.panes, PROMPT)
        if restarting:
            self.visible['w1:p1'] = '› Ask Codex to do anything\nGPT-6.2-Sol'
        if scenario == 'pane_busy':
            self.visible['w1:p3'] = 'Occupied by another process'
        self.pid = 701
        self.universal_running = restarting
        self.cache_running = scenario != 'cache_down'
        self.lanes = {lane: {'busy': False, 'current_job': None} for lane in
                      ('handoff', 'checks', 'research', 'claude', 'overseer')}
        self.subprocess = SimpleNamespace(
            run=self.run, Popen=self.spawn, list2cmdline=subprocess.list2cmdline,
            **{name: getattr(subprocess, name, default) for name, default in (
                ('CREATE_NO_WINDOW', 0x08000000), ('CREATE_NEW_CONSOLE', 16), ('DETACHED_PROCESS', 8),
                ('DEVNULL', -3), ('PIPE', -1), ('SubprocessError', subprocess.SubprocessError))},
        )
        self.clock = SimpleNamespace(monotonic=self.monotonic, sleep=self.sleep, time=self.time,
                                     strftime=self.strftime)

    def record(self, *call):
        self.calls.append(call)

    def monotonic(self):
        self.record('monotonic', self.elapsed)
        return self.elapsed

    def time(self):
        self.record('time')
        return 1000 + self.elapsed

    def strftime(self, pattern):
        self.record('strftime', pattern)
        return '2026-12-03 12:00:00'

    def now(self):
        self.record('datetime.now')
        return datetime.fromisoformat('2026-12-03T12:00:00+00:00')

    def sleep(self, seconds):
        self.record('sleep', seconds)
        self.elapsed += seconds
        assert self.elapsed < 500, 'unbounded simulated wait'

    def http(self, url, **options):
        self.record('GET', url, options)
        return io.StringIO(json.dumps({'lanes': self.lanes}))

    def rows(self):
        rows = []
        if self.scenario != 'detached':
            rows.append(dict(ProcessId=10, ParentProcessId=1, Name='herdr.exe',
                             CommandLine='herdr.exe session attach gan-ecc'))
        if self.universal_running:
            rows.append(dict(ProcessId=self.pid, ParentProcessId=1, Name='python.exe',
                             CommandLine=f'python.exe "{WATCHER / "universal.py"}"'))
        if self.scenario == 'cycle_cache' and self.cache_running:
            rows.append(dict(ProcessId=81, ParentProcessId=1, Name='cmd.exe',
                             CommandLine='cmd /k nitric start --no-browser',
                             WindowTitle='Andrew research cache'))
        return rows

    def herdr(self, args):
        kind, command, *rest = args
        if kind == 'notification':
            assert command == 'show'
            return 0, ''
        if kind == 'session':
            assert [command, *rest] == ['attach', 'gan-ecc']
            return 0, ''
        assert kind == 'pane'
        if command == 'list':
            if self.scenario == 'no_session':
                return 1, ''
            panes = [dict(pane_id=pane, label=label, tab_id='w1:t1', workspace_id='w1')
                     for pane, label in self.panes.items()]
            if self.scenario == 'malformed_split' and 'w1:p6' in self.panes:
                return 0, '{'
            return 0, json.dumps({'result': {'panes': panes}})
        if command == 'split':
            self.panes['w1:p6'] = ''
            self.visible['w1:p6'] = PROMPT
            return 0, ''
        if command == 'rename':
            pane, self.panes[rest[0]] = rest
            return 0, ''
        if command == 'read':
            if rest[1] == 'recent':
                return 0, 'Scripted chat tail'
            pane = rest[-1]
            if pane not in self.visible:
                return 1, ''
            text = self.visible[pane]
            # Force at least one 500 ms poll while the old launcher exits.
            if text == 'Old launcher exiting':
                self.visible[pane] = PROMPT
            return 0, text
        if command == 'process-info':
            assert rest == ['--pane', 'w1:p3']
            reply = {'shell_pid': 33, 'foreground_processes': [{'pid': 33, 'argv': ['pwsh']}]}
            return 0, json.dumps({'result': {'process_info': reply}})
        pane, value = rest
        if command == 'send-keys' and value == 'enter':
            self.provider = 'codex'
        elif (command, value) in (('run', '/exit'), ('send-keys', 'ctrl+d')):
            self.provider = None
            self.visible[pane] = STANDBY
        elif command == 'run':
            self.visible[pane] = ('Old launcher exiting' if value == 'q'
                                  else STANDBY if self.panes[pane] == 'Overseer' else 'App running')
        else:
            raise AssertionError(args)
        return 0, ''

    def run(self, argv, **options):
        self.record('run', argv, options)
        exe = Path(argv[0]).name.lower()
        rc, output = 0, ''
        if exe == 'herdr.exe':
            assert argv[1:3] == ['--session', 'gan-ecc']
            rc, output = self.herdr(argv[3:])
        elif exe == 'powershell.exe':
            output = json.dumps(self.rows())
        elif exe == 'taskkill.exe':
            assert argv[1:] in (['/PID', str(self.pid), '/T', '/F'], ['/PID', '81', '/T', '/F'])
            if argv[2] == '81':
                self.cache_running = False
            else:
                self.universal_running = False
        elif exe == 'bash.exe':
            assert argv[-1] == '42'
        elif exe == 'cmd':
            assert Path(argv[-1]).name == 'rotate-nitric-history.cmd'
        elif exe == 'python.exe':
            operation = Path(argv[-1]).name
            if operation == 'ping':
                rc = int(not self.cache_running)
            elif operation == 'sync_overseer_harness.py':
                rc = int(self.scenario == 'sync_failed')
                output = 'Synced' if not rc else ''
            else:
                assert operation == 'update_clis.py'
        else:
            raise AssertionError(argv)
        stderr = 'Scripted command failure' if rc else ''
        if options.get('check') and rc:
            raise subprocess.CalledProcessError(rc, argv, output, stderr)
        return SimpleNamespace(returncode=rc, stdout=output, stderr=stderr)

    def spawn(self, argv, **options):
        self.record('Popen', argv, options)
        if isinstance(argv, str):
            assert argv.startswith('cmd.exe /d /c title Gan_Herd & ')
        elif argv[0] == 'cmd':
            assert argv[-1] == 'nitric start --no-browser'
            self.cache_running = self.scenario != 'cache_down'
        elif '--worker' in argv:
            assert Path(argv[2]).name == 'watcher_host.py'
            self.pid = 702
            self.universal_running = True
            return SimpleNamespace(stdout=io.StringIO('starting hidden universal watcher\n'))
        else:
            assert Path(argv[-1]).name == 'job_notifier.py'
        return SimpleNamespace()

    def exists(self, path):
        self.record('exists', path)
        assert path.name in ('herdr.exe', 'pid', 'pythonw.exe')
        return True

    def read_text(self, path, **options):
        self.record('read', path, options)
        if path.name == '_alive.json':
            return json.dumps({'pid': self.pid, 'lanes': self.lanes})
        if path.name == 'overseer-active.json':
            return json.dumps({'provider': self.provider, 'pane': 'w1:p1'})
        assert path.name == 'pid'
        return '42'

    def stat(self, path, **options):
        self.record('stat', path, options)
        assert path.name == '_alive.json'
        return SimpleNamespace(st_mtime=999 + self.elapsed)

    def open(self, path, mode, **options):
        self.record('open', path, mode, options)
        assert path.name == 'start-gan.log' and mode == 'a'
        return SimpleNamespaceFile(self, path)


class SimpleNamespaceFile(io.StringIO):
    def __init__(self, recorder, path):
        super().__init__()
        self.recorder = recorder
        self.path = path

    def write(self, text):
        self.recorder.record('write', self.path, text)
        return super().write(text)


def module_from(sources, path, name):
    module = ModuleType(name)
    module.__file__ = str(ROOT / path)
    exec(compile(sources[path], module.__file__, 'exec'), vars(module))
    return module


def trace_test(recorder, module, name):
    original = getattr(module, name)

    def traced(*args, **kwargs):
        recorder.record('evaluate', name, args, kwargs)
        value = original(*args, **kwargs)
        recorder.record('result', name, value)
        return value

    setattr(module, name, traced)


def batch_live_lines(text):
    """Extract the live batch lines, including its actual if/errorlevel branches."""
    lines = []
    in_preview = False
    for raw in text.splitlines():
        line = raw.strip()
        if line == 'if /i "%~1"=="--dry-run" (':
            in_preview = True
        elif in_preview and line == ')':
            in_preview = False
        elif not in_preview and line and line != ':result' and not line.startswith(('rem ', '@echo ', 'setlocal')):
            lines.append(line)
    assert not in_preview
    return lines


def play_wrapper(recorder, source, path, launch):
    """Emulate cmd's small live branch and invoke its exact Python target in-process."""
    lines = batch_live_lines(source)
    if path == RESTART_CMD:
        command, save_status, pause, finish = lines
        assert (save_status, pause, finish) == ('set "RESULT=%ERRORLEVEL%"', 'if "%~1"=="" pause',
                                                'exit /b %RESULT%')
        argv = shlex.split(command.replace('%~dp0', str(ROOT) + '\\'), posix=False)
        assert argv.pop() == '%*'
        flags = ['--cache'] if recorder.scenario == 'cycle_cache' else []
        recorder.record('batch', argv, flags)
        code = launch(Path(argv[1].strip('"')).name, flags)
        if not flags:
            recorder.record('batch', 'pause')
        return code

    watcher, pinned, probe, where, fallback, end, update, start, cim, attached, echo, delay, done, end2, title, attach = lines
    assert (watcher, probe, end, end2) == ('set "W=%~dp0watcher\\"', 'if not exist "%HERDR%" (', ')', ')')
    assert (where, fallback) == ('where herdr.exe >nul 2>nul || (echo herdr not found & pause & exit /b 1)',
                                 'set "HERDR=herdr.exe"')
    assert (attached, done) == ('if not errorlevel 1 (', 'exit /b 0')
    assert echo.startswith('echo ')
    executable = pinned.removeprefix('set "HERDR=').removesuffix('"').replace('%LOCALAPPDATA%', str(overseer.HERDR.parents[3]))
    recorder.record('batch', probe, executable)
    expand = lambda line: line.replace('%W%', str(WATCHER) + '\\')
    recorder.record('batch', expand(update))
    argv = shlex.split(expand(start), posix=False)
    assert argv[:3] == ['start', '"GAN_ecc pane starter"', '/min']
    recorder.record('batch', argv)
    child_code = launch(Path(argv[4].strip('"')).name, [])
    recorder.record('batch-child-exit', child_code)
    recorder.record('batch', cim)
    is_attached = recorder.scenario != 'detached'
    recorder.record('predicate', attached, is_attached)
    if is_attached:
        recorder.record('batch', delay)
        recorder.sleep(3)
        return 0
    recorder.record('batch', title)
    recorder.record('batch', attach.replace('%HERDR%', executable))
    return 0


def record_launcher(monkeypatch, sources, launcher, mode, scenario):
    restarting = launcher in (RESTART, RESTART_CMD)
    rec = Recorder(scenario, restarting)
    if scenario == 'malformed_split':
        del rec.panes['w1:p2']
    with monkeypatch.context() as env:
        if mode is None:
            env.delenv('GAN_WATCHER_PANE', raising=False)
        else:
            env.setenv('GAN_WATCHER_PANE', mode)
        starter = module_from(sources, START, 'start_gan_panes')
        env.setitem(sys.modules, 'start_gan_panes', starter)
        restart = module_from(sources, RESTART, 'restart_gan')
        if scenario == 'malformed_split':
            rec.visible.pop('w1:p2')
        for module in (starter, restart, overseer, watcher_host):
            env.setattr(module, 'subprocess', rec.subprocess)
            env.setattr(module, 'time', rec.clock)
        env.setattr(starter, 'open', rec.open, raising=False)
        env.setattr(overseer, 'datetime', SimpleNamespace(now=rec.now))
        env.setattr(restart, 'urlopen', rec.http)
        # restart() captures urlopen indirectly through its real lane_state default.
        env.setattr(Path, 'exists', lambda path: rec.exists(path))
        env.setattr(Path, 'stat', lambda path, **kw: rec.stat(path, **kw))
        env.setattr(Path, 'read_text', lambda path, **kw: rec.read_text(path, **kw))
        env.setattr(Path, 'write_text', lambda path, data, **kw: rec.record('write', path, data, kw))
        env.setattr(Path, 'mkdir', lambda path, **kw: rec.record('mkdir', path, kw))
        for name in ('wait_for_session', 'start_cache', 'cache_up', 'idle', 'chat_open', 'resolve'):
            trace_test(rec, starter, name)
        for name in ('window_attached', 'busy_jobs'):
            trace_test(rec, restart, name)
        wait_until = restart.wait_until

        def wait(predicate, description):
            rec.record('wait', description)

            def check():
                result = predicate()
                rec.record('predicate', description, result)
                return result

            wait_until(check, description)

        restart.wait_until = wait

        def launch(target, flags):
            env.setattr(sys, 'argv', [target, *flags])
            if target == Path(RESTART).name:
                return restart.main()
            assert target == Path(START).name
            return starter.main()

        try:
            if launcher.endswith('.cmd'):
                code = play_wrapper(rec, sources[launcher], launcher, launch)
            else:
                flags = ['--cache'] if restarting and scenario == 'cycle_cache' else []
                code = launch(Path(launcher).name, flags)
        except (ValueError, KeyError, TypeError) as error:
            code = ('raises', type(error).__name__, str(error))
        rec.record('exit', code)
    return rec


@pytest.mark.parametrize('launcher', LAUNCHERS)
@pytest.mark.parametrize('scenario', ['ready', 'detached', 'no_session', 'cache_down', 'sync_failed',
                                     'pane_busy', 'malformed_split', 'cycle_cache'])
def test_shell_call_parity(monkeypatch, head_sources, worktree_sources, launcher, scenario):
    expected = record_launcher(monkeypatch, head_sources, launcher, None, scenario).calls
    if launcher in (RESTART, RESTART_CMD) and scenario == 'ready':
        assert ('wait', 'Overseer shell prompt') in expected
        assert ('predicate', 'Overseer shell prompt', False) in expected
        assert ('predicate', 'Overseer shell prompt', True) in expected
        assert expected[-1] == ('exit', 0)
    for mode in (None, 'shell'):
        actual = record_launcher(monkeypatch, worktree_sources, launcher, mode, scenario).calls
        assert actual == expected


def herdr_calls(recorder):
    return [call for call in recorder.calls
            if call[0] == 'run' and Path(call[1][0]).name == 'herdr.exe']


def window_calls(recorder):
    """Preserve the Watcher launch position and every operation on the other panes."""
    calls = []
    for kind, argv, options in herdr_calls(recorder):
        operation = argv[3:]
        if operation in (['pane', 'read', '--source', 'visible', 'w1:p3'],
                         ['pane', 'process-info', '--pane', 'w1:p3']):
            continue
        if operation[:3] == ['pane', 'run', 'w1:p3']:
            argv = [*argv[:-1], '<Watcher command>']
        calls.append((kind, argv, options))
    return calls


@pytest.mark.parametrize(('launcher', 'scenario'), [
    (START, 'ready'), (START_CMD, 'ready'), (RESTART, 'ready'), (RESTART_CMD, 'ready'),
    (START, 'missing_overview'), (START_CMD, 'missing_overview'),
    (RESTART, 'detached'), (RESTART_CMD, 'detached'),
])
def test_explorer_window_parity(monkeypatch, worktree_sources, launcher, scenario):
    shell = record_launcher(monkeypatch, worktree_sources, launcher, 'shell', scenario)
    explorer = record_launcher(monkeypatch, worktree_sources, launcher, 'explorer', scenario)
    assert shell.calls[-1] == explorer.calls[-1] == ('exit', 0)
    assert list(explorer.panes.items()) == list(shell.panes.items())
    commands = [argv[-1] for _, argv, _ in herdr_calls(explorer)
                if argv[3:6] == ['pane', 'run', 'w1:p3']]
    assert commands == [f"& '{WATCHER / '.venv/Scripts/python.exe'}' -B '{WATCHER / 'explorer.py'}'"]
    assert any(argv[3:] == ['pane', 'process-info', '--pane', 'w1:p3']
               for _, argv, _ in herdr_calls(explorer))
    assert any(call[0] == 'Popen' and call[1] == watcher_host.worker_command()
               for call in explorer.calls)
    if launcher in (RESTART, RESTART_CMD):
        assert ('predicate', 'fresh watcher heartbeat and /status', True) in explorer.calls
    assert window_calls(explorer) == window_calls(shell)


def preview_launcher(monkeypatch, sources, launcher, mode, flags=()):
    """Run the preview with live calls blocked and an idle lane report."""
    with monkeypatch.context() as env:
        if mode is None:
            env.delenv('GAN_WATCHER_PANE', raising=False)
        else:
            env.setenv('GAN_WATCHER_PANE', mode)
        starter = module_from(sources, START, 'start_gan_panes')
        env.setitem(sys.modules, 'start_gan_panes', starter)
        restart = module_from(sources, RESTART, 'restart_gan')
        argv = ['--dry-run', *flags]
        target = Path(launcher).name
        if launcher.endswith('.cmd'):
            branch = sources[launcher].split('if /i "%~1"=="--dry-run" (\n', 1)[1]
            command, finish, closing = [line.strip() for line in branch.splitlines()[:3]]
            expected_finish = 'goto :result' if launcher == RESTART_CMD else 'exit /b'
            assert (finish, closing) == (expected_finish, ')')
            python, no_bytecode, script, *wrapper_args = shlex.split(command, posix=False)
            assert python.endswith(r'.venv\Scripts\python.exe"')
            assert no_bytecode == '-B'
            target = script.strip('"').removeprefix('%W%').split('\\')[-1]
            argv = [arg for item in wrapper_args for arg in (argv if item == '%*' else [item])]

        def forbidden(*args, **kwargs):
            raise AssertionError(f'unexpected live call in preview: {args}')

        for name in ('run', 'Popen'):
            env.setattr(subprocess, name, forbidden)
        env.setattr(starter, 'herdr', forbidden)
        env.setattr(restart, 'urlopen', forbidden)
        env.setattr(overseer, 'herdr', forbidden)
        env.setattr(starter, 'HERDR', overseer.HERDR)
        env.setattr(Path, 'exists', lambda path: path in (starter.HERDR, WATCHER / '.venv/Scripts/pythonw.exe'))
        if target == Path(RESTART).name:
            parse = restart.restart
            restart.restart = lambda args: parse(args, read_lanes=lambda: {'lanes': {}})
            env.setattr(sys, 'argv', [target, *argv])
            return restart.main()
        assert target == Path(START).name
        assert all(arg in ('--dry-run', '--from-start-cmd') for arg in argv)
        return starter.main(dry_run='--dry-run' in argv, from_start_cmd='--from-start-cmd' in argv)


def normalize_preview(output):
    locations = ((ROOT.parent, '<MACHINE>/projects'),
                 (Path(os.environ['LOCALAPPDATA']), '<MACHINE>/localappdata'))
    for path, token in locations:
        for source in (str(path), str(path).replace('\\', '\\\\')):
            output = output.replace(source, token)
    return output


@pytest.mark.parametrize('launcher', LAUNCHERS)
def test_shell_preview_transcript(monkeypatch, capsys, worktree_sources, launcher):
    expected = (TRANSCRIPTS / (Path(launcher).name + '.txt')).read_text(encoding='utf-8')
    for mode in (None, 'shell'):
        assert preview_launcher(monkeypatch, worktree_sources, launcher, mode) == 0
        output = capsys.readouterr()
        assert normalize_preview(output.out) == expected
        assert output.err == ''


@pytest.mark.parametrize('launcher', [RESTART, RESTART_CMD])
def test_shell_restart_preview_orders_recorded_waits(monkeypatch, capsys, worktree_sources, launcher):
    recorded = record_launcher(monkeypatch, worktree_sources, launcher, 'shell', 'cycle_cache')
    capsys.readouterr()
    assert recorded.calls[-1] == ('exit', 0)
    assert preview_launcher(monkeypatch, worktree_sources, launcher, 'shell', ['--cache']) == 0
    output = capsys.readouterr().out
    descriptions = {
        'watchers exit': 'Wait for watchers exit',
        'Overseer chat exit': 'wait for Overseer chat exit',
        'old Overseer launcher standby': 'wait for old Overseer launcher standby',
        'Overseer shell prompt': 'Wait for Overseer shell prompt',
        'cache stops': 'wait until cache stops answering',
        'Watcher shell prompt': 'wait for Watcher shell prompt',
        'Watcher leaves shell prompt': 'Wait for Watcher to leave the shell prompt',
        'Overview leaves shell prompt': 'Wait for Overview to leave the shell prompt',
        'Overseer leaves shell prompt': 'Wait for Overseer to leave the shell prompt',
        'fresh Overseer launcher': 'Wait for fresh Overseer launcher',
        'fresh Overseer chat': 'Wait for fresh Overseer chat',
    }
    offsets = [output.index(descriptions[call[1]]) for call in recorded.calls if call[0] == 'wait']
    assert offsets == sorted(set(offsets))
