"""Living spec deltas: an edit spec as a change against a codebase's living spec.

A codebase keeps one accepted spec at harness/living_specs/<codebase>/spec.md.
Each requirement there is a `### R-<id>: <title>` block (up to the next ### or ##).
An edit spec opts in with two sections:

    ## Baseline
    - living `<codebase>` `<sha12>`        the sha of the living spec it was written against

    ## Delta
    ### Added
    #### R-<new id>: <title>
    <body>
    ### Modified
    #### R-<existing id>: <title>
    <the whole new body>
    ### Removed
    - R-<existing id>

spec_check.py calls check(): a stale baseline or a bad id is refused. A spec without
## Baseline is untouched (check returns no problems), so every existing spec checks
exactly as before.

    spec_delta.py apply SPEC                      print the living spec the delta would produce
    spec_delta.py publish SPEC --quest QUEST_LOG  write it, archive the old one (needs a real QUEST: PASS)

Publishing happens only after the Gated Quest passed, so a living spec never records
a change the loop did not deliver. The archive records each published spec's sha, so
one edit spec cannot be applied twice.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIVING = HERE / 'living_specs'
ARCHIVE = HERE / 'spec_archive'

_ID = r'R-[A-Za-z0-9][A-Za-z0-9._-]*'
_REQ = re.compile(rf'^### ({_ID})\s*:', re.M)
_BASE = re.compile(r'^\s*-\s+living\s+`([a-z0-9][a-z0-9_-]*)`\s+`([0-9a-f]{12})`\s*$')
_PASS = re.compile(r'^QUEST: PASS\. ', re.M)   # the published pass line; dry runs say "PASS (dry run" / "PASS on verdict"


def _section(text, name):
    m = re.search(rf'^## {name}[ \t]*\n(.*?)(?=^## |\Z)', text, re.M | re.S)
    return m.group(1) if m else None


def sha12(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()[:12]


def baseline(text):
    """(codebase, sha12) from ## Baseline, None when absent; ValueError when malformed."""
    body = _section(text, 'Baseline')
    if body is None:
        return None
    lines = [l for l in body.splitlines() if l.strip()]
    m = _BASE.fullmatch(lines[0]) if len(lines) == 1 else None
    if not m:
        raise ValueError('## Baseline expects exactly one line: - living `<codebase>` `<sha12>`')
    return m.group(1), m.group(2)


def living_path(codebase, root=None):
    return Path(root or LIVING) / codebase / 'spec.md'


def requirements(living):
    """{id: (start, end)} spans of each ### R-id block in the living spec."""
    out, marks = {}, list(_REQ.finditer(living))
    for i, m in enumerate(marks):
        nxt = re.compile(r'^#{2,3} ', re.M).search(living, m.end())
        end = nxt.start() if nxt else len(living)
        if m.group(1) in out:
            raise ValueError(f'living spec repeats requirement {m.group(1)}')
        out[m.group(1)] = (m.start(), end)
    return out


def delta(text):
    """{'added': [(id, block)], 'modified': [(id, block)], 'removed': [id]} from ## Delta."""
    body = _section(text, 'Delta')
    if body is None:
        raise ValueError('## Baseline needs a ## Delta section')
    parts = dict.fromkeys(('added', 'modified', 'removed'))
    for m in re.finditer(r'^### (Added|Modified|Removed)[ \t]*\n(.*?)(?=^### |\Z)', body, re.M | re.S):
        key = m.group(1).lower()
        if parts[key] is not None:
            raise ValueError(f'## Delta has ### {m.group(1)} twice')
        parts[key] = m.group(2)
    out = {'added': [], 'modified': [], 'removed': []}
    for key in ('added', 'modified'):
        chunk = parts[key] or ''
        heads = list(re.finditer(rf'^#### ({_ID})\s*:(.*)$', chunk, re.M))
        if chunk.strip() and not heads:
            raise ValueError(f'### {key.title()} expects #### R-<id>: <title> blocks')
        for i, h in enumerate(heads):
            end = heads[i + 1].start() if i + 1 < len(heads) else len(chunk)
            block = '### ' + chunk[h.start() + 5:end].rstrip() + '\n'
            out[key].append((h.group(1), block))
    for line in (parts['removed'] or '').splitlines():
        if not line.strip():
            continue
        m = re.fullmatch(rf'\s*-\s+({_ID})\s*', line)
        if not m:
            raise ValueError('### Removed expects lines of the form - R-<id>')
        out['removed'].append(m.group(1))
    if not any(out.values()):
        raise ValueError('## Delta is empty')
    return out


def problems(text, root=None):
    """spec_check's view: [] when the spec has no ## Baseline or the delta is valid."""
    try:
        base = baseline(text)
    except ValueError as exc:
        return [str(exc)]
    if base is None:
        return []
    codebase, want = base
    path = living_path(codebase, root)
    if not path.is_file():
        return [f'## Baseline: no living spec for {codebase} at {path}']
    living = path.read_text(encoding='utf-8')
    now = sha12(living)
    if now != want:
        return [f'## Baseline is stale: living spec is now {now}']
    try:
        reqs, d = requirements(living), delta(text)
    except ValueError as exc:
        return [str(exc)]
    out, seen = [], set()
    for key in ('added', 'modified', 'removed'):
        for rid in (r if key == 'removed' else r[0] for r in d[key]):
            if rid in seen:
                out.append(f'## Delta names {rid} more than once')
            seen.add(rid)
            if key == 'added' and rid in reqs:
                out.append(f'## Delta: Added {rid} already exists in the living spec')
            if key != 'added' and rid not in reqs:
                out.append(f'## Delta: {key.title()} {rid} is not in the living spec')
    return out


def apply(text, root=None):
    """The living spec text after the delta; ValueError if the delta does not check."""
    bad = problems(text, root)
    if bad:
        raise ValueError('; '.join(bad))
    if baseline(text) is None:
        raise ValueError('the spec has no ## Baseline: nothing to apply')
    codebase, _ = baseline(text)
    living = living_path(codebase, root).read_text(encoding='utf-8')
    d, spans = delta(text), requirements(living)
    edits = [(spans[rid], block) for rid, block in d['modified']]
    edits += [(spans[rid], '') for rid in d['removed']]
    for (start, end), block in sorted(edits, key=lambda e: e[0][0], reverse=True):
        tail = living[end:]
        # a replaced block keeps one blank line before whatever followed it; a removed one leaves nothing
        living = living[:start] + (block + ('\n' if tail.strip() else '') if block else '') + tail
    if d['added']:
        living = living.rstrip('\n') + '\n\n' + '\n'.join(block for _, block in d['added'])
    return living


def publish(spec, quest_log, root=None, archive=None):
    spec = Path(spec)
    text = spec.read_text(encoding='utf-8')
    log = Path(quest_log)
    if not log.is_file() or not _PASS.search(log.read_text(encoding='utf-8', errors='replace')):
        raise ValueError('publish needs the log of a passing Gated Quest (a "QUEST: PASS." line; dry runs do not count)')
    base = baseline(text)
    if base is None:
        raise ValueError('the spec has no ## Baseline: nothing to publish')
    codebase = base[0]
    arch = Path(archive or ARCHIVE) / codebase
    spec_sha = hashlib.sha256(text.encode('utf-8')).hexdigest()
    ledger = arch / 'published.jsonl'
    if ledger.is_file() and any(json.loads(l).get('spec_sha') == spec_sha
                                for l in ledger.read_text(encoding='utf-8').splitlines() if l.strip()):
        raise ValueError('this edit spec was already published')
    new = apply(text, root)
    path = living_path(codebase, root)
    old = path.read_text(encoding='utf-8')
    stamp = _dt.datetime.now(_dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    dest = arch / f'{stamp}-{spec.parent.name}'
    dest.mkdir(parents=True)
    (dest / 'living-before.md').write_text(old, encoding='utf-8')
    shutil.copy2(spec, dest / 'edit-spec.md')
    shutil.copy2(log, dest / 'quest.log')
    tmp = path.with_suffix('.tmp')
    tmp.write_text(new, encoding='utf-8')
    tmp.replace(path)
    with ledger.open('a', encoding='utf-8') as f:
        f.write(json.dumps({'spec_sha': spec_sha, 'spec': str(spec), 'from': sha12(old),
                            'to': sha12(new), 'at': stamp, 'archive': str(dest)}) + '\n')
    return sha12(old), sha12(new), dest


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('apply').add_argument('spec')
    p = sub.add_parser('publish'); p.add_argument('spec'); p.add_argument('--quest', required=True)
    a = ap.parse_args(argv)
    try:
        if a.cmd == 'apply':
            sys.stdout.write(apply(Path(a.spec).read_text(encoding='utf-8')))
        else:
            old, new, dest = publish(a.spec, a.quest)
            print(f'published: living spec {old} -> {new}; archived at {dest}')
    except (ValueError, OSError) as exc:
        print(f'REFUSED: {exc}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
