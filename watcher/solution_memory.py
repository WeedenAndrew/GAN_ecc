"""Solution memory: what fixed a failed job, chunked into the cascading cache for quick retrieval.

Andrew 2026-12-01: "establish as well that if it finds a good solution it chunks it and feeds it
through the kv cache for quick retrieval". Overseer only: save_solution is on gan-staging,
find_solution on gan-memory; the builder's and tester's tools tables never hold either server.

  save_solution(job, problem, solution, sources)
      refused unless <job> or a <job>-fix-N has a DONE marker, and refused for text holding a test
      body (tools_affirm.leaks_tests, the check research_gate.py uses). The solution is cut into
      ~800-char chunks that reassemble exactly; each chunk carries its sha256, the problem, the
      sources and an index (failure category, exception types, spec name, libraries named).
      Chunks go to L2, custom_Database namespace gan-solutions, as Cascade entries: the same 7-day
      sliding window as gan-lookup, and the sweep cold-saves them by value into gan-lookup-cold
      (lookup_cache.important() counts save_solution) before evicting. If L2 is down they go
      straight to cold (or its spool), so nothing is dropped.
  find_solution(query, k=3)
      Hybrid: BM25 (research/chunk_search.py) plus cosine over each chunk's vector, fused by reciprocal rank
      (retrieval_index.rank; GAN_EMBED=0 gives BM25 only), over the chunks in L2, plus cold records of
      evicted ones. Vectors are stored at save (retrieval_index.embed); a chunk saved without one, or under
      another embedder, is embedded in memory on read;
      returns job, problem, matching chunks and sources, at most 4,000 chars. It writes no
      solution; a returned L2 chunk's last_used is slid forward, as every gan-memory hit does.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time

WATCHER = Path(__file__).resolve().parent
REPO = WATCHER.parent
sys.path.insert(0, str(WATCHER))
sys.path.insert(0, str(REPO / "research"))
sys.path.insert(0, str(REPO / "harness"))
import chunk_search  # noqa: E402
import lookup_cache  # noqa: E402
import retrieval_index  # noqa: E402
import tools_affirm  # noqa: E402

NAMESPACE = "gan-solutions"
TOOL = "save_solution"
PROBLEM_MAX = 1000
SOLUTION_MAX = 4000
CHUNK = 800
FIND_MAX = 4000
JOB = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,90}$")
CATEGORIES = re.compile(r"\b(CONTRACT|BEHAVIOU?R|STOPPED|HALT|STALL|CAP|AGENT)\b")
EXCEPTION = re.compile(r"\b([A-Z][A-Za-z0-9]*(?:Error|Exception|Warning|Exit|Interrupt))\b")
SPEC = re.compile(r"harness/specs/([a-z0-9][a-z0-9-]{0,80})")
IMPORT = re.compile(r"(?m)^\s*(?:import|from)\s+([A-Za-z_][\w]*)")
PACKAGE_URL = re.compile(r"(?:pypi\.org/project|npmjs\.com/package|pub\.dev/packages|crates\.io/crates)/([\w.@-]+)", re.I)
TICKED = re.compile(r"`([a-z][a-z0-9_.-]{1,40})`")


def handoffs() -> Path:
    return Path(os.environ.get("HANDOFF_DIR") or REPO / "research" / "handoffs")


def done_marker(job: str) -> Path | None:
    """<job>/DONE, or the DONE of one of its fixes (<job>-fix-N)."""
    for folder in [handoffs() / job, *sorted(handoffs().glob(f"{job}-fix-[0-9]*"))]:
        if (folder / "DONE").is_file():
            return folder / "DONE"
    return None


def chunks(text: str, size: int = CHUNK) -> list[str]:
    """Cut at a paragraph, line, sentence or word boundary near `size`; "".join() gives text back."""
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


def spec_names(job: str, text: str) -> list[str]:
    names = set(SPEC.findall(text.replace("\\", "/")))
    folder = handoffs() / job
    for path in [folder / n for n in ("common.md", "CLAUDE-PROMPT.md")] + sorted(folder.glob("part-[0-9][0-9].md")):
        if path.is_file():
            names |= set(SPEC.findall(path.read_text(encoding="utf-8", errors="replace").replace("\\", "/")))
    return sorted(names)


def index_terms(job: str, problem: str, solution: str, sources: list[str]) -> dict:
    text = problem + "\n" + solution
    category = sorted({c.upper().replace("BEHAVIOR", "BEHAVIOUR") for c in CATEGORIES.findall(text)})
    libraries = set(IMPORT.findall(text)) | set(TICKED.findall(text))
    for url in sources:
        libraries |= set(PACKAGE_URL.findall(url))
    return {"category": category, "exceptions": sorted(set(EXCEPTION.findall(text))),
            "spec": spec_names(job, text + "\n" + "\n".join(sources)), "libraries": sorted(libraries)}


def check(job, problem, solution, sources) -> list[str]:
    if not isinstance(job, str) or not JOB.match(job):
        raise ValueError("job must be a research/handoffs folder name")
    if done_marker(job) is None:
        raise ValueError(f"{job} has no DONE marker (nor any {job}-fix-N): save only what worked")
    if not isinstance(problem, str) or not problem.strip():
        raise ValueError("problem is empty")
    if not isinstance(solution, str) or not solution.strip():
        raise ValueError("solution is empty")
    if len(problem) > PROBLEM_MAX:
        raise ValueError(f"problem is {len(problem)} chars; at most {PROBLEM_MAX}")
    if len(solution) > SOLUTION_MAX:
        raise ValueError(f"solution is {len(solution)} chars; at most {SOLUTION_MAX}")
    if sources is None:
        sources = []
    if not isinstance(sources, list) or not all(isinstance(s, str) for s in sources):
        raise ValueError("sources must be a list of strings (URLs or repo paths)")
    leak = tools_affirm.leaks_tests("\n".join([problem, solution, *sources]))
    if leak:
        raise ValueError(f"refused: {leak}. Save the cause and the fix, never a test body or expected value")
    return sources


class Memory:
    def __init__(self, store, cold, clock=time.time):
        self.cascade = lookup_cache.Cascade(store, clock, cold=cold)
        self.cascade.flush = lambda: None  # no lookup day counters in gan-solutions
        self.store, self.cold, self.clock = store, cold, clock

    def save(self, job, problem, solution, sources=None) -> dict:
        sources = check(job, problem, solution, sources)
        now = self.clock()
        whole = hashlib.sha256(solution.encode("utf-8")).hexdigest()
        index = index_terms(job, problem, solution, sources)
        parts = chunks(solution)
        stored, where = [], "L2 gan-solutions"
        for n, text in enumerate(parts):
            sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
            payload = {"job": job, "problem": problem, "sources": sources, "n": n, "of": len(parts),
                       "text": text, "sha256": sha, "solution_sha256": whole, "index": index}
            eid, (vec,) = retrieval_index.embed([doc_text(payload)])
            if vec is not None:
                payload.update(embedder=eid, dim=len(vec), vec=retrieval_index.pack(vec))
            args = {"job": job, "solution": whole[:16], "n": n}
            key = TOOL + ":" + lookup_cache.canonical(args)
            entry = {"source_sha": whole, "sha": lookup_cache.digest(payload), "payload": payload,
                     "last_used": now, "first_seen": now, "bytes": len(lookup_cache.canonical(payload).encode())}
            try:
                self.store.put(key, entry, self.cascade.native_ttl())
            except Exception:
                # L2 down: keep it anyway, by value, in cold (whose own fallback is the local spool).
                self.cold.save(TOOL, args, payload, now, now, now)
                where = "gan-lookup-cold (L2 unreachable)"
            stored.append(sha)
        return {"saved": job, "namespace": NAMESPACE, "stored_in": where, "chunks": len(parts),
                "chunk_sha256": stored, "solution_sha256": whole, "index": index}

    def candidates(self) -> tuple[dict, list[str]]:
        """{(solution_sha, n): (payload, l2 key or None)} from L2, then cold for what L2 no longer holds."""
        found, notes = {}, []
        try:
            for key in self.store.keys(TOOL + ":"):
                entry = self.store.get(key)
                if isinstance(entry, dict) and isinstance(entry.get("payload"), dict):
                    p = entry["payload"]
                    found[(p["solution_sha256"], p["n"])] = (p, key, entry)
        except Exception as error:
            notes.append(f"gan-solutions unreachable ({type(error).__name__}); searched cold only")
        try:
            rows, error = self.cold.rows()
            if error:
                notes.append("gan-lookup-cold unreachable; searched its spool only")
            for sha, row in rows.items():
                if row.get("tool") != TOOL or row.get("kind") != "value" or row.get("dropped"):
                    continue
                rec = self.cold.get(sha, 0, SOLUTION_MAX * 4)
                p = json.loads(rec["content"])
                found.setdefault((p["solution_sha256"], p["n"]), (p, None, None))
        except Exception as error:
            notes.append(f"cold search failed ({type(error).__name__})")
        return found, notes

    def find(self, query, k=3) -> dict:
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be a non-empty string")
        if type(k) is not int or not 1 <= k <= 10:
            raise ValueError("k must be an integer from 1 to 10")
        found, notes = self.candidates()
        docs = [(ident, doc_text(p), p.get("vec"), p.get("embedder")) for ident, (p, _, _) in found.items()]
        ranker, ranked = retrieval_index.rank(docs, query, k * 3)
        now, results = self.clock(), {}
        for r in ranked:
            ident = r["key"]
            p, key, entry = found[ident]
            sol = results.setdefault(p["solution_sha256"], {
                "job": p["job"], "problem": p["problem"], "sources": p["sources"], "index": p.get("index", {}),
                "score": r.get("rrf", r["bm25"]), "bm25": r["bm25"], "cosine": r.get("cosine"),
                "chunks": [], "from": "L2" if key else "cold"})
            sol["chunks"].append({"n": p["n"], "of": p["of"], "sha256": p["sha256"], "text": p["text"]})
            if key:  # a hit slides the window, as every gan-memory read does
                try:
                    self.store.put(key, {**entry, "last_used": now}, self.cascade.native_ttl())
                except Exception:
                    pass
        out = {"query": query, "ranker": ranker, "solutions": list(results.values())[:k], "searched": len(docs)}
        if notes:
            out["notes"] = notes
        return fit(out)

    def sweep(self) -> dict:
        return {**self.cascade.sweep(), "namespace": NAMESPACE}


def doc_text(p: dict) -> str:
    """What a chunk is ranked on: job, its index terms (twice), problem and text."""
    idx = p.get("index", {})
    terms = " ".join(idx.get("category", []) + idx.get("exceptions", []) + idx.get("spec", [])
                     + idx.get("libraries", []))
    return f"{p['job']} {terms} {terms} {p['problem']} {p['text']}"


def fit(out: dict) -> dict:
    """Trim to FIND_MAX chars: drop trailing chunks, then trailing solutions, never cut mid-sentence silently."""
    def size():
        return len(json.dumps(out, ensure_ascii=False))
    while size() > FIND_MAX:
        biggest = max(out["solutions"], key=lambda s: len(s["chunks"]), default=None)
        if biggest and len(biggest["chunks"]) > 1:
            biggest["chunks"].pop()
            out["truncated"] = True
        elif out["solutions"] and len(out["solutions"]) > 1:
            out["solutions"].pop()
            out["truncated"] = True
        elif out["solutions"]:
            c = out["solutions"][0]["chunks"][0]
            c["text"] = c["text"][:max(0, len(c["text"]) - (size() - FIND_MAX) - 20)] + "…"
            out["truncated"] = True
            break
        else:
            break
    return out


def live():
    """The real stores: L2 gan-solutions and gan-lookup-cold over custom_Database."""
    sys.path.insert(0, str(REPO.parent / "custom_Database" / "tools"))
    import cache_helper
    cold = lookup_cache.ColdStore(lookup_cache.HttpStore(cache_helper, lookup_cache.COLD_NAMESPACE))
    return Memory(lookup_cache.HttpStore(cache_helper, NAMESPACE), cold)
