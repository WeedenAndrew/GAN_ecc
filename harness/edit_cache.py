"""Optional edit artifacts; only validated signatures cross to the tester.

seam_map takes touched symbol spans, not the entire allowed slice. Symbols are
resolved again after the build; baseline line numbers are deliberately ignored.
No existing round imports this module: edit orchestration opts in separately.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import edit_slice

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'custom_Database' / 'tools'))
try:
    import cache_helper as cache
except ImportError:
    cache = None

_memory = {}
_offline = False
TTL = 604800


def _fallback():
    global _offline
    if not _offline:
        print('edit cache unavailable; using memory for this process', file=sys.stderr)
        _offline = True


def _call(method, *args):
    if cache is None or _offline:
        _fallback()
        return None
    token = cache.CALL_TIMEOUT.set(2.0)
    try:
        return getattr(cache, method)(*args)
    except Exception:
        # An unavailable optimization must not change a grading outcome.
        _fallback()
        return None
    finally:
        cache.CALL_TIMEOUT.reset(token)


def _key(project, file, context):
    root = Path(project).resolve(strict=True)
    file = edit_slice._relative(file)
    path = (root / file).resolve(strict=True)
    if not path.is_relative_to(root):
        raise ValueError('cache file outside project')
    # cache_helper puts keys in URLs; a project's dependency inventory must not
    # grow the request beyond the service's URL limit.
    context_hash = hashlib.sha256(json.dumps(context, sort_keys=True,
                                           separators=(',', ':')).encode()).hexdigest()
    return json.dumps([str(root), file, hashlib.sha256(path.read_bytes()).hexdigest(), context_hash],
                      sort_keys=True, separators=(',', ':'))


def put(kind, project, file, value, *, context=None):
    if kind not in {'slice', 'map', 'chunks'}:
        raise ValueError('unknown edit cache kind')
    if kind == 'map':
        validate_map(value)
    elif kind == 'chunks':
        if not isinstance(value, list) or not all(isinstance(c, dict) and 'text' in c for c in value):
            raise ValueError('chunks must be a list of chunk records')
    elif not isinstance(value, str):
        raise ValueError('slice must be text')
    key = _key(project, file, context)
    _memory[kind, key] = copy.deepcopy(value)
    _call('put', 'gan-edit-' + kind, key, value, TTL)


def get(kind, project, file, *, context=None):
    if kind not in {'slice', 'map', 'chunks'}:
        raise ValueError('unknown edit cache kind')
    key = _key(project, file, context)
    result = _call('get', 'gan-edit-' + kind, key, 'gan-edit')
    value = result.get('v') if isinstance(result, dict) else _memory.get((kind, key))
    if value is not None:
        if kind == 'map':
            validate_map(value)
        elif kind == 'chunks':
            if not isinstance(value, list):
                raise ValueError('chunks must be a list of chunk records')
        elif not isinstance(value, str):
            raise ValueError('slice must be text')
        _memory[kind, key] = copy.deepcopy(value)
    return copy.deepcopy(value)


def slice_text(project, span):
    context = [span['first'], span['last']]
    first, last = context
    if type(first) is not int or type(last) is not int or first < 1 or last < first:
        raise ValueError('invalid slice span')
    value = get('slice', project, span['file'], context=context)
    if value is None:
        lines = (Path(project) / span['file']).read_text(encoding='utf-8').splitlines(keepends=True)
        if last > len(lines):
            raise ValueError('slice span beyond file')
        value = ''.join(lines[first - 1:last])
        put('slice', project, span['file'], value, context=context)
    return value


def _signature(text):
    # Semantic signatures contain no literals, comments, defaults or statements.
    # Braces inside parentheses describe named parameters and record types.
    if not isinstance(text, str) or not text or re.search(r"=>|[=;'\"\n\r]|/\*|//", text):
        raise ValueError('map signature contains a body or non-signature text')
    stack = []
    previous = ''
    for char in text:
        if char in '([{':
            if char == '{' and ('(' not in stack or previous not in {'(', ','}):
                raise ValueError('map signature contains a body')
            stack.append(char)
        elif char in ')]}':
            if not stack or stack.pop() != {')': '(', ']': '[', '}': '{'}[char]:
                raise ValueError('unbalanced map signature')
        if not char.isspace():
            previous = char
    if stack:
        raise ValueError('unbalanced map signature')


def _name(text):
    if not isinstance(text, str) or not re.fullmatch(r'[\w$ .+*/<>=!~%&|^\[\]-]+', text) or '=>' in text:
        raise ValueError('invalid seam name')


def validate_map(entries):
    if not isinstance(entries, list):
        raise ValueError('map must be a list')
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != {'file', 'symbol', 'signature', 'changed', 'calls'}:
            raise ValueError('unexpected map fields')
        edit_slice._relative(entry['file'])
        _name(entry['symbol'])
        _signature(entry['signature'])
        if type(entry['changed']) is not bool or not isinstance(entry['calls'], list):
            raise ValueError('invalid seam metadata')
        for call in entry['calls']:
            if not isinstance(call, dict) or set(call) != {'file', 'caller', 'callee', 'line'}:
                raise ValueError('unexpected call fields')
            edit_slice._relative(call['file'])
            _name(call['caller'])
            _name(call['callee'])
            if type(call['line']) is not int or call['line'] < 1:
                raise ValueError('invalid call-site line')
    return entries


def seam_map(project_after, spans):
    root = Path(project_after).resolve(strict=True)
    seeds = sorted({(edit_slice._relative(s['file']), s['symbol']) for s in spans})
    if not seeds:
        return []
    # A caller can change in another file, or a new caller can appear. Include
    # the source inventory so a per-file cache hit cannot hide that change.
    inventory = [(p.relative_to(root).as_posix(), hashlib.sha256(p.read_bytes()).hexdigest())
                 for p in sorted(root.rglob('*.dart')) if '.dart_tool' not in p.parts]
    context = {'seeds': seeds, 'sources': inventory, 'version': 1}
    cached = get('map', root, seeds[0][0], context=context)
    if cached is not None:
        return cached
    dart = os.environ.get('DART_BIN') or shutil.which('dart') or shutil.which('dart.bat')
    if not dart:
        raise RuntimeError('dart not found; cannot extract seam map')
    result = subprocess.run([dart, 'run', 'bin/seams.dart', str(root)], cwd=edit_slice.TOOLS,
                            input=json.dumps([{'file': f, 'symbol': s} for f, s in seeds]),
                            capture_output=True, text=True, encoding='utf-8', errors='replace',
                            shell=os.name == 'nt' and dart.lower().endswith('.bat'), timeout=180)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or 'seam extraction failed')
    entries = validate_map(json.loads(result.stdout))
    entries.sort(key=lambda e: (not e['changed'], e['file'], e['symbol']))
    put('map', root, seeds[0][0], entries, context=context)
    return entries


def chunks(map, budget=4000):
    """JSON lines, changed seams first; oversized entries split across chunks.

    Joining chunks with no separator reconstructs the complete JSONL map.
    """
    validate_map(map)
    if type(budget) is not int or budget < 1:
        raise ValueError('budget must be a positive integer')
    result, pending = [], ''
    for entry in sorted(map, key=lambda e: not e['changed']):
        line = json.dumps(entry, ensure_ascii=False, separators=(',', ':')) + '\n'
        # A tester should receive whole seams when they fit; only an entry
        # larger than the budget needs continuation in the following chunk.
        if pending and len(pending) + len(line) > budget:
            result.append(pending)
            pending = ''
        while len(line) > budget:
            result.append(line[:budget])
            line = line[budget:]
        pending += line
    if pending:
        result.append(pending)
    return result
