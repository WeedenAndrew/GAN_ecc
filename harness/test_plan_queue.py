import hashlib
import json

import pytest

import plan_queue as pq

PLAN = """# Big plan

Intro line.

## Part A

Build the parser. Done when: parse('1') returns 1.

## Part B

### B1

""" + ("word " * 400) + """

Done when: B1 tests pass.

### B2

Short. Acceptance: B2 returns ok.

## Part C

Wire A to B. Done when: the end-to-end example passes.
"""


@pytest.fixture
def q(tmp_path, monkeypatch):
    monkeypatch.setattr(pq, 'ROOT', tmp_path / 'queues')
    monkeypatch.setattr(pq, 'cache', None)          # disk path only; the cache is optional
    plan = tmp_path / 'plan.md'
    plan.write_text(PLAN, encoding='utf-8')
    return plan


def test_chunks_respect_budget_and_keep_context():
    parts = pq.chunk(PLAN, budget=1000)
    assert all(len(t) <= 1000 for _, t in parts)
    assert ''.join(t for _, t in parts).count('Done when') == 3
    b1 = [t for title, t in parts if title.startswith('B1')]
    assert b1 and all(t.startswith('(part of: Part B)') for t in b1)


def test_small_plan_is_one_chunk_per_section():
    parts = pq.chunk('## A\nx\n## B\ny\n', budget=1000)
    assert [t for t, _ in parts] == ['A', 'B']


def test_budget_floor():
    with pytest.raises(ValueError):
        pq.chunk(PLAN, budget=50)


def test_single_pointer_in_order_then_overview(q, capsys):
    assert pq.main(['split', str(q), '--name', 'big', '--budget', '1000']) == 0
    state = pq._load('big')
    ids = [i['id'] for i in state['items']]
    assert len(ids) >= 4
    capsys.readouterr()
    pq.main(['next', 'big'])
    assert capsys.readouterr().out.startswith(f'# {ids[0]} of {len(ids)}')
    with pytest.raises(SystemExit, match='pointer is at'):
        pq.main(['done', 'big', ids[1]])               # out of order is refused
    for cid in ids:
        pq.main(['done', 'big', cid])
    with pytest.raises(SystemExit, match='overview run is next'):
        pq.main(['done', 'big', ids[-1]])
    capsys.readouterr()
    pq.main(['next', 'big'])                          # after the last chunk: the overview brief
    out = capsys.readouterr().out
    assert out.startswith('# Overview run for big') and 'WHOLE implementation' in out
    assert 'parse' in out and 'B2 returns ok' in out   # every chunk's done-when line is listed


def test_complete_needs_all_chunks_and_a_passing_overview(q, tmp_path):
    pq.main(['split', str(q), '--name', 'big2'])
    log = tmp_path / 'overview.log'
    log.write_text('all 12 tests passed\n', encoding='utf-8')
    with pytest.raises(SystemExit, match='still pending'):
        pq.main(['complete', 'big2', '--evidence', str(log), '--exit', '0'])
    for it in pq._load('big2')['items']:
        pq.main(['done', 'big2', it['id']])
    with pytest.raises(SystemExit, match='exited 1'):
        pq.main(['complete', 'big2', '--evidence', str(log), '--exit', '1'])
    assert pq._load('big2')['overview']['status'] == 'failed'
    empty = tmp_path / 'empty.log'; empty.write_text('', encoding='utf-8')
    with pytest.raises(SystemExit, match='non-empty log'):
        pq.main(['complete', 'big2', '--evidence', str(empty), '--exit', '0'])
    pq.main(['complete', 'big2', '--evidence', str(log), '--exit', '0'])
    assert pq._load('big2')['overview'] == {'status': 'done', 'evidence': str(log.resolve()), 'exit': 0}


def test_never_overwrites_a_queue(q):
    pq.main(['split', str(q), '--name', 'big3'])
    with pytest.raises(SystemExit, match='already exists'):
        pq.main(['split', str(q), '--name', 'big3'])


def test_tampered_chunk_is_refused(q):
    pq.main(['split', str(q), '--name', 'big4'])
    (pq._dir('big4') / 'chunks' / 'c01.md').write_text('changed', encoding='utf-8')
    with pytest.raises(SystemExit, match='does not match'):
        pq.main(['next', 'big4'])


class FakeCache:
    class _T:
        def set(self, v): return None
        def reset(self, t): pass
    CALL_TIMEOUT = _T()

    def __init__(self):
        self.store = {}

    def put(self, ns, key, value, ttl):
        self.store[ns, key] = value; return {'ok': True}

    def get(self, ns, key, label):
        return {'v': self.store.get((ns, key))}


def test_cache_is_read_first_and_refilled(q, monkeypatch, capsys):
    fake = FakeCache()
    monkeypatch.setattr(pq, 'cache', fake)
    pq.main(['split', str(q), '--name', 'big5'])
    state = pq._load('big5')
    assert len(fake.store) == len(state['items'])     # every chunk went to the cache
    fake.store.clear()                                # cache expired: the disk copy refills it
    capsys.readouterr()
    pq.main(['next', 'big5'])
    assert (pq.NS, f"{state['plan_sha']}:c01") in fake.store


def test_bad_name(q):
    with pytest.raises(ValueError):
        pq.main(['split', str(q), '--name', 'Bad Name'])
