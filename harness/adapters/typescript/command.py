'''TypeScript adapter for the language adapter contract, version 1.

detect, setup, test and literals run here. slice, seams, compile, check,
mutants and dead are delegated to ts_tool.cjs, which loads the TypeScript
compiler that setup copied into the fixture node_modules directory.
One JSON reply goes to stdout; logs go to stderr.
'''
import json
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape, quoteattr

NL = chr(10)
ADAPTER = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(ADAPTER, 'ts_tool.cjs')
DEFAULT_TS_SOURCE = 'C:/Users/andre/Desktop/projects/Fantasy_Blackjack/frontend/node_modules/typescript'
TIMEOUT = 600
WORDS = {'true': 'True', 'false': 'False', 'null': 'None'}
TO_DIALECT = {'True': 'true', 'False': 'false', 'None': 'null'}
ERRORS = ['EvalError', 'RangeError', 'ReferenceError', 'SyntaxError', 'TypeError', 'URIError']
TOOL_JOBS = ('slice', 'seams', 'compile', 'check', 'mutants', 'dead')
TEST_SUFFIXES = ('.test.cjs', '.test.js', '.test.mjs')


class Fail(Exception):
    def __init__(self, kind, message):
        Exception.__init__(self, message)
        self.kind = kind


def log(text):
    if text:
        sys.stderr.write(str(text).rstrip() + NL)


def node_exe():
    found = shutil.which('node')
    if not found:
        raise Fail('RuntimeError', 'node is not on PATH')
    return found


def project_dir(req):
    project = req.get('project')
    if not isinstance(project, str) or not project:
        raise Fail('ValueError', 'project is required')
    if not os.path.isabs(project):
        raise Fail('ValueError', 'project must be an absolute path')
    if not os.path.isdir(project):
        raise Fail('OSError', 'project does not exist: ' + project)
    return os.path.abspath(project)


def run(argv, cwd, data=None):
    try:
        return subprocess.run(argv, cwd=cwd, input=data, capture_output=True,
                              text=True, encoding='utf-8', errors='replace',
                              timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        raise Fail('RuntimeError', 'timed out: ' + ' '.join(argv))
    except OSError as exc:
        raise Fail('OSError', str(exc))


def detect(req):
    project = req.get('project')
    if not isinstance(project, str) or not project or not os.path.isabs(project):
        return {'detected': False}
    if not os.path.isdir(project):
        return {'detected': False}
    return {'detected': os.path.isfile(os.path.join(project, 'tsconfig.json'))}


def setup(req):
    project = project_dir(req)
    target = os.path.join(project, 'node_modules', 'typescript')
    tsc = os.path.join(target, 'bin', 'tsc')
    argv = [node_exe(), tsc, '--version']
    if req.get('plan'):
        return {'argv': argv, 'output': ''}
    lines = []
    if not os.path.exists(target):
        source = os.environ.get('GAN_TYPESCRIPT_SOURCE') or DEFAULT_TS_SOURCE
        if not os.path.isfile(os.path.join(source, 'bin', 'tsc')):
            raise Fail('OSError', 'TypeScript installation not found: ' + source)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copytree(source, target)
        lines.append('copied ' + source + ' to ' + target)
    if not os.path.isfile(tsc):
        raise Fail('OSError', 'fixture compiler is incomplete: ' + tsc)
    proc = run(argv, project)
    output = ((proc.stdout or '') + (proc.stderr or '')).strip()
    lines.append(output)
    if proc.returncode != 0 or 'Version' not in (proc.stdout or ''):
        raise Fail('RuntimeError', 'fixture compiler did not report its version: ' + output)
    return {'argv': argv, 'output': NL.join(lines)}


def translate(text):
    out = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch.isalnum() or ch in '_$':
            j = i
            while j < n and (text[j].isalnum() or text[j] in '_$'):
                j += 1
            word = text[i:j]
            out.append(TO_DIALECT.get(word, word))
            i = j
        else:
            out.append(ch)
            i += 1
    return ''.join(out)


def literals(req):
    reply = {'words': dict(WORDS), 'errors': list(ERRORS)}
    text = req.get('text')
    if text is not None:
        if not isinstance(text, str):
            raise Fail('ValueError', 'text must be a string')
        reply['text'] = translate(text)
    return reply


def rel_id(project, value):
    if not isinstance(value, str) or not value:
        raise Fail('ValueError', 'test ids must be nonempty strings')
    path = value if os.path.isabs(value) else os.path.join(project, value)
    rel = os.path.relpath(os.path.normpath(path), project)
    if rel == os.pardir or rel.startswith(os.pardir + os.sep) or os.path.isabs(rel):
        raise Fail('ValueError', 'test id escapes project: ' + value)
    return rel.replace(os.sep, '/')


def default_tests(project):
    found = []
    for base, dirs, files in os.walk(project):
        dirs[:] = sorted(d for d in dirs if d not in ('node_modules', '.git'))
        for name in sorted(files):
            if name.endswith(TEST_SUFFIXES):
                found.append(os.path.relpath(os.path.join(base, name), project).replace(os.sep, '/'))
    return found


def clean(text):
    return ''.join(ch for ch in str(text) if ch >= ' ' or ch in (chr(9), NL, chr(13)))


def case_outcome(case, test_id):
    name = case.get('name') or test_id
    skipped = case.find('skipped')
    problem = case.find('failure')
    if problem is None:
        problem = case.find('error')
    if skipped is not None:
        return {'name': name, 'outcome': 'SKIPPED', 'message': skipped.get('message') or 'skipped', 'detail': ''}
    if problem is not None:
        detail = (problem.get('message') or '') + NL + ''.join(problem.itertext())
        assertion = 'AssertionError' in detail or 'ERR_ASSERTION' in detail
        message = problem.get('message') or detail.strip()[:500] or 'failed'
        return {'name': name, 'outcome': 'BEHAVIOUR' if assertion else 'CONTRACT',
                'message': message, 'detail': detail}
    return {'name': name, 'outcome': 'PASS', 'message': '', 'detail': ''}


def read_cases(raw, test_id, proc):
    cases = []
    note = ''
    if os.path.isfile(raw):
        try:
            root = ET.parse(raw).getroot()
        except ET.ParseError as exc:
            root = None
            note = 'unreadable runner report: ' + str(exc)
        if root is not None:
            for case in root.iter('testcase'):
                cases.append(case_outcome(case, test_id))
    else:
        note = 'runner wrote no report'
    detail = ((proc.stderr or '') + (proc.stdout or ''))[-4000:]
    if not cases:
        cases.append({'name': test_id, 'outcome': 'CONTRACT',
                      'message': (note or 'no test finished') + ' (node exit ' + str(proc.returncode) + ')',
                      'detail': detail})
    elif proc.returncode != 0 and not any(c['outcome'] in ('BEHAVIOUR', 'CONTRACT') for c in cases):
        cases.append({'name': test_id + ' (runner)', 'outcome': 'CONTRACT',
                      'message': 'runner exited ' + str(proc.returncode) + ' without a reported failure',
                      'detail': detail})
    return cases


def attr(name, value):
    return ' ' + name + '=' + quoteattr(clean(value))


def build_junit(suites):
    counts = {'tests': 0, 'passed': 0, 'failed': 0, 'errors': 0, 'skipped': 0}
    body = []
    for test_id, cases in suites:
        suite = {'failed': 0, 'errors': 0, 'skipped': 0}
        rows = []
        for case in cases:
            outcome = case['outcome']
            head = '    <testcase' + attr('classname', test_id) + attr('name', case['name']) + attr('file', test_id)
            if outcome == 'PASS':
                counts['passed'] += 1
                rows.append(head + '/>')
                continue
            if outcome == 'BEHAVIOUR':
                suite['failed'] += 1
                inner = ('<failure' + attr('type', 'AssertionError') + attr('message', case['message']) + '>'
                         + escape(clean(case['detail'])) + '</failure>')
            elif outcome == 'SKIPPED':
                suite['skipped'] += 1
                inner = '<skipped' + attr('message', case['message']) + '/>'
            else:
                suite['errors'] += 1
                inner = ('<error' + attr('type', 'ContractError') + attr('message', case['message']) + '>'
                         + escape(clean(case['detail'])) + '</error>')
            rows.append(head + '>' + inner + '</testcase>')
        counts['tests'] += len(cases)
        for key in ('failed', 'errors', 'skipped'):
            counts[key] += suite[key]
        body.append('  <testsuite' + attr('name', test_id) + attr('tests', len(cases))
                    + attr('failures', suite['failed']) + attr('errors', suite['errors'])
                    + attr('skipped', suite['skipped']) + '>')
        body.extend(rows)
        body.append('  </testsuite>')
    decl = '<?xml version=' + quoteattr('1.0') + ' encoding=' + quoteattr('utf-8') + '?>'
    top = ('<testsuites' + attr('tests', counts['tests']) + attr('failures', counts['failed'])
           + attr('errors', counts['errors']) + attr('skipped', counts['skipped']) + '>')
    xml = NL.join([decl, top] + body + ['</testsuites>']) + NL
    return xml, counts


def test(req):
    project = project_dir(req)
    report = req.get('report')
    if not isinstance(report, str) or not os.path.isabs(report):
        raise Fail('ValueError', 'report must be an absolute JUnit destination')
    ids = req.get('ids')
    if ids is None:
        ids = default_tests(project)
    if not isinstance(ids, list):
        raise Fail('ValueError', 'ids must be a list of test paths')
    ordered = []
    for item in ids:
        rel = rel_id(project, item)
        if rel not in ordered:
            ordered.append(rel)
    if not ordered:
        raise Fail('ValueError', 'no test files to run')
    exe = node_exe()
    folder = os.path.dirname(report)
    if folder:
        os.makedirs(folder, exist_ok=True)
    suites = []
    events = []
    for index, test_id in enumerate(ordered):
        path = os.path.join(project, test_id.replace('/', os.sep))
        if not os.path.isfile(path):
            raise Fail('ValueError', 'test file not found: ' + test_id)
        raw = report + '.node' + str(index) + '.xml'
        if os.path.exists(raw):
            os.remove(raw)
        argv = [exe, '--test-reporter=junit', '--test-reporter-destination=' + raw, '--test', path]
        log('run: ' + ' '.join(argv))
        proc = run(argv, project)
        log(proc.stdout)
        log(proc.stderr)
        cases = read_cases(raw, test_id, proc)
        suites.append((test_id, cases))
        for case in cases:
            events.append({'id': test_id, 'name': case['name'], 'outcome': case['outcome'],
                           'message': case['message']})
    xml, counts = build_junit(suites)
    with open(report, 'w', encoding='utf-8', newline='') as handle:
        handle.write(xml)
    return {'junit': xml, 'counts': counts, 'events': events}


def tool(job, req):
    if not os.path.isfile(TOOL):
        raise Fail('OSError', 'missing adapter script: ' + TOOL)
    proc = run([node_exe(), TOOL, job], ADAPTER, json.dumps(req))
    log(proc.stderr)
    try:
        reply = json.loads(proc.stdout or '')
    except ValueError:
        raise Fail('RuntimeError', 'ts_tool ' + job + ' returned malformed output (exit ' + str(proc.returncode) + ')')
    if not isinstance(reply, dict):
        raise Fail('RuntimeError', 'ts_tool ' + job + ' returned a non-object reply')
    if proc.returncode == 2 and isinstance(reply.get('error'), dict):
        return reply, 2
    if proc.returncode != 0 or 'error' in reply:
        raise Fail('RuntimeError', 'ts_tool ' + job + ' exited ' + str(proc.returncode))
    return reply, 0


LOCAL_JOBS = {'detect': detect, 'setup': setup, 'test': test, 'literals': literals}


def main():
    job = sys.argv[1] if len(sys.argv) > 1 else ''
    try:
        raw = sys.stdin.buffer.read().decode('utf-8')
        req = json.loads(raw) if raw.strip() else {}
        if not isinstance(req, dict):
            raise Fail('ValueError', 'request must be a JSON object')
        if job in LOCAL_JOBS:
            reply, code = LOCAL_JOBS[job](req), 0
        elif job in TOOL_JOBS:
            if job != 'mutants' or req.get('project') is not None:
                project_dir(req)
            reply, code = tool(job, req)
        else:
            raise Fail('ValueError', 'unknown job: ' + job)
    except Fail as exc:
        reply, code = {'error': {'type': exc.kind, 'message': str(exc)}}, 2
    except ValueError as exc:
        reply, code = {'error': {'type': 'ValueError', 'message': str(exc)}}, 2
    except OSError as exc:
        reply, code = {'error': {'type': 'OSError', 'message': str(exc)}}, 2
    except Exception as exc:
        reply, code = {'error': {'type': 'RuntimeError', 'message': repr(exc)}}, 2
    sys.stdout.write(json.dumps(reply))
    sys.stdout.flush()
    return code


if __name__ == '__main__':
    sys.exit(main())
