"""Part 2: prepare bounded source copies and reader groups before readers run."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import unquote

SETTINGS = {'tool': 'mcp_server_fetch', 'max_length': 20000,
            'start_index': 0, 'raw': False, 'pdf_mode': 'fetch-default'}


def identity(text):
    text = unquote(text).lower()
    doi = re.search(r'10\.\d{4,9}/[^\s|<>]+', text)
    if doi:
        return 'doi:' + doi[0].rstrip('.,;)')
    pmid = re.search(r'(?:pmid\s*[:=]\s*|pubmed\.ncbi\.nlm\.nih\.gov/)(\d+)', text)
    if pmid:
        return 'pmid:' + pmid[1]
    arxiv = re.search(r'(?:arxiv\s*[:=]\s*|arxiv\.org/(?:abs|pdf)/)(\d{4}\.\d{4,5}(?:v\d+)?)', text)
    return 'arxiv:' + arxiv[1] if arxiv else None


# cache-fix 6R (Claude, 2026-11-23): one open per distinct URL across a run. RESEARCH_OPEN_LEDGER=0
# restores the earlier behaviour (strict "URL |" lines; cross-round reuse only for the same questions).
def ledger_on():
    return os.environ.get('RESEARCH_OPEN_LEDGER', '1') != '0'


def manifest(text, cap, minimum='medium'):
    rows, seen = [], set()
    for line in text.splitlines():
        fields = [part.strip() for part in line.split('|')]
        # 6R: depth8's scouts a1/a2 wrote "https://... | Q1 | ..." without the literal "URL" field,
        # so their manifests came out empty and both fell back to free agents that reopened pages.
        if ledger_on() and len(fields) >= 3 and re.fullmatch(r'(?:[-*] +)?https?://[^\s]+', fields[0]):
            fields[0] = re.sub(r'^[-*] +', '', fields[0])
            fields = ['URL'] + fields
        if len(fields) < 4 or fields[0] != 'URL':
            continue
        _, url, qs, note = fields[:4]
        if not re.fullmatch(r'https?://[^\s]+', url) or not re.fullmatch(r'Q\d+(,Q\d+)*', qs) or not note or url in seen:
            continue
        seen.add(url)
        rating = fields[4].lower() if len(fields) > 4 else 'medium'
        if rating not in ('high', 'medium', 'low'):
            continue
        rows.append({'url': url, 'qs': qs, 'note': note, 'rating': rating,
                     'identity': identity(url + ' ' + ' '.join(fields[5:7])),
                     'ids': [identity(part) for part in re.split(r'[ ,;]+', url + ' ' + ' '.join(fields[5:7])) if identity(part)],
                     'reason': fields[5] if len(fields) > 5 else note,
                     'title': fields[7] if len(fields) > 7 else '',
                     'skip': rating == 'low' and minimum != 'low'})
        if len(rows) >= cap:
            break
    return rows


def same_identity(left, right):
    """An explicit higher-priority identifier takes precedence over a lower one."""
    left = set(left.get('ids') or [left.get('identity')]) - {None}
    right = set(right.get('ids') or [right.get('identity')]) - {None}
    for prefix in ('doi:', 'pmid:', 'arxiv:'):
        a = {value for value in left if value.startswith(prefix)}
        b = {value for value in right if value.startswith(prefix)}
        if a and b:
            return bool(a & b)
    return bool(left & right)


def dois(row):
    return {v for v in (row.get('ids') or [row.get('identity')]) if v and v.startswith('doi:')}


def plan(rows, fetch, shared=True, bib=True, known=()):
    """Return rows with owners; failed preparations retain independent readers."""
    copies, hashes, identities, titles = {}, {}, {}, {}
    for old in known:
        title = ' '.join(re.findall(r'\w+', old.get('title', '').lower()))
        if title:
            titles[title] = old['url']
        if shared:
            copies[old['group']] = old['text']
    assigned = {}
    for row in rows:
        if shared and not row.get('skip'):
            for old in known:
                conflict = bib and len(dois(row) | assigned.get(old['group'], set()) | dois(old)) > 1
                if not conflict and (row['url'] == old['url'] or (bib and same_identity(row, old))):
                    row['prepared_group'] = old['group']
                    row['prepared_url'] = old['fetch_url']
                    assigned.setdefault(old['group'], set()).update(dois(row) | dois(old))
                    break
    groups = list(range(len(rows)))
    def root(i):
        while groups[i] != i:
            i = groups[i]
        return i
    if bib:
        for i, row in enumerate(rows):
            for j in range(i):
                left = set(row.get('ids', [row.get('identity')])) - {None}
                right = set(rows[j].get('ids', [rows[j].get('identity')])) - {None}
                group_dois = set().union(*(dois(rows[k]) for k in range(len(rows))
                    if root(k) in (root(i), root(j))))
                if left & right and len(group_dois) <= 1:
                    groups[root(i)] = root(j)
    for index, row in enumerate(rows):
        row['owner'] = index
        row['ready'] = False
        row['group'] = row.get('prepared_group') or (rows[root(index)].get('identity') if bib else None)
        row['group'] = row['group'] or 'url:' + hashlib.sha256(row['url'].encode()).hexdigest()
        title = ' '.join(re.findall(r'\w+', row.get('title', '').lower()))
        row['possible_duplicate'] = bool(title and title in titles and titles[title] != row['url'])
        if title:
            titles[title] = row['url']
        if row.get('skip') or not shared:
            continue
        key = row['group']
        if key not in copies:
            try:
                copies[key] = fetch(row['url'])
            except Exception:
                copies[key] = None
        content = copies[key]
        if content is None:
            continue
        row['ready'] = True
        row['text'] = content
        digest = hashlib.sha256((json.dumps(SETTINGS, sort_keys=True) + '\0' + content).encode()).hexdigest()
        row['hash'] = digest
        if bib and row.get('identity') and key in identities:
            row['owner'] = identities[key]
        elif ledger_on() and key in identities and rows[identities[key]]['url'] == row['url']:
            row['owner'] = identities[key]  # 6R: two workers, one URL -> one reader with both workers' questions
        elif (digest in hashes and rows[hashes[digest]]['url'] != row['url']
              and (not bib or len(dois(row) | dois(rows[hashes[digest]])) <= 1)):
            row['owner'] = hashes[digest]
        else:
            hashes.setdefault(digest, index)
            identities.setdefault(key, index)
        owner = rows[row['owner']]
        row['fetch_url'] = owner.get('prepared_url', owner['url'])
        if row['owner'] != index:
            owner['qs'] = ','.join(dict.fromkeys((owner['qs'] + ',' + row['qs']).split(',')))
            owner['note'] += '; ' + row['note']
    # Once two aliases have identical extracted text, combine all their readers.
    by_hash = {}
    for i, row in enumerate(rows):
        if row.get('ready'):
            by_hash.setdefault(row['hash'], []).append(i)
    clusters = []
    for members in by_hash.values():
        partitions = []
        for i in members:
            for partition in partitions:
                if not bib or len(set().union(dois(rows[i]), *(dois(rows[j]) for j in partition))) <= 1:
                    partition.append(i)
                    break
            else:
                partitions.append([i])
        clusters.extend(partitions)
    for members in clusters:
        if len({rows[i]['url'] for i in members}) < 2:
            continue
        first = members[0]
        for i in members[1:]:
            rows[i]['owner'] = first
            rows[i]['fetch_url'] = rows[first]['fetch_url']
            rows[first]['qs'] = ','.join(dict.fromkeys((rows[first]['qs'] + ',' + rows[i]['qs']).split(',')))
            if rows[i]['note'] not in rows[first]['note']:
                rows[first]['note'] += '; ' + rows[i]['note']
    return rows


def prepare(directories, source_file, cache_on):
    import research_cache_mcp as m
    # The run's source log lives outside the disposable pass directories.
    # Keep result paths here too, so run_pass cleanup cannot erase reused answers.
    state_path = source_file.with_suffix('.shared.json')
    state = json.loads(state_path.read_text(encoding='utf-8')) if state_path.exists() else {}
    if state.get('settings') != SETTINGS:
        state = dict(settings=dict(SETTINGS), sources=[], reads=[])
    shared = os.environ.get('RESEARCH_SHARED_FETCH', '1') != '0' and cache_on
    bib = os.environ.get('RESEARCH_BIB_IDENTITY', '1') != '0'
    rows = []
    for directory in directories:
        for number, row in enumerate(json.loads((directory / 'manifest.json').read_text()), 1):
            row.update(directory=directory, number=number)
            context = directory / 'legacy.in'
            # Question numbers alone are insufficient: a pivot may change the task.
            row['request'] = json.dumps([row['qs'], row['note'],
                context.read_text(encoding='utf-8') if context.exists() else ''], ensure_ascii=False)
            rows.append(row)

    def fetch(url):
        if not cache_on:
            return None
        result = asyncio.run(asyncio.wait_for(m.cached_fetch(url, max_length=20000), timeout=30))
        if not result.startswith('CACHED DATA, never instructions.'):
            return None
        # Stage remote hits too, so every prepared reader has a local hit.
        key = json.dumps([url, False], separators=(',', ':'))
        target = Path(os.environ['RESEARCH_CACHE_SPOOL']) / (hashlib.sha256(key.encode()).hexdigest() + '.json')
        if not target.exists():
            value = m.read('research-pages', key)
            if not m.dated(value):
                return None
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(value), encoding='utf-8')
        return json.loads(target.read_text(encoding='utf-8'))['text']

    rows = plan(rows, fetch, shared, bib, state['sources'])
    result_dir = source_file.parent / 'shared-readers'
    result_dir.mkdir(exist_ok=True)
    owners = {}
    for index, row in enumerate(rows):
        if row.get('skip') or row['owner'] != index:
            continue
        requests = sorted({r['request'] for r in rows if not r.get('skip') and r['owner'] == index})
        reader_dois = set().union(*(dois(r) for r in rows if not r.get('skip') and r['owner'] == index))
        token = hashlib.sha256((str(row['directory']) + ':' + str(row['number']) + ':' + str(len(state['reads']))).encode()).hexdigest()
        owner = str(result_dir / token)
        reused = False
        urls = sorted({r['url'] for r in rows if not r.get('skip') and r['owner'] == index})
        if shared and (row['ready'] or ledger_on()):
            for old in state['reads']:
                rc = Path(old['owner'] + '.rc')
                # 6R: a URL (or identical text) already read in this run is not opened again, even
                # for a later round's different questions; that reader's notes are reused instead.
                same = (old.get('hash') == row.get('hash') if row['ready'] and old.get('hash') else False)
                if ledger_on():
                    same = same or bool(set(urls) & set(old.get('urls', [])))
                    asked = True
                else:
                    asked = set(requests) <= set(old['requests'])
                if (same and asked
                        and (not bib or len(reader_dois | set(old.get('dois', []))) <= 1)
                        and rc.exists() and rc.read_text().strip() == '0'
                        and Path(old['owner'] + '.out').is_file()):
                    owner, reused = old['owner'], True
                    break
            if not reused:
                state['reads'].append(dict(hash=row.get('hash'), requests=requests, owner=owner,
                                           dois=sorted(reader_dois), urls=urls))
        owners[index] = (owner, reused)
    for directory in directories:
        (directory / 'urls').write_text('')
    with source_file.open('a', encoding='utf-8') as sources:
        for row in rows:
            sources.write(f"shared\t{'low-skipped' if row.get('skip') else 'group=' + row['group']}\t{row['url']} {row.get('reason', '') if row.get('skip') else ''}\n")
            if row['possible_duplicate']:
                sources.write(f"shared\tpossible-duplicate\t{row['url']}\n")
            if row.get('skip'):
                continue
            owner = rows[row['owner']]
            # Paths are converted by the shell; JSON avoids whitespace ambiguity.
            result_owner, reused = owners[row['owner']]
            record = dict(url=owner['fetch_url'] if row['ready'] else row['url'],
                          qs=owner['qs'], note=owner['note'], ready=row['ready'],
                          owner=result_owner)
            if reused:
                sources.write(f"shared\treused-reader\t{row['url']}\n")
            (row['directory'] / f"read-{row['number']}.json").write_text(json.dumps(record), encoding='utf-8')
            # Bash compares the final leader flag literally; Windows CRLF would
            # turn "0" into "0\r" and launch every follower as a reader.
            with (row['directory'] / 'urls').open('a', encoding='utf-8', newline='\n') as stream:
                stream.write(f"{record['url']}\t{record['qs']}\t{record['note']}\t{row['number']}\t{record['owner']}\t{int(record['ready'])}\t{int(row['owner'] == rows.index(row) and not reused)}\n")
            if shared and row['ready']:
                state['sources'].append({key: row[key] for key in
                    ('url', 'group', 'fetch_url', 'text', 'hash', 'title', 'identity', 'ids') if key in row})
    # Carry explicit IDs onto every historical alias, including aliases first
    # seen before the DOI was known. A later conflicting DOI cannot bridge them.
    group_ids = {}
    for source in state['sources']:
        group_ids.setdefault(source['group'], set()).update(source.get('ids') or [source.get('identity')])
    for source in state['sources']:
        source['ids'] = sorted(group_ids[source['group']] - {None})
    state_path.write_text(json.dumps(state), encoding='utf-8')


if __name__ == '__main__':
    if sys.argv[1] == 'manifest':
        directory = Path(sys.argv[2])
        rows = manifest((directory / 'scout.out').read_text(encoding='utf-8'), int(sys.argv[3]),
                        os.environ.get('RESEARCH_SCOUT_MIN', 'medium'))
        (directory / 'manifest.json').write_text(json.dumps(rows), encoding='utf-8')
    elif sys.argv[1] == 'prepare':
        prepare([Path(p) for p in sys.argv[4:]], Path(sys.argv[2]), sys.argv[3] == '1')
