"""chunk_search: structure-aware chunks and BM25 ranking for the research cache (cache-fix 7C/7S).

Claude, 2026-11-23, for plan amendment 4, option C (Andrew 7:50 PM: "lets implement C"). Owned research
code, standard library only. No new interface: research_cache_mcp.py stores the chunks as values in the
'research-chunks' namespace over the existing cache routes, and ranks them here, in Python.

The 6C draft (projects/_to_delete/cache-fix-6C-draft/research_chunks.py) held only the Postgres table and
its routes, no splitter, so the splitter below is new.

- split_document: pages ('[page N]' markers from pdf_text), then sections (markdown '#' headings,
  numbered headings like '2.1 Data and Summary Statistics', 'Table 2 ...', and a few named ones), then
  paragraphs, lines and sentences, recursively, to at most ~1,500 tokens (CHUNK_CHARS, ~4 chars/token)
  with ~10% overlap. Chunks never cross a page, so each has one page number. Each chunk keeps its
  title, page and section path; context() is the prefix the ranker and the reader see.
- bm25: Okapi BM25 (k1 1.2, b 0.75) over a chunk list; the prefix is indexed with the body.
Undo: RESEARCH_CHUNKS=0 (research_cache_mcp.py stops listing cached_chunks and storing chunks).

Vectors (job retrieval-embed-cache-2, 2026-12-02): chunk_value adds each chunk's 'vec' (watcher/retrieval_index.py
hash-v1 or the loopback embedder, int8 base64) and the value's 'embedder' and 'dim'. Backward compatible: the
chunker VERSION is unchanged, and a value without vectors still ranks (cached_chunks embeds it in memory, or
ranks by BM25 alone with GAN_EMBED=0). GAN_EMBED=0 stores no vectors.
"""
import hashlib
import math
import re

VERSION = 1
CHUNK_CHARS = 6000      # ~1,500 tokens at ~4 chars per token
OVERLAP_CHARS = 600     # ~10%
MIN_CHARS = 400         # a lone heading line shorter than this joins the block after it

_NAMED = r'(?:abstract|introduction|conclusions?|references|bibliography|appendix(?: [a-z0-9]+)?|tables|figures|acknowledgements?)'
_STOP = set('the of and to in a is for on that by with as are be this it from at or an we our their its was were '
            'which has have not but can also than these those such into more other there they all'.split())


def heading(line):
    """(depth, title) when a line looks like a heading, else None."""
    text = line.strip()
    cap = re.match(r'^((?:Table|Figure|Exhibit)\s+[0-9A-Z]+[:.])\s*(.*)', text)
    if cap:  # a caption: in PDFs it usually sits below its table, so it names its block, not what follows
        rest = re.split(r'(?<=[.!?])\s', cap[2], maxsplit=1)[0]
        return 9, (cap[1] + ' ' + rest).strip()[:80]
    if not text or len(text) > 90:
        return None
    md = re.match(r'^(#{1,6})\s+(.+?)\s*#*$', text)
    if md:
        return len(md[1]), md[2].strip()
    num = re.match(r'^((?:\d+|[A-Z])(?:\.\d+){0,3})\.?\s+([A-Z][^.!?]{1,80}\??)$', text)
    words = len(num[2].split()) if num else 0
    if num and not re.search(r'\d\s+\d', num[2]) and words <= (12 if num[1][0].isdigit() else 8):
        return num[1].count('.') + 1, f'{num[1]} {num[2]}'
    if re.fullmatch(_NAMED, text, re.I):
        return 1, text
    return None


def doc_title(text, url):
    for line in text.splitlines()[:40]:
        line = line.strip()
        md = re.match(r'^#\s+(.+)', line)
        if md:
            return md[1].strip()[:200]
        if line and not re.match(r'^\[page \d+\]$|^contents of ', line, re.I) and len(line) > 2:
            return line[:200]
    return url.rstrip('/').rsplit('/', 1)[-1][:200] or url[:200]


def _pieces(text, limit):
    """Recursive split: paragraphs, then lines, then sentences, then a hard cut."""
    if len(text) <= limit:
        return [text]
    for sep in (r'\n\s*\n', r'\n', r'(?<=[.!?])\s+'):
        parts = [p for p in re.split(sep, text) if p.strip()]
        if len(parts) > 1:
            out, current = [], ''
            for part in parts:
                joiner = '\n\n' if sep == r'\n\s*\n' else ('\n' if sep == r'\n' else ' ')
                candidate = current + joiner + part if current else part
                if len(candidate) <= limit:
                    current = candidate
                    continue
                if current:
                    out.append(current)
                if len(part) > limit:
                    out.extend(_pieces(part, limit))
                    current = ''
                else:
                    current = part
            if current:
                out.append(current)
            return out
    return [text[i:i + limit] for i in range(0, len(text), limit)]


def split_document(text, url, title=None):
    """A list of {'n', 'page', 'section', 'body'} dicts, in document order."""
    title = title or doc_title(text, url)
    pages = re.split(r'(?m)^\[page (\d+)\]\s*$', text)
    units = [(None, pages[0])] + [(int(pages[i]), pages[i + 1]) for i in range(1, len(pages) - 1, 2)]
    path, blocks = [], []          # path: [(depth, title)]
    for page, body in units:
        lines, section, captions = [], ' > '.join(t for _, t in path), []

        def flush():
            if ''.join(lines).strip():
                name = ' > '.join(([section] if section else []) + ['; '.join(captions)] * bool(captions))
                blocks.append((page, name, '\n'.join(lines).strip()))

        for line in body.splitlines():
            found = heading(line)
            if found and found[0] == 9:
                captions.append(found[1])
            elif found:
                flush()
                lines, captions = [], []
                path = [p for p in path if p[0] < found[0]] + [found]
                section = ' > '.join(t for _, t in path)
            lines.append(line)
        flush()
    room = CHUNK_CHARS - OVERLAP_CHARS
    chunks = []
    for page, section, body in blocks:
        prev = chunks[-1] if chunks else None
        if prev and prev['page'] == page and prev['section'] == section and len(prev['body']) + len(body) + 1 <= room:
            prev['body'] += '\n' + body
            continue
        if (prev and prev['page'] == page and '\n' not in prev['body'] and len(prev['body']) < MIN_CHARS
                and heading(prev['body']) and len(prev['body']) + len(body) + 1 <= room):
            prev['body'] += '\n' + body  # a lone heading joins the section that follows it on its page
            prev['section'] = section
            continue
        for piece in _pieces(body, room):
            chunks.append({'page': page, 'section': section, 'body': piece})
    for i, chunk in enumerate(chunks):
        chunk['n'] = i
        if i and chunks[i - 1]['page'] == chunk['page'] and OVERLAP_CHARS:
            tail = chunks[i - 1]['body'][-OVERLAP_CHARS:]
            if not chunk.get('_overlap'):
                chunk['body'] = '…' + tail + '\n' + chunk['body']
                chunk['_overlap'] = True
    for chunk in chunks:
        chunk.pop('_overlap', None)
    return title, chunks


def doc_hash(text):
    return hashlib.sha256(text.encode('utf-8', 'surrogatepass')).hexdigest()


def retrieval():
    """watcher/retrieval_index.py, or None (then no vectors; BM25 as before)."""
    import os
    import sys
    watcher = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'watcher')
    if watcher not in sys.path:
        sys.path.insert(0, watcher)
    try:
        import retrieval_index
        return retrieval_index
    except Exception:
        return None


def chunk_value(url, text, fetched):
    title, chunks = split_document(text, url)
    for chunk in chunks:  # the cache stores no null (_pg.py _encode); a page-less chunk omits 'page'
        if chunk.get('page') is None:
            chunk.pop('page', None)
    value = {'url': url, 'title': title, 'doc_hash': doc_hash(text), 'fetched': fetched,
             'chunker': VERSION, 'chunks': chunks}
    ri = retrieval()
    if ri is not None and ri.embedding_on() and chunks:
        eid, vecs = ri.embed([context(title, c) + '\n' + c['body'] for c in chunks])
        if eid is not None:
            for chunk, vec in zip(chunks, vecs):
                chunk['vec'] = ri.pack(vec)
            value.update(embedder=eid, dim=len(vecs[0]))
    return value


def hybrid(values, query, k):
    """(ranker, [(score, (i, j), detail)]) over chunk values: BM25 + cosine by RRF, or BM25 alone when
    embedding is off or retrieval_index.py is missing. Values without vectors are embedded in memory."""
    docs = [((i, j), context(v['title'], c) + '\n' + c['body']) for i, v in enumerate(values)
            for j, c in enumerate(v['chunks'])]
    ri = retrieval()
    if ri is None or not ri.embedding_on():
        return 'BM25', [(score, key, {'bm25': round(score, 3)}) for score, key in bm25(docs, query, k)]
    vec = {(i, j): (c.get('vec'), v.get('embedder')) for i, v in enumerate(values) for j, c in enumerate(v['chunks'])}
    ranker, ranked = ri.rank([(key, text, *vec[key]) for key, text in docs], query, k)
    label = 'hybrid BM25+cosine (RRF k=60)' if ranker == 'hybrid' else 'BM25'
    return label, [(r.get('rrf', r['bm25']), r['key'], r) for r in ranked]


def context(title, chunk):
    page = f"p.{chunk['page']}" if chunk.get('page') is not None else 'p.n/a'
    return f"[{title} | {page} | {chunk.get('section') or '(no section)'}]"


def tokens(text):
    return [w for w in re.findall(r'[a-z0-9]+', text.lower()) if (len(w) > 1 or w.isdigit()) and w not in _STOP]


def bm25(docs, query, k=4, k1=1.2, b=0.75):
    """docs: list of (key, text). Returns [(score, key)] best first, only positive scores."""
    terms = list(dict.fromkeys(tokens(query)))
    if not terms or not docs:
        return []
    bags = [tokens(text) for _, text in docs]
    avg = sum(map(len, bags)) / len(bags) or 1
    df = {t: sum(t in set(bag) for bag in bags) for t in terms}
    n = len(bags)
    scored = []
    for (key, _), bag in zip(docs, bags):
        counts = {}
        for w in bag:
            if w in df:
                counts[w] = counts.get(w, 0) + 1
        score = 0.0
        for t in terms:
            f = counts.get(t, 0)
            if f:
                idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
                score += idf * f * (k1 + 1) / (f + k1 * (1 - b + b * len(bag) / avg))
        # Adjacent query words as a phrase ("crude oil") get a small bonus.
        if len(terms) > 1 and ' '.join(terms) in ' '.join(bag):
            score *= 1.25
        if score > 0:
            scored.append((score, key))
    scored.sort(key=lambda s: -s[0])
    return scored[:k]
