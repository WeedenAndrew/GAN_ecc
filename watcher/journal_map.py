"""Read-only map of the Engineering Journal for gan-memory's journal_index() and journal(path).

Andrew 2026-12-01 10:40 PM: "see how we can enable it automatically upon pointing it at the journal".

Root: GAN_JOURNAL_DIR, else the folder herdr_overseer.JOURNAL points at (the journal's Projects folder,
which the Claude Overseer already gets with --add-dir). GAN_JOURNAL_DIR may point at the whole vault.
GAN_JOURNAL_DIR set to an empty string, or a root that is not a folder, disables the tools.

Privacy: nothing under a Daily/ or Feelings/ folder (any depth, any case) is ever read, listed or
hashed; a path in one, outside the root (.., absolute, drive) or through a symlink/junction is refused.
Only .md notes are served. Nothing here writes.
"""
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re

WATCHER = Path(__file__).resolve().parent
DEFAULT_ROOT = WATCHER.parent.parent / "~~vaults~~" / "engineering_Journal" / "Projects"  # = herdr_overseer.JOURNAL
PRIVATE = ("daily", "feelings")
INDEX_LIMIT = 4000
INDEX_FORMAT = 2
PINNED = ("_Resume.md", "_Board.md")
HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*#*\s*$")


def root():
    """The configured journal root (resolved), or None when the tools are disabled."""
    if "GAN_JOURNAL_DIR" in os.environ:
        value = os.environ["GAN_JOURNAL_DIR"].strip()
        if not value:
            return None
        folder = Path(value)
    else:
        folder = DEFAULT_ROOT
    if not folder.is_dir() or is_link(folder):
        return None
    folder = folder.resolve()
    if any(part.lower() in PRIVATE for part in folder.parts):
        return None
    return folder


def disabled():
    configured = os.environ.get("GAN_JOURNAL_DIR")
    where = f"GAN_JOURNAL_DIR={configured!r}" if configured is not None else f"default {DEFAULT_ROOT}"
    return {"enabled": False, "reason": f"no journal root configured ({where} is not a readable folder); "
                                         "set GAN_JOURNAL_DIR to the journal folder to enable journal tools"}


def is_link(path):
    path = Path(path)
    try:
        return path.is_symlink() or (hasattr(os.path, "isjunction") and os.path.isjunction(path))
    except OSError:
        return True


def private(rel):
    return any(part.lower() in PRIVATE for part in PurePosixPath(rel).parts)


def resolve(base, rel):
    """The note at base/rel, or ValueError. Refuses Daily/Feelings, traversal, links and non-notes."""
    if not isinstance(rel, str) or not rel.strip():
        raise ValueError("path must be a note path from journal_index()")
    text = rel.strip().replace("\\", "/")
    if PureWindowsPath(text).is_absolute() or PureWindowsPath(text).drive or text.startswith("/"):
        raise ValueError(f"refused: {rel!r} is not a path inside the journal root")
    parts = PurePosixPath(text).parts
    if ".." in text.split("/"):
        raise ValueError(f"refused: {rel!r} leaves the journal root")
    if private(text):
        raise ValueError(f"refused: {rel!r} is in Daily/ or Feelings/, which are never read")
    if not text.lower().endswith(".md"):
        raise ValueError(f"refused: {rel!r} is not a .md note")
    path = base
    for part in parts:
        path = path / part
        if is_link(path):
            raise ValueError(f"refused: {rel!r} goes through a symlink or junction")
    try:
        real = path.resolve(strict=True)
    except (OSError, RuntimeError):
        raise ValueError(f"no journal note {rel!r}")
    if not real.is_relative_to(base) or private(real.relative_to(base).as_posix()) or not real.is_file():
        raise ValueError(f"refused: {rel!r} resolves outside the journal root")
    return real, PurePosixPath(*parts).as_posix()


def notes(base):
    """[(rel, path)] for every .md note under base, skipping Daily/, Feelings/, dot folders and links."""
    out = []
    for folder, dirs, files in os.walk(base, followlinks=False):
        here = Path(folder)
        dirs[:] = sorted(d for d in dirs if d.lower() not in PRIVATE and not d.startswith(".")
                         and not is_link(here / d))
        for name in sorted(files):
            path = here / name
            if name.lower().endswith(".md") and not is_link(path):
                out.append((path.relative_to(base).as_posix(), path))
    return out


def fingerprint_index():
    base = root()
    if base is None:
        raise ValueError(disabled()["reason"])
    h = hashlib.sha256(f"index-format-{INDEX_FORMAT}:{base}".encode())  # a format change invalidates L2
    for rel, path in notes(base):
        st = path.stat()
        h.update(f"\n{rel}:{st.st_size}:{st.st_mtime_ns}".encode())
    return h.hexdigest()


def fingerprint_note(rel):
    base = root()
    if base is None:
        raise ValueError(disabled()["reason"])
    path, rel = resolve(base, rel)
    return hashlib.sha256(f"{rel}\n".encode() + path.read_bytes()).hexdigest()


def read_note(path):
    data = path.read_bytes()
    return data, data.decode("utf-8", errors="replace")


def title_and_heading(text, stem):
    title, heading, body = stem, "", text
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end > 0:
            for line in text[3:end].splitlines():
                key, _, value = line.partition(":")
                if key.strip().lower() == "title" and value.strip():
                    title = value.strip().strip("\"'")
            body = text[end + 4:]
    for line in body.splitlines():
        m = HEADING.match(line)
        if m:
            heading = m[1]
            break
    return title, heading


def when(path):
    return datetime.fromtimestamp(path.stat().st_mtime).astimezone().strftime("%Y-%m-%dT%H:%M")


def index():
    """At most INDEX_LIMIT chars: newest first, [path, title, mtime, sha, first heading] per note."""
    base = root()
    rows = []
    for rel, path in notes(base):
        data, text = read_note(path)
        title, heading = title_and_heading(text, path.stem)
        rows.append([rel, title[:40], when(path), hashlib.sha256(data).hexdigest()[:12], heading[:40]])
    rows.sort(key=lambda r: r[2], reverse=True)
    out = {"root": str(base), "count": len(rows), "columns": ["path", "title", "mtime", "sha", "heading"],
           "notes": [], "fallback": False}
    for row in rows:
        out["notes"].append(row)
        # As gan-memory sends it (json.dumps defaults), plus its "sha" and "tier" (~100 chars) and the note.
        if len(json.dumps(out, ensure_ascii=False)) + 200 > INDEX_LIMIT:
            out["notes"].pop()
            out["truncated"] = f"{len(rows) - len(out['notes'])} older notes not listed; journal(path) reads any note"
            break
    return out


def note(rel):
    base = root()
    path, rel = resolve(base, rel)
    data, text = read_note(path)
    title, _ = title_and_heading(text, path.stem)
    return {"path": rel, "title": title, "mtime": when(path), "sha256": hashlib.sha256(data).hexdigest(),
            "content": text, "fallback": False}


def pinned(base=None):
    """Rel paths of _Resume.md / _Board.md under the root (or its Projects/ folder) that exist."""
    base = base or root()
    out = []
    for name in PINNED:
        for rel in (name, "Projects/" + name):
            if base and (base / rel).is_file():
                out.append(rel)
                break
    return out


def projects(base=None):
    """[(rel, mtime)] for the Projects notes: the root's own notes, or its Projects/ folder's."""
    base = base or root()
    if base is None:
        return []
    folder, prefix = (base / "Projects", "Projects/") if (base / "Projects").is_dir() else (base, "")
    out = []
    for path in sorted(folder.glob("*.md")):
        if not is_link(path) and path.is_file():
            out.append((prefix + path.name, path.stat().st_mtime))
    return out
