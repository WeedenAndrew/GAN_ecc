"""Serialized command line adapter for the unchanged queue core."""
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import uuid
from datetime import datetime, timezone

import queue_core as core


def cache_for(question):
    if os.environ.get('RESEARCH_CACHE', '1') == '0':
        return None
    try:
        import research_cache_mcp as research_cache
        if research_cache.scope(question.read_text(encoding='utf-8')) and research_cache.cache.ping():
            return research_cache.cache
    except (ImportError, OSError, ValueError):
        pass
    return None


def now():
    return datetime.now(timezone.utc)


@contextlib.contextmanager
def locked(path):
    import msvcrt
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'a+b') as stream:
        if stream.tell() == 0:
            stream.write(b'0')
            stream.flush()
        stream.seek(0)
        msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
        try:
            yield
        finally:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


def archive(path):
    if path.exists():
        target = path.parent / '_to_delete'
        target.mkdir(exist_ok=True)
        path.rename(target / (path.name + '-' + uuid.uuid4().hex))


def alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    return subprocess.run([r'C:\Program Files\Git\bin\bash.exe', '-c',
                           'kill -0 "$1" 2>/dev/null', 'queue', str(pid)],
                          timeout=10).returncode == 0


def start(registry, question, out, pid, fresh=False):
    key = core.request_key(str(question))
    owner = uuid.uuid4().hex
    active = registry.parent / '_active' / key
    active.parent.mkdir(parents=True, exist_ok=True)
    with locked(registry.with_suffix('.lock')):
        if active.exists():
            state = json.loads((active / 'owner.json').read_text(encoding='utf-8'))
            if alive(state['pid']):
                core.heartbeat(str(registry), key, state['owner'], now())
                core.record(str(registry), key, owner, now(), 'dropped',
                            question=str(question), run_folder=str(out), live_run=state['run_folder'])
                print('duplicate in progress: ' + state['run_folder'])
                return 6
            core.release(str(registry), key, state['owner'], now(), 'interrupted')
            archive(active)
        result = core.decide(str(registry), key, now(), fresh=fresh)
        cache = cache_for(question)
        if cache and not fresh:
            try:
                cached = cache.get('research-runs', key, 'research')
                if cached:
                    entry = cached['v']
                    age = (now() - datetime.fromisoformat(entry['finished'])).total_seconds()
                    if 0 <= age < 604800:
                        result = dict(entry, action='serve')
            except (OSError, ValueError, KeyError, TypeError):
                pass
        if result['action'] == 'serve':
            source = Path(result['map_path'])
            if source.is_file() and hashlib.sha256(source.read_bytes()).hexdigest() == result['map_sha256']:
                out.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, out / 'map.md')
                (out / 'served.md').write_text(
                    'Served from ' + result['run_folder'] + '\nFinished: ' + result['finished'] +
                    '\nMap: ' + str(source) + '\nSHA256: ' + result['map_sha256'] + '\n', encoding='utf-8')
                core.record(str(registry), key, owner, now(), 'served', question=str(question),
                            run_folder=str(out), map_path=str(source), map_sha256=result['map_sha256'])
                print('served: ' + str(source))
                return 10
        # Claims left by an older adapter retain the core's heartbeat lease.
        if not core.claim(str(registry), key, owner, str(out), now()):
            core.record(str(registry), key, owner, now(), 'dropped', question=str(question), run_folder=str(out))
            return 6
        active.mkdir()
        state = dict(key=key, owner=owner, pid=pid, question=str(question), run_folder=str(out))
        (active / 'owner.json').write_text(json.dumps(state), encoding='utf-8')
        out.mkdir(parents=True, exist_ok=True)
        (out / 'queue.json').write_text(json.dumps(state), encoding='utf-8')
    return 0


def finish(registry, out, outcome):
    state = json.loads((out / 'queue.json').read_text(encoding='utf-8'))
    with locked(registry.with_suffix('.lock')):
        fields = {}
        path = out / 'map.md'
        if outcome == 'map':
            fields = dict(map_path=str(path), map_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        core.release(str(registry), state['key'], state['owner'], now(), outcome, **fields)
        archive(registry.parent / '_active' / state['key'])
    cache = cache_for(Path(state['question']))
    if cache and outcome == 'map':
        try:
            from research_cache_mcp import production_cost
            cache.put('research-runs', state['key'], dict(fields, key=state['key'],
                      run_folder=str(out), finished=now().isoformat()), 604800,
                      production_cost(out))
        except (OSError, ValueError):
            pass


def main():
    p = argparse.ArgumentParser()
    p.add_argument('action', choices=['start', 'finish', 'heartbeat', 'key'])
    p.add_argument('--registry', type=Path)
    p.add_argument('--question', type=Path)
    p.add_argument('--out', type=Path)
    p.add_argument('--pid', type=int)
    p.add_argument('--fresh', action='store_true')
    p.add_argument('--outcome', default='failed')
    a = p.parse_args()
    if a.action == 'key':
        print(core.request_key(str(a.question)))
    elif a.action == 'start':
        return start(a.registry, a.question, a.out, a.pid, a.fresh)
    elif a.action == 'finish':
        finish(a.registry, a.out, a.outcome)
    else:
        state = json.loads((a.out / 'queue.json').read_text(encoding='utf-8'))
        with locked(a.registry.with_suffix('.lock')):
            core.heartbeat(str(a.registry), state['key'], state['owner'], now())
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
