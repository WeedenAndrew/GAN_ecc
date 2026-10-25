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

Refused when a spec has a `## Target` but no plan, a plan that does not exist,
a plan for another codebase, or a plan made at a different HEAD of the target
than it has now (stale: the target moved since the plan was made). A spec
without `## Target` is untouched: it builds a module inside GAN_ecc, as before.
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
    a = ap.parse_args(argv)
    raw = a.coverage.read_text(encoding="utf-8")
    cov = json.loads(raw) if a.coverage.suffix == ".json" else tomllib.loads(raw)
    found = problems(a.spec, cov, Path(os.environ.get("GAN_BASE") or GAN))
    for p in found:
        print(f"REFUSED: {p}", file=sys.stderr)
    return 2 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
