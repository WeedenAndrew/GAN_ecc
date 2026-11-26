"""codebase-chunker: split a codebase into symbol-sized chunks, cache them, rank them (gan-spec-pipeline).

    python harness/chunker.py outline ROOT [--budget N]     the codebase as files and their symbols
    python harness/chunker.py search ROOT "query" [-k N]    the k chunks that best match, BM25
    python harness/chunker.py index ROOT                    chunk counts per language

A chunk is one declaration where the language allows it (a Python function,
class or method via `ast`; a Dart top-level declaration or member by bracket
depth, read with dart_units' lexical scan), otherwise a run of lines. Chunks
are cached per file by content hash (edit_cache, custom_Database with a memory
fallback), so an unchanged file is never re-chunked. The scanners, /grill-me,
the slice finder and the seam map read chunks instead of whole files.

No model is called. Nothing here writes to the codebase.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "research")]
import dart_units  # noqa: E402
from chunk_search import bm25  # noqa: E402

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "build", "dist", ".dart_tool", "__pycache__",
             "_to_delete", "_reference", ".idea", ".gradle", "Pods", ".pytest_cache", "runs"}
TEXT_EXT = {".py", ".dart", ".ts", ".tsx", ".js", ".jsx", ".cs", ".rs", ".go", ".java", ".kt",
            ".md", ".yaml", ".yml", ".toml", ".json", ".sh", ".cmd", ".html", ".css", ".sql"}
MAX_FILE = 400_000            # bytes; larger files (generated vectors, lockfiles) are skipped
MAX_CHUNK = 1500              # characters; a longer declaration is split into line runs


def _candidates(root: Path):
    """git's own list (tracked + untracked, minus ignored) when ROOT is a repo; else every file."""
    import subprocess
    try:
        r = subprocess.run(["git", "-C", str(root), "ls-files", "-co", "--exclude-standard", "-z"],
                           capture_output=True, timeout=60)
        if r.returncode == 0:
            return sorted(root / f for f in r.stdout.decode("utf-8", "replace").split("\0") if f)
    except (OSError, subprocess.SubprocessError):
        pass
    return sorted(root.rglob("*"))


def files(root: Path):
    for p in _candidates(root):
        rel = p.relative_to(root)
        if any(part in SKIP_DIRS or part.startswith(".") for part in rel.parts[:-1]):
            continue
        if p.is_file() and p.suffix.lower() in TEXT_EXT and p.stat().st_size <= MAX_FILE \
                and not p.name.endswith((".lock", "-lock.json")):
            yield p


def _lines(text: str, a: int, b: int) -> str:
    return "\n".join(text.splitlines()[a - 1:b])


def _split(c: dict, text: str) -> list[dict]:
    """A chunk over MAX_CHUNK becomes consecutive line runs, each still naming its symbol."""
    if len(c["text"]) <= MAX_CHUNK:
        return [c]
    out, start, buf = [], c["start"], []
    for n, line in enumerate(c["text"].splitlines(), c["start"]):
        if buf and sum(len(x) + 1 for x in buf) + len(line) > MAX_CHUNK:
            out.append({**c, "start": start, "end": n - 1, "text": "\n".join(buf)})
            start, buf = n, []
        buf.append(line)
    if buf:
        out.append({**c, "start": start, "end": c["end"], "text": "\n".join(buf)})
    return out


def _python(rel: str, text: str) -> list[dict]:
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return _plain(rel, text)
    out, covered = [], set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            first = min([node.lineno] + [d.lineno for d in node.decorator_list])
            if isinstance(node, ast.ClassDef) and len(_lines(text, first, node.end_lineno)) > MAX_CHUNK:
                head_end = node.body[0].lineno - 1 if node.body else node.end_lineno
                out.append({"file": rel, "symbol": node.name, "kind": "class", "start": first, "end": head_end,
                            "text": _lines(text, first, head_end)})
                for sub in node.body:
                    if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        a = min([sub.lineno] + [d.lineno for d in sub.decorator_list])
                        out.append({"file": rel, "symbol": f"{node.name}.{sub.name}", "kind": "method",
                                    "start": a, "end": sub.end_lineno, "text": _lines(text, a, sub.end_lineno)})
            else:
                kind = "class" if isinstance(node, ast.ClassDef) else "function"
                out.append({"file": rel, "symbol": node.name, "kind": kind, "start": first, "end": node.end_lineno,
                            "text": _lines(text, first, node.end_lineno)})
            covered.update(range(first, node.end_lineno + 1))
    rest = [n for n in range(1, len(text.splitlines()) + 1) if n not in covered]
    if rest and any(text.splitlines()[n - 1].strip() for n in rest):
        out.append({"file": rel, "symbol": "(module)", "kind": "module", "start": rest[0], "end": rest[-1],
                    "text": "\n".join(text.splitlines()[n - 1] for n in rest)})
    return out


_DART_DECL = re.compile(r"^\s*(?:abstract |sealed |final |base |interface |mixin |extension |enum |class |"
                        r"typedef |const |static |late |final |external |factory |@\w+)*[\w<>?,\s\[\]]*?"
                        r"(\w+)\s*(?:[<(=]|extends|with|implements|on\b|\{)")


def _dart(rel: str, text: str) -> list[dict]:
    """Top-level declarations by bracket depth; a class too long for one chunk is cut into its members."""
    try:
        code, _ = dart_units._scan(text)
    except ValueError:
        return _plain(rel, text)
    lines = text.splitlines()
    offs, o = [], 0
    for line in lines:
        offs.append(o)
        o += len(line) + 1
    depth_at = []
    depth = 0
    for n, line in enumerate(lines):
        depth_at.append(depth)
        for i, ch in enumerate(line):
            if code[offs[n] + i]:
                depth += {"{": 1, "}": -1}.get(ch, 0)
    out, n = [], 0
    while n < len(lines):
        if depth_at[n] == 0 and lines[n].strip() and not lines[n].lstrip().startswith(("import ", "export ",
                                                                                   "part ", "library ", "//")):
            start = n
            end = n
            while end + 1 < len(lines) and (depth_at[end + 1] > 0 or (lines[end + 1].strip().startswith("}")
                                                                       and depth_at[end + 1] == 1)):
                end += 1
            while end + 1 < len(lines) and depth_at[end + 1] == 0 and lines[end + 1].strip() in ("}", "};", ");"):
                end += 1
            m = _DART_DECL.match(lines[start])
            sym = m.group(1) if m else lines[start].strip()[:40]
            out.append({"file": rel, "symbol": sym, "kind": "declaration", "start": start + 1, "end": end + 1,
                        "text": "\n".join(lines[start:end + 1])})
            n = end + 1
        else:
            n += 1
    return out or _plain(rel, text)


def _plain(rel: str, text: str) -> list[dict]:
    """Paragraph runs (blank-line separated), merged up to MAX_CHUNK."""
    out, start, buf = [], 1, []
    lines = text.splitlines()
    for n, line in enumerate(lines, 1):
        if not buf:
            start = n
        buf.append(line)
        if (not line.strip() and sum(len(x) + 1 for x in buf) > MAX_CHUNK // 2) or n == len(lines):
            if any(x.strip() for x in buf):
                out.append({"file": rel, "symbol": f"lines {start}-{n}", "kind": "text", "start": start, "end": n,
                            "text": "\n".join(buf)})
            buf = []
    return out


def chunk_file(root: Path, path: Path) -> list[dict]:
    rel = path.relative_to(root).as_posix()
    text = path.read_text(encoding="utf-8", errors="replace")
    raw = _python(rel, text) if path.suffix == ".py" else _dart(rel, text) if path.suffix == ".dart" \
        else _plain(rel, text)
    out = []
    for c in raw:
        out += _split(c, text)
    return out


def index(root: str | Path, use_cache: bool = True) -> list[dict]:
    """Every chunk of the codebase. Cached per file by content hash, so unchanged files are read from cache."""
    root = Path(root).resolve()
    out = []
    for p in files(root):
        cached = None
        if use_cache:
            try:
                import edit_cache
                cached = edit_cache.get("chunks", root, p.relative_to(root).as_posix())
            except Exception:
                cached = None
        if cached is None:
            cached = chunk_file(root, p)
            if use_cache:
                try:
                    import edit_cache
                    edit_cache.put("chunks", root, p.relative_to(root).as_posix(), cached)
                except Exception:
                    pass
        out += cached
    return out


def search(chunks: list[dict], query: str, k: int = 5) -> list[dict]:
    docs = [(i, f"{c['file']} {c['symbol']}\n{c['text']}") for i, c in enumerate(chunks)]
    return [chunks[i] for _, i in bm25(docs, query, k=k)]


def outline(chunks: list[dict], budget: int = 4000) -> str:
    """Files and their symbols, no bodies: the cheap map a scanner or interview reads first."""
    by_file: dict[str, list[str]] = {}
    for c in chunks:
        if c["kind"] not in ("text", "module"):
            by_file.setdefault(c["file"], [])
            if c["symbol"] not in by_file[c["file"]]:
                by_file[c["file"]].append(c["symbol"])
        else:
            by_file.setdefault(c["file"], [])
    lines, used = [], 0
    for f, syms in by_file.items():
        line = f"{f}: {', '.join(syms)}" if syms else f
        if used + len(line) + 1 > budget:
            lines.append(f"... {len(by_file) - len(lines)} more files")
            break
        lines.append(line)
        used += len(line) + 1
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["outline", "search", "index"])
    ap.add_argument("root")
    ap.add_argument("query", nargs="?", default="")
    ap.add_argument("-k", type=int, default=5)
    ap.add_argument("--budget", type=int, default=4000)
    ap.add_argument("--no-cache", action="store_true")
    a = ap.parse_args(argv)
    chunks = index(a.root, use_cache=not a.no_cache)
    if a.cmd == "outline":
        print(outline(chunks, a.budget))
    elif a.cmd == "search":
        for c in search(chunks, a.query, a.k):
            print(f"--- {c['file']}:{c['start']}-{c['end']} {c['symbol']}\n{c['text']}")
    else:
        counts: dict[str, int] = {}
        for c in chunks:
            ext = Path(c["file"]).suffix or "(none)"
            counts[ext] = counts.get(ext, 0) + 1
        print(json.dumps({"chunks": len(chunks), "files": len({c['file'] for c in chunks}), "by_ext": counts}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
