#!/usr/bin/env python3
"""target.py — a spec's `## Target` and `## Steward` sections (Steward-Installed, DoD box 3).

A spec that builds into an existing codebase names it:

    ## Target

    - codebase `custom_Database`
    - path `custom_database/feature_x.py`

and records the steward plan it was written against, which `gan.sh <target>`
made BEFORE the spec was written:

    ## Steward

    - plan `harness/plans/custom_Database/20261025-030000/plan.json`

    python harness/target.py --spec SPEC       exit 0: fine (or no ## Target)
                                               exit 2: refused, and why
    python harness/target.py --spec SPEC --root   print the folder of the spec's
                                               ## Target codebase, or nothing

Refused when a spec has a `## Target` but no plan, a plan that does not exist,
a plan for another codebase, or a plan made at a different HEAD of the target
than it has now (stale: the target moved since the plan was made). A spec
without `## Target` is untouched: it builds a module inside GAN_ecc, as before.

A spec with a `## Target` is graded by the target's own interpreter (grader()),
and its agents are told which packages they may import from the spec's own
Non-functional section (packages_note()). harness/AGENTS.md, "A target spec is
graded in the target's own environment".
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAN = HERE.parent
COVERAGE = GAN / "steward" / "coverage.toml"


def section(text: str, name: str) -> str | None:
    m = re.search(rf"^## {name}[ \t]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1) if m else None


def field_value(body: str, key: str) -> str | None:
    m = re.search(rf"^\s*-\s+{key}\s+`([^`]+)`", body, re.M)
    return m.group(1) if m else None


def target_of(spec_text: str) -> dict | None:
    body = section(spec_text, "Target")
    if body is None:
        return None
    return {"codebase": field_value(body, "codebase"), "path": field_value(body, "path")}


def plan_of(spec_text: str) -> str | None:
    body = section(spec_text, "Steward")
    return field_value(body, "plan") if body is not None else None


def target_root(codebase: str, coverage: dict, base: Path = GAN) -> Path | None:
    cb = next((c for c in coverage.get("codebase", []) if c["name"] == codebase), None)
    return (base / cb["root"]).resolve() if cb else None


def _coverage(path: Path | None = None) -> dict:
    path = path or Path(os.environ.get("GAN_COVERAGE") or COVERAGE)
    raw = path.read_text(encoding="utf-8")
    return json.loads(raw) if path.suffix == ".json" else tomllib.loads(raw)


def project_dir(spec: Path, coverage: dict | None = None, base: Path | None = None) -> Path | None:
    """The folder of the project a spec builds into: the root of the codebase
    its ## Target names, as steward/coverage.toml gives it. None when the spec
    has no ## Target or names a codebase that is not covered. This is the only
    way the harness learns the project (for ifc_check.py --project): it is what
    the spec declares, never a guess from where the spec file sits."""
    try:
        t = target_of(Path(spec).read_text(encoding="utf-8"))
        if not t or not t.get("codebase"):
            return None
        cov = coverage if coverage is not None else _coverage()
        return target_root(t["codebase"], cov, base or Path(os.environ.get("GAN_BASE") or GAN))
    except (OSError, ValueError):
        return None


def project_args(spec: Path) -> list[str]:
    """['--project', DIR] for ifc_check.py when the spec declares its project, else []."""
    root = project_dir(spec)
    return ["--project", str(root)] if root else []


def packages_note(spec_text: str) -> str:
    """What both agents are told about packages, for a spec with a ## Target. It is made
    from the spec's own Non-functional section and nothing else: no path, no Python
    version and no list of what is installed ever reaches a prompt."""
    body = section(spec_text, "Non-functional")
    lines = [ln.rstrip() for ln in (body or "").strip().splitlines()]
    if not any(lines):
        return ("Packages: the specification has no Non-functional section naming any package, "
                "so import the Python standard library only.")
    return ("Packages: import only what the specification's Non-functional section allows. "
            "That section, word for word:\n" + "\n".join(lines))


def _how_to_make(cb: dict, root: Path, cands: list[str]) -> str:
    """The commands that make a codebase's venv, read from its gate in coverage.toml."""
    mine = [c for c in cands if ("Scripts" in c) == (os.name == "nt")] or cands
    subst = {"$HOST_PYTHON": "python", "$VENV_PY": str(root / mine[0])}
    cmds = [" ".join(subst.get(x, x) for x in c) for c in cb.get("gate", [])
            if "pytest" not in c and ("venv" in c or "pip" in c)]
    if not cmds:
        return "make a virtual environment there and install the codebase's dependencies and pytest into it"
    return f"in {root} run: " + " ; then ".join(cmds)


def grader(spec: Path, coverage: dict | None = None, base: Path | None = None, nitric: bool = False) -> dict:
    """The one interpreter that runs a spec's code: its tests in every round, the second
    reading, the anchors and the mutation run. -> {"python", "version", "own", "target", "problem"}.

    A spec whose ## Target names a covered codebase is graded by the first path in that
    codebase's `python` list (steward/coverage.toml) that exists under its root: the
    codebase's own virtual environment, with the packages it pins. `$HOST_PYTHON` in that
    list means the interpreter running the harness. A spec without ## Target, or a codebase
    that lists no `python`, is graded by the harness's interpreter, as before.

    "problem" is set, in plain words, when the target's environment cannot grade: no venv
    there, an interpreter that does not start, no pytest in it, or (`nitric`: the spec lists
    resources) no Nitric SDK in it. Callers refuse the run on it before any agent is called.
    "own" is True when the interpreter is the target's own and not the harness's."""
    out = {"python": sys.executable, "version": "%d.%d.%d" % sys.version_info[:3], "own": False,
           "target": None, "problem": ""}
    try:
        t = target_of(Path(spec).read_text(encoding="utf-8"))
        if not t or not t.get("codebase"):
            return out
        cov = coverage if coverage is not None else _coverage()
    except (OSError, ValueError):
        return out
    cb = next((c for c in cov.get("codebase", []) if c["name"] == t["codebase"]), None)
    if cb is None or not cb.get("python"):
        return out
    out["target"] = cb["name"]
    root = (Path(base or os.environ.get("GAN_BASE") or GAN) / cb["root"]).resolve()
    cands = [c for c in cb["python"] if c != "$HOST_PYTHON"]
    found = None
    for cand in cb["python"]:
        if cand == "$HOST_PYTHON":
            return out
        if (root / cand).is_file():
            found = root / cand
            break
    if found is None:
        out["problem"] = (f"{cb['name']}'s virtual environment is missing: none of {', '.join(cands)} exists under "
                          f"{root}. A spec that targets {cb['name']} is graded in that environment. To make it, "
                          + _how_to_make(cb, root, cands))
        return out
    try:
        if os.path.samefile(found, sys.executable):
            return out
    except OSError:
        pass
    out.update(python=str(found), own=True, version="unknown")
    try:
        v = subprocess.run([str(found), "-c", "import sys; print('%d.%d.%d' % sys.version_info[:3])"],
                           capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as exc:
        out["problem"] = f"{cb['name']}'s interpreter {found} could not be started ({type(exc).__name__}: {exc})"
        return out
    if v.returncode != 0 or not v.stdout.strip():
        out["problem"] = f"{cb['name']}'s interpreter {found} could not be started: {(v.stderr or '').strip()[-200:]}"
        return out
    out["version"] = v.stdout.strip()
    for module, what in [("pytest", "pytest")] + ([("nitric", "Nitric SDK")] if nitric else []):
        try:
            ok = subprocess.run([str(found), "-c", f"import {module}"], capture_output=True, text=True,
                                timeout=120).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            ok = False
        if not ok:
            why = (" This spec lists resources, so its tests run inside `nitric start` and its code imports the SDK."
                   if module == "nitric" else "")
            out["problem"] = (f"{cb['name']}'s virtual environment has no {what}: {found} cannot import `{module}`, so it "
                              f"cannot grade this spec.{why} Install it there: {found} -m pip install {module}")
            return out
    return out


def head(root: Path) -> str:
    r = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def problems(spec: Path, coverage: dict, base: Path = GAN) -> list[str]:
    text = spec.read_text(encoding="utf-8")
    t = target_of(text)
    if t is None:
        return []
    out = []
    if not t["codebase"] or not t["path"]:
        out.append("## Target needs both lines: - codebase `<name>` and - path `<file inside it>`")
        return out
    root = target_root(t["codebase"], coverage, base)
    if root is None:
        return [f"## Target names `{t['codebase']}`, which steward/coverage.toml does not cover"]
    plan = plan_of(text)
    if not plan:
        return [f"## Target is `{t['codebase']}` but there is no ## Steward plan. Make one first, before writing "
                f"the spec: harness/gan.sh {t['codebase']}"]
    p = (base / plan).resolve()
    if not p.is_file():
        return [f"the ## Steward plan {plan} does not exist"]
    data = json.loads(p.read_text(encoding="utf-8"))
    if data.get("target") != t["codebase"]:
        out.append(f"the plan is for `{data.get('target')}`, not `{t['codebase']}`")
    now = head(root)
    if data.get("head") != now:
        out.append(f"the plan is stale: it was made at {t['codebase']} {str(data.get('head'))[:10]}, which is now "
                   f"at {now[:10]}. Make a new plan: harness/gan.sh {t['codebase']}")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--spec", type=Path, required=True)
    # gan.py hands down the coverage it was given (GAN_COVERAGE, as JSON), so the
    # check inside rounds.py sees the same codebases the run does.
    ap.add_argument("--coverage", type=Path, default=Path(os.environ.get("GAN_COVERAGE") or COVERAGE))
    ap.add_argument("--root", action="store_true",
                    help="print the folder of the spec's ## Target codebase (nothing when it has none) and stop; "
                         "run.sh, quest.sh and drill.sh hand it to ifc_check.py --project")
    a = ap.parse_args(argv)
    cov = _coverage(a.coverage)
    if a.root:
        root = project_dir(a.spec, cov)
        if root:
            print(root)
        return 0
    found = problems(a.spec, cov, Path(os.environ.get("GAN_BASE") or GAN))
    for p in found:
        print(f"REFUSED: {p}", file=sys.stderr)
    return 2 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
