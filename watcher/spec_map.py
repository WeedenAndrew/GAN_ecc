"""Read-only map of the coding specs for gan-memory's spec_index(), find_spec() and spec() (Overseer only).

Job retrieval-embed-cache-2 (Andrew 2026-12-02 2:15 PM). Only harness/specs/<name>/spec.md and intake.md are
ever read. Never: anything under run/ (except the one "verdict" word of run/rounds.json for spec_index), test
files, *.log, sealed material (harness/sealed.py Fernet tokens), or any text tools_affirm.leaks_tests flags.
Path traversal and symlinks/junctions out of harness/specs/ are refused. Nothing here writes.
The builder and tester never reach this: their tools tables hold no gan-memory server.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import sys

WATCHER = Path(__file__).resolve().parent
sys.path.insert(0, str(WATCHER.parent / "harness"))
import tools_affirm  # noqa: E402

FILES = ("spec.md", "intake.md")
NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}$")
SEALED = re.compile(r"gAAAAA[A-Za-z0-9_=-]{40,}")      # a Fernet token (sealed.seal output)
LANGUAGE = re.compile(r"^## Language[ \t]*\n+\s*`?([A-Za-z#+]+)", re.M)
TITLE = re.compile(r"^#\s+(.+?)\s*$", re.M)
INDEX_MAX = 4000
_leaks = {}   # (path, sha) -> refusal or None: leaks_tests reads every run's tests, so once per content


def repo():
    return Path(os.environ.get("GAN_SPEC_REPO") or WATCHER.parent)


def root():
    return repo() / "harness" / "specs"


def is_link(path):
    try:
        return path.is_symlink() or (hasattr(os.path, "isjunction") and os.path.isjunction(path))
    except OSError:
        return True


def resolve(name, file="spec.md"):
    """The path of one spec file, or ValueError: a folder name and spec.md/intake.md only, no links."""
    if not isinstance(name, str) or not NAME.match(name):
        raise ValueError(f"refused: {name!r} is not a harness/specs folder name")
    if file not in FILES:
        raise ValueError(f"refused: {file!r}; only {', '.join(FILES)} are served")
    base = root()
    folder, path = base / name, base / name / file
    if is_link(folder) or is_link(path):
        raise ValueError(f"refused: harness/specs/{name}/{file} is a symlink or junction")
    try:
        real = path.resolve(strict=True)
    except (OSError, RuntimeError):
        raise ValueError(f"no harness/specs/{name}/{file}")
    if not real.is_file() or real.parent != base.resolve() / name:
        raise ValueError(f"refused: harness/specs/{name}/{file} resolves outside harness/specs/{name}")
    return real


def names():
    base = root()
    out = []
    for folder in sorted(base.iterdir()) if base.is_dir() else ():
        if folder.is_dir() and NAME.match(folder.name) and not is_link(folder):
            try:
                resolve(folder.name, "spec.md")
                out.append(folder.name)
            except ValueError:
                continue
    return out


def refusal(path, text):
    """Why this text may not be served, or None."""
    sha = hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()
    key = (str(path), sha)
    if key not in _leaks:
        why = None
        if SEALED.search(text):
            why = "it holds a sealed (encrypted) token"
        else:
            why = tools_affirm.leaks_tests(text, repo())
        _leaks[key] = why
    return _leaks[key]


def read(name, file="spec.md"):
    """(rel, text) of one spec file, or ValueError if it is refused."""
    path = resolve(name, file)
    text = path.read_bytes().decode("utf-8", errors="replace")
    why = refusal(path, text)
    if why:
        raise ValueError(f"refused: harness/specs/{name}/{file}: {why}")
    return f"{name}/{file}", text


def sources():
    """{rel: (path, sha256 of bytes)} for every servable spec.md and intake.md (unread text not checked yet)."""
    out = {}
    for name in names():
        for file in FILES:
            try:
                path = resolve(name, file)
            except ValueError:
                continue
            out[f"{name}/{file}"] = (path, hashlib.sha256(path.read_bytes()).hexdigest())
    return out


def fingerprint():
    h = hashlib.sha256(b"spec-map-1")
    for rel, (_, sha) in sorted(sources().items()):
        h.update(f"\n{rel}:{sha}".encode())
    return h.hexdigest()


def verdict(name):
    """The latest run/rounds.json "verdict" (that one field only), or None."""
    path = root() / name / "run" / "rounds.json"
    try:
        value = json.loads(path.read_text(encoding="utf-8")).get("verdict")
    except (OSError, ValueError, AttributeError):
        return None
    return value if isinstance(value, str) and len(value) <= 40 else None


def language(text):
    m = LANGUAGE.search(text)
    return m.group(1).lower() if m else "python"


def index():
    """{columns, specs: [[name, title, language, verdict, sha]]}, at most INDEX_MAX chars of JSON."""
    rows, refused = [], []
    for name in names():
        try:
            _, text = read(name)
        except ValueError:
            refused.append(name)
            continue
        m = TITLE.search(text)
        title = (m.group(1) if m else name)[:60]
        rows.append([name, title, language(text), verdict(name),
                     hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]])
    out = {"columns": ["name", "title", "language", "verdict", "sha16"], "count": len(rows), "specs": rows,
           "intake": [n for n in names() if (root() / n / "intake.md").is_file()]}
    if refused:
        out["refused"] = refused
    while len(json.dumps(out, ensure_ascii=False)) > INDEX_MAX and out["specs"]:
        for row in out["specs"]:
            row[1] = row[1][:24]
        if len(json.dumps(out, ensure_ascii=False)) <= INDEX_MAX:
            break
        out["specs"].pop()
        out["truncated"] = True
    return out
