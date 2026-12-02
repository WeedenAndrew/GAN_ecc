import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import xml.etree.ElementTree as ET

NL = chr(10)
BS = chr(92)
Q = chr(34)
SQ = chr(39)
WS = ' ' + NL + chr(13) + chr(9)
DIRMARK = '@@GAN-CSHARP-DIR@@'
TRXMARK = '@@GAN-CSHARP-TRX@@'
NODOTNET = '@@GAN-CSHARP-NO-DOTNET@@'
NS = '{http://microsoft.com/schemas/VisualStudio/TeamTest/2010}'
CORE = ['ArgumentException', 'ArgumentNullException', 'ArgumentOutOfRangeException', 'InvalidOperationException', 'NotSupportedException', 'NullReferenceException', 'IndexOutOfRangeException', 'DivideByZeroException', 'FormatException', 'KeyNotFoundException']
WORDS = {'true': 'True', 'false': 'False', 'null': 'None'}
KEYW = set('if for foreach while switch catch using lock fixed return new nameof typeof sizeof default checked unchecked when do else try finally get set init add remove class struct interface record enum namespace delegate event operator this base await throw is as in out ref var'.split())
TYPEWORDS = ('class', 'struct', 'interface', 'record', 'enum', 'namespace', 'delegate', 'operator')
IDENT = re.compile('[A-Za-z_][A-Za-z0-9_]*')
NAME_END = re.compile('([A-Za-z_][A-Za-z0-9_]*)[ ]*(<[^()]*>)?[ ]*$')
CALL = re.compile('([A-Za-z_][A-Za-z0-9_]*)[ ]*[(]')
NEW_BEFORE = re.compile('(?<![A-Za-z0-9_])new[ ]*$')
DIAG = re.compile('^(.+?)[(]([0-9]+),([0-9]+)[)]: (error|warning) ([A-Za-z]+[0-9]+): (.*)$')
LITERAL = re.compile('(?<![A-Za-z0-9_])(true|false|null)(?![A-Za-z0-9_])')
NAMESPACE = re.compile('(?<![A-Za-z0-9_])namespace[ ]+([A-Za-z_][A-Za-z0-9_.]*)')
CLASS = re.compile('(?<![A-Za-z0-9_])class[ ]+([A-Za-z_][A-Za-z0-9_]*)')
DEFAULTS = re.compile('[ ]*=[^,)]*')
DEAD = {'CS0162': ('DEAD_CODE', 'UNREACHABLE'), 'CS0219': ('UNUSED_VARIABLE', 'UNUSED_VARIABLE'), 'CS0168': ('UNUSED_VARIABLE', 'UNUSED_VARIABLE')}
OPS = {'+': '-', '-': '+', '*': '+'}


class Fail(Exception):
    def __init__(self, kind, message):
        Exception.__init__(self, message)
        self.kind = kind


def log(text):
    if text and text.strip():
        sys.stderr.write(text.rstrip() + NL)


def tail(text, size=3000):
    return (text or '').strip()[-size:]


def quote(argv):
    return ' '.join(shlex.quote(a) for a in argv)


def read(path):
    with open(path, 'r', encoding='utf-8-sig', newline='') as fh:
        return fh.read()


def need_project(req):
    project = req.get('project')
    if not isinstance(project, str) or not project:
        raise Fail('ValueError', 'project is required')
    if not os.path.isdir(project):
        raise Fail('ValueError', 'project directory not found: ' + project)
    return os.path.abspath(project)


def norm(path, project):
    if not isinstance(path, str) or not path:
        raise Fail('ValueError', 'a project-relative file is required')
    if os.path.isabs(path):
        path = os.path.relpath(path, project)
    path = path.replace(BS, '/')
    while path.startswith('./'):
        path = path[2:]
    if path == '..' or path.startswith('../'):
        raise Fail('ValueError', 'path escapes the project: ' + path)
    return path


def csproj(project):
    found = sorted(f for f in os.listdir(project) if f.lower().endswith('.csproj'))
    if len(found) != 1:
        raise Fail('ValueError', 'expected exactly one top-level .csproj in %s, found %d' % (project, len(found)))
    return found[0]


def mask(text):
    out = list(text)
    n = len(text)

    def blank(a, b):
        for k in range(a, min(b, n)):
            if out[k] != NL:
                out[k] = ' '

    i = 0
    while i < n:
        c = text[i]
        if text.startswith('//', i):
            j = text.find(NL, i)
            j = n if j < 0 else j
            blank(i, j)
            i = j
        elif text.startswith('/*', i):
            j = text.find('*/', i + 2)
            j = n if j < 0 else j + 2
            blank(i, j)
            i = j
        elif text.startswith(Q * 3, i):
            j = text.find(Q * 3, i + 3)
            j = n if j < 0 else j + 3
            blank(i, j)
            i = j
        elif c == Q:
            pre = text[max(0, i - 2):i]
            verbatim = pre.endswith('@') or pre == '@$'
            j = i + 1
            while j < n:
                d = text[j]
                if verbatim:
                    if d == Q:
                        if j + 1 < n and text[j + 1] == Q:
                            j += 2
                            continue
                        break
                else:
                    if d == BS:
                        j += 2
                        continue
                    if d == Q or d == NL:
                        break
                j += 1
            blank(i, j + 1)
            i = j + 1
        elif c == SQ:
            j = i + 1
            while j < n and text[j] != SQ and text[j] != NL:
                j += 2 if text[j] == BS else 1
            blank(i, j + 1)
            i = j + 1
        else:
            i += 1
    return ''.join(out)


def lineno(text, offset):
    return text.count(NL, 0, offset) + 1


def flat(text):
    return ''.join(' ' if ch in WS else ch for ch in text)


def strip_attrs(text):
    chars = list(text)
    n = len(chars)
    i = 0
    while True:
        while i < n and chars[i] in WS:
            i += 1
        if i >= n or chars[i] != '[':
            return ''.join(chars)
        depth = 0
        j = i
        while j < n:
            if chars[j] == '[':
                depth += 1
            elif chars[j] == ']':
                depth -= 1
                if depth == 0:
                    break
            j += 1
        if j >= n:
            return ''.join(chars)
        for k in range(i, j + 1):
            chars[k] = ' '
        i = j + 1


def head(m, start, brace):
    h = flat(strip_attrs(m[start:brace]))
    p = h.find('(')
    if p < 0 or '=>' in h:
        return None
    before = h[:p]
    if '=' in before:
        return None
    words = IDENT.findall(before)
    if len(words) < 2 or any(w in TYPEWORDS for w in words):
        return None
    found = NAME_END.search(before)
    if not found or found.group(1) in KEYW:
        return None
    sig = ' '.join(DEFAULTS.sub('', h).split())
    return (found.group(1), start + found.start(1), sig)


def methods(text):
    m = mask(text)
    found = []
    stack = []
    start = 0
    for i, ch in enumerate(m):
        if ch == '{':
            info = None
            if not any(stack):
                got = head(m, start, i)
                if got:
                    info = got + (i,)
            stack.append(info)
            start = i + 1
        elif ch == '}':
            if stack:
                info = stack.pop()
                if info:
                    found.append({'symbol': info[0], 'first': lineno(m, info[1]), 'last': lineno(m, i), 'signature': info[2], 'open': info[3], 'close': i})
            start = i + 1
        elif ch == ';':
            start = i + 1
    found.sort(key=lambda r: r['open'])
    return m, found


def is_test(rel):
    parts = rel.split('/')
    base = parts[-1]
    return parts[0].lower() in ('tests', 'test') or base.endswith('Tests.cs') or base.endswith('Test.cs')


def sources(project):
    rows = []
    for root, dirs, files in os.walk(project):
        dirs[:] = sorted(d for d in dirs if d not in ('bin', 'obj', 'probe-runs') and not d.startswith('.'))
        for f in files:
            if f.endswith('.cs'):
                rows.append(os.path.relpath(os.path.join(root, f), project).replace(os.sep, '/'))
    return sorted(rows)


def mkey(r):
    return (r['file'], r['symbol'], r['first'])


def index(project):
    meths = []
    masked = {}
    for rel in sources(project):
        m, found = methods(read(os.path.join(project, rel)))
        masked[rel] = m
        for r in found:
            r['file'] = rel
            r['test'] = is_test(rel)
            meths.append(r)
    names = {}
    for r in meths:
        if not r['test']:
            names.setdefault(r['symbol'], []).append(r)
    edges = []
    seen = set()
    for r in meths:
        if r['test']:
            continue
        m = masked[r['file']]
        base = r['open'] + 1
        body = m[base:r['close']]
        for c in CALL.finditer(body):
            name = c.group(1)
            if name in KEYW or NEW_BEFORE.search(body[:c.start()]):
                continue
            targets = names.get(name, [])
            if len(targets) != 1:
                continue
            line = lineno(m, base + c.start(1))
            key = (mkey(r), mkey(targets[0]), line)
            if key in seen:
                continue
            seen.add(key)
            edges.append({'from': r, 'to': targets[0], 'line': line})
    return meths, edges


def find(meths, project, file, symbol, first=None):
    rel = norm(file, project)
    if not isinstance(symbol, str) or not symbol:
        raise Fail('ValueError', 'symbol is required')
    name = symbol.split('.')[-1]
    hits = [r for r in meths if r['file'] == rel and r['symbol'] == name]
    if first is not None:
        exact = [r for r in hits if r['first'] == first]
        if exact:
            hits = exact
    if not hits:
        raise Fail('ValueError', 'unresolved symbol %s in %s' % (symbol, rel))
    return hits


def pack(project):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode='w', format=tarfile.PAX_FORMAT) as tar:
        for root, dirs, files in os.walk(project):
            dirs[:] = sorted(d for d in dirs if d not in ('bin', 'obj') and not d.startswith('.gan-'))
            rel = os.path.relpath(root, project).replace(os.sep, '/')
            for f in sorted(files):
                if f.startswith('.gan-'):
                    continue
                arc = f if rel == '.' else rel + '/' + f
                tar.add(os.path.join(root, f), arcname=arc, recursive=False)
    return buf.getvalue()


def vm(project, command, timeout=900):
    wsl = shutil.which('wsl.exe') or shutil.which('wsl')
    if not wsl:
        raise Fail('RuntimeError', 'wsl.exe not found; the .NET SDK exists only inside the gan-lab VM')
    # Round sources and build products must leave no copy in the toolchain VM.
    vm_limit = str(max(1, timeout - 10))
    script = (
        'export PATH=$HOME/.dotnet:$PATH DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1; '
        'if [ ! -x "$HOME/.dotnet/dotnet" ]; then echo ' + NODOTNET + '; exit 97; fi; '
        'd=$(mktemp -d /tmp/gan-csharp.XXXXXXXX) || exit 1; '
        'trap \'rm -rf -- "$d"\' EXIT; '
        'cd "$d" && tar -xf - && echo ' + DIRMARK + '$(pwd) && '
        + quote(['timeout', '--kill-after=2s', vm_limit, 'bash', '-c', command])
    )
    data = pack(project)
    try:
        proc = subprocess.run([wsl, '-d', 'gan-lab', '--exec', 'bash', '-lc', script], input=data, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise Fail('RuntimeError', 'gan-lab command timed out after %d s' % timeout)
    except OSError as exc:
        raise Fail('RuntimeError', 'could not start wsl.exe: %s' % exc)
    out = proc.stdout.decode('utf-8', errors='replace').replace(chr(0), '')
    err = proc.stderr.decode('utf-8', errors='replace').replace(chr(0), '')
    if NODOTNET in out:
        raise Fail('RuntimeError', 'dotnet SDK missing in gan-lab at $HOME/.dotnet/dotnet; provision it with the [toolchain.install] gan-lab command; nothing was installed')
    lines = out.splitlines()
    for k, line in enumerate(lines):
        if line.startswith(DIRMARK):
            return proc.returncode, NL.join(lines[k + 1:]), err, line[len(DIRMARK):].strip()
    raise Fail('RuntimeError', 'gan-lab bridge failed (exit %d): %s' % (proc.returncode, tail(out + NL + err)))


def diags(text, vmdir):
    prefix = vmdir.rstrip('/') + '/'
    seen = set()
    rows = []
    for raw in text.splitlines():
        hit = DIAG.match(raw.strip())
        if not hit:
            continue
        path, line, col, sev, code, msg = hit.groups()
        msg = msg.strip()
        if msg.endswith(']') and ' [' in msg:
            msg = msg[:msg.rfind(' [')]
        if path.startswith(prefix):
            path = path[len(prefix):]
        key = (path, line, col, sev, code, msg)
        if key in seen:
            continue
        seen.add(key)
        rows.append({'file': path, 'line': int(line), 'column': int(col), 'severity': sev, 'code': code, 'message': msg})
    return rows


def build(project):
    argv = ['dotnet', 'build', csproj(project), '-nologo', '-v', 'q', '-clp:NoSummary', '--no-incremental']
    rc, out, err, vmdir = vm(project, quote(argv))
    log(out)
    log(err)
    text = out + NL + err
    return argv, rc, text, diags(text, vmdir)


def compile_errors(rows):
    errors = []
    for r in rows:
        if r['severity'] != 'error':
            continue
        blame = 'tester' if r['file'].startswith('tests/') else 'builder'
        errors.append({'file': r['file'], 'line': r['line'], 'column': r['column'], 'code': r['code'], 'kind': 'CONTRACT', 'blame': blame, 'message': 'CSharpCompileError (%s): %s: %s' % (blame, r['code'], r['message'])})
    return errors


def wanted(req, project):
    keep = []
    files = req.get('files') or []
    if isinstance(files, str):
        files = [files]
    for f in files:
        rel = norm(f, project).rstrip('/')
        if os.path.exists(os.path.join(project, rel)):
            keep.append(rel)
    return keep


def selected(rel, keep):
    return not keep or any(rel == k or rel.startswith(k + '/') for k in keep)


def job_compile(req):
    project = need_project(req)
    argv, rc, text, rows = build(project)
    errors = compile_errors(rows)
    if rc != 0 and not errors:
        raise Fail('RuntimeError', 'dotnet build failed (exit %d) without compiler diagnostics: %s' % (rc, tail(text)))
    keep = wanted(req, project)
    errors = [e for e in errors if selected(e['file'], keep)]
    warnings = [{'file': r['file'], 'line': r['line'], 'column': r['column'], 'code': r['code'], 'message': r['message']} for r in rows if r['severity'] == 'warning' and selected(r['file'], keep)]
    return {'errors': errors, 'warnings': warnings, 'ok': rc == 0, 'exit': rc, 'argv': argv}


def job_dead(req):
    project = need_project(req)
    rel = norm(req.get('file'), project)
    if not os.path.isfile(os.path.join(project, rel)):
        raise Fail('ValueError', 'no such source file: ' + rel)
    argv, rc, text, rows = build(project)
    errors = compile_errors(rows)
    if rc != 0 and not errors:
        raise Fail('RuntimeError', 'dotnet build failed (exit %d) without compiler diagnostics: %s' % (rc, tail(text)))
    diagnostics = []
    for r in rows:
        if r['file'] != rel or r['code'] not in DEAD:
            continue
        code, rule = DEAD[r['code']]
        diagnostics.append({'file': rel, 'line': r['line'], 'column': r['column'], 'code': code, 'rule': rule, 'compiler_code': r['code'], 'message': r['message']})
    result = {'diagnostics': diagnostics, 'errors': [e for e in errors if e['file'] == rel], 'removed': 0, 'changed': False, 'argv': argv}
    if req.get('apply'):
        result['refused'] = 'automatic C# dead-code removal is not supported; the file was not changed'
    return result


def class_filter(project, tid):
    rel = norm(tid, project)
    path = os.path.join(project, rel)
    if not os.path.isfile(path):
        raise Fail('ValueError', 'test id is not a test file: ' + rel)
    m = mask(read(path))
    ns = NAMESPACE.search(m)
    cl = CLASS.search(m)
    if not cl:
        raise Fail('ValueError', 'no test class found in ' + rel)
    return 'FullyQualifiedName~' + (ns.group(1) + '.' if ns else '') + cl.group(1)


def to_junit(trx, console):
    counts = {'tests': 0, 'passed': 0, 'failures': 0, 'errors': 0, 'skipped': 0}
    suite = ET.Element('testsuite', {'name': 'dotnet-test'})
    results = []
    classes = {}
    if trx:
        try:
            root = ET.fromstring(trx.encode('utf-8'))
            for ut in root.iter(NS + 'UnitTest'):
                tm = ut.find(NS + 'TestMethod')
                if tm is not None:
                    classes[ut.get('id')] = tm.get('className', '')
            results = list(root.iter(NS + 'UnitTestResult'))
        except ET.ParseError as exc:
            console = console + NL + 'TRX parse error: ' + str(exc)
            results = []
    for r in results:
        case = ET.SubElement(suite, 'testcase', {'classname': classes.get(r.get('testId'), ''), 'name': r.get('testName', '')})
        outcome = r.get('outcome', '')
        counts['tests'] += 1
        if outcome == 'Passed':
            counts['passed'] += 1
        elif outcome == 'Failed':
            info = NS + 'Output/' + NS + 'ErrorInfo/' + NS
            failure = ET.SubElement(case, 'failure', {'message': (r.findtext(info + 'Message') or 'test failed').strip()})
            failure.text = r.findtext(info + 'StackTrace') or ''
            counts['failures'] += 1
        elif outcome == 'NotExecuted':
            ET.SubElement(case, 'skipped')
            counts['skipped'] += 1
        else:
            error = ET.SubElement(case, 'error', {'type': 'CONTRACT', 'message': 'CONTRACT: test outcome ' + (outcome or 'missing')})
            error.text = tail(console)
            counts['errors'] += 1
    if not results:
        case = ET.SubElement(suite, 'testcase', {'classname': 'gan.contract', 'name': 'dotnet test'})
        error = ET.SubElement(case, 'error', {'type': 'CONTRACT', 'message': 'CONTRACT: no test ran (build failure, empty filter or missing TRX)'})
        error.text = tail(console)
        counts['tests'] += 1
        counts['errors'] += 1
    top = ET.Element('testsuites')
    for key in ('tests', 'failures', 'errors', 'skipped'):
        suite.set(key, str(counts[key]))
        top.set(key, str(counts[key]))
    top.append(suite)
    return ET.tostring(top, encoding='unicode'), counts


def job_test(req):
    project = need_project(req)
    report = req.get('report')
    if not isinstance(report, str) or not os.path.isabs(report):
        raise Fail('ValueError', 'test needs an absolute report path')
    argv = ['dotnet', 'test', csproj(project), '--logger', 'trx;LogFileName=gan.trx', '--results-directory', '.gan-results']
    ids = req.get('ids') or []
    if isinstance(ids, str):
        ids = [ids]
    if ids:
        argv += ['--filter', '|'.join(class_filter(project, t) for t in ids)]
    command = quote(argv) + '; rc=$?; echo; echo ' + TRXMARK + '; cat .gan-results/gan.trx 2>/dev/null; exit $rc'
    rc, out, err, vmdir = vm(project, command)
    console, marker, trx = out.partition(TRXMARK)
    log(console)
    log(err)
    trx = trx.replace(chr(65279), '').strip() if marker else ''
    junit, counts = to_junit(trx, console + NL + err)
    folder = os.path.dirname(report)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(report, 'w', encoding='utf-8', newline='') as fh:
        fh.write(junit)
    return {'junit': junit, 'counts': counts, 'events': [], 'exit': rc, 'argv': argv}


def job_setup(req):
    project = need_project(req)
    argv = ['dotnet', 'restore', csproj(project)]
    if req.get('plan'):
        return {'argv': argv, 'output': '', 'plan': True}
    rc, out, err, vmdir = vm(project, quote(argv))
    output = (out + NL + err).strip()
    log(output)
    if rc != 0:
        raise Fail('RuntimeError', 'dotnet restore failed in gan-lab (exit %d): %s' % (rc, tail(output)))
    return {'argv': argv, 'output': output}


def job_detect(req):
    project = req.get('project')
    ok = isinstance(project, str) and os.path.isdir(project) and any(f.lower().endswith('.csproj') for f in os.listdir(project))
    return {'detected': bool(ok)}


def job_slice(req):
    project = need_project(req)
    meths, edges = index(project)
    asked = req.get('edits') or [{'file': req.get('file'), 'symbol': req.get('symbol')}]
    rings = req.get('rings')
    rings = 1 if rings is None else int(rings)
    chosen = {}
    for e in asked:
        if not isinstance(e, dict):
            raise Fail('ValueError', 'each edit must be an object')
        for r in find(meths, project, e.get('file'), e.get('symbol')):
            chosen[mkey(r)] = r
    frontier = list(chosen.values())
    for _ in range(max(0, rings)):
        nxt = []
        for r in frontier:
            k = mkey(r)
            for e in edges:
                for a, b in ((e['from'], e['to']), (e['to'], e['from'])):
                    if mkey(a) == k and mkey(b) not in chosen:
                        chosen[mkey(b)] = b
                        nxt.append(b)
        frontier = nxt
    spans = [{'file': r['file'], 'symbol': r['symbol'], 'first': r['first'], 'last': r['last']} for r in chosen.values()]
    spans.sort(key=lambda s: (s['file'], s['first'], s['symbol']))
    return {'spans': spans}


def job_seams(req):
    project = need_project(req)
    meths, edges = index(project)
    spans = req.get('spans')
    if not isinstance(spans, list) or not spans:
        raise Fail('ValueError', 'seams needs a nonempty spans list')
    seeds = []
    for s in spans:
        if not isinstance(s, dict):
            raise Fail('ValueError', 'each span must be an object')
        seeds.extend(find(meths, project, s.get('file'), s.get('symbol'), s.get('first')))
    entries = []
    done = set()

    def add(r, changed):
        k = mkey(r)
        if k in done:
            return
        done.add(k)
        calls = [{'file': r['file'], 'caller': r['symbol'], 'callee': e['to']['symbol'], 'line': e['line']} for e in edges if mkey(e['from']) == k]
        entries.append({'file': r['file'], 'symbol': r['symbol'], 'signature': r['signature'], 'changed': changed, 'calls': calls})

    for r in seeds:
        add(r, True)
    for r in seeds:
        k = mkey(r)
        for e in edges:
            if mkey(e['to']) == k:
                add(e['from'], False)
    return {'entries': entries}


def job_literals(req):
    result = {'words': dict(WORDS), 'errors': list(CORE)}
    text = req.get('text')
    if isinstance(text, str):
        result['text'] = LITERAL.sub(lambda hit: WORDS[hit.group(1)], text)
    return result


def job_mutants(req):
    limit = req.get('limit')
    limit = 40 if limit is None else int(limit)
    if req.get('project') and req.get('file'):
        project = need_project(req)
        rel = norm(req.get('file'), project)
        path = os.path.join(project, rel)
        if not os.path.isfile(path):
            raise Fail('ValueError', 'no such source file: ' + rel)
        source = read(path)
    elif isinstance(req.get('source'), str):
        source = req.get('source')
    else:
        raise Fail('ValueError', 'mutants needs project and file, or source')
    m, found = methods(source)
    sites = []
    for r in found:
        a = r['open'] + 1
        b = r['close']
        i = a
        while i < b:
            ch = m[i]
            if ch.isdigit() and not (m[i - 1].isalnum() or m[i - 1] in '_.'):
                j = i
                while j < b and (m[j].isalnum() or m[j] == '_'):
                    j += 1
                tok = m[i:j]
                frac = j + 1 < b and m[j] == '.' and m[j + 1].isdigit()
                if tok.isdigit() and not frac:
                    value = int(tok)
                    for new in (str(value + 1), str(value - 1)):
                        if not new.startswith('-'):
                            sites.append((i, j, new, 'line %d in %s: integer %s -> %s' % (lineno(m, i), r['symbol'], tok, new)))
                i = j
                continue
            if ch in OPS:
                prev = m[i - 1]
                nxt = m[i + 1] if i + 1 < len(m) else ''
                k = i - 1
                while k >= a and m[k] in WS:
                    k -= 1
                left = m[k] if k >= a else ''
                if prev != ch and nxt not in (ch, '=', '>') and (left.isalnum() or left in ('_', ')', ']')):
                    sites.append((i, i + 1, OPS[ch], 'line %d in %s: operator %s -> %s' % (lineno(m, i), r['symbol'], ch, OPS[ch])))
            i += 1
    mutants = []
    seen = {source}
    for start, end, new, what in sites:
        if len(mutants) >= max(0, limit):
            break
        text = source[:start] + new + source[end:]
        if text in seen:
            continue
        seen.add(text)
        mutants.append({'source': text, 'what': what})
    return {'mutants': mutants}


JOBS = {'detect': job_detect, 'setup': job_setup, 'slice': job_slice, 'seams': job_seams, 'test': job_test, 'compile': job_compile, 'check': job_compile, 'literals': job_literals, 'mutants': job_mutants, 'dead': job_dead}


def emit(obj):
    sys.stdout.write(json.dumps(obj) + NL)
    sys.stdout.flush()


def main():
    job = sys.argv[1] if len(sys.argv) > 1 else ''
    try:
        if job not in JOBS:
            raise Fail('ValueError', 'unknown job: ' + job)
        raw = sys.stdin.buffer.read().decode('utf-8')
        req = json.loads(raw) if raw.strip() else {}
        if not isinstance(req, dict):
            raise Fail('ValueError', 'request must be a JSON object')
        result = JOBS[job](req)
    except Fail as exc:
        emit({'error': {'type': exc.kind, 'message': str(exc)}})
        return 2
    except (ValueError, KeyError, TypeError) as exc:
        emit({'error': {'type': 'ValueError', 'message': '%s: %s' % (type(exc).__name__, exc)}})
        return 2
    except OSError as exc:
        emit({'error': {'type': 'OSError', 'message': str(exc)}})
        return 2
    except Exception as exc:
        emit({'error': {'type': 'RuntimeError', 'message': '%s: %s' % (type(exc).__name__, exc)}})
        return 2
    emit(result)
    return 0


if __name__ == '__main__':
    sys.exit(main())
