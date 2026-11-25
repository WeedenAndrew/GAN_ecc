"""Analyzer slices and a baseline-coordinate gate. No agent or round side effects.

edits is a sequence of {file, symbol} dictionaries. Spans are dictionaries
with project-relative file, first and last (inclusive, 1-based), and symbol.
rings=1 includes the seed and its immediate connections; 0 is the seed only.
Run `dart pub get` in dart_tools and the target project before extracting.
"""
from __future__ import annotations

import difflib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess

TOOLS = Path(__file__).resolve().parent / "dart_tools"


def _relative(value):
    name = str(value).replace("\\", "/")
    path = PurePosixPath(name)
    if not name or path.is_absolute() or ".." in path.parts or ":" in name:
        raise ValueError(f"not a project-relative path: {value}")
    return path.as_posix()


def slice(project, edits, rings=1):
    """Return deduplicated declaration spans; an unresolved target fails closed."""
    if type(rings) is not int or rings < 0:
        raise ValueError("rings must be a nonnegative integer")
    dart = os.environ.get("DART_BIN") or shutil.which("dart") or shutil.which("dart.bat")
    if not dart:
        raise RuntimeError("dart not found on PATH (set DART_BIN); cannot extract edit slice")
    project = Path(project).resolve(strict=True)
    found = {}
    for edit in edits:
        file = _relative(edit["file"])
        if not (project / file).resolve(strict=True).is_relative_to(project):
            raise ValueError(f"file outside project: {file}")
        result = subprocess.run(
            [dart, "run", "bin/slice.dart", str(project), file, edit["symbol"], "--rings", str(rings)],
            cwd=TOOLS, capture_output=True, text=True, encoding="utf-8", errors="replace",
            shell=os.name == "nt" and dart.lower().endswith(".bat"), timeout=180,
        )
        if result.returncode:
            raise RuntimeError(f"slice extractor failed: {result.stderr.strip() or result.stdout.strip()}")
        for span in json.loads(result.stdout)["spans"]:
            found[(span["file"], span["first"], span["last"], span["symbol"])] = span
    return [found[key] for key in sorted(found)]


def _files(root):
    files = {}
    for folder, dirs, names in os.walk(root, followlinks=False):
        # Worktree metadata and Dart's generated package cache are not source.
        dirs[:] = sorted(d for d in dirs if d not in {".git", ".dart_tool"})
        for name in dirs + names:
            path = Path(folder) / name
            if path.is_symlink() or path.is_junction():
                raise ValueError(f"slice gate refuses link: {path.relative_to(root).as_posix()}:1")
        for name in names:
            if name == ".git":
                continue
            path = Path(folder) / name
            files[path.relative_to(root).as_posix()] = path.read_bytes()
    return files


def gate(project_before, project_after, spans, *, new_files=()):
    """Return violations (empty means PASS); never write either tree.

    new_files contains exact paths explicitly listed by the spec. Replacements
    and deletions must cover allowed baseline lines only. A pure insertion
    must be between two lines of the same span, so appending a declaration
    just outside an allowed function cannot sneak through its boundary.
    """
    before, after = Path(project_before), Path(project_after)
    if not before.is_dir() or not after.is_dir():
        raise ValueError("slice gate needs two existing project directories")
    allowed = {}
    for span in spans:
        name = _relative(span["file"])
        first, last = span["first"], span["last"]
        if type(first) is not int or type(last) is not int or first < 1 or last < first:
            raise ValueError(f"invalid span: {span}")
        allowed.setdefault(name, []).append((first, last))
    additions = {_relative(name) for name in new_files}
    old, new = _files(before), _files(after)
    violations = []
    for name in sorted(old.keys() | new.keys()):
        if name not in old:
            if name not in additions:
                violations.append(f"{name}:1: new file is not listed by the spec")
            continue
        if old[name] == new.get(name):
            continue
        ranges = allowed.get(name, [])
        if name not in new and not old[name]:
            violations.append(f"{name}:1: removed file outside slice")
            continue
        # Byte lines also catch newline-only and non-UTF-8 changes.
        left = old[name].splitlines(keepends=True)
        right = new.get(name, b"").splitlines(keepends=True)
        for kind, a, b, c, d in difflib.SequenceMatcher(None, left, right, autojunk=False).get_opcodes():
            if kind == "equal":
                continue
            if kind == "insert":
                if not any(first <= a and a + 1 <= last for first, last in ranges):
                    violations.append(f"{name}:{c + 1}: insertion outside slice (baseline gap {a}/{a + 1})")
            else:
                for line in range(a + 1, b + 1):
                    if not any(first <= line <= last for first, last in ranges):
                        violations.append(f"{name}:{line}: changed baseline line outside slice")
    return violations
