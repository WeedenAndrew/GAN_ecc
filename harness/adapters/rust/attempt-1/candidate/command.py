import json
import os
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

WORDS = {'true': 'True', 'false': 'False'}

def mask(s):
    pattern = re.compile(r'//[^\n]*|/\*|"(?:\\.|[^"\\])*"')
    out = list(s)
    pos = 0
    while True:
        m = pattern.search(s, pos)
        if not m:
            break
        end = m.end()
        if m.group() == '/*':
            depth = 1
            while depth:
                n = re.search(r'/\*|\*/', s[end:])
                if not n:
                    raise ValueError('Unterminated comment')
                end += n.end()
                depth += 1 if n.group() == '/*' else -1
        for i in range(m.start(), end):
            if s[i] != '\n':
                out[i] = ' '
        pos = end
    return ''.join(out)

def relative(p, name):
    q = Path(name)
    if q.is_absolute() or '..' in q.parts:
        raise ValueError('Expected project-relative path')
    q = (p / q).resolve()
    if not q.is_relative_to(p):
        raise ValueError('Path escapes project')
    return q

def run(p, args):
    env = os.environ.copy()
    env['CARGO_TARGET_DIR'] = str(p / 'target')
    r = subprocess.run(args, cwd=p, env=env, capture_output=True, text=True, encoding='utf-8', errors='strict', timeout=120)
    return r

def check(p, files=None):
    args = ['cargo', 'check', '--offline', '--color', 'never', '--message-format=json']
    if files and any(str(f).startswith('tests/') for f in files):
        args += ['--tests']
    else:
        args += ['--lib']
    for f in files or []:
        if not relative(p, f).is_file():
            raise ValueError('Missing source: ' + f)
    r = run(p, args)
    diagnostics = []
    for line in r.stdout.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            raise RuntimeError('Cargo emitted malformed JSON')
        if row.get('reason') != 'compiler-message':
            continue
        msg = row['message']
        if msg.get('level') not in ('error', 'warning'):
            continue
        primary = next((s for s in msg.get('spans', []) if s.get('is_primary')), None)
        if primary is None:
            if msg['level'] == 'error':
                raise RuntimeError('Compiler error has no attributable source: ' + msg['message'])
            continue
        f = Path(primary['file_name'])
        if f.is_absolute():
            try:
                f = f.resolve().relative_to(p)
            except ValueError:
                raise RuntimeError('Diagnostic outside project')
        name = f.as_posix()
        if not name.startswith(('src/', 'tests/')):
            raise RuntimeError('Diagnostic has unsupported attribution: ' + name)
        diagnostics.append({'kind': 'CONTRACT', 'blame': 'tester' if name.startswith('tests/') else 'builder', 'file': name, 'line': primary['line_start'], 'message': msg['message'], 'code': (msg.get('code') or {}).get('code'), 'level': msg['level']})
    errors = [d for d in diagnostics if d['level'] == 'error']
    if r.returncode and not errors:
        raise RuntimeError('Cargo check failed without attributable diagnostics: ' + r.stderr)
    return args, r, errors, diagnostics

def declarations(source, file):
    clean = mask(source)
    if re.search(r'\br#*"|\b(?:impl|trait|macro_rules|use)\b|\bmod\s+\w+\s*\{|\b\w+\s*!|\x27(?:\\.|[^\x27\n])\x27', clean):
        raise ValueError('Source uses syntax outside the supported declaration subset')
    result = []
    pattern = r'(?m)^[ \t]*(?:pub(?:\(crate\))?[ \t]+)?fn[ \t]+([A-Za-z_]\w*)[ \t]*\([^\n{}]*\)[ \t]*(?:->[ \t]*[^\n{}]+)?[ \t]*\{'
    for m in re.finditer(pattern, clean):
        opening = m.end() - 1
        depth = 1
        end = opening + 1
        while end < len(clean) and depth:
            depth += (clean[end] == '{') - (clean[end] == '}')
            end += 1
        if depth:
            raise ValueError('Unbalanced function body')
        head = clean[m.start():opening].strip()
        stack = []
        for c in head:
            if c in '([':
                stack.append(c)
            elif c in ')]':
                if not stack or stack.pop() != {')': '(', ']': '['}[c]:
                    raise ValueError('Unbalanced signature')
        if stack:
            raise ValueError('Unbalanced signature')
        result.append({'file': file, 'symbol': m.group(1), 'first': clean.count('\n', 0, m.start()) + 1, 'last': clean.count('\n', 0, end - 1) + 1, '_start': opening + 1, '_end': end - 1, '_signature': head, '_clean': clean})
    if len(re.findall(r'\bfn\b', clean)) != len(result):
        raise ValueError('Unsupported function declaration')
    return result

def span(d):
    return {k: d[k] for k in ('file', 'symbol', 'first', 'last')}

def key(d):
    return d['file'], d['symbol']

def graph(p):
    ds = []
    for f in sorted((p / 'src').rglob('*.rs')):
        ds.extend(declarations(f.read_text(encoding='utf-8'), f.relative_to(p).as_posix()))
    if not ds:
        raise ValueError('No supported declarations')
    names = {}
    for d in ds:
        parts = Path(d['file']).relative_to('src').with_suffix('').parts
        if parts[-1] in ('lib', 'main', 'mod'):
            parts = parts[:-1]
        qualified = 'crate::' + '::'.join((*parts, d['symbol']))
        if qualified in names:
            raise ValueError('Ambiguous declaration')
        names[qualified] = d
    edges = []
    controls = {'if', 'while', 'for', 'match', 'return', 'Some', 'Ok', 'Err'}
    for d in ds:
        clean = d['_clean']
        body = clean[d['_start']:d['_end']]
        for m in re.finditer(r'(?<![\w:])(?:[A-Za-z_]\w*::)*[A-Za-z_]\w*\s*\(', body):
            name = m.group().rstrip()[:-1].strip()
            if name in controls:
                continue
            prefix = body[:m.start()].rstrip()
            if prefix.endswith('.'):
                raise ValueError('Method dispatch is unsupported')
            target = names.get(name) if name.startswith('crate::') else None
            if '::' not in name:
                candidates = [x for x in ds if x['file'] == d['file'] and x['symbol'] == name]
                if len(candidates) == 1:
                    target = candidates[0]
            if target is None:
                raise ValueError('Unresolved call: ' + name)
            edges.append((key(d), key(target), {'file': d['file'], 'caller': d['symbol'], 'callee': target['symbol'], 'line': clean.count('\n', 0, d['_start'] + m.start()) + 1}))
    return ds, edges

def selected(ds, requests):
    keys = set()
    for request in requests:
        k = (request['file'], request['symbol'])
        if sum(key(d) == k for d in ds) != 1:
            raise ValueError('Unresolved or ambiguous symbol: ' + str(k))
        keys.add(k)
    return keys

def testing(p, request):
    ids = request.get('ids')
    if ids is None:
        ids = [f.relative_to(p).as_posix() for f in sorted((p / 'tests').glob('*.rs'))]
    if not ids or len(set(ids)) != len(ids):
        raise ValueError('Expected distinct integration test paths')
    suite = ET.Element('testsuite', name='rust')
    events = []
    counts = {'tests': 0, 'passed': 0, 'failures': 0, 'errors': 0, 'skipped': 0}
    for name in ids:
        f = relative(p, name)
        if f.parent != p / 'tests' or f.suffix != '.rs' or not f.is_file():
            raise ValueError('Unsupported integration test path: ' + name)
        r = run(p, ['cargo', 'test', '--offline', '--color', 'never', '--test', f.stem])
        output = r.stdout + '\n' + r.stderr
        statuses = re.findall(r'^test (\S+) \.\.\. (ok|FAILED|ignored)(?:,.*)?$', r.stdout, re.M)
        summaries = re.findall(r'^test result: (?:ok|FAILED)\. (\d+) passed; (\d+) failed; (\d+) ignored; (\d+) measured; (\d+) filtered out;', r.stdout, re.M)
        if not statuses or len(summaries) != 1:
            raise RuntimeError('Missing or unfinished libtest results: ' + output)
        expected = tuple(map(int, summaries[0]))
        actual = tuple(sum(s == label for _, s in statuses) for label in ('ok', 'FAILED', 'ignored'))
        if actual != expected[:3] or expected[3:] != (0, 0) or len({n for n, _ in statuses}) != len(statuses):
            raise RuntimeError('Inconsistent libtest results')
        if r.returncode not in (0, 101) or bool(actual[1]) != bool(r.returncode):
            raise RuntimeError('Cargo status does not match executed tests: ' + output)
        for test_name, status in statuses:
            case = ET.SubElement(suite, 'testcase', classname=name, name=test_name)
            stable = name + '::' + test_name
            kind = 'PASS'
            if status == 'FAILED':
                blocks = re.findall(r'---- (.*?) stdout ----\n(.*?)(?=\n---- |\nfailures:|\Z)', r.stdout, re.S)
                block = next((b for n, b in blocks if n == test_name), '')
                if not re.search(r'assertion\b.*\bfailed', block, re.S):
                    ET.SubElement(case, 'error', type='CONTRACT', message='Executed test failed without an assertion diagnostic').text = output
                    counts['errors'] += 1
                    kind = 'CONTRACT'
                else:
                    ET.SubElement(case, 'failure', type='BEHAVIOUR', message='Rust assertion failed').text = block
                    counts['failures'] += 1
                    kind = 'BEHAVIOUR'
            elif status == 'ignored':
                ET.SubElement(case, 'skipped')
                counts['skipped'] += 1
                kind = 'SKIP'
            else:
                counts['passed'] += 1
            counts['tests'] += 1
            events.append({'id': stable, 'file': name, 'name': test_name, 'kind': kind, 'status': kind})
    for field in ('tests', 'failures', 'errors', 'skipped'):
        suite.set(field, str(counts[field]))
    xml = ET.tostring(suite, encoding='unicode')
    report = Path(request['report'])
    if not report.is_absolute():
        raise ValueError('Report must be absolute')
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(xml, encoding='utf-8')
    return {'junit': xml, 'counts': counts, 'events': events}

def main(job, q):
    if job == 'literals':
        result = {'words': WORDS, 'errors': ['panic', 'E0308', 'E0425']}
        if 'text' in q:
            original = q['text']
            clean = mask(original)
            result['text'] = re.sub(r'\b(?:true|false)\b', lambda m: WORDS[m.group()] if clean[m.start():m.end()] == m.group() else m.group(), original)
        return result
    if job == 'mutants' and 'source' in q:
        p = None
    else:
        p = Path(q['project'])
        if not p.is_absolute():
            raise ValueError('Project must be absolute')
        p = p.resolve()
        if job == 'detect':
            manifest = p / 'Cargo.toml'
            return {'detected': p.is_dir() and manifest.is_file() and bool(manifest.read_text(encoding='utf-8').strip())}
        if not p.is_dir() or not (p / 'Cargo.toml').is_file():
            raise ValueError('Missing Rust project')
        if (p / 'build.rs').exists():
            raise ValueError('Build scripts are unsupported')
    if job == 'setup':
        args, r, errors, _ = check(p)
        if errors:
            raise RuntimeError('Fixture setup failed: ' + json.dumps(errors))
        return {'argv': args, 'output': r.stdout + r.stderr}
    if job in ('compile', 'check'):
        return {'errors': check(p, q.get('files'))[2]}
    if job in ('slice', 'seams'):
        ds, edges = graph(p)
        requests = q.get('edits', [{'file': q.get('file'), 'symbol': q.get('symbol')}]) if job == 'slice' else q['spans']
        seeds = selected(ds, requests)
        included = set(seeds)
        rings = q.get('rings', 1) if job == 'slice' else 1
        if not isinstance(rings, int) or rings < 0:
            raise ValueError('Invalid rings')
        for _ in range(rings):
            previous = set(included)
            for a, b, _ in edges:
                if a in previous or b in previous:
                    included.update((a, b))
        if job == 'slice':
            return {'spans': [span(d) for d in ds if key(d) in included]}
        return {'entries': [{'file': d['file'], 'symbol': d['symbol'], 'signature': d['_signature'], 'changed': key(d) in seeds, 'calls': [row for a, b, row in edges if a == key(d) and b in included]} for d in ds if key(d) in included]}
    if job == 'test':
        return testing(p, q)
    if job == 'mutants':
        source = q['source'] if 'source' in q else relative(p, q['file']).read_text(encoding='utf-8')
        ds = declarations(source, q.get('file', 'source.rs'))
        limit = q.get('limit', 40)
        if not isinstance(limit, int) or limit < 0:
            raise ValueError('Invalid mutation limit')
        mutants = []
        seen = set()
        for d in ds:
            for m in re.finditer(r'(?<![\w.])\d+(?![\w.])', d['_clean'][d['_start']:d['_end']]):
                start = d['_start'] + m.start()
                end = d['_start'] + m.end()
                for value in (int(m.group()) + 1, int(m.group()) + 2):
                    changed = source[:start] + str(value) + source[end:]
                    if changed not in seen:
                        seen.add(changed)
                        mutants.append({'source': changed, 'what': 'Replace integer ' + m.group() + ' with ' + str(value) + ' at line ' + str(source.count('\n', 0, start) + 1)})
        return {'mutants': mutants[:limit]}
    if job == 'dead':
        if q.get('apply', False):
            raise ValueError('Automatic Rust diagnostic removal is unsupported')
        relative(p, q['file'])
        _, _, errors, rows = check(p, [q['file']])
        if errors:
            raise ValueError('Dead-code inspection requires compiling source')
        diagnostics = []
        for row in rows:
            code = row.get('code') or ''
            if row['file'] != q['file']:
                continue
            if code == 'dead_code' or code == 'unreachable_code' or code.startswith('unused_'):
                row = dict(row)
                row['kind'] = 'DEAD_CODE' if code == 'dead_code' else 'UNREACHABLE' if code == 'unreachable_code' else code.upper()
                diagnostics.append(row)
        return {'diagnostics': diagnostics}
    raise ValueError('Unsupported command: ' + job)

if __name__ == '__main__':
    try:
        request = json.load(sys.stdin)
        if not isinstance(request, dict):
            raise ValueError('Expected JSON object')
        result = main(sys.argv[1], request)
        print(json.dumps(result, ensure_ascii=False))
    except Exception as exc:
        category = 'OSError' if isinstance(exc, OSError) else 'ValueError' if isinstance(exc, (ValueError, KeyError, TypeError, IndexError)) else 'RuntimeError'
        print(json.dumps({'error': {'type': category, 'message': str(exc)}}))
        sys.exit(2)
