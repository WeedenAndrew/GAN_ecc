"""Best-effort updates for the two standalone Windows CLIs used by Gan_Herd."""
import argparse
from datetime import datetime
import os
from pathlib import Path
import re
import subprocess
import time

import restart_gan
import start_gan_panes as starter

LOG = starter.WATCHER / 'state' / 'cli-update.log'
UPDATE_TIMEOUT = 120
PROBE_ERRORS = (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError)


def installed_clis():
    # Use the verified standalone installs even if a different codex shim precedes them on PATH.
    return (
        ('Claude Code', Path.home() / '.local/bin/claude.exe'),
        ('Codex', Path(os.environ['LOCALAPPDATA']) / 'Programs/OpenAI/Codex/bin/codex.exe'),
    )


def skip_reason():
    try:
        busy = restart_gan.busy_jobs(restart_gan.lane_state(heartbeat_fallback=True))
        if busy:
            return 'lane busy (' + ', '.join(busy) + ')'
        rows = restart_gan.processes(timeout=10)
        if restart_gan.window_attached(rows):
            return 'gan-ecc window already attached'
        for row in rows:
            name = row['Name'].lower()
            if re.fullmatch(r'(?:claude|codex)(?:-[\w.-]+)?(?:\.exe)?', name):
                return f'{name} process running'
    except PROBE_ERRORS as error:
        return f'idle state unavailable ({type(error).__name__})'
    return None


def version(executable):
    try:
        result = subprocess.run([str(executable), '--version'], stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, encoding='utf-8', errors='replace',
                                timeout=5, creationflags=starter.NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return 'unavailable'
    return ' '.join(result.stdout.split())[:120] if result.returncode == 0 and result.stdout.strip() else 'unavailable'


def update(executable):
    try:
        result = subprocess.run([str(executable), 'update'], stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                timeout=UPDATE_TIMEOUT, creationflags=starter.NO_WINDOW)
        return f'failed (exit {result.returncode})' if result.returncode else 'ok'
    except subprocess.TimeoutExpired:
        return f'timeout ({UPDATE_TIMEOUT} s)'
    except OSError as error:
        return f'failed ({type(error).__name__}: {error})'


def record(name, before, after, result, elapsed):
    message = f'{name} before={before} after={after} result={result} seconds={elapsed:.2f}'
    line = f'{datetime.now().astimezone().isoformat(timespec="seconds")} {message}\n'
    try:
        LOG.parent.mkdir(exist_ok=True)
        with LOG.open('a', encoding='utf-8') as log:
            log.write(line)
    except OSError as error:
        print(f'CLI update log unavailable ({error}): {message}', flush=True)


def notify(summary):
    try:
        if starter.herdr('pane', 'list', timeout=3).returncode == 0:
            starter.notify('Gan_Herd CLI updates', summary)
    except (OSError, subprocess.SubprocessError):
        pass


def run(dry_run=False):
    reason = skip_reason()
    if dry_run and reason:
        print(f'skipped: {reason}')
        return

    outcomes = []
    for name, executable in installed_clis():
        started = time.monotonic()
        before = after = '-'
        if reason:
            result = f'skipped: {reason}'
        elif dry_run:
            print(f'{name}: "{executable}" --version, update (timeout {UPDATE_TIMEOUT} s), --version')
            continue
        else:
            before = version(executable)
            # Recheck after the version probe and before each update can replace a binary.
            reason = skip_reason()
            if reason:
                result = f'skipped: {reason}'
            elif before == 'unavailable':
                result = 'skipped: standalone version unavailable'
            else:
                result = update(executable)
                after = version(executable)
        record(name, before, after, result, time.monotonic() - started)
        outcomes.append(f'{name}: {result}')
    if outcomes:
        notify('\n'.join(outcomes))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true')
    run(parser.parse_args().dry_run)
