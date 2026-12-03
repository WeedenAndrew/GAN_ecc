"""One shared retrieval index: exact chunks, local embeddings, hybrid ranking, cached in memory only.

Andrew 2026-12-02 2:15 PM: "assure that the returval for the coding specs as well as apply any retrival to be
chunked embedded and pushed through the cache for low cost lokup and retreival that stays confined with memory".
Job retrieval-embed-cache-2 (Claude).

Chunks   chunk(text) cuts at section headings (chunk_search.heading), then at paragraph, line, sentence or
         word boundaries near CHUNK chars (solution_memory.chunks); "".join() gives the text back exactly.
         Each chunk carries its sha256, source, section path, char offset and n/of.
Embed    embed(texts) -> (embedder_id, vectors). Default "hash-v1": standard library only, deterministic, no
         model, no network: 384-dim signed feature hashing (blake2b, never Python's hash()) of lowercased word
         unigrams and bigrams, identifier subtokens (camelCase, snake_case, :: and . split) and char 4-grams,
         each weighted 1 + log(tf), L2-normalised; stored as int8 in base64. Optional: GAN_EMBED_URL at a
         loopback address that already answers (e.g. a running Ollama /api/embed, GAN_EMBED_MODEL already
         pulled). Any other host is refused; nothing is installed or pulled; no key, no cloud. On any failure
         it falls back to hash-v1 and says so. Vectors from different embedders are never compared: a chunk
         stored under another embedder is re-embedded in memory with the current one.
         GAN_EMBED=0: no embedding anywhere, pure BM25.
Rank     BM25 (chunk_search.bm25) plus cosine, fused by reciprocal rank fusion (k=60). Results say ranker
         "hybrid" or "bm25" and give the scores.
Store    custom_Database namespace gan-retrieval only, as Cascade entries: L1 this process, L2 with the same
         7-day sliding window (a hit slides last_used), L3 built from disk. Keys <corpus>:<source-sha>:<n>, so an
         edited source misses by fingerprint. The sweep (sync_overseer_harness.py) cold-saves evicted entries
         through lookup_cache.important() into gan-lookup-cold. L2 down: answered from L1/L3, and said so.
         No content or vector goes anywhere else; the only network is the optional loopback embedder.
"""
from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import sys
import threading
import time
from urllib.parse import urlsplit

WATCHER = Path(__file__).resolve().parent
REPO = WATCHER.parent
for _p in (WATCHER, REPO / "research"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
import chunk_search  # noqa: E402
import lookup_cache  # noqa: E402

NAMESPACE = "gan-retrieval"
DIM = 384
HASH_ID = "hash-v1"
CHUNK = 2000      # fewer L2 entries: the local cache service slows under many small writes
RRF_K = 60
# A cosine below this is hashing noise (unrelated words measured at 0.04-0.07 over the specs), not a match.
MIN_COSINE = 0.1
FIND_MAX = 4000
PAGE_MAX = 8000
L2_WORKERS = 2   # gentle: 8 parallel PUTs stalled the local cache service for ~5 min on 2026-12-02
WORD = re.compile(r"[a-z0-9]+")
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:(?:::|\.)[A-Za-z_][A-Za-z0-9_]*)*")
CAMEL = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|[0-9]+")
LOOPBACK_NAMES = ("localhost",)


def embedding_on():
    return os.environ.get("GAN_EMBED", "1") != "0"


# ---- chunks -------------------------------------------------------------------------------------

def _cut(text, size):
    """solution_memory.chunks: boundary cuts near size that reassemble exactly (kept here: no import cycle)."""
    out, start = [], 0
    while start < len(text):
        end = start + size
        if end >= len(text):
            out.append(text[start:])
            break
        window = text[start:end]
        cut = next((window.rfind(sep) + len(sep) for sep in ("\n\n", "\n", ". ", " ")
                    if window.rfind(sep) >= size // 2), size)
        out.append(text[start:start + cut])
        start += cut
    return out


def chunk(text, source, size=CHUNK):
    """[{n, of, offset, section, source, sha256, text}] in order; "".join(c["text"]) == text."""
    sections, path, start, offset = [], [], 0, 0
    lines = text.splitlines(keepends=True)
    current = ""
    for line in lines:
        found = chunk_search.heading(line)
        if found and found[0] != 9 and offset > start:
            sections.append((start, current, text[start:offset]))
            start = offset
        if found and found[0] != 9:
            path = [p for p in path if p[0] < found[0]] + [found]
            current = " > ".join(t for _, t in path)
        offset += len(line)
    if offset > start or not sections:
        sections.append((start, current, text[start:]))
    out = []
    for begin, section, body in sections:
        at = begin
        for piece in _cut(body, size) if body else [""]:
            if piece or not out:
                out.append({"offset": at, "section": section, "source": source, "text": piece,
                            "sha256": hashlib.sha256(piece.encode("utf-8", "surrogatepass")).hexdigest()})
            at += len(piece)
    for n, c in enumerate(out):
        c.update(n=n, of=len(out))
    return out


# ---- embedding ------------------------------------------------------------------------------------

def _ident_parts(token):
    parts = []
    for piece in re.split(r"::|\.|_+", token):
        parts += [p.lower() for p in CAMEL.findall(piece)]
    return [p for p in parts if p]


def features(text):
    """{feature: count}: word unigrams and bigrams, identifier subtokens (and the joined identifier), char 4-grams."""
    counts = {}

    def add(f, by=1):
        counts[f] = counts.get(f, 0) + by
    words = WORD.findall(text.lower())
    for w in words:
        add("w:" + w)
    for a, b in zip(words, words[1:]):
        add("b:" + a + " " + b)
    for token in IDENT.findall(text):
        parts = _ident_parts(token)
        if len(parts) > 1:
            for p in parts:
                add("i:" + p)
        if parts:
            add("j:" + "".join(parts))
    flat = " ".join(text.lower().split())
    for i in range(len(flat) - 3):
        add("c:" + flat[i:i + 4])
    return counts


GROUP_WEIGHT = {"w": 1.0, "b": 0.7, "i": 1.0, "j": 1.2, "c": 0.35}


def hash_vector(text):
    vec = [0.0] * DIM
    for f, tf in features(text).items():
        h = int.from_bytes(hashlib.blake2b(f.encode("utf-8", "surrogatepass"), digest_size=8).digest(), "big")
        vec[h % DIM] += (1.0 if (h >> 40) & 1 else -1.0) * (1.0 + math.log(tf)) * GROUP_WEIGHT[f[0]]
    norm = math.sqrt(sum(x * x for x in vec))
    return [x / norm for x in vec] if norm else vec


def pack(vec):
    """int8 base64 (scaled by the largest magnitude; cosine does not depend on the scale)."""
    peak = max((abs(x) for x in vec), default=0.0) or 1.0
    q = bytes((round(x / peak * 127) & 0xFF) for x in vec)
    return base64.b64encode(q).decode("ascii")


def unpack(text):
    raw = base64.b64decode(text)
    vec = [b - 256 if b > 127 else b for b in raw]
    norm = math.sqrt(sum(x * x for x in vec))
    return [x / norm for x in vec] if norm else [0.0] * len(vec)


def cosine(a, b):
    return sum(x * y for x, y in zip(a, b)) if len(a) == len(b) else 0.0


def loopback(url):
    """'' when url is http(s) on a loopback host, else why it is refused."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return "GAN_EMBED_URL is not a URL"
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return "GAN_EMBED_URL must be http(s)://<loopback>"
    host = parts.hostname.lower()
    if host in LOOPBACK_NAMES:
        return ""
    try:
        if ipaddress.ip_address(host).is_loopback:
            return ""
    except ValueError:
        pass
    return f"refused GAN_EMBED_URL host {host!r}: only 127.0.0.1, localhost or ::1"


class LocalEmbedder:
    """A loopback embedder that already answers (Ollama /api/embed shape: {model, input} -> {embeddings})."""

    def __init__(self, url, model, timeout=10.0):
        self.url, self.model, self.timeout = url, model, timeout
        self.id = None

    def __call__(self, texts):
        import urllib.request
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never through a proxy
        body = json.dumps({"model": self.model, "input": list(texts)}).encode("utf-8")
        req = urllib.request.Request(self.url, data=body, headers={"Content-Type": "application/json"}, method="POST")
        with opener.open(req, timeout=self.timeout) as response:
            got = json.loads(response.read())
        vectors = got.get("embeddings")
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise ValueError("embedder returned no embeddings")
        out = []
        for v in vectors:
            norm = math.sqrt(sum(float(x) * float(x) for x in v)) or 1.0
            out.append([float(x) / norm for x in v])
        self.id = f"local:{self.model}:{len(out[0]) if out else 0}"
        return out


_local_state: dict = {"note": None}


def current():
    """(embedder_id or None, note). None: embedding is off (GAN_EMBED=0)."""
    if not embedding_on():
        return None, "GAN_EMBED=0: BM25 only"
    url = os.environ.get("GAN_EMBED_URL", "").strip()
    if not url:
        return HASH_ID, None
    why = loopback(url)
    if why:
        return HASH_ID, why + "; using hash-v1"
    model = os.environ.get("GAN_EMBED_MODEL", "").strip()
    if not model:
        return HASH_ID, "GAN_EMBED_URL set without GAN_EMBED_MODEL; using hash-v1"
    if _local_state.get("failed") == (url, model):
        return HASH_ID, _local_state["note"]
    return f"local:{model}", None


def embed(texts, embedder_id=None):
    """(embedder_id, unit vectors) for texts; embedder_id None means the current one. A local embedder that
    fails falls back to hash-v1, and embed_note() says why."""
    texts = list(texts)
    wanted, _ = current() if embedder_id is None else (embedder_id, None)
    if wanted is None:
        return None, [None] * len(texts)
    if wanted.startswith("local:"):
        url, model = os.environ.get("GAN_EMBED_URL", "").strip(), os.environ.get("GAN_EMBED_MODEL", "").strip()
        if not loopback(url) and model and wanted.split(":")[1] == model and _local_state.get("failed") != (url, model):
            try:
                emb = LocalEmbedder(url, model)
                vectors = emb(texts) if texts else []
                return f"local:{model}", vectors
            except Exception as error:
                _local_state.update(failed=(url, model),
                                    note=f"local embedder at {url} failed ({type(error).__name__}); fell back to hash-v1")
        return HASH_ID, [hash_vector(t) for t in texts]
    return HASH_ID, [hash_vector(t) for t in texts]


def embed_note():
    return current()[1]


# ---- ranking --------------------------------------------------------------------------------------

def rank(docs, query, k):
    """docs: [(key, text, packed vector or None, embedder_id or None)]. Returns (ranker, [{key, rrf, bm25,
    cosine}]) best first. Cosine only against vectors of the query's embedder; others re-embedded in memory."""
    if not docs:
        return ("bm25" if current()[0] is None else "hybrid"), []
    bm = chunk_search.bm25([(key, text) for key, text, _, _ in docs], query, k=len(docs))
    bm_rank = {key: (i, score) for i, (score, key) in enumerate(bm)}
    eid, _ = current()
    if eid is None:
        return "bm25", [{"key": key, "bm25": round(score, 3)} for score, key in bm[:k]]
    eid, (qvec,) = embed([query])
    stale = [(i, text) for i, (_, text, vec, vid) in enumerate(docs) if not vec or vid != eid]
    fresh = dict(zip((i for i, _ in stale), embed([t for _, t in stale], eid)[1])) if stale else {}
    cos = []
    for i, (key, _, vec, vid) in enumerate(docs):
        v = fresh[i] if i in fresh else unpack(vec)
        cos.append((cosine(qvec, v), key))
    cos.sort(key=lambda c: -c[0])
    cos_rank = {key: (i, score) for i, (score, key) in enumerate(cos) if score >= MIN_COSINE}
    fused = {}
    for key in set(bm_rank) | set(cos_rank):
        fused[key] = sum(1.0 / (RRF_K + r[0] + 1) for r in (bm_rank.get(key), cos_rank.get(key)) if r)
    order = sorted(fused, key=lambda key: -fused[key])[:k]
    return "hybrid", [{"key": key, "rrf": round(fused[key], 5),
                       "bm25": round(bm_rank[key][1], 3) if key in bm_rank else 0.0,
                       "cosine": round(cos_rank[key][1], 3) if key in cos_rank else 0.0} for key in order]


# ---- the index (L1 / L2 gan-retrieval / L3 disk) --------------------------------------------------

def l2_budget():
    """Seconds the L2 phase may take before a reply is built from disk instead. The local cache service has
    answered one call in 0.5-5 s and stalled under load, and a disk rebuild of every spec takes ~0.5 s."""
    return float(os.environ.get("GAN_RETRIEVAL_L2_SECONDS", "3"))


def entry_key(corpus, source_sha, n):
    return f"{corpus}:{source_sha}:{n}"


class Index:
    """Chunks with vectors per (corpus, source fingerprint). L1 here, L2 gan-retrieval, L3 build()."""

    def __init__(self, store, cold=None, clock=time.time, background=False):
        self.store, self.cold, self.clock = store, cold, clock
        self.cascade = lookup_cache.Cascade(store, clock, background=background, cold=cold)
        self.cascade.flush = lambda: None   # no lookup day counters in gan-retrieval
        self.l1 = {}                        # (corpus, sha) -> {"chunks": [...], "touched": t}
        self.lock = threading.Lock()

    def _payloads(self, chunks, corpus, sha):
        eid, _ = current()
        vecs = embed([c["section"] + "\n" + c["text"] for c in chunks])[1] if eid else [None] * len(chunks)
        used = embed_used(eid)
        out = []
        for c, v in zip(chunks, vecs):
            p = {**c, "corpus": corpus, "source_sha": sha}
            if v is not None:
                p.update(embedder=used, dim=len(v), vec=pack(v))
            out.append(p)
        return out

    def _entry(self, payload, now):
        return {"source_sha": payload["source_sha"], "sha": lookup_cache.digest(payload), "payload": payload,
                "last_used": now, "first_seen": now, "bytes": len(lookup_cache.canonical(payload).encode("utf-8"))}

    def put(self, corpus, sha, chunks, sync=False):
        """Store chunks (embedding them) in L1 and L2. sync: write now and cold-save if L2 refuses (docs:
        nothing on disk rebuilds them). Returns (payloads, note or None)."""
        now = self.clock()
        payloads = self._payloads(chunks, corpus, sha)
        self.l1[(corpus, sha)] = {"chunks": payloads, "touched": now}
        note = None
        items = [(entry_key(corpus, sha, p["n"]), self._entry(p, now)) for p in payloads]
        if not sync:
            self.cascade.later(self.put_many, items)   # one queued task; its PUTs go out in parallel
            return payloads, note
        try:
            self.put_many(items)
        except Exception as error:
            note = f"gan-retrieval unreachable ({type(error).__name__}); kept in L1 and cold-saved"
            if self.cold is not None:
                for p in payloads:
                    try:
                        self.cold.save(corpus, f"{sha}:{p['n']}", p, now, now, now)
                    except Exception:
                        pass
        return payloads, note

    def put_many(self, items):
        """PUT [(key, entry)] to L2 one at a time, on the background writer (parallel PUTs stalled the local
        cache service on 2026-12-02). Raises the first error after all have been tried."""
        ttl = self.cascade.native_ttl()

        def one(item):
            try:
                self.store.put(item[0], item[1], ttl)
                return None
            except Exception as error:
                return error
        errors = [one(i) for i in items]
        first = next((e for e in errors if e is not None), None)
        if first is not None:
            raise first

    def _l2_listing(self, corpus):
        """{sha: [keys]} for corpus in L2 (one keys call)."""
        held = {}
        for key in self.store.keys(corpus + ":"):
            rest = key[len(corpus) + 1:]
            sha, _, n = rest.rpartition(":")
            if sha and n.isdigit():
                held.setdefault(sha, []).append(key)
        return held

    def _read_l2(self, keys):
        def one(key):
            try:
                return key, self.store.get(key)
            except Exception:
                return key, None
        if len(keys) <= 1:
            return dict(map(one, keys))
        with ThreadPoolExecutor(max_workers=min(L2_WORKERS, len(keys))) as pool:
            return dict(pool.map(one, keys))

    def _from_l2(self, corpus, missing, now, box):
        """L2 for the missing sources, into box["found"] = {sha: (payloads, entries)} (or box["error"])."""
        try:
            listing = self._l2_listing(corpus)
            keys = [k for sha in missing for k in listing.get(sha, [])]
            got = self._read_l2(keys)
            found = {}
            for sha in missing:
                entries = [got.get(k) for k in listing.get(sha, [])]
                entries = sorted((e for e in entries if isinstance(e, dict) and isinstance(e.get("payload"), dict)),
                                 key=lambda e: e["payload"].get("n", -1))
                # Keep the set chunk 0 names (n < of, same of): leftover keys from an older chunking of the
                # same source are ignored here and age out of the window.
                of = entries[0]["payload"].get("of") if entries else None
                entries = [e for e in entries if e["payload"].get("of") == of and e["payload"].get("n", of) < of]
                payloads = [e["payload"] for e in entries]
                if not payloads or len(payloads) != payloads[0].get("of") or any(
                        p.get("source_sha") != sha or p.get("n") != i for i, p in enumerate(payloads)):
                    continue
                if any(now - float(e.get("last_used", 0)) > self.cascade.ttl() for e in entries):
                    continue   # outside the window: the sweep cold-saves and evicts it; rebuild here
                found[sha] = (payloads, entries)
            box["found"] = found
        except Exception as error:
            box["error"] = type(error).__name__

    def sources(self, corpus, wanted, tiers=None, budget=None):
        """wanted: {source sha: build() -> (source, text) or None}. Returns ({sha: [payloads]}, l2 note).
        L1, then L2 (parallel GETs, at most `budget` seconds: GAN_RETRIEVAL_L2_SECONDS, default 3), then
        build() from disk; tiers counts which served each source. A slow or down L2 is said in the note."""
        tiers = tiers if tiers is not None else {"L1": 0, "L2": 0, "L3": 0}
        out, now, note = {}, self.clock(), None
        missing, slides = [], []
        for sha in wanted:
            held = self.l1.get((corpus, sha))
            if held:
                out[sha] = held["chunks"]
                tiers["L1"] += 1
                if now - held["touched"] >= lookup_cache.L1_TOUCH_SECONDS:  # keep a long chat inside the window
                    held["touched"] = now
                    slides.extend((entry_key(corpus, sha, p["n"]), self._entry(p, now)) for p in held["chunks"])
            else:
                missing.append(sha)
        if missing:
            budget = l2_budget() if budget is None else budget
            box = {}
            worker = threading.Thread(target=self._from_l2, args=(corpus, missing, now, box), daemon=True)
            worker.start()
            worker.join(budget)
            if worker.is_alive():
                note = f"gan-retrieval slower than {budget:g} s; answered from L1/L3"
            elif "error" in box:
                note = f"gan-retrieval unreachable ({box['error']}); answered from L1/L3"
            for sha, (payloads, entries) in ({} if note else box.get("found", {})).items():
                out[sha] = payloads
                self.l1[(corpus, sha)] = {"chunks": payloads, "touched": now}
                tiers["L2"] += 1
                slides.extend((entry_key(corpus, sha, p["n"]), {**e, "last_used": now})  # a hit slides the window
                              for e, p in zip(entries, payloads))
        if slides:
            self.cascade.later(self.put_many, slides)
        for sha in missing:
            if sha in out:
                continue
            built = wanted[sha]()
            if built is None:
                continue
            source, text = built
            if note is None:
                out[sha], _ = self.put(corpus, sha, chunk(text, source))
            else:  # L2 down: keep it in L1 only; disk rebuilds it
                out[sha] = self._payloads(chunk(text, source), corpus, sha)
                self.l1[(corpus, sha)] = {"chunks": out[sha], "touched": now}
            tiers["L3"] += 1
        return out, note

    def search(self, corpus, wanted, query, k, label=lambda p: p["source"]):
        """Hybrid (or BM25) top-k chunks over the given sources. Returns (ranker, hits, tiers, note)."""
        tiers = {"L1": 0, "L2": 0, "L3": 0}
        held, note = self.sources(corpus, wanted, tiers)
        docs, by = [], {}
        for sha, payloads in held.items():
            for p in payloads:
                key = (sha, p["n"])
                by[key] = p
                docs.append((key, f"{label(p)} {p['section']}\n{p['text']}", p.get("vec"), p.get("embedder")))
        ranker, ranked = rank(docs, query, k)
        hits = [{**r, "payload": by[r["key"]]} for r in ranked]
        return ranker, hits, tiers, note

    def sweep(self):
        return {**self.cascade.sweep(), "namespace": NAMESPACE}


def embed_used(eid):
    """The id actually used by embed() for the current setting (a failed local embedder is hash-v1)."""
    if eid is None:
        return None
    if eid.startswith("local:") and _local_state.get("failed"):
        return HASH_ID
    return eid


def fit(result, limit, field="hits"):
    """Trim a result to limit chars of JSON: shorten the longest hit text, then drop the last hits."""
    def size():
        return len(json.dumps(result, ensure_ascii=False))
    while size() > limit and result.get(field):
        items = result[field]
        longest = max(items, key=lambda h: len(h.get("text", "")))
        over = size() - limit
        if len(longest.get("text", "")) > 200:
            keep = max(160, len(longest["text"]) - over - 20)
            longest["text"] = longest["text"][:keep] + "…"
            longest["truncated"] = True
        else:
            items.pop()
        result["truncated"] = True
    return result


def live(background=False):
    """The real index: L2 gan-retrieval and gan-lookup-cold over custom_Database."""
    sys.path.insert(0, str(REPO.parent / "custom_Database" / "tools"))
    import cache_helper
    cold = lookup_cache.ColdStore(lookup_cache.HttpStore(cache_helper, lookup_cache.COLD_NAMESPACE))
    return Index(lookup_cache.HttpStore(cache_helper, NAMESPACE), cold, background=background)
