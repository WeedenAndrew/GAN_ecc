"""Shared code for the optional contract jobs packages, assets and migrate (README, "Optional jobs").

Language syntax stays here as plain text editing of each manifest, so a language's command.py only
chooses the manifest and the runner. Nothing here installs: packages edits the manifest, and the
adapter's setup job installs project-locally afterwards.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tomllib
import uuid

OPTIONAL = ("assets", "migrate", "packages")
VERSION = re.compile(r"[\w.<>=!~^*, +-]*")


def relative(name):
    if (not isinstance(name, str) or not name or "\\" in name or ":" in name
            or PurePosixPath(name).is_absolute()
            or any(p in {"", ".", ".."} for p in name.split("/"))):
        raise ValueError("expected a relative file path: " + repr(name))
    return name


def inside(root, name):
    root = Path(root).resolve(strict=True)
    path = root / relative(name)
    probe = path
    while probe != root:
        if probe.is_symlink():
            raise ValueError("path crosses a symlink: " + name)
        probe = probe.parent
    if not path.resolve().is_relative_to(root):
        raise ValueError("path outside project: " + name)
    return path


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def packages_list(packages, name_pattern):
    if not isinstance(packages, list) or not packages:
        raise ValueError("packages needs a nonempty list of {name, version, dev}")
    out = []
    for item in packages:
        if not isinstance(item, dict) or not set(item) <= {"name", "version", "dev"}:
            raise ValueError("each package is {name, version, dev}")
        name, version = item.get("name"), item.get("version", "")
        if not isinstance(name, str) or not re.fullmatch(name_pattern, name):
            raise ValueError("invalid package name: " + repr(name))
        if not isinstance(version, str) or "\n" in version or not VERSION.fullmatch(version):
            raise ValueError(f"invalid version constraint for {name}: {version!r}")
        out.append({"name": name, "version": version.strip(), "dev": bool(item.get("dev", False))})
    return out


# --- Dart: pubspec.yaml -----------------------------------------------------------------------

def pubspec(text, packages):
    """Set `  name: constraint` lines under dependencies / dev_dependencies; returns new text."""
    lines = text.splitlines()
    for item in packages:
        section = "dev_dependencies" if item["dev"] else "dependencies"
        constraint = item["version"] or "any"
        value = f"'{constraint}'" if re.search(r"[\s#:]", constraint) or constraint[0] in "<>" else constraint
        entry = f"  {item['name']}: {value}"
        head = next((i for i, line in enumerate(lines) if re.fullmatch(section + r":\s*", line)), None)
        if head is None:
            if lines and lines[-1].strip():
                lines.append("")
            lines += [section + ":", entry]
            continue
        end = head + 1
        while end < len(lines) and (not lines[end].strip() or lines[end].startswith((" ", "\t"))):
            end += 1
        while end > head + 1 and not lines[end - 1].strip():
            end -= 1
        found = None
        for i in range(head + 1, end):
            if re.match(r"  " + re.escape(item["name"]) + r":", lines[i]):
                found = i
        if found is not None:
            rest = lines[found].split(":", 1)[1].strip()
            nested = found + 1 < end and lines[found + 1].startswith("    ")
            if not rest or nested:
                raise ValueError(f"{item['name']} has a non-version entry (path/git/sdk); refusing to rewrite it")
            lines[found] = entry
        else:
            lines.insert(end, entry)
    return "\n".join(lines) + "\n"


# --- Python: pyproject.toml or requirements.txt -----------------------------------------------

def _norm(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def _requirement_name(requirement):
    return _norm(re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)", requirement).group(1))


def _merged(existing, packages):
    out = list(existing)
    for item in packages:
        spec = item["name"] + item["version"]
        hits = [i for i, r in enumerate(out) if _requirement_name(r) == _norm(item["name"])]
        if hits:
            out[hits[0]] = spec
        else:
            out.append(spec)
    return out


def _array_span(text, start):
    """Index just past the TOML array that opens at text[start] == '[' (strings may hold brackets)."""
    depth, i, quote = 0, start, None
    while i < len(text):
        ch = text[i]
        if quote:
            if ch == "\\" and quote == '"':
                i += 1
            elif ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == "#":
            i = text.index("\n", i) if "\n" in text[i:] else len(text)
            continue
        elif ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    raise ValueError("unterminated TOML array")


def _set_array(text, table, key, values):
    rendered = key + " = [" + "".join(f"\n    {json.dumps(v)}," for v in values) + "\n]"
    header = re.search(r"^\[" + re.escape(table) + r"\]\s*$", text, re.M)
    if not header:
        return text.rstrip("\n") + f"\n\n[{table}]\n{rendered}\n"
    nxt = re.search(r"^\[", text[header.end():], re.M)
    stop = header.end() + (nxt.start() if nxt else len(text) - header.end())
    found = re.search(r"^" + re.escape(key) + r"\s*=\s*(?=\[)", text[header.end():stop], re.M)
    if not found:
        return text[:header.end()] + "\n" + rendered + text[header.end():]
    a = header.end() + found.start()
    b = _array_span(text, header.end() + found.end())
    return text[:a] + rendered + text[b:]


def pyproject(text, packages):
    data = tomllib.loads(text)
    project = data.get("project")
    if not isinstance(project, dict):
        raise ValueError("pyproject.toml has no [project] table")
    runtime = [p for p in packages if not p["dev"]]
    dev = [p for p in packages if p["dev"]]
    want_runtime = _merged(project.get("dependencies", []), runtime)
    want_dev = _merged(project.get("optional-dependencies", {}).get("dev", []), dev)
    if runtime:
        text = _set_array(text, "project", "dependencies", want_runtime)
    if dev:
        text = _set_array(text, "project.optional-dependencies", "dev", want_dev)
    check = tomllib.loads(text)["project"]
    if (runtime and check.get("dependencies") != want_runtime) or (
            dev and check.get("optional-dependencies", {}).get("dev") != want_dev):
        raise ValueError("pyproject.toml edit did not round-trip; refusing to write it")
    return text


def requirements(text, packages):
    lines = text.splitlines()
    names = [_requirement_name(l) if l.strip() and not l.lstrip().startswith(("#", "-")) else None for l in lines]
    for item in packages:
        spec = item["name"] + item["version"]
        if _norm(item["name"]) in names:
            lines[names.index(_norm(item["name"]))] = spec
        else:
            lines.append(spec)
            names.append(_norm(item["name"]))
    return "\n".join(lines) + "\n"


def write_manifest(root, name, edit, packages, apply=True):
    path = inside(root, name)
    before = path.read_text(encoding="utf-8") if path.is_file() else ""
    after = edit(before, packages)
    if apply and after != before:
        path.write_bytes(after.encode("utf-8"))
    return {"manifest": name, "changed": after != before, "applied": bool(apply),
            "packages": packages, "text": after, "next": "run setup to install project-locally"}


# --- assets -----------------------------------------------------------------------------------

def assets(root, items):
    """Copy each verified source file to its project path and verify the placed bytes."""
    if not isinstance(items, list) or not items:
        raise ValueError("assets needs a nonempty list of {path, source, sha256}")
    out = []
    for item in items:
        if not isinstance(item, dict) or set(item) != {"path", "source", "sha256"}:
            raise ValueError("each asset is {path, source, sha256}")
        want = str(item["sha256"]).lower()
        if not re.fullmatch(r"[0-9a-f]{64}", want):
            raise ValueError("asset sha256 must be 64 hex characters")
        source = Path(item["source"])
        if not source.is_absolute() or not source.is_file():
            raise ValueError("asset source must be an existing absolute file: " + str(source))
        if sha256(source) != want:
            raise ValueError(f"asset source {source} does not match its declared sha256")
        dest = inside(root, item["path"])
        placed = not (dest.is_file() and sha256(dest) == want)
        if placed:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest)
        if sha256(dest) != want:
            raise RuntimeError("placed asset failed verification: " + item["path"])
        out.append({"path": item["path"], "sha256": want, "placed": placed, "verified": True})
    return {"assets": out}


# --- migrate ----------------------------------------------------------------------------------

def migrate(root, request, argv_for):
    """Run the project's migration runner on a copy of each old fixture; return before/after.

    argv_for(runner_path, input_path) -> argv. The old fixtures are never touched."""
    root = Path(root).resolve(strict=True)
    for field in ("from", "to", "runner", "fixtures"):
        if field not in request:
            raise ValueError("migrate needs from, to, runner and fixtures")
    if str(request["from"]) == str(request["to"]):
        raise ValueError("migration from and to versions must differ")
    runner = inside(root, request["runner"])
    if not runner.is_file():
        raise ValueError("migration runner not found in project: " + request["runner"])
    fixtures = request["fixtures"]
    if not isinstance(fixtures, list) or not fixtures:
        raise ValueError("migrate needs a nonempty fixtures list of absolute paths")
    work = root / ".gan-migrate" / uuid.uuid4().hex
    work.mkdir(parents=True)
    (root / ".gan-migrate" / ".gitignore").write_text("*\n", encoding="utf-8")
    cases = []
    for number, name in enumerate(fixtures):
        old = Path(name)
        if not old.is_absolute() or not old.is_file():
            raise ValueError("migration fixture must be an existing absolute file: " + str(name))
        digest = sha256(old)
        copy = work / f"{number:03d}-{old.name}"
        shutil.copyfile(old, copy)
        before = old.read_text(encoding="utf-8")
        result = subprocess.run([str(a) for a in argv_for(runner, copy)], cwd=root, capture_output=True,
                                text=True, encoding="utf-8", errors="replace", timeout=600)
        if sha256(old) != digest:
            raise RuntimeError("migration changed an old fixture: " + str(old))
        case = {"fixture": str(old), "before": before, "after": result.stdout,
                "exit": result.returncode, "stderr": result.stderr[-2000:]}
        for key, text in (("before_json", before), ("after_json", result.stdout)):
            try:
                case[key] = json.loads(text)
            except ValueError:
                pass
        cases.append(case)
    return {"from": request["from"], "to": request["to"], "runner": request["runner"], "cases": cases}
