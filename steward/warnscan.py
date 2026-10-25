"""warnscan.py — run each covered test suite and collect its deprecation warnings (DoD box 2).

Each codebase's own test command runs unchanged, from its own folder, with
the recording plugin (steward_warnings.py) loaded through PYTEST_ADDOPTS.
The warnings are then grouped by who is responsible:

  ours (<codebase>)   the warning points at a file inside a covered codebase:
                      our code calls something deprecated, and we fix it
  <package>           it points inside an installed package (site-packages):
                      that dependency uses something deprecated
  python              the standard library or Python's import machinery
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAN = HERE.parent


def python_for(cb: dict, root: Path) -> str | None:
    for cand in cb.get("python", []):
        if cand == "$HOST_PYTHON":
            return sys.executable
        p = root / cand
        if p.is_file():
            return str(p)
    return None


def site_package(filename: str) -> str | None:
    parts = re.split(r"[\\/]", filename)
    for marker in ("site-packages", "dist-packages"):
        if marker in parts:
            i = parts.index(marker)
            return parts[i + 1] if i + 1 < len(parts) else None
    return None


def distribution(top: str) -> str:
    """The import name's distribution, as pinned (protobuf for google, ...)."""
    top = re.sub(r"\.py$", "", top)
    try:
        from importlib.metadata import packages_distributions
        dists = packages_distributions().get(top)
        if dists:
            return dists[0].lower()
    except Exception:
        pass
    return re.sub(r"-[\d.]+\.dist-info$", "", top).lower().replace("_", "-")


def origin(filename: str, roots: dict[str, Path], dist: str | None = None, real: bool = True,
           owner_file: str | None = None) -> tuple[str, str]:
    """-> (key used for verdicts, plain label).

    A dependency is named by the plugin, which read the test's own venv. Ours
    means a REAL file inside a covered codebase. A warning with no file (Python's
    import machinery) was once counted as ours, because "<frozen ...>" resolved
    against the codebase folder; it never is now (found 2026-10-25)."""
    if dist:
        return dist.lower(), f"dependency {dist.lower()}"
    top = site_package(owner_file or filename)
    if top:
        d = distribution(top)
        return d, f"dependency {d}"
    if real:
        try:
            f = Path(filename).resolve()
            for name, root in roots.items():
                if f.is_file() and f.is_relative_to(root):
                    return f"ours:{name}", f"ours ({name})"
        except (OSError, ValueError):
            pass
    return "python", "python (standard library or import machinery)"


def scan(coverage: dict, full: bool = False, base: Path = GAN) -> dict[str, list[dict]]:
    roots = {cb["name"]: (base / cb["root"]).resolve() for cb in coverage.get("codebase", [])}
    found: dict[str, list[dict]] = {}
    seen = set()
    for cb in coverage.get("codebase", []):
        root = roots[cb["name"]]
        py = python_for(cb, root)
        cmds = cb.get("full_tests" if full and cb.get("full_tests") else "tests", [])
        if not cmds:
            continue
        if not py:
            found.setdefault("(not scanned)", []).append(
                {"category": "-", "message": f"{cb['name']}: no Python found at {cb.get('python')}",
                 "where": "", "origin": "-", "codebase": cb["name"]})
            continue
        for cmd in cmds:
            log = Path(tempfile.mkstemp(prefix="steward-warn-", suffix=".jsonl")[1])
            env = dict(os.environ, STEWARD_WARN_LOG=str(log),
                       PYTEST_ADDOPTS=(os.environ.get("PYTEST_ADDOPTS", "") + " -p steward_warnings -W always").strip(),
                       PYTHONPATH=str(HERE) + os.pathsep + os.environ.get("PYTHONPATH", ""))
            argv = [py if c == "$PY" else c for c in cmd]
            print(f"   [warnings] {cb['name']}: {' '.join(argv[1:])}", flush=True)
            try:
                p = subprocess.run(argv, cwd=root, env=env, capture_output=True, text=True, timeout=3600)
                rc = p.returncode
            except (OSError, subprocess.TimeoutExpired) as e:
                rc = f"{type(e).__name__}: {e}"
            for line in log.read_text(encoding="utf-8").splitlines() if log.is_file() else []:
                w = json.loads(line)
                key, label = origin(w["filename"], roots, w.get("dist"), w.get("real_file", True),
                                    w.get("owner_file"))
                where = f"{w['filename']}:{w['lineno']}"
                if w.get("via") == "named in the message":
                    where += f" (no file of its own; owner from the module it names: {w.get('owner_file')})"
                sig = (key, w["category"], w["message"], where)
                if sig in seen:
                    continue
                seen.add(sig)
                found.setdefault(key, []).append({"category": w["category"], "message": w["message"],
                                                  "where": where, "origin": label, "codebase": cb["name"],
                                                  "test_exit": rc})
            try:
                log.unlink()
            except OSError:
                pass
    return found
