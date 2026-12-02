"""Spec sections for changes beyond one function: ## Packages, ## Assets, ## Migration.

Plan item 3 (docs/plans/universal-language-adapter-2026-12-01.md). Each section is optional;
a spec without them checks exactly as before. Paths in Assets sources and Migration fixtures are
relative to the spec's directory; Assets destinations and the Migration runner are relative to
the project.

    ## Packages
    - `http` `^1.2.0`
    - `pytest` `>=8` dev

    ## Assets
    - `assets/sounds/flip.wav` from `files/flip.wav` sha256 `<64 hex>`

    ## Migration
    - from `7`
    - to `8`
    - fixtures `saves`            (a directory: every file in it; or one line per file)
    - runner `tool/migrate_save.dart`

read() turns them into the request fields of the packages / assets / migrate contract jobs.
"""
from __future__ import annotations

import hashlib
from pathlib import Path, PurePosixPath
import re

from anchors import section_lines

PACKAGE = re.compile(r"-\s+`([^`\s]+)`(?:\s+`([^`\n]*)`)?(\s+dev)?\s*")
ASSET = re.compile(r"-\s+`([^`]+)`\s+from\s+`([^`]+)`\s+sha256\s+`([0-9a-fA-F]{64})`\s*")
FIELD = re.compile(r"-\s+(from|to|fixtures|runner)\s+`([^`]+)`\s*")
NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]*")
VERSION = re.compile(r"[\w.<>=!~^*, +-]*")


def _relative(name):
    return (name and "\\" not in name and ":" not in name and not PurePosixPath(name).is_absolute()
            and not any(p in {"", ".", ".."} for p in name.split("/")))


def _body(text, name):
    lines = section_lines(text, name)
    return None if lines is None else [(n, ln) for n, ln in lines if ln.strip()]


def read(text: str, base: Path) -> tuple[dict, list[str]]:
    """(contract request fields by job, problems). Problems name the section and spec line."""
    base = Path(base)
    jobs, out = {}, []
    body = _body(text, "Packages")
    if body is not None:
        packages = []
        for n, ln in body:
            m = PACKAGE.fullmatch(ln)
            if not m or not NAME.fullmatch(m.group(1)) or not VERSION.fullmatch(m.group(2) or ""):
                out.append(f"## Packages line {n}: expected - `name` `version` [dev]")
                continue
            packages.append({"name": m.group(1), "version": (m.group(2) or "").strip(), "dev": bool(m.group(3))})
        if not body:
            out.append("## Packages is empty")
        names = [p["name"] for p in packages]
        if len(set(names)) != len(names):
            out.append("## Packages names a package twice")
        jobs["packages"] = {"packages": packages}
    body = _body(text, "Assets")
    if body is not None:
        assets = []
        for n, ln in body:
            m = ASSET.fullmatch(ln)
            if not m or not _relative(m.group(1)) or not _relative(m.group(2)):
                out.append(f"## Assets line {n}: expected - `project/path` from `spec/relative/source` sha256 `<64 hex>`")
                continue
            source = base / m.group(2)
            if not source.is_file():
                out.append(f"## Assets line {n}: source {m.group(2)} not found beside the spec")
            elif hashlib.sha256(source.read_bytes()).hexdigest() != m.group(3).lower():
                out.append(f"## Assets line {n}: {m.group(2)} does not match its sha256")
            assets.append({"path": m.group(1), "source": str(source.resolve()), "sha256": m.group(3).lower()})
        if not body:
            out.append("## Assets is empty")
        jobs["assets"] = {"assets": assets}
    body = _body(text, "Migration")
    if body is not None:
        fields, fixtures = {}, []
        for n, ln in body:
            m = FIELD.fullmatch(ln)
            if not m:
                out.append(f"## Migration line {n}: expected - from|to|fixtures|runner `value`")
                continue
            key, value = m.groups()
            if key == "fixtures":
                if not _relative(value):
                    out.append(f"## Migration line {n}: fixtures must be relative to the spec")
                    continue
                path = base / value
                if path.is_dir():
                    fixtures += sorted(str(p.resolve()) for p in path.iterdir() if p.is_file())
                elif path.is_file():
                    fixtures.append(str(path.resolve()))
                else:
                    out.append(f"## Migration line {n}: fixtures {value} not found beside the spec")
            elif key in fields:
                out.append(f"## Migration line {n}: {key} given twice")
            else:
                fields[key] = value
        for key in ("from", "to", "runner"):
            if key not in fields:
                out.append(f"## Migration is missing - {key} `...`")
        if "runner" in fields and not _relative(fields["runner"]):
            out.append("## Migration runner must be relative to the project")
        if fields.get("from") is not None and fields.get("from") == fields.get("to"):
            out.append("## Migration from and to must differ")
        if not fixtures:
            out.append("## Migration names no old fixtures")
        jobs["migrate"] = dict(fields, fixtures=fixtures)
    return jobs, out


def problems(text: str, base: Path) -> list[str]:
    return read(text, base)[1]
