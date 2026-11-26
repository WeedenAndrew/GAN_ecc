"""Chunk a large plan or spec into a single-pointer implementation queue.

/grill-me calls this when an approved plan is too large to hand to one round.
The plan is cut at its headings into chunks no larger than a budget, each chunk
is stored in the custom_Database cache (with a durable copy on disk, since cache
entries expire), and one pointer says which chunk is next. Only the chunk under
the pointer is ever printed, so an agent reads one piece at a time.

The queue always ends with an overview item. It cannot be skipped: `complete`
is refused until every chunk is done and an overview run over the whole
implementation has been recorded with exit code 0.

Usage (from harness/):
  plan_queue.py split PLAN.md --name NAME [--budget 6000]
  plan_queue.py status NAME
  plan_queue.py next NAME            print the chunk under the pointer (or the overview brief)
  plan_queue.py done NAME CHUNK_ID   mark the pointed chunk done and advance
  plan_queue.py overview NAME        print the overview brief: every chunk's title and done-when lines
  plan_queue.py complete NAME --evidence LOG --exit CODE
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE / 'plan-queues'
NS = 'gan-plan-chunks'
TTL = 604800
BUDGET = 6000
DONE_WHEN = re.compile(r'(?i)\b(done[- ]when|done when|acceptance|checkable)\b')

sys.path.insert(0, str(HERE.parents[1] / 'custom_Database' / 'tools'))
try:
    import cache_helper as cache
except ImportError:
    cache = None


def _cache(method, *args):
    """The cache is an optimisation: any failure falls back to the disk copy."""
    if cache is None:
        return None
    token = cache.CALL_TIMEOUT.set(2.0)
    try:
        return getattr(cache, method)(*args)
    except Exception:
        return None
    finally:
        cache.CALL_TIMEOUT.reset(token)


def _sections(text, level):
    """Split text at headings of exactly this level; the preamble is its own piece."""
    mark = '#' * level + ' '
    parts, cur = [], []
    for line in text.splitlines(keepends=True):
        if line.startswith(mark) and cur:
            parts.append(''.join(cur))
            cur = []
        cur.append(line)
    if cur:
        parts.append(''.join(cur))
    return [p for p in parts if p.strip()]


def _paragraphs(text, budget):
    out, cur = [], ''
    for para in re.split(r'(\n\s*\n)', text):
        if cur and len(cur) + len(para) > budget:
            out.append(cur)
            cur = ''
        cur += para
    if cur.strip():
        out.append(cur)
    # a single paragraph longer than the budget is cut by lines, then hard-cut
    final = []
    for piece in out:
        while len(piece) > budget:
            cut = piece.rfind('\n', 0, budget)
            cut = cut if cut > 0 else budget
            final.append(piece[:cut])
            piece = piece[cut:]
        if piece.strip():
            final.append(piece)
    return final


def _heading(piece):
    first = piece.lstrip().splitlines()[0] if piece.strip() else ''
    return first.lstrip('#').strip() if first.startswith('#') else ''


def chunk(text, budget=BUDGET):
    """Return [(title, text)], each text <= budget, cut at ##, then ###, then paragraphs.

    A piece cut below its ## heading carries that heading as a context line, so
    every chunk says which part of the plan it belongs to.
    """
    if budget < 200:
        raise ValueError('budget must be at least 200 characters')
    out = []
    for sec in _sections(text, 2):
        if len(sec) <= budget:
            out.append((_heading(sec) or 'Preamble', sec))
            continue
        top = _heading(sec)
        ctx = f'(part of: {top})\n\n' if top else ''
        room = budget - len(ctx)
        for sub in _sections(sec, 3):
            pieces = [sub] if len(sub) <= room else _paragraphs(sub, room)
            for i, p in enumerate(pieces):
                title = _heading(sub) or top or 'Preamble'
                if len(pieces) > 1:
                    title += f' ({i + 1}/{len(pieces)})'
                body = p if p.lstrip().startswith('## ') else ctx + p
                out.append((title, body))
    return out


def _dir(name):
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]*', name):
        raise ValueError('queue name must be lowercase letters, digits and hyphens')
    return ROOT / name


def _load(name):
    q = _dir(name) / 'queue.json'
    if not q.is_file():
        raise SystemExit(f'no queue named {name} (run split first)')
    return json.loads(q.read_text(encoding='utf-8'))


def _save(name, state):
    q = _dir(name) / 'queue.json'
    tmp = q.with_suffix('.tmp')
    tmp.write_text(json.dumps(state, indent=2) + '\n', encoding='utf-8')
    tmp.replace(q)


def _chunk_text(name, state, item):
    """The cache first, then the disk copy; the sha must match either way."""
    key = f"{state['plan_sha']}:{item['id']}"
    got = _cache('get', NS, key, 'gan-plan')
    text = got.get('v') if isinstance(got, dict) else None
    if not isinstance(text, str) or hashlib.sha256(text.encode()).hexdigest() != item['sha']:
        text = (_dir(name) / 'chunks' / f"{item['id']}.md").read_text(encoding='utf-8')
        if hashlib.sha256(text.encode()).hexdigest() != item['sha']:
            raise SystemExit(f"chunk {item['id']} does not match its recorded sha; re-split the plan")
        _cache('put', NS, key, text, TTL)
    return text


def split(plan, name, budget=BUDGET):
    text = Path(plan).read_text(encoding='utf-8')
    d = _dir(name)
    if (d / 'queue.json').exists():
        raise SystemExit(f'queue {name} already exists; pick a new name (queues are never overwritten)')
    (d / 'chunks').mkdir(parents=True)
    plan_sha = hashlib.sha256(text.encode()).hexdigest()
    items, cached = [], 0
    for i, (title, body) in enumerate(chunk(text, budget), 1):
        cid = f'c{i:02d}'
        (d / 'chunks' / f'{cid}.md').write_text(body, encoding='utf-8')
        # counted only when the cache gives the exact text back (a put's return value is not proof)
        _cache('put', NS, f'{plan_sha}:{cid}', body, TTL)
        got = _cache('get', NS, f'{plan_sha}:{cid}', 'gan-plan')
        if isinstance(got, dict) and got.get('v') == body:
            cached += 1
        done_when = [l.strip() for l in body.splitlines() if DONE_WHEN.search(l)]
        items.append({'id': cid, 'title': title, 'chars': len(body),
                      'sha': hashlib.sha256(body.encode()).hexdigest(),
                      'done_when': done_when, 'status': 'pending'})
    state = {'name': name, 'plan': str(Path(plan).resolve()), 'plan_sha': plan_sha,
             'budget': budget, 'pointer': 0, 'items': items,
             'overview': {'status': 'pending', 'evidence': None, 'exit': None}}
    _save(name, state)
    return state, cached


def status(state):
    n = len(state['items'])
    done = sum(i['status'] == 'done' for i in state['items'])
    p = state['pointer']
    at = state['items'][p]['id'] if p < n else 'overview'
    return f"{state['name']}: {done}/{n} chunks done; pointer at {at}; overview {state['overview']['status']}"


def overview_brief(state):
    lines = [f"# Overview run for {state['name']}",
             '',
             'Check the WHOLE implementation against the whole plan, not one chunk:',
             f"- plan: {state['plan']} (sha {state['plan_sha'][:12]})",
             '- run every test and example the chunks produced, together, in one run',
             '- check the seams between chunks: names, signatures and data passed from one to the next',
             '- confirm nothing in the plan was left unbuilt and nothing outside it was added',
             '', '## Chunks and their done-when lines', '']
    for it in state['items']:
        lines.append(f"- {it['id']} {it['title']} [{it['status']}]")
        lines.extend(f'  - {d}' for d in it['done_when'])
    return '\n'.join(lines) + '\n'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('split'); s.add_argument('plan'); s.add_argument('--name', required=True)
    s.add_argument('--budget', type=int, default=BUDGET)
    for c in ('status', 'next', 'overview'):
        sub.add_parser(c).add_argument('name')
    d = sub.add_parser('done'); d.add_argument('name'); d.add_argument('chunk')
    c = sub.add_parser('complete'); c.add_argument('name')
    c.add_argument('--evidence', required=True); c.add_argument('--exit', type=int, required=True)
    a = ap.parse_args(argv)

    if a.cmd == 'split':
        state, cached = split(a.plan, a.name, a.budget)
        print(f"split {len(state['items'])} chunks (budget {a.budget} chars); "
              f"{cached} read back from the cache, all on disk at {_dir(a.name)}"
              + ('' if cache is not None else ' (cache_helper not importable)'))
        print(status(state))
        return 0
    state = _load(a.name)
    n, p = len(state['items']), state['pointer']
    if a.cmd == 'status':
        print(status(state))
    elif a.cmd == 'next':
        if p < n:
            it = state['items'][p]
            print(f"# {it['id']} of {n}: {it['title']}\n")
            print(_chunk_text(a.name, state, it), end='')
        elif state['overview']['status'] != 'done':
            print(overview_brief(state), end='')
        else:
            print(f"{state['name']} is complete")
    elif a.cmd == 'done':
        if p >= n:
            raise SystemExit('every chunk is done; the overview run is next (plan_queue.py overview)')
        if a.chunk != state['items'][p]['id']:
            raise SystemExit(f"the pointer is at {state['items'][p]['id']}, not {a.chunk}: "
                             'chunks are done in order, one at a time')
        state['items'][p]['status'] = 'done'
        state['pointer'] = p + 1
        _save(a.name, state)
        print(status(state))
    elif a.cmd == 'overview':
        print(overview_brief(state), end='')
    elif a.cmd == 'complete':
        if p < n:
            raise SystemExit(f"{n - p} chunk(s) still pending; the overview runs only after the last one")
        ev = Path(a.evidence)
        if not ev.is_file() or not ev.read_text(encoding='utf-8', errors='replace').strip():
            raise SystemExit('the overview evidence must be the non-empty log of the overview run')
        if a.exit != 0:
            state['overview'].update(status='failed', evidence=str(ev.resolve()), exit=a.exit)
            _save(a.name, state)
            raise SystemExit(f'overview run exited {a.exit}: the queue stays open until it passes')
        state['overview'].update(status='done', evidence=str(ev.resolve()), exit=0)
        _save(a.name, state)
        print(status(state))
    return 0


if __name__ == '__main__':
    sys.exit(main())
