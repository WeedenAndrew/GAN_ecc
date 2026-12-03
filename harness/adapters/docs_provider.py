"""Language docs for formulate.py through one docs_provider interface (plan item 4).

Order (Andrew's standard, 2026-11-26): Context7 for public library and system docs when it is
already configured; otherwise the research cache's cached_fetch of the language's llms.txt or
official docs; the codebase-chunker for a private repo. Nothing here adds keys or accounts.

A provider has a name, available() -> "" or the reason it is not, and
fetch(language, query) -> [{"source": url-or-path, "text": str}]. gather() uses the first public
provider that is available, adds the chunker when a private repo is named, and returns
{"provider", "sources", "skipped", "text", "cache"}; formulate.py records provider/sources/skipped/cache
in the published adapter's probe.json.

Chunk cache (job retrieval-embed-cache-2, Andrew 2026-12-02 2:15 PM): a provider that names its URLs up front
(CachedFetch.urls_for) is looked up first in watcher/retrieval_index.py, corpus docs:<language>, fingerprint
the URL list. A hit serves the top-k chunks for the query, under MAX_CHARS, with no fetch; a miss fetches as
before (CachedFetch's private spool unchanged), then chunks, embeds and stores the documents (custom_Database
namespace gan-retrieval, 7-day sliding window) and serves the top-k chunks the same way. cache: hit | miss |
off (no index reachable, or a provider without a URL list). Nothing leaves this machine except the fetch.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HARNESS = Path(__file__).resolve().parents[1]
RESEARCH = HARNESS.parent / "research"
MAX_CHARS = 12000
TOP_K = 8

# Official documentation entry points, llms.txt first where the project publishes one.
DOCS = {
    "csharp": ["https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-test",
               "https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-build"],
    "typescript": ["https://www.typescriptlang.org/llms.txt",
                   "https://github.com/microsoft/TypeScript/wiki/Using-the-Compiler-API"],
    "rust": ["https://doc.rust-lang.org/cargo/commands/cargo-test.html"],
    "dart": ["https://dart.dev/llms.txt", "https://dart.dev/tools/dart-test"],
    "python": ["https://docs.python.org/3/library/ast.html"],
}


class Context7:
    """Used only when Context7 is already configured: CONTEXT7_API_KEY, or a context7 MCP server
    entry in ~/.claude.json or a .mcp.json here. The key, if any, is read, never written."""
    name = "context7"
    URL = "https://context7.com/api/v1"

    def __init__(self, home=None, project=None, environ=None, http=None):
        self.home = Path(home) if home else Path.home()
        self.project = Path(project) if project else HARNESS.parent
        self.environ = os.environ if environ is None else environ
        self.http = http

    def configured(self):
        if self.environ.get("CONTEXT7_API_KEY"):
            return "env"
        for path in (self.home / ".claude.json", self.project / ".mcp.json", self.project.parent / ".mcp.json"):
            try:
                if "context7" in json.dumps(json.loads(path.read_text(encoding="utf-8")).get("mcpServers", {})).lower():
                    return str(path)
            except (OSError, ValueError, AttributeError):
                continue
        return ""

    def available(self):
        return "" if self.configured() else "Context7 is not configured on this machine"

    def _get(self, url):
        if self.http:
            return self.http(url)
        import urllib.request
        headers = {"User-Agent": "gan-docs-provider"}
        if self.environ.get("CONTEXT7_API_KEY"):
            headers["Authorization"] = "Bearer " + self.environ["CONTEXT7_API_KEY"]
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
            return r.read().decode("utf-8", "replace")

    def fetch(self, language, query):
        from urllib.parse import quote
        found = json.loads(self._get(f"{self.URL}/search?query={quote(language)}"))
        results = found.get("results") or []
        if not results:
            return []
        library = results[0]["id"].lstrip("/")
        url = f"{self.URL}/{library}?type=txt&tokens=6000&topic={quote(query)}"
        return [{"source": f"https://context7.com/{library}", "text": self._get(url)}]


FETCH = r"""
import asyncio, json, sys
sys.path.insert(0, sys.argv[1])
import research_cache_mcp as c
out = []
for url in json.loads(sys.argv[2]):
    try:
        out.append({"source": url, "text": asyncio.run(c.cached_fetch(url, max_length=int(sys.argv[3])))})
    except Exception as exc:
        out.append({"source": url, "error": type(exc).__name__ + ": " + str(exc)[:300]})
print(json.dumps(out))
"""


class CachedFetch:
    """research/research_cache_mcp.cached_fetch in the research Python (the one with
    mcp_server_fetch), spooling misses privately; it never publishes to the shared cache."""
    name = "cached_fetch"

    def __init__(self, python=None, spool=None, runner=subprocess.run, urls=None):
        self.python = python or os.environ.get("GAN_RESEARCH_PY") or self._find()
        self.spool = spool
        self.runner = runner
        self.urls = urls or DOCS

    @staticmethod
    def _find():
        home = Path.home()
        for candidate in (shutil.which("py"), home / "AppData/Local/Python/pythoncore-3.15-64/python.exe",
                          home / "AppData/Local/Programs/Python/Python312/python.exe", home / "miniconda3/python.exe"):
            if candidate and Path(candidate).is_file():
                probe = subprocess.run([str(candidate), "-c", "import mcp_server_fetch"], capture_output=True, timeout=60)
                if probe.returncode == 0:
                    return str(candidate)
        return ""

    def urls_for(self, language):
        return list(self.urls.get(language) or [])

    def available(self):
        if not (RESEARCH / "research_cache_mcp.py").is_file():
            return "research/research_cache_mcp.py is missing"
        return "" if self.python else "no Python with mcp_server_fetch (set GAN_RESEARCH_PY)"

    def fetch(self, language, query):
        urls = self.urls.get(language)
        if not urls:
            return []
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
        if self.spool:
            env["RESEARCH_CACHE_SPOOL"] = str(self.spool)
        result = self.runner([self.python, "-B", "-c", FETCH, str(RESEARCH), json.dumps(urls), str(MAX_CHARS)],
                             capture_output=True, text=True, encoding="utf-8", errors="replace",
                             timeout=600, env=env)
        if result.returncode:
            raise RuntimeError("cached_fetch failed: " + (result.stderr or result.stdout)[-500:])
        return [row for row in json.loads(result.stdout) if row.get("text")]


class Chunker:
    """harness/chunker.py over a private repo: BM25-ranked chunks, as file:line sources."""
    name = "chunker"

    def __init__(self, repo):
        self.repo = Path(repo)

    def available(self):
        return "" if self.repo.is_dir() else f"private repo not found: {self.repo}"

    def fetch(self, language, query):
        sys.path.insert(0, str(HARNESS))
        import chunker
        hits = chunker.search(chunker.index(self.repo, use_cache=False), query, k=8)
        return [{"source": f"{self.repo.name}/{h['file']}:{h['start']}-{h['end']}",
                 "text": h.get("text", "")} for h in hits]


def retrieval_index():
    """The shared index (watcher/retrieval_index.py) over the live cache, or None if it cannot load."""
    try:
        watcher = str(HARNESS.parent / "watcher")
        if watcher not in sys.path:
            sys.path.insert(0, watcher)
        import retrieval_index as ri
        return ri, ri.live()
    except Exception:
        return None


def url_sha(urls):
    import hashlib
    return hashlib.sha256("\n".join(urls).encode("utf-8")).hexdigest()


def ranked_rows(ri, index, corpus, sha, payloads, query):
    """Top-k chunks of the cached documents as rows, under MAX_CHARS in all."""
    docs = [((p["n"],), p["section"] + "\n" + p["text"], p.get("vec"), p.get("embedder")) for p in payloads]
    _, ranked = ri.rank(docs, query, TOP_K)
    by = {(p["n"],): p for p in payloads}
    rows, room = [], MAX_CHARS
    for r in sorted(ranked, key=lambda r: (by[r["key"]]["source"], r["key"])):
        p = by[r["key"]]
        text = p["text"][:room]
        if not text:
            break
        rows.append({"source": p["source"], "text": text})
        room -= len(text)
    merged = {}
    for row in rows:            # one row per source, chunks in document order
        merged.setdefault(row["source"], []).append(row["text"])
    return [{"source": s, "text": "\n…\n".join(t)} for s, t in merged.items()]


def cached(provider, language, query, index):
    """(rows, "hit") from the chunk cache, or (None, "miss"/"off")."""
    urls = provider.urls_for(language) if hasattr(provider, "urls_for") else None
    if not urls or index is None:
        return None, "off"
    ri, idx = index
    corpus, sha = f"docs:{language}", url_sha(urls)
    try:
        held, note = idx.sources(corpus, {sha: lambda: None}, budget=30.0)  # a fetch costs more than waiting
    except Exception:
        return None, "off"
    if sha in held and held[sha]:
        return ranked_rows(ri, idx, corpus, sha, held[sha], query), "hit"
    return None, "miss"


def store(provider, language, query, got, index):
    """After a miss: chunk, embed and store the fetched documents; serve their top-k chunks."""
    ri, idx = index
    corpus, sha = f"docs:{language}", url_sha(provider.urls_for(language))
    chunks = []
    for row in got:
        for c in ri.chunk(row["text"], row["source"]):
            chunks.append(c)
    for n, c in enumerate(chunks):
        c.update(n=n, of=len(chunks))
    payloads, _ = idx.put(corpus, sha, chunks, sync=True)
    return ranked_rows(ri, idx, corpus, sha, payloads, query)


def gather(language, query="test runner, build diagnostics, project setup", *, public=None, repo=None, index=None):
    """Docs for one language from the first available public provider, plus the chunker for a repo.
    index: (retrieval_index module, Index) for the chunk cache; None loads the live one when a provider
    names its URLs (tests pass their own, or use providers without urls_for)."""
    providers = public if public is not None else [Context7(), CachedFetch()]
    skipped, rows, used, cache = [], [], [], "off"
    for provider in providers:
        reason = provider.available()
        if reason:
            skipped.append({"provider": provider.name, "reason": reason})
            continue
        if hasattr(provider, "urls_for") and provider.urls_for(language) and index is None:
            index = retrieval_index()
        hit, cache = cached(provider, language, query, index)
        if hit:
            rows += hit
            used.append(provider.name)
            break
        try:
            got = provider.fetch(language, query)
        except (OSError, ValueError, RuntimeError, KeyError, subprocess.TimeoutExpired) as exc:
            skipped.append({"provider": provider.name, "reason": f"{type(exc).__name__}: {exc}"[:300]})
            continue
        if got:
            if cache == "miss":
                try:
                    got = store(provider, language, query, got, index) or got
                except Exception:
                    cache = "off"
            rows += got
            used.append(provider.name)
            break
        skipped.append({"provider": provider.name, "reason": "returned no documents"})
    if repo is not None:
        private = Chunker(repo)
        reason = private.available()
        if reason:
            skipped.append({"provider": private.name, "reason": reason})
        else:
            got = private.fetch(language, query)
            rows += got
            used.append(private.name) if got else skipped.append({"provider": private.name, "reason": "no chunks"})
    text = "\n\n".join(f"[{r['source']}]({r['source']})\n{r['text'][:MAX_CHARS]}" if r["source"].startswith("http")
                       else f"{r['source']}\n{r['text'][:MAX_CHARS]}" for r in rows)
    return {"provider": "+".join(used) or "none", "sources": [r["source"] for r in rows],
            "skipped": skipped, "text": text, "cache": cache}
