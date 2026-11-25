"""Cache outage and real analyzer seam checks; no model calls or live cache."""
import copy
from contextvars import ContextVar
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

import edit_cache

FIXTURE = Path(__file__).parent / 'drills/edit-dart/fixture'
DART = os.environ.get('DART_BIN') or shutil.which('dart') or shutil.which('dart.bat')


class Cache:
    CALL_TIMEOUT = ContextVar('test_timeout')

    def __init__(self):
        self.values = {}

    def put(self, namespace, key, value, ttl):
        assert self.CALL_TIMEOUT.get() == 2.0
        self.values[namespace, key] = {'v': copy.deepcopy(value)}

    def get(self, namespace, key, caller):
        assert caller == 'gan-edit'
        return copy.deepcopy(self.values.get((namespace, key)))


@pytest.fixture(autouse=True)
def cache(monkeypatch):
    backend = Cache()
    monkeypatch.setattr(edit_cache, 'cache', backend)
    monkeypatch.setattr(edit_cache, '_memory', {})
    monkeypatch.setattr(edit_cache, '_offline', False)
    return backend


def entry(signature='int price(int n)', changed=True):
    return {'file': 'lib/price.dart', 'symbol': 'price', 'signature': signature,
            'changed': changed, 'calls': []}


@pytest.mark.parametrize('signature', [
    'int price(int n) { return n; }', 'int price(int n) => n',
    'int price(int n) async { return n; }',
    'int price(int n); int leaked() {}', 'int price(int n) /* secret */',
    'int price(void callback() {})',
])
def test_body_refused(signature, tmp_path):
    bad = [entry(signature)]
    with pytest.raises(ValueError):
        edit_cache.validate_map(bad)
    with pytest.raises(ValueError):
        edit_cache.chunks(bad)
    with pytest.raises(ValueError):
        edit_cache.put('map', tmp_path, 'file.dart', bad)


def test_named_parameters_and_records():
    edit_cache.validate_map([entry('(int, {String name}) price({required int n}, [int? x])')])


def test_extra_body_field_refused():
    with pytest.raises(ValueError):
        edit_cache.chunks([{**entry(), 'body': 'return 1;'}])


def test_hash_invalidation_and_project_isolation(tmp_path, cache):
    a, b = tmp_path / 'a', tmp_path / 'b'
    for root in (a, b):
        (root / 'lib').mkdir(parents=True)
        (root / 'lib/price.dart').write_text('int price(int n) => n;\n')
    for kind, value in [('slice', 'slice code'), ('map', [entry()])]:
        edit_cache.put(kind, a, 'lib/price.dart', value)
        edit_cache._memory.clear()
        assert edit_cache.get(kind, a, 'lib/price.dart') == value
        assert edit_cache.get(kind, b, 'lib/price.dart') is None
    (a / 'lib/price.dart').write_text('int price(int n) => n + 1;\n')
    assert edit_cache.get('slice', a, 'lib/price.dart') is None
    assert edit_cache.get('map', a, 'lib/price.dart') is None


def test_memory_fallback(tmp_path, cache, capsys):
    def down(*args):
        raise ConnectionError('down')
    cache.get = cache.put = down
    (tmp_path / 'a.dart').write_text('first\nsecond\n')
    span = {'file': 'a.dart', 'first': 1, 'last': 1}
    assert edit_cache.slice_text(tmp_path, span) == 'first\n'
    assert edit_cache.slice_text(tmp_path, {**span, 'first': 2, 'last': 2}) == 'second\n'
    edit_cache.put('map', tmp_path, 'a.dart', [entry()])
    value = edit_cache.get('map', tmp_path, 'a.dart')
    value.clear()
    assert edit_cache.get('map', tmp_path, 'a.dart') == [entry()]
    assert capsys.readouterr().err.splitlines() == ['edit cache unavailable; using memory for this process']


def test_missing_helper_falls_back(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(edit_cache, 'cache', None)
    (tmp_path / 'a.dart').write_text('int value = 1;\n')
    span = {'file': 'a.dart', 'first': 1, 'last': 1}
    assert edit_cache.slice_text(tmp_path, span) == 'int value = 1;\n'
    assert edit_cache.slice_text(tmp_path, span) == 'int value = 1;\n'
    assert len(capsys.readouterr().err.splitlines()) == 1


def test_dependency_context_is_bounded_and_invalidates(tmp_path):
    (tmp_path / 'a.dart').write_text('int value = 1;\n')
    context = {'sources': [[f'lib/source_{n}.dart', 'a' * 64] for n in range(1000)]}
    edit_cache.put('map', tmp_path, 'a.dart', [entry()], context=context)
    key = edit_cache._key(tmp_path, 'a.dart', context)
    assert len(key) < 1024
    assert edit_cache.get('map', tmp_path, 'a.dart', context=context) == [entry()]
    context['sources'][-1][1] = 'b' * 64
    assert edit_cache.get('map', tmp_path, 'a.dart', context=context) is None


def test_cached_body_refused(tmp_path, cache):
    (tmp_path / 'a.dart').write_text('anything')
    edit_cache.put('map', tmp_path, 'a.dart', [entry()])
    next(iter(cache.values.values()))['v'][0]['signature'] += ' {}'
    with pytest.raises(ValueError, match='body'):
        edit_cache.get('map', tmp_path, 'a.dart')


@pytest.mark.parametrize('budget', [1, 80, 4000])
def test_chunks_order_budget_and_lossless(budget):
    original = [entry(changed=False), entry('int changed(int x)'), entry('int long(' + 'int x, ' * 900 + ')')]
    pieces = edit_cache.chunks(original, budget)
    assert all(0 < len(p) <= budget for p in pieces)
    restored = [json.loads(line) for line in ''.join(pieces).splitlines()]
    assert restored == [original[1], original[2], original[0]]
    assert edit_cache.chunks([]) == []
    with pytest.raises(ValueError):
        edit_cache.chunks([], 0)


def test_chunks_keep_entries_whole_when_they_fit():
    original = [entry(changed=False), entry(), entry('int other(int x)')]
    pieces = edit_cache.chunks(original, 150)
    assert len(pieces) == 3
    assert all(len(piece) <= 150 for piece in pieces)
    assert [json.loads(piece) for piece in pieces] == [original[1], original[2], original[0]]


@pytest.mark.skipif(not DART, reason='Dart SDK required for analyzer seam integration')
def test_post_build_map_and_dependency_invalidation(tmp_path):
    project = tmp_path / 'fixture'
    shutil.copytree(FIXTURE, project, ignore=shutil.ignore_patterns('.dart_tool'))
    result = subprocess.run([DART, 'pub', 'get', '--offline'], cwd=project, capture_output=True,
                            text=True, shell=os.name == 'nt' and DART.lower().endswith('.bat'))
    assert result.returncode == 0, result.stdout + result.stderr
    spans = [{'file': 'lib/price.dart', 'symbol': 'price', 'first': 5, 'last': 7}]
    mapped = edit_cache.seam_map(project, spans)
    by_name = {e['symbol']: e for e in mapped}
    assert {'price', 'cartTotal', 'quote', 'doubleValue', 'Amount'} <= by_name.keys()
    assert 'checkout' not in by_name and 'unrelated' not in by_name
    assert by_name['price']['signature'] == 'Amount price(Amount amount)'
    assert by_name['price']['changed']
    calls = by_name['price']['calls']
    assert any(c['caller'] == 'cartTotal' and c['callee'] == 'price' for c in calls)
    assert any(c['caller'] == 'price' and c['callee'] == 'doubleValue' for c in calls)
    for call in calls:
        source_line = (project / call['file']).read_text().splitlines()[call['line'] - 1]
        assert call['callee'].split('.')[0] in source_line
    assert 'return ' not in json.dumps(mapped) and '=>' not in json.dumps(mapped)
    caller = project / 'lib/cart.dart'
    caller.write_text('\n' + caller.read_text())
    updated = edit_cache.seam_map(project, spans)
    new_calls = next(e for e in updated if e['symbol'] == 'price')['calls']
    old_line = next(c['line'] for c in calls if c['caller'] == 'cartTotal')
    assert next(c['line'] for c in new_calls if c['caller'] == 'cartTotal') == old_line + 1
    price = project / 'lib/price.dart'
    price.write_text(price.read_text().replace('price(Amount amount)', 'price(Amount amount, {int extra = 0})'))
    current = edit_cache.seam_map(project, spans)
    assert next(e for e in current if e['symbol'] == 'price')['signature'] == 'Amount price(Amount amount, {int extra})'
