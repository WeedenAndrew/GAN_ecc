"""Read-only MCP server exposing the live Overseer harness, spec pins, symbols and skills.

Most reads use lookup_cache's cascade. The file dependency reader reads
gan-fsdag directly and validates its inputs on each call.
"""
import atexit
import hashlib
import json
import os
from pathlib import Path
import sys

WATCHER = Path(__file__).resolve().parent
ROOT = WATCHER.parent
DB_TOOLS = ROOT.parent / "custom_Database" / "tools"
sys.path.insert(0, str(DB_TOOLS))
import cache_helper  # noqa: E402
sys.path.insert(0, str(ROOT / "harness"))
import pins as pin_map  # noqa: E402
import symbol_map  # noqa: E402
from symbol_map import symbols  # noqa: E402
sys.path.insert(0, str(WATCHER))
import harness_map  # noqa: E402
import fsdag_index  # noqa: E402
import fsdag_roots  # noqa: E402
from chunk_store import CacheRefusal  # noqa: E402
import journal_map  # noqa: E402
from harness_map import COMPONENT_SUMMARIES, harness_index, section_text, snapshot  # noqa: E402
import lookup_cache  # noqa: E402
import retrieval_index  # noqa: E402
import skills_map  # noqa: E402
import solution_memory  # noqa: E402
import spec_map  # noqa: E402

NAMESPACE = "overseer-harness"
KEY = "harness"
PINS_NAMESPACE = "gan-pins"
SOURCE_DIR = Path(os.environ.get("GAN_HARNESS_DIR", WATCHER / "herdr-overseer"))
SOURCES = {"AGENTS.md": SOURCE_DIR / "AGENTS.md", "PICKUP.md": SOURCE_DIR / "PICKUP.md"}
SECTION_NAMES = (*COMPONENT_SUMMARIES, "jobs", "files")
# Keep a section stable between page requests, even if the cache syncs mid-read.
section_pages = {}
skill_pages = {}
journal_pages = {}
spec_pages = {}
COLD = lookup_cache.ColdStore(lookup_cache.HttpStore(cache_helper, lookup_cache.COLD_NAMESPACE))
CACHE = lookup_cache.Cascade(lookup_cache.HttpStore(cache_helper), background=True, cold=COLD)
SOLUTIONS = solution_memory.Memory(lookup_cache.HttpStore(cache_helper, solution_memory.NAMESPACE), COLD)
# Chunks and vectors for find_spec / find_note: namespace gan-retrieval only (retrieval_index.py).
RETRIEVAL = retrieval_index.Index(lookup_cache.HttpStore(cache_helper, retrieval_index.NAMESPACE), COLD,
                                  background=True)
# The files the component map is built from (harness_map.component_map). Their bytes,
# the schedules, and each job folder's job files and markers make the harness source sha.
# _alive.json and logs are left out: they change every few seconds.
# Andrew 2026-12-03: "yes stage a3 with the commit". Invalidate the generated tool inventory on changes.
HARNESS_FILES = ("watcher/universal.py", "watcher/harness_map.py", "watcher/gan_memory_mcp.py",
                 "checks/watch.sh", "checks/README.md",
                 "policy/scopes.json", "harness/rounds.py", "harness/spec_check.py", "harness/models.sh",
                 "harness/rounds.sh", "harness/overhead/tickets.toml", "research/handoff-watch.sh",
                 "watcher/README.md", "watcher/state/schedules.json")
JOB_FILES = ("sandbox", "model", "common.md", "claude-model", "CLAUDE-PROMPT.md", "OVERSEER-CARD",
             "READY", "DONE", "STOPPED", ".running")


def file_sha(path):
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except FileNotFoundError:
        return "absent"


def harness_fingerprint():
    h = hashlib.sha256()
    for name, path in sorted(SOURCES.items()):
        h.update(f"{name}:{file_sha(path)}\n".encode())
    for rel in HARNESS_FILES:
        h.update(f"{rel}:{file_sha(harness_map.ROOT / rel)}\n".encode())
    handoffs = Path(os.environ.get("HANDOFF_DIR", harness_map.ROOT / "research/handoffs"))
    for folder in sorted(handoffs.iterdir()) if handoffs.is_dir() else ():
        if not folder.is_dir():
            continue
        for path in [*(folder / name for name in JOB_FILES), *sorted(folder.glob("part-[0-9][0-9].md"))]:
            try:
                st = path.stat()
            except FileNotFoundError:
                continue
            h.update(f"{folder.name}/{path.name}:{st.st_size}:{st.st_mtime_ns}\n".encode())
    return h.hexdigest()


def disk_files_match(files):
    """A harness value is stored only if its AGENTS.md / PICKUP.md hashes are current on disk."""
    return all(files.get(name, {}).get("sha256") == file_sha(path) for name, path in SOURCES.items())


def disk_harness(reason):
    value = snapshot(SOURCES)
    for entry in [*value["files"].values(), value["component_map"], value["current_jobs"]]:
        entry.update(version=None, sync_time=None)
    return {**value, "version": None, "sync_time": None,
            "fallback": True, "reason": reason}


def full_harness():
    try:
        response = cache_helper.request("GET", NAMESPACE, "values/" + cache_helper.b64(KEY))
        value = response.get("value", {}).get("v") if response else None
        if (isinstance(value, dict) and value.get("files")
                and value.get("component_map") and value.get("current_jobs")
                and isinstance(value.get("index"), dict) and "memory_tools" in value["index"].get("component_map", {})):
            return {**value, "fallback": False}
    except Exception as error:
        return disk_harness(f"cache is unreachable ({type(error).__name__}); built from disk")
    return disk_harness("cache entry is missing or predates the harness index; built from disk")


def build_harness():
    value = full_harness()
    if value["fallback"]:
        return {**harness_index(value), "fallback": True, "reason": value["reason"]}
    return {**value["index"], "fallback": False}


def harness(if_sha=None):
    return CACHE.read("harness", {}, harness_fingerprint, build_harness, if_sha,
                      storable=lambda payload: disk_files_match(payload.get("files", {})),
                      shape_with_metadata=harness_map.bound_harness_index)


def build_section(name):
    value = full_harness()
    if name == "files":
        section = value["files"]
    elif name == "jobs":
        section = value["current_jobs"]["value"]
    else:
        section = value["component_map"]["value"][name]
    return {"name": name, "content": section_text(section), "fallback": value["fallback"],
            "files_current": disk_files_match(value["files"])}


def check_page(offset, max_chars):
    if type(offset) is not int or offset < 0:
        raise ValueError("offset must be a nonnegative integer")
    if type(max_chars) is not int or max_chars < 1:
        raise ValueError("max_chars must be a positive integer")


def paged(pages, key, payload, offset, max_chars):
    """Slice one page; hold the payload so later pages come from the same version."""
    content = payload["content"]
    end = offset + max_chars
    page = {k: v for k, v in payload.items() if k not in ("content", "files_current")}
    page.update(offset=offset, total_chars=len(content), content=content[offset:end])
    if end < len(content):
        pages[key] = payload
        page["next_offset"] = end
    else:
        pages.pop(key, None)
    return page


def harness_section(name, offset=0, max_chars=8000, if_sha=None):
    if name not in SECTION_NAMES:
        return {"error": f"Unknown harness section: {name}", "valid_names": list(SECTION_NAMES)}
    check_page(offset, max_chars)
    return CACHE.read("harness_section", {"name": name}, harness_fingerprint, lambda: build_section(name),
                      if_sha, held=section_pages.get(name) if offset else None,
                      shape=lambda payload: paged(section_pages, name, payload, offset, max_chars),
                      storable=lambda payload: payload["files_current"])


def disk_pins(spec, reason):
    name, value = pin_map.entry(spec)
    return {"namespace": PINS_NAMESPACE, "spec": name, **value, "fallback": True, "reason": reason}


def build_pins(spec):
    try:
        response = cache_helper.request("GET", PINS_NAMESPACE, "values/" + cache_helper.b64(spec))
        value = response.get("value", {}).get("v") if response else None
        if isinstance(value, dict) and isinstance(value.get("files"), dict):
            return {"namespace": PINS_NAMESPACE, "spec": spec, **value, "fallback": False}
        return disk_pins(spec, "cache entry is missing; computed current hashes from disk")
    except Exception as error:
        return disk_pins(spec, f"cache is unreachable ({type(error).__name__}: {error}); computed current hashes from disk")


def git_head():
    return lookup_cache.git_head(pin_map.ROOT)


def pins_fingerprint(spec):
    folder = pin_map.spec_folder(spec)
    return hashlib.sha256("\n".join([git_head(), *(f"{name}:{file_sha(folder / name)}"
                                                   for name in pin_map.FILES)]).encode()).hexdigest()


def pins_current(spec, payload):
    """Store pins only when the pinned hashes and HEAD are the current ones."""
    folder = pin_map.spec_folder(spec)
    files = payload.get("files", {})
    return payload.get("head") == git_head() and all(
        files.get(name, {}).get("sha256", "absent") == file_sha(folder / name) for name in pin_map.FILES)


def pins(spec, if_sha=None):
    pin_map.spec_folder(spec)
    return CACHE.read("pins", {"spec": spec}, lambda: pins_fingerprint(spec), lambda: build_pins(spec),
                      if_sha, storable=lambda payload: pins_current(spec, payload))


def symbol_sources(repo):
    root = symbol_map.repo_folder(repo)
    language = "dart" if (root / "pubspec.yaml").is_file() else "python"
    return root, list(symbol_map.source_paths(root, language))


def symbols_fingerprint(repo):
    root, paths = symbol_sources(repo)
    h = hashlib.sha256(str(root).encode())
    for path in paths:
        st = path.stat()
        h.update(f"\n{path.relative_to(root).as_posix()}:{st.st_size}:{st.st_mtime_ns}".encode())
    return h.hexdigest()


def symbols_current(repo):
    """Store a symbols answer only if the index covers exactly the current files and bytes."""
    try:
        index = symbol_map.cached_metadata(repo)
        root, paths = symbol_sources(repo)
        if not index or index.get("root") != str(root):
            return False
        current = {p.relative_to(root).as_posix(): file_sha(p) for p in paths}
        return current == index["files_sha256"]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False


def cached_symbols(repo, query, if_sha=None):
    symbol_map.repo_folder(repo)
    if not isinstance(query, (str, dict)):
        raise ValueError("query must be a symbol name or {changes: [{file, first, last}]}")
    return CACHE.read("symbols", {"repo": repo, "query": query}, lambda: symbols_fingerprint(repo),
                      lambda: symbols(repo, query), if_sha, storable=lambda payload: symbols_current(repo))


# Andrew 2026-12-03: "replace the watcher window with an ascii redner of the current filesystem with opportunity to click into it to display the dictionary within in a legible way"
# Andrew 2026-12-03: "all 3 will have access"
def fsdag(folder, file=None, offset=0, max_chars=8000, if_sha=None, root=fsdag_roots.DEFAULT):
    """Page dependency records directly from gan-fsdag without refilling lookup caches."""
    check_page(offset, max_chars)
    if not isinstance(folder, str) or (file is not None and not isinstance(file, str)):
        raise ValueError("folder and file must be repo-relative paths")
    if file is not None and (not file or file.rpartition("/")[0] != folder):
        raise ValueError("file must be a repo-relative path directly in folder")
    fsdag_roots.folder_name(root)
    for path in (folder, file):
        if path and ("\\" in path or ":" in path or any(part in ("", ".", "..") for part in path.split("/"))):
            raise ValueError("folder and file must be repo-relative paths")
    if fsdag_roots.excluded(folder, directory=True) or (file and fsdag_roots.excluded(file)):
        return {"status": "missing", "reason": "path not indexed"}
    try:
        with symbol_map.cache_timeout():
            index = fsdag_index.Reader() if root == fsdag_roots.DEFAULT else fsdag_index.Reader(root)
            data = index.folder_entry(folder)["files"] if file is None else index.read_file(file)
    except fsdag_index.MissingMap as error:
        return {"status": "missing", "reason": str(error)}
    except fsdag_index.StaleMap as error:
        return {"status": "stale", "reason": str(error)}
    except (CacheRefusal, OSError):
        return {"status": "unavailable", "reason": "dependency map or its inputs could not be read"}

    content = json.dumps(data, ensure_ascii=False, indent=2)
    sha = hashlib.sha256(content.encode("utf-8")).hexdigest()
    if if_sha == sha:
        return {"unchanged": True, "sha": sha}

    cap = 4000 if file is None else 8000
    page = {"status": "current", "sha": sha, "offset": min(offset, len(content)),
            "total_chars": len(content), "content": ""}
    start = page["offset"]
    # Binary search includes JSON escaping and the pagination envelope in the reply cap.
    low, high = start, min(len(content), start + max_chars, start + cap)
    while low < high:
        end = (low + high + 1) // 2
        candidate = {**page, "content": content[start:end], "next_offset": end}
        if len(json.dumps(candidate, ensure_ascii=False)) <= cap:
            low = end
        else:
            high = end - 1
    page["content"] = content[start:low]
    if low < len(content):
        page["next_offset"] = low
    return page


def skills(if_sha=None):
    return CACHE.read("skills", {}, skills_map.fingerprint, skills_map.listing, if_sha)


def skill(name, offset=0, max_chars=8000, if_sha=None):
    if not isinstance(name, str) or not name:
        raise ValueError("name must be a skill name from skills()")
    check_page(offset, max_chars)
    return CACHE.read("skill", {"name": name}, skills_map.fingerprint,
                      lambda: {**skills_map.text(name), "fallback": False}, if_sha,
                      held=skill_pages.get(name) if offset else None,
                      shape=lambda payload: paged(skill_pages, name, payload, offset, max_chars))


def journal_index(if_sha=None):
    """Read-only: the journal's notes (path, title, mtime, sha, first heading), at most 4,000 chars.
    Never Daily/ or Feelings/. Disabled (says so) when no journal root is configured."""
    if journal_map.root() is None:
        return journal_map.disabled()
    return CACHE.read("journal_index", {}, journal_map.fingerprint_index, journal_map.index, if_sha)


def journal(path, offset=0, max_chars=8000, if_sha=None):
    """Read-only, paged: one journal note. Refuses Daily/, Feelings/, paths outside the root and links."""
    base = journal_map.root()
    if base is None:
        return journal_map.disabled()
    check_page(offset, max_chars)
    _, rel = journal_map.resolve(base, path)
    return CACHE.read("journal", {"path": rel}, lambda: journal_map.fingerprint_note(rel),
                      lambda: journal_map.note(rel), if_sha,
                      held=journal_pages.get(rel) if offset else None,
                      shape=lambda payload: paged(journal_pages, rel, payload, offset, max_chars))


def lookup_stats():
    return {**CACHE.stats(), **lookup_cache.backend(CACHE.store)}


def cold_index(limit=20):
    """Read-only: cold records evicted from the window. Never refills L1/L2."""
    return CACHE.cold.index(limit)


def cold_get(sha, offset=0, max_chars=8000):
    """Read-only, paged: one cold record's value (or its pointer). Never refills L1/L2."""
    return CACHE.cold.get(sha, offset, max_chars)


def find_solution(query, k=3):
    """Read-only: hybrid BM25 + cosine over saved solution chunks (gan-solutions, then cold). At most 4,000 chars."""
    return SOLUTIONS.find(query, k)


# ---- coding specs and notes: chunked, embedded, cached (job retrieval-embed-cache-2) ---------------
# Overseer only. The builder's and tester's tools tables never hold gan-memory (tools_affirm.py).

def spec_index(if_sha=None):
    """Read-only: per spec name, title, language, latest run verdict and sha, at most 4,000 chars."""
    return CACHE.read("spec_index", {}, spec_map.fingerprint, spec_map.index, if_sha)


def spec_fingerprint(name, file):
    return file_sha(spec_map.resolve(name, file))


def build_spec(name, file):
    rel, text = spec_map.read(name, file)
    return {"name": name, "file": file, "path": "harness/specs/" + rel, "content": text, "fallback": False}


def spec(name, offset=0, max_chars=8000, if_sha=None, file="spec.md"):
    """Read-only, paged (at most 8,000 chars a page): one spec's spec.md (or intake.md)."""
    check_page(offset, max_chars)
    max_chars = min(max_chars, retrieval_index.PAGE_MAX)
    spec_map.resolve(name, file)
    key = f"{name}/{file}"
    return CACHE.read("spec", {"name": name, "file": file}, lambda: spec_fingerprint(name, file),
                      lambda: build_spec(name, file), if_sha,
                      held=spec_pages.get(key) if offset else None,
                      shape=lambda payload: paged(spec_pages, key, payload, offset, max_chars))


def check_find(query, k):
    if not isinstance(query, str) or not query.strip() or len(query) > 300:
        raise ValueError("query must be 1 to 300 characters")
    if type(k) is not int or not 1 <= k <= 10:
        raise ValueError("k must be an integer from 1 to 10")


def finish_find(out, hits, tiers, note, if_sha):
    """Cap at FIND_MAX, then if_sha over the content (not over which tier served it)."""
    out["hits"] = hits
    retrieval_index.fit(out, retrieval_index.FIND_MAX - 200)
    sha = lookup_cache.digest(out)
    response = {"unchanged": True, "sha": sha} if if_sha is not None and if_sha == sha else {**out, "sha": sha}
    response["tiers"] = tiers
    if note:
        response.update(fallback=True, lookup_reason=note)
    embed_note = retrieval_index.embed_note()
    if embed_note:
        response["embed_note"] = embed_note[:200]
    return response


def find_spec(query, k=3, if_sha=None):
    """Read-only: hybrid (BM25 + cosine, RRF) search over chunks of harness/specs/*/spec.md and intake.md."""
    check_find(query, k)
    wanted = {}
    for rel, (path, sha) in spec_map.sources().items():
        name, file = rel.split("/", 1)
        if spec_map.refusal(path, path.read_bytes().decode("utf-8", errors="replace")):
            continue                 # leaks_tests or sealed: never chunked, never served

        def build(name=name, file=file):
            try:
                return spec_map.read(name, file)
            except ValueError:
                return None
        wanted[sha] = build
    ranker, ranked, tiers, note = RETRIEVAL.search("spec", wanted, query, k)
    hits = []
    for r in ranked:
        p = r["payload"]
        name, file = p["source"].split("/", 1)
        hits.append({"spec": name, "file": file, "section": p["section"][:120], "n": p["n"], "of": p["of"],
                     "offset": p["offset"], **{s: r[s] for s in ("rrf", "bm25", "cosine") if s in r},
                     "text": p["text"]})
    out = {"query": query, "ranker": ranker, "embedder": retrieval_index.embed_used(retrieval_index.current()[0]),
           "sources": len(wanted), "page_with": "spec(name, offset)"}
    return finish_find(out, hits, tiers, note, if_sha)


def find_note(query, k=3, if_sha=None):
    """Read-only: hybrid search over the journal's notes. Same privacy as journal(): never Daily/ or Feelings/."""
    base = journal_map.root()
    if base is None:
        return journal_map.disabled()
    check_find(query, k)
    wanted = {}
    for rel, _ in journal_map.notes(base):
        try:
            real, rel = journal_map.resolve(base, rel)   # refuses Daily/, Feelings/, links, traversal
            data = real.read_bytes()
        except (ValueError, OSError):
            continue
        sha = hashlib.sha256(rel.encode("utf-8") + b"\n" + data).hexdigest()
        wanted[sha] = (lambda rel=rel, data=data: (rel, data.decode("utf-8", errors="replace")))
    ranker, ranked, tiers, note = RETRIEVAL.search("note", wanted, query, k)
    hits = [{"path": r["payload"]["source"], "section": r["payload"]["section"][:120], "n": r["payload"]["n"],
             "of": r["payload"]["of"], "offset": r["payload"]["offset"],
             **{s: r[s] for s in ("rrf", "bm25", "cosine") if s in r}, "text": r["payload"]["text"]}
            for r in ranked]
    out = {"query": query, "ranker": ranker, "embedder": retrieval_index.embed_used(retrieval_index.current()[0]),
           "sources": len(wanted), "page_with": "journal(path, offset)"}
    return finish_find(out, hits, tiers, note, if_sha)


IF_SHA = {"type": "string", "description": "sha from an earlier identical call; if unchanged, returns {unchanged: true} instead of the text"}
PAGE = {"offset": {"type": "integer", "minimum": 0, "default": 0},
        "max_chars": {"type": "integer", "minimum": 1, "default": 8000}}

TOOLS = [
    {"name": "symbols", "description": "Planning symbol definitions, callers/callees, or diff affected symbols; never indexes or writes.",
     "inputSchema": {"type": "object", "properties": {"repo": {"type": "string"},
         "query": {"oneOf": [{"type": "string"}, {"type": "object", "properties": {
             "changes": {"type": "array", "items": {"type": "object", "properties": {
                 "file": {"type": "string"}, "first": {"type": "integer", "minimum": 1},
                 "last": {"type": "integer", "minimum": 1}}, "required": ["file", "first", "last"]}}},
             "required": ["changes"]}]}, "if_sha": IF_SHA}, "required": ["repo", "query"]}},
    # Andrew 2026-12-03: "yes stage a3 with the commit".
    {"name": "fsdag", "description": "Read dependency summaries by folder (empty for the root folder) or a full file record. Use repo-relative paths and next_offset to page. Read-only.",
     "inputSchema": {"type": "object", "properties": {"folder": {"type": "string"},
         "root": {"type": "string", "enum": list(fsdag_roots.ROOTS), "default": fsdag_roots.DEFAULT},
         "file": {"type": "string"}, **PAGE, "if_sha": IF_SHA}, "required": ["folder"]}},
    {"name": "harness", "description": "Read the Overseer harness index with architecture and file hashes, current jobs, version and sync time.",
     "inputSchema": {"type": "object", "properties": {"if_sha": IF_SHA}, "required": []}},
    {"name": "harness_section", "description": "Read a page of a full harness component, jobs, or files. Use next_offset to continue the section.",
     "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}, **PAGE, "if_sha": IF_SHA},
                     "required": ["name"]}},
    {"name": "pins", "description": "Read pinned source hashes for a spec folder.",
     "inputSchema": {"type": "object", "properties": {"spec": {"type": "string"}, "if_sha": IF_SHA},
                     "required": ["spec"]}},
    {"name": "skills", "description": "List the Overseer's skills: name, description, source folder, sha256 and lines. Text only.",
     "inputSchema": {"type": "object", "properties": {"if_sha": IF_SHA}, "required": []}},
    {"name": "skill", "description": "Read one skill's SKILL.md by name, paged; use next_offset to continue. Text only, nothing executes.",
     "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}, **PAGE, "if_sha": IF_SHA},
                     "required": ["name"]}},
    {"name": "journal_index", "description": "List the Engineering Journal's notes (path, title, mtime, sha, first heading), newest first, at most 4,000 chars. Read-only; never Daily/ or Feelings/.",
     "inputSchema": {"type": "object", "properties": {"if_sha": IF_SHA}, "required": []}},
    {"name": "journal", "description": "Read one Engineering Journal note by its journal_index() path, paged; use next_offset to continue. Read-only; refuses Daily/, Feelings/ and paths outside the journal.",
     "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}, **PAGE, "if_sha": IF_SHA},
                     "required": ["path"]}},
    {"name": "lookup_stats", "description": "Lookup cache hits per tier, evictions, and bytes served versus bytes avoided by if_sha over the sliding window.",
     "inputSchema": {"type": "object", "properties": {}, "required": []}},
    {"name": "cold_index", "description": "List cold-saved lookups that left the 7-day window (newest first): sha, tool, args, evicted_at, size. At most 4,000 chars. Read-only.",
     "inputSchema": {"type": "object", "properties": {"limit": {"type": "integer", "minimum": 1, "default": 20}}, "required": []}},
    {"name": "cold_get", "description": "Read one cold record by sha, paged; a pointer-only record returns its path, sha256 and git HEAD. Read-only; it never refills the cache.",
     "inputSchema": {"type": "object", "properties": {"sha": {"type": "string"}, **PAGE}, "required": ["sha"]}},
    {"name": "find_solution", "description": "On a STOPPED job, before research: search solutions saved after earlier fixes (hybrid BM25 + embedding over ~800-char chunks indexed by failure category, exception type, spec name and libraries). Returns job, problem, matching chunks and sources, at most 4,000 chars. Read-only.",
     "inputSchema": {"type": "object", "properties": {"query": {"type": "string"},
         "k": {"type": "integer", "minimum": 1, "maximum": 10, "default": 3}}, "required": ["query"]}},
    {"name": "spec_index", "description": "List the coding specs: name, title, language, latest run verdict, sha. At most 4,000 chars. Read-only; never run/ files or tests.",
     "inputSchema": {"type": "object", "properties": {"if_sha": IF_SHA}, "required": []}},
    {"name": "find_spec", "description": "Search the coding specs (spec.md and intake.md chunks, hybrid BM25 + embedding ranking). Returns the top chunks with spec, section and offset (page on with spec()), at most 4,000 chars. Read-only.",
     "inputSchema": {"type": "object", "properties": {"query": {"type": "string"},
         "k": {"type": "integer", "minimum": 1, "maximum": 10, "default": 3}, "if_sha": IF_SHA}, "required": ["query"]}},
    {"name": "spec", "description": "Read one spec's spec.md (or file=intake.md), paged, at most 8,000 chars a page; use next_offset to continue. Read-only.",
     "inputSchema": {"type": "object", "properties": {"name": {"type": "string"},
         "file": {"type": "string", "enum": ["spec.md", "intake.md"], "default": "spec.md"}, **PAGE, "if_sha": IF_SHA},
                     "required": ["name"]}},
    {"name": "find_note", "description": "Search the Engineering Journal's notes (hybrid BM25 + embedding ranking): top chunks with path and offset (page on with journal()), at most 4,000 chars. Read-only; never Daily/ or Feelings/.",
     "inputSchema": {"type": "object", "properties": {"query": {"type": "string"},
         "k": {"type": "integer", "minimum": 1, "maximum": 10, "default": 3}, "if_sha": IF_SHA}, "required": ["query"]}},
]
READS = tuple(tool["name"] for tool in TOOLS)


def call(name, args):
    if_sha = args.get("if_sha")
    if if_sha is not None and not isinstance(if_sha, str):
        raise ValueError("if_sha must be a string")
    # Andrew 2026-12-03: "yes stage a3 with the commit".
    if name == "fsdag":
        return fsdag(args.get("folder"), args.get("file"), args.get("offset", 0),
                     args.get("max_chars", 8000), if_sha, root=args.get("root", fsdag_roots.DEFAULT))
    if name == "harness":
        return harness(if_sha)
    if name == "harness_section":
        return harness_section(args.get("name", ""), args.get("offset", 0), args.get("max_chars", 8000), if_sha)
    if name == "pins":
        return pins(args.get("spec", ""), if_sha)
    if name == "skills":
        return skills(if_sha)
    if name == "skill":
        return skill(args.get("name", ""), args.get("offset", 0), args.get("max_chars", 8000), if_sha)
    if name == "lookup_stats":
        return lookup_stats()
    if name == "journal_index":
        return journal_index(if_sha)
    if name == "journal":
        return journal(args.get("path", ""), args.get("offset", 0), args.get("max_chars", 8000), if_sha)
    if name == "cold_index":
        return cold_index(args.get("limit", 20))
    if name == "cold_get":
        return cold_get(args.get("sha", ""), args.get("offset", 0), args.get("max_chars", 8000))
    if name == "find_solution":
        return find_solution(args.get("query", ""), args.get("k", 3))
    if name == "spec_index":
        return spec_index(if_sha)
    if name == "find_spec":
        return find_spec(args.get("query", ""), args.get("k", 3), if_sha)
    if name == "spec":
        return spec(args.get("name", ""), args.get("offset", 0), args.get("max_chars", 8000), if_sha,
                    args.get("file", "spec.md"))
    if name == "find_note":
        return find_note(args.get("query", ""), args.get("k", 3), if_sha)
    return cached_symbols(args.get("repo", ""), args.get("query", ""), if_sha)


CHANGED = None  # called after a read that changed the cache; set only when run as the server


def warm_l1():
    """At start: fill L1 from L2 with the last prefill's keys (cache_prefill.fill_l1). Reads only."""
    try:
        import cache_prefill
        cache_prefill.fill_l1(CACHE, cache_prefill.live_builders(sys.modules[__name__]))
    except Exception as error:  # the reader works without it
        print(f"prefill L1 fill skipped: {error}", file=sys.stderr)


STATS_FILE = WATCHER / "state" / "lookup-stats.json"  # the Overview's Memory line


def main():
    CACHE.on_flush = lambda: lookup_cache.write_stats_file(CACHE, STATS_FILE)
    atexit.register(lambda: (CACHE.flush(), CACHE.drain(5.0)))
    import threading
    threading.Thread(target=warm_l1, daemon=True, name="prefill-l1").start()
    for line in sys.stdin:
        try:
            req = json.loads(line)
        except ValueError:
            continue
        method, rid = req.get("method"), req.get("id")
        if method == "initialize":
            result = {"protocolVersion": req.get("params", {}).get("protocolVersion", "2024-11-05"),
                      "capabilities": {"tools": {}}, "serverInfo": {"name": "gan-memory", "version": "1"}}
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            params = req.get("params", {})
            if params.get("name") not in READS:
                result = {"isError": True, "content": [{"type": "text", "text": "Tool unavailable"}]}
            else:
                try:
                    value = call(params["name"], params.get("arguments") or {})
                    result = {"content": [{"type": "text", "text": json.dumps(value, ensure_ascii=False)}]}
                    # A fresh build wrote L2. Queued behind that write on the same writer thread.
                    if CHANGED and isinstance(value, dict) and value.get("tier") == "L3" and not value.get("fallback"):
                        CACHE.later(CHANGED)
                except (ValueError, OSError) as error:
                    result = {"isError": True, "content": [{"type": "text", "text": str(error)}]}
        elif rid is None:
            continue
        else:
            result = {}
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": rid, "result": result}, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    try:
        import cache_snapshot
        CHANGED = cache_snapshot.request_snapshot
    except Exception as error:  # the reader works without the snapshot
        print(f"cache snapshot unavailable: {error}", file=sys.stderr)
    main()
