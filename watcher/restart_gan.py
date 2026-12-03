"""Explicit, local herd restart. Never run a real restart from a watcher job."""
import argparse
import json
import subprocess
import sys
import time
from urllib.request import urlopen

import herdr_overseer as ov
import herdr_switch as switch
import start_gan_panes as starter

REPO = starter.REPO
PYTHON = starter.WATCHER / '.venv/Scripts/python.exe'
BASH = 'C:/Program Files/Git/bin/bash.exe'


def run(args, *, timeout=45, **kwargs):
    return subprocess.run(args, capture_output=True, text=True, encoding='utf-8',
                          errors='replace', timeout=timeout, creationflags=starter.NO_WINDOW,
                          check=True, **kwargs).stdout


def processes(*, timeout=45):
    value = run(['powershell.exe', '-NoProfile', '-Command',
                 "Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId,Name,CommandLine,@{n='WindowTitle';e={if ($_.Name -eq 'cmd.exe') {(Get-Process -Id $_.ProcessId -ErrorAction SilentlyContinue).MainWindowTitle}}} | ConvertTo-Json -Compress"],
                timeout=timeout)
    rows = json.loads(value)
    return rows if isinstance(rows, list) else [rows]


def lane_state(*, heartbeat_fallback=False):
    # The watcher writes this atomically, including jobs owned by the old bash loops.
    value = json.loads((ov.STATE / '_alive.json').read_text(encoding='utf-8'))
    # Query the live owner's in-memory lanes too, avoiding a heartbeat interval gap.
    try:
        with urlopen('http://127.0.0.1:8765/status', timeout=5) as response:
            value['lanes'] = json.load(response)['lanes']
    except OSError:
        if not heartbeat_fallback:
            raise
    lanes = value['lanes']
    if not isinstance(lanes, dict) or not {'handoff', 'checks', 'research', 'claude', 'overseer'} <= lanes.keys():
        raise ValueError('incomplete watcher lane state')
    for name, lane in lanes.items():
        if not isinstance(lane, dict) or 'busy' not in lane or 'current_job' not in lane:
            raise ValueError(f'incomplete lane {name}')
    return value


def busy_jobs(state):
    return [f"{name}: {lane.get('current_job') or '(job identity unavailable)'}"
            for name, lane in state['lanes'].items() if lane['busy'] or lane['current_job']]


def window_attached(rows):
    for row in rows:
        if row['Name'].lower() != 'herdr.exe':
            continue
        command = row['CommandLine'] or ''
        if starter.re.search(r'\battach\s+"?gan-ecc"?(?:\s|$)', command, starter.re.I):
            return True
        if starter.re.search(r'\s--session(?:=|\s+)"?gan-ecc"?\s*$', command, starter.re.I):
            return True
    return False


def wait_until(predicate, description):
    deadline = time.monotonic() + 25
    while not predicate():
        if time.monotonic() >= deadline:
            raise RuntimeError('timed out: ' + description)
        time.sleep(.5)


class Machine:
    def __init__(self):
        self.rows = processes()
        self.active = ov.read_state('overseer-active')
        self.pane = self.active.get('pane') or ov.read_state('overseer-panes').get('auto', 'w1:p1')
        self.checks_pid = None
        lock = REPO / 'checks/runs/_lock/pid'
        if lock.exists():
            pid = lock.read_text().strip()
            if not pid.isdigit():
                raise ValueError('invalid checks watcher PID')
            # Same lock PID + TERM mechanism as stop-old-watchers.sh, limited to checks.
            self.checks_pid = pid
        self.universal = [p for p in self.rows if 'universal.py' in (p['CommandLine'] or '')
                          and str(starter.WATCHER).lower().replace('\\', '/') in
                          (p['CommandLine'] or '').lower().replace('\\', '/')
                          and p['Name'].lower() in ('python.exe', 'pythonw.exe')]
        self.cache = [p for p in self.rows if p['Name'].lower() == 'cmd.exe'
                      and 'nitric start' in (p['CommandLine'] or '')
                      and (('cache-service' in (p['CommandLine'] or '') and
                            'custom_database' in (p['CommandLine'] or '').lower()) or
                           (p.get('WindowTitle') or '').startswith('Andrew research cache'))]
        self.cache_ok = starter.cache_up()

    def describe(self):
        print(f"Checks: Git Bash lock PID {self.checks_pid or 'none'} (TERM; verify checks/watch.sh)")
        for p in self.universal:
            print(f"Universal: PID {p['ProcessId']} {p['CommandLine']}")
            if not any(parent['ProcessId'] == p['ParentProcessId'] for parent in self.universal):
                print(f"  Would run: taskkill.exe /PID {p['ProcessId']} /T /F (includes child processes)")
        print(f"Overseer: pane {self.pane}, provider {self.active.get('provider') or 'standby'}")
        if self.active.get('provider'):
            print(f"  Would capture: herdr --session gan-ecc pane read --source recent --lines {switch.HANDOFF_LINES} {self.pane}")
            ending = 'run ' + self.pane + ' /exit' if self.active['provider'] == 'claude' else 'send-keys ' + self.pane + ' ctrl+d'
            print('  Would close: herdr --session gan-ecc pane ' + ending + '; then q at launcher standby')
        print(f'  Would sync: "{PYTHON}" "{starter.WATCHER / "sync_overseer_harness.py"}"')
        print('  Would attempt Claude Code then Codex updates after closing the panes, if idle and detached.')
        print(f'  Would start: start_gan_panes.main() from {starter.WATCHER / "start_gan_panes.py"}')
        for pane, label, command in starter.PANES:
            print(f'    Empty {label} {pane}: {command}')
        print(f'  Would reopen chat: herdr --session gan-ecc pane send-keys {self.pane} enter')
        print(f"Cache ping: {'answers; keep running' if self.cache_ok else 'not answering; starter will recover'}")
        for p in self.cache:
            print(f"Cache candidate (--cache only): PID {p['ProcessId']} {p['CommandLine']}")

    def preflight(self, state):
        if time.time() - (ov.STATE / '_alive.json').stat().st_mtime > 30:
            raise RuntimeError('watcher lane heartbeat is stale; no process stopped')
        owners = [p for p in self.universal if p['ProcessId'] == state['pid']]
        if len(owners) != 1:
            raise RuntimeError('watcher heartbeat owner cannot be verified')
        if self.active.get('provider'):
            visible = ov.herdr('read', '--source', 'visible', self.pane)
            if not ov.empty_prompt(visible, self.active['provider']):
                raise RuntimeError('Overseer must be at an empty prompt; finish or clear its message')

    def stop_watchers(self):
        if self.checks_pid:
            script = ('pid="$1"; if kill -0 "$pid" 2>/dev/null; then '
                      'args="$(ps -p "$pid" -f)"; case "$args" in *checks/watch.sh*) ;; '
                      '*) echo "checks PID identity unverified"; exit 1;; esac; '
                      'kill -TERM "$pid" || exit 1; '
                      'for i in {1..40}; do kill -0 "$pid" 2>/dev/null || exit 0; sleep .25; done; exit 1; fi')
            run([BASH, '-c', script, '_', self.checks_pid], cwd=REPO)
        for p in self.universal:
            if any(parent['ProcessId'] == p['ParentProcessId'] for parent in self.universal):
                continue  # Windows venv launcher and child: stop their tree only once.
            current = next((row for row in processes() if row['ProcessId'] == p['ProcessId']), None)
            if not current or current['CommandLine'] != p['CommandLine']:
                raise RuntimeError('watcher process identity changed')
            # Include descendants for an explicitly forced running job; never kill herdr.
            run(['taskkill.exe', '/PID', str(p['ProcessId']), '/T', '/F'])
        wait_until(lambda: not any(p['ProcessId'] in {r['ProcessId'] for r in processes()}
                                  for p in self.universal), 'watchers exit')

    def capture(self):
        if self.active.get('provider'):
            provider = self.active['provider']
            switch.capture_chat(provider, provider, self.pane)

    def close_chat(self):
        provider = self.active.get('provider')
        if provider:
            if provider == 'claude':
                ov.herdr('run', self.pane, '/exit')
            else:
                ov.herdr('send-keys', self.pane, 'ctrl+d')
            wait_until(lambda: not ov.read_state('overseer-active').get('provider'), 'Overseer chat exit')
            wait_until(lambda: 'or Q to leave standby:' in ov.herdr('read', '--source', 'visible', self.pane),
                       'old Overseer launcher standby')
        # Exit the old launcher too so tonight's launcher code is reloaded.
        visible = ov.herdr('read', '--source', 'visible', self.pane)
        if 'or Q to leave standby:' in visible:
            ov.herdr('run', self.pane, 'q')
        wait_until(lambda: starter.idle(self.pane), 'Overseer shell prompt')

    def restart_cache(self):
        if self.cache_ok and not self.cache:
            raise RuntimeError('cache answers but its local launcher cannot be verified')
        for p in self.cache:
            run(['taskkill.exe', '/PID', str(p['ProcessId']), '/T', '/F'])
        if self.cache:
            wait_until(lambda: not starter.cache_up(), 'cache stops')
        if starter.start_cache() == 'not answering':
            raise RuntimeError('cache did not answer after restart')

    def sync(self):
        # Andrew 2026-12-02: "...auto update of both claude code and codex upon startup of the Gan_Herd window..."
        try:
            subprocess.run([str(PYTHON), '-B', str(starter.WATCHER / 'update_clis.py')],
                           timeout=350, creationflags=starter.NO_WINDOW, check=True)
        except (OSError, subprocess.SubprocessError) as error:
            print(f'CLI updater unavailable; continuing restart ({type(error).__name__})')
        print(run([str(PYTHON), str(starter.WATCHER / 'sync_overseer_harness.py')]).strip())

    def start(self):
        wait_until(lambda: starter.idle('w1:p3'), 'Watcher shell prompt')
        if starter.main() != 0:
            raise RuntimeError('start_gan_panes failed')
        for pane, label, _ in starter.PANES:
            wait_until(lambda: not starter.idle(pane), f'{label} leaves shell prompt')
        wait_until(lambda: 'or Q to leave standby:' in ov.herdr('read', '--source', 'visible', self.pane),
                   'fresh Overseer launcher')
        ov.herdr('send-keys', self.pane, 'enter')
        wait_until(lambda: bool(ov.read_state('overseer-active').get('provider')), 'fresh Overseer chat')
        if window_attached(processes()):
            print('Existing gan-ecc window attached; no second window.')
        else:
            attach = subprocess.list2cmdline([str(ov.HERDR), 'session', 'attach', 'gan-ecc'])
            subprocess.Popen(f'cmd.exe /d /c title Gan_Herd & {attach}',
                             creationflags=subprocess.CREATE_NEW_CONSOLE)


def restart(args, machine_factory=Machine, read_lanes=lane_state, answer=input):
    step = 'lane safety check'
    try:
        state = read_lanes()
        busy = busy_jobs(state)
        if busy:
            print('Running jobs: ' + '; '.join(busy))
        machine = machine_factory()
        machine.describe()
        steps = [('stop checks and universal watchers', machine.stop_watchers),
                 ('save Overseer chat tail to watcher/state/overseer-switch.md', machine.capture),
                 ('end Overseer chat/MCP servers and old launcher', machine.close_chat)]
        if args.cache:
            steps.append(('restart research cache (--cache)', machine.restart_cache))
        steps += [('sync Overseer harness after attempting CLI updates', machine.sync),
                  ('start via start_gan_panes.py and reopen Overseer chat; attach only if absent', machine.start)]
        for i, (name, _) in enumerate(steps, 1):
            print(f'Plan {i}: {name}')
        if args.dry_run:
            print('SUMMARY: DRY RUN; ' + ('REFUSED busy lanes: ' + '; '.join(busy) if busy else 'nothing stopped'))
            return 2 if busy else 0
        if busy:
            if not args.force:
                raise RuntimeError('busy lanes: ' + '; '.join(busy))
            print('WARNING: the running job(s) will be killed: ' + '; '.join(busy))
            if answer('Type yes to kill the running job(s) and restart: ').strip() != 'yes':
                raise RuntimeError('force confirmation was not yes')
        machine.preflight(state)
        # Re-read immediately before the first stop; new jobs also require explicit consent.
        latest = busy_jobs(read_lanes())
        if latest != busy:
            raise RuntimeError('lane state changed; run restart again')
        for step, action in steps:
            print('STEP: ' + step, flush=True)
            action()
            print('OK: ' + step, flush=True)
        print('SUMMARY: DONE; GAN herd restarted')
        return 0
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, EOFError, subprocess.SubprocessError) as error:
        print(f'SUMMARY: FAILED at {step}: {error}')
        return 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--force', action='store_true')
    parser.add_argument('--cache', action='store_true')
    return restart(parser.parse_args())


if __name__ == '__main__':
    sys.exit(main())
