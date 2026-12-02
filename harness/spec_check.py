#!/usr/bin/env python3
"""Refuse incomplete interview specs before handing them to the loop.

    python harness/spec_check.py --spec harness/specs/iaa-margin/spec.md

Exit 0: complete. Exit 2: refused, with one REFUSED line per problem.
This is a standalone check; it does not start any agents.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import tomllib
from pathlib import Path

import anchors
import change_spec
import classify
import ifc_check
import target
import edit_spec
import spec_delta

REQUIRED_PREFIXES = ("What it must do", "Errors", "Edge cases", "Non-functional")
CONTRACT_FIELDS = ("Module", "Public", "Signature")


def problems(spec: Path) -> list[str]:
    text = spec.read_text(encoding="utf-8")
    headings = re.findall(r"^## ([^\r\n]+)", text, re.M)
    out = [
        f"missing ## {name} section"
        for name in REQUIRED_PREFIXES
        if not any(heading.startswith(name) for heading in headings)
    ]
    edit = None
    try:
        edit = edit_spec.read(spec)
    except (ValueError, OSError) as exc:
        out.append(str(exc))

    # Living spec deltas (2026-11-26): only a spec with ## Baseline is checked here;
    # every other spec gets no new lines, so existing specs check exactly as before.
    out.extend(spec_delta.problems(text))

    # ## Packages / ## Assets / ## Migration (universal adapter, 2026-12-01): each is optional;
    # a spec with none of them gets no new lines.
    out.extend(change_spec.problems(text, spec.parent))

    try:
        ifc_check.resources(text, ifc_check.load_policy()["kinds"])
    except ifc_check.SpecError as exc:
        out.append(f"## Resources: {exc}")

    contract = target.section(text, "Contract")
    if contract is None:
        out.append("missing ## Contract section")
    else:
        declared = set()
        for line in contract.splitlines():
            match = classify._DECLARED.fullmatch(line)
            if match and match.group(1).strip():
                label = re.search(r"\*\*(Module|Public|Signature):?\*\*", line)
                declared.add(label.group(1))
        for name in CONTRACT_FIELDS:
            if name not in declared:
                out.append(f"## Contract is missing **{name}:**")
        # Quest-Checks box 1: the worked examples, in the one form anchors.py reads
        # (they call the Public names, so they are read once those are declared)
        body = anchors.section_lines(text, "Examples")
        # An issue may contain no reproducible example. Only the explicit flag
        # permits that absence of evidence; malformed or missing sections still fail.
        empty_autonomous = (anchors.section_lines(text, "Autonomous") is not None
                            and body is not None and not any(ln.strip() for _, ln in body))
        if "Public" in declared and not empty_autonomous:
            try:
                # A `## Language` dart spec writes Dart literals and errors, edit or not
                # (until 2026-11-26 only edit specs were read as Dart, so the goblin specs were refused).
                if (edit and edit.get("language", "dart") == "dart") or re.match(r"\s*`?dart\b", target.section(text, "Language") or "", re.I):
                    anchors.examples(text, dart=True)
                else:
                    anchors.examples(text)
            except anchors.ExampleError as exc:
                out.append(str(exc))

    if target.target_of(text) is not None:
        try:
            coverage_path = Path(os.environ.get("GAN_COVERAGE") or target.COVERAGE)
            raw = coverage_path.read_text(encoding="utf-8")
            coverage = json.loads(raw) if coverage_path.suffix == ".json" else tomllib.loads(raw)
            base = Path(os.environ.get("GAN_BASE") or target.GAN)
            out.extend(target.problems(spec, coverage, base))
            # The project is the codebase ## Target names. If its AGENTS.md holds a rule 29
            # exception block that cannot be used, say so now, before the spec goes to the loop.
            # A spec without ## Target has no project here: nothing to read, the gate stays strict.
            project = target.project_dir(spec, coverage, base)
            if project is not None and project.is_dir():
                try:
                    ifc_check.load_exceptions(project, ifc_check.load_policy())
                except ifc_check.ExceptionError as exc:
                    out.append(f"rule 29 exception: {exc}")
        except (OSError, ValueError) as exc:
            out.append(f"## Target / ## Steward could not be checked: {exc}")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        found = problems(args.spec)
    except OSError as exc:
        found = [f"spec could not be read: {exc}"]
    for problem in found:
        print(f"REFUSED: {problem}")
    return 2 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
