"""Explicit, local herd restart. Never run a real restart from a watcher job."""
import argparse
import json
import subprocess
import sys
import time
from urllib.request import urlopen

# A direct dry run should not create local bytecode caches.
if __name__ == '__main__' and '--dry-run' in sys.argv[1:]:
    sys.dont_write_bytecode = True

import herdr_overseer as ov
import herdr_switch as switch
import start_gan_panes as starter
import watcher_host

REPO = starter.REPO
PYTHON = starter.WATCHER / '.venv/Scripts/python.exe'
BASH = 'C:/Program Files/Git/bin/bash.exe'
STATUS = 'http://127.0.0.1:8765/status'
GUIDE_SECONDS = 60
PROCESS_QUERY = "Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId,Name,CommandLine,@{n='WindowTitle';e={if ($_.Name -eq 'cmd.exe') {(Get-Process -Id $_.ProcessId -ErrorAction SilentlyContinue).MainWindowTitle}}} | ConvertTo-Json -Compress"
LISTENER_QUERY = ("Get-NetTCPConnection -State Listen -ErrorAction Stop | Where-Object LocalPort -eq 8765 | "
                  "ForEach-Object { '{0} {1}' -f $_.LocalAddress, $_.OwningProcess }")
STOP_CHECKS = ('pid="$1"; if kill -0 "$pid" 2>/dev/null; then '
               'args="$(ps -p "$pid" -f)"; case "$args" in *checks/watch.sh*) ;; '
               '*) echo "checks PID identity unverified"; exit 1;; esac; '
               'kill -TERM "$pid" || exit 1; '
               'for i in {1..40}; do kill -0 "$pid" 2>/dev/null || exit 0; sleep .25; done; exit 1; fi')


def run(args, *, timeout=45, **kwargs):
    return subprocess.run(args, capture_output=True, text=True, encoding='utf-8',
                          errors='replace', timeout=timeout, creationflags=starter.NO_WINDOW,
                          check=True, **kwargs).stdout


def processes(*, timeout=45):
    value = run(['powershell.exe', '-NoProfile', '-Command', PROCESS_QUERY], timeout=timeout)
    rows = json.loads(value)
    return rows if isinstance(rows, list) else [rows]


def lane_state(*, heartbeat_fallback=False, require_http_200=False):
    # The watcher writes this atomically, including jobs owned by the old bash loops.
    value = json.loads((ov.STATE / '_alive.json').read_text(encoding='utf-8'))
    # Query the live owner's in-memory lanes too, avoiding a heartbeat interval gap.
    try:
        with urlopen(STATUS, timeout=5) as response:
            if require_http_200 and response.status != 200:
                raise ValueError('watcher /status did not return HTTP 200')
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


# Andrew 2026-12-03: "implement B2 and B3 as a dry run and gurantee A4 as a finalized check"
def watcher_ready(previous_pids, *, require_listener=False):
    try:
        heartbeat = ov.STATE / '_alive.json'
        if time.time() - heartbeat.stat().st_mtime > 30:
            return False
        state = lane_state(require_http_200=True) if require_listener else lane_state()
        pid = state['pid']
        if type(pid) is not int or pid <= 0 or pid in previous_pids:
            return False
        if require_listener:
            listeners = run(['powershell.exe', '-NoProfile', '-Command', LISTENER_QUERY], timeout=5)
            return listeners.split() == ['127.0.0.1', str(pid)]
        return True
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return False


def shell_rollback_panes(active):
    panes = starter.resolve_shell_panes(starter.pane_list())
    if active.get('provider') and active.get('pane') != panes['Overseer']:
        raise RuntimeError('active Overseer pane conflicts with the Overseer label')
    return panes


def attach_command():
    attach = subprocess.list2cmdline([str(ov.HERDR), 'session', 'attach', 'gan-ecc'])
    return f'cmd.exe /d /c title Gan_Herd & {attach}'


def guide_directory(label, pane, shell_pid):
    import msvcrt

    deadline = time.monotonic() + GUIDE_SECONDS
    print(f'Guided Explorer recovery for {label} ({pane}), PowerShell PID {shell_pid}.\n'
          'In the existing Herdr window, inspect that pane and take sole control of its input.\n'
          'If you can safely discard any pending edit, use your known PowerShell cancel-line binding. '
          'Avoid submitting hidden input.\n'
          'Once a bare primary PowerShell prompt is visible, stop typing there and return to this console.\n'
          f'Press R here to recheck or C to cancel within {GUIDE_SECONDS} seconds. '
          'Keep Directory input untouched until restart finishes.', flush=True)
    try:
        while time.monotonic() < deadline:
            if msvcrt.kbhit():
                key = msvcrt.getwch().lower()
                if key in ('\x00', '\xe0'):
                    msvcrt.getwch()  # Consume the second code of a function or arrow key.
                elif key == 'r':
                    return
                elif key == 'c':
                    break
            time.sleep(.1)
        else:
            raise RuntimeError('guided Explorer recovery timed out before the operator requested a recheck')
    except KeyboardInterrupt:
        pass
    raise RuntimeError('guided Explorer recovery cancelled by operator')


def describe_dry_run(args, shell_panes=None):
    mode = watcher_host.pane_mode()
    guided = getattr(args, 'guided_explorer', False)
    show = starter.show_command
    herdr = starter.herdr_command
    print(f"Restart plan ({mode}; runtime IDs shown as placeholders)")
    if getattr(args, 'from_restart_cmd', False):
        show("Gan_Herd_restart.cmd delegates to Python", [str(PYTHON), str(starter.WATCHER / 'restart_gan.py'), '%*'])
        print("The wrapper saves and propagates Python's exit code, pausing only when invoked without arguments.")
    if guided:
        print("With --guided-explorer, require an interactive Windows restart console before live restart.")

    def overseer_command(label, *argv):
        show(label, [str(ov.HERDR), '--session', starter.SESSION, 'pane', *argv], timeout=10)

    cim = ['powershell.exe', '-NoProfile', '-Command', PROCESS_QUERY]
    pane = shell_panes['Overseer'] if shell_panes is not None else '<Overseer id>'
    visible = ('read', '--source', 'visible', pane)
    cache_branch = 'selected' if args.cache else 'only with --cache'
    print(f"Read _alive.json and GET {STATUS} (HTTP timeout 5 s). Require all five lanes, each with "
          "busy and current_job. Missing or invalid state, or an unavailable endpoint, fails the check.")
    if shell_panes is not None:
        print("The preview reads pane identities and lane state. Return 2 for busy lanes or 0 for idle lanes.")
    else:
        print("The preview itself performs only this lane read and returns 2 for busy lanes or 0 for idle lanes.")
    show("Discover process identities", cim, timeout=45)
    if shell_panes is not None:
        print("Read overseer-active.json for the provider and pane. Read checks/runs/_lock/pid if present and require digits.")
    else:
        print("Read overseer-active.json for the provider and pane. Resolve the pane from active state, "
              "overseer-panes.json auto, then w1:p1. Read checks/runs/_lock/pid if present and require digits.")
    print("Identify local universal Python processes and cache cmd.exe launchers by command line and window title.")
    show("Discovery cache ping", starter.CACHE_PING, timeout=20)
    print("A ping failure or subprocess error marks cache unavailable.")
    print("For busy lanes, refuse unless --force is passed and confirmation is exactly yes after trimming whitespace.")
    print("Require heartbeat age at most 30 s and exactly one matching universal PID from process discovery.")
    if shell_panes is not None:
        show("Resolve rollback panes before stopping processes", herdr('pane', 'list'), timeout=15)
        print("Require one Directory or legacy Watcher, one Overview and one Overseer with distinct IDs. "
              "Refuse unreadable or ambiguous identities or disagreement with the active Overseer pane.")
        show("Check the Watcher foreground before teardown",
             herdr('pane', 'process-info', '--pane', shell_panes['Watcher']), timeout=15)
    overseer_command("If a provider is active, read its prompt and require an empty chat input", *visible)
    print("Repeat the heartbeat and /status lane read immediately before any stop. Refuse if the busy-job list changed.")
    print("All restart polls below allow 25 s and sleep 0.5 s after a false predicate. A timed-out wait "
          "or a handled error reports the failed step and returns 1.")
    show("Stop checks watcher when the lock PID is alive and matches checks/watch.sh",
         [BASH, '-c', STOP_CHECKS, '_', '<checks PID>'], timeout=45)
    print("The Bash command sends TERM, then checks for exit up to 40 times with 0.25 s sleeps. "
          "Refuse an unverified PID or an unsuccessful TERM or exit wait.")
    print("Skip universal children whose parent is already in the universal process set.")
    show("Before each top-level kill, repeat CIM and require identical command line for the PID", cim, timeout=45)
    show("Stop verified universal process tree", ['taskkill.exe', '/PID', '<universal PID>', '/T', '/F'], timeout=45)
    print("Wait for watchers exit by repeating CIM until none of the original watcher PIDs remain.")
    overseer_command("If a provider is active, capture chat", 'read', '--source', 'recent', '--lines',
                     str(switch.HANDOFF_LINES), pane)
    print("Save the captured tail to watcher/state/overseer-switch.md. Read or write failure aborts before close.")
    overseer_command("Close active Claude", 'run', pane, '/exit')
    overseer_command("Close active Codex", 'send-keys', pane, 'ctrl+d')
    print("If a provider was active, wait for Overseer chat exit by reading overseer-active.json until it has no provider.")
    overseer_command("If a provider was active, wait for old Overseer launcher standby (or Q to leave standby:)", *visible)
    overseer_command("Read Overseer prompt to detect old launcher standby", *visible)
    overseer_command("Exit old launcher if standby is visible", 'run', pane, 'q')
    show("Wait for Overseer shell prompt (starter.idle)", herdr('pane', *visible), timeout=15)
    if shell_panes is not None:
        print("Require a readable Overseer pane with empty output or a bare last shell-prompt line. "
              "The active-chat guard uses the resolved Overseer ID.")
    else:
        print("The starter idle check uses empty output or a bare last shell-prompt line, with the historical "
              "Overseer ID protected by the active-chat guard.")
    print(f"Cache restart branch ({cache_branch}). Refuse if the cache answers but no local launcher was verified.")
    show("Stop each verified cache launcher", ['taskkill.exe', '/PID', '<cache PID>', '/T', '/F'], timeout=45)
    show("If launchers were stopped, wait until cache stops answering", starter.CACHE_PING, timeout=20)
    starter.describe_cache()
    print("Abort if cache still does not answer.")
    show("Best-effort CLI update with idle checks", starter.UPDATE, timeout=350)
    print("On updater error or nonzero exit, print a warning and continue.")
    show("Sync harness", starter.SYNC, timeout=45)
    print("Abort on sync failure.")
    if shell_panes is not None:
        target = shell_panes['Watcher']
        show("Recheck rollback pane identities", herdr('pane', 'list'), timeout=15)
        show("Recheck Watcher foreground",
             herdr('pane', 'process-info', '--pane', target), timeout=15)
        overseer_command("Quit only a confirmed foreground Explorer", 'send-keys', target, 'ctrl+c')
        print("After quitting Explorer, wait for the Watcher shell to own the foreground again.")
        show("Before pane starter, wait for Watcher shell prompt",
             herdr('pane', 'read', '--source', 'visible', target), timeout=15)
    print("Call start_gan_panes.main() in process:")
    readiness = (f"Watcher ready: new PID (positive integer) in _alive.json (age <= 30 s) and "
                 f"GET {STATUS} (HTTP timeout 5 s) with all lanes. Retry on invalid or unavailable state."
                 if mode == 'explorer' else None)
    starter.describe(mode, watcher_readiness=readiness, shell_panes=shell_panes,
                     guide_seconds=GUIDE_SECONDS if guided else None)
    print("Abort restart if the pane starter fails, and include its component and cause in SUMMARY.")
    if mode == 'explorer':
        labels = ('Overview', 'Overseer')
        print("Reuse Overview and Overseer IDs from the pane starter. Abort on a missing ID.")
    else:
        labels = ('Watcher', 'Overview', 'Overseer')
    for target, label, _ in starter.pane_commands(mode, shell_panes):
        if label in labels:
            show(f"Wait for {label} to leave the shell prompt",
                 herdr('pane', 'read', '--source', 'visible', target if mode == 'shell' else f'<{label} id>'),
                 timeout=15)
    overseer_command("Wait for fresh Overseer launcher standby (or Q to leave standby:)", *visible)
    overseer_command("Reopen chat", 'send-keys', pane, 'enter')
    print("Wait for fresh Overseer chat by reading overseer-active.json until it reports a provider"
          + (" in the resolved Overseer pane." if shell_panes is not None else "."))
    if shell_panes is not None:
        print(f"Watcher ready: new PID in _alive.json (age <= 30 s), HTTP 200 from {STATUS} with "
              "all five lanes (HTTP timeout 5 s), and exactly one listener at 127.0.0.1:8765 owned by that PID.")
        show("Read port 8765 listeners", ['powershell.exe', '-NoProfile', '-Command', LISTENER_QUERY], timeout=5)
    show("Repeat CIM to check for an attached gan-ecc herdr client", cim, timeout=45)
    print("If attached, print status and keep the existing window.")
    print(f"Attach in a new console only if detached: {attach_command()}")
    print("Return 0 after all restart steps succeed.")


class Machine:
    explorer_guide = None

    def __init__(self):
        self.mode = watcher_host.pane_mode()
        self.rows = processes()
        self.active = ov.read_state('overseer-active')
        self.pane = (self.active.get('pane') or ov.read_state('overseer-panes').get('auto', 'w1:p1')
                     if self.mode == 'explorer' else None)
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
        print(f"Overseer: pane {self.pane or 'resolved at preflight'}, provider {self.active.get('provider') or 'standby'}")
        if self.active.get('provider') and self.pane is not None:
            print(f"  Would capture: herdr --session gan-ecc pane read --source recent --lines {switch.HANDOFF_LINES} {self.pane}")
            ending = 'run ' + self.pane + ' /exit' if self.active['provider'] == 'claude' else 'send-keys ' + self.pane + ' ctrl+d'
            print('  Would close: herdr --session gan-ecc pane ' + ending + '; then q at launcher standby')
        print(f'  Would sync: "{PYTHON}" "{starter.WATCHER / "sync_overseer_harness.py"}"')
        print('  Would attempt Claude Code then Codex updates after closing the panes, if idle and detached.')
        print(f'  Would start: start_gan_panes.main() from {starter.WATCHER / "start_gan_panes.py"}')
        if self.mode == 'explorer':
            for pane, label, command in starter.pane_commands(self.mode):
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
        if self.mode == 'shell':
            self.shell_panes = shell_rollback_panes(self.active)
            self.pane = self.shell_panes['Overseer']
            starter.watcher_pane_state(self.shell_panes['Watcher'])
            for pane, label, command in starter.pane_commands(self.mode, self.shell_panes):
                print(f'    Empty {label} {pane}: {command}')
        if self.active.get('provider'):
            visible = ov.herdr('read', '--source', 'visible', self.pane)
            if not ov.empty_prompt(visible, self.active['provider']):
                raise RuntimeError('Overseer must be at an empty prompt; finish or clear its message')

    def stop_watchers(self):
        if self.checks_pid:
            run([BASH, '-c', STOP_CHECKS, '_', self.checks_pid], cwd=REPO)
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
        if self.mode == 'shell':
            wait_until(lambda: starter.idle(self.pane, 'Overseer', strict=True), 'Overseer shell prompt')
        else:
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
            subprocess.run(starter.UPDATE,
                           timeout=350, creationflags=starter.NO_WINDOW, check=True)
        except (OSError, subprocess.SubprocessError) as error:
            print(f'CLI updater unavailable; continuing restart ({type(error).__name__})')
        try:
            print(run(starter.SYNC).strip())
        except subprocess.CalledProcessError as error:
            detail = (error.stderr or '').strip()
            raise RuntimeError(f'Overseer harness sync failed: {detail or error}') from error

    def start(self):
        previous_pids = {p['ProcessId'] for p in self.universal}
        if self.mode == 'explorer':

            def wait_for_watcher():
                wait_until(lambda: watcher_ready(previous_pids), 'fresh watcher heartbeat and /status')

            resolved_panes = {}
            guided = {'explorer_guide': self.explorer_guide} if self.explorer_guide else {}
            starter.main(watcher_readiness=wait_for_watcher, resolved_panes=resolved_panes,
                         raise_on_failure=True, **guided)
            readiness = [(resolved_panes.get(label), label) for label in ('Overview', 'Overseer')]
        else:
            if starter.resolve_shell_panes(starter.pane_list()) != self.shell_panes:
                raise RuntimeError('rollback pane identities changed')
            target = self.shell_panes['Watcher']
            if starter.watcher_pane_state(target) == 'explorer':
                ov.herdr('send-keys', target, 'ctrl+c')
                wait_until(lambda: starter.watcher_pane_state(target) == 'shell', 'Explorer exits to shell')
            wait_until(lambda: starter.idle(target, 'Watcher', strict=True), 'Watcher shell prompt')
            starter.main(shell_panes=self.shell_panes, raise_on_failure=True)
            readiness = [(pane, label) for label, pane in self.shell_panes.items()]
        for pane, label in readiness:
            if pane is None:
                raise RuntimeError(f'no pane is labelled {label}')
            if self.mode == 'shell':
                wait_until(lambda: not starter.idle(pane, label, strict=True), f'{label} leaves shell prompt')
            else:
                wait_until(lambda: not starter.idle(pane), f'{label} leaves shell prompt')
        wait_until(lambda: 'or Q to leave standby:' in ov.herdr('read', '--source', 'visible', self.pane),
                   'fresh Overseer launcher')
        ov.herdr('send-keys', self.pane, 'enter')

        def chat_ready():
            active = ov.read_state('overseer-active')
            return bool(active.get('provider')) and (self.mode == 'explorer' or active.get('pane') == self.pane)

        wait_until(chat_ready, 'fresh Overseer chat')
        if self.mode == 'shell':
            wait_until(lambda: watcher_ready(previous_pids, require_listener=True),
                       'fresh watcher heartbeat, /status and sole listener')
        if window_attached(processes()):
            print('Existing gan-ecc window attached; no second window.')
        else:
            subprocess.Popen(attach_command(),
                             creationflags=subprocess.CREATE_NEW_CONSOLE)


def restart(args, machine_factory=None, read_lanes=lane_state, answer=input):
    step = 'lane safety check'
    try:
        guided = getattr(args, 'guided_explorer', False)
        if guided:
            step = 'guided Explorer preflight'
            if watcher_host.pane_mode() != 'explorer':
                raise RuntimeError('--guided-explorer requires GAN_WATCHER_PANE=explorer')
            if not args.dry_run and (sys.platform != 'win32' or not sys.stdin.isatty() or not sys.stdout.isatty()):
                raise RuntimeError('--guided-explorer requires an interactive Windows restart console')
            step = 'lane safety check'
        if args.dry_run and machine_factory is None:
            shell_panes = None
            if watcher_host.pane_mode() == 'shell':
                step = 'rollback pane preflight'
                shell_panes = shell_rollback_panes(ov.read_state('overseer-active'))
            describe_dry_run(args, shell_panes)
            step = 'lane safety check'
            busy = busy_jobs(read_lanes())
            print('SUMMARY: DRY RUN; ' + ('REFUSED busy lanes: ' + '; '.join(busy) if busy else 'nothing stopped'))
            return 2 if busy else 0
        state = read_lanes()
        busy = busy_jobs(state)
        if busy:
            print('Running jobs: ' + '; '.join(busy))
        machine = (machine_factory or Machine)()
        if guided:
            machine.explorer_guide = guide_directory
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
        step = 'restart preflight'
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
    parser.add_argument('--guided-explorer', action='store_true',
                        help='offer one interactive Directory prompt recheck when a stale Explorer footer obscures PowerShell')
    parser.add_argument('--from-restart-cmd', action='store_true', help=argparse.SUPPRESS)
    return restart(parser.parse_args())


if __name__ == '__main__':
    sys.exit(main())
