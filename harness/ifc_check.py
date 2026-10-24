#!/usr/bin/env python3
"""ifc_check.py — rule 29 (infrastructure from code) as a gate. No model votes.

    python ifc_check.py --spec SPEC                 check the spec's ## Resources only
    python ifc_check.py --spec SPEC --run-dir DIR   check a build in DIR/impl against it
    python ifc_check.py --spec SPEC --house-rules   print the rules block both agents get

Exit 0 = pass. Exit 1 = BLOCK (the build broke the rule; blame: builder).
Exit 2 = the spec itself is unusable (no or malformed ## Resources): refused
before any agent runs.

A build is blocked when it:
  1. contains an infrastructure file (policy/ifc.json "forbidden_files");
  2. makes infrastructure by hand in code ("forbidden_code");
  3. lacks a declaration for a resource that ## Resources lists; or
  4. declares a resource that ## Resources does not list.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
POLICY = HERE.parent / "policy" / "ifc.json"
HOUSE = HERE.parent / "policy" / "house-rules.md"
LINE = re.compile(r"^-\s+([a-z]+)\s+`([A-Za-z0-9][A-Za-z0-9._-]*)`\s+[—–-]\s+\S")


class SpecError(Exception):
    pass


def load_policy(path: Path = POLICY, profile: str | None = None) -> dict:
    pol = json.loads(path.read_text(encoding="utf-8"))
    if profile:
        pol["active_profile"] = profile
    pol["profile"] = pol["profiles"][pol["active_profile"]]
    return pol


def declare_pattern(prof: dict, kind: str) -> str | None:
    """A kind may be declared through another kind's syntax (cache -> kv)."""
    return prof["declare"].get(prof.get("aliases", {}).get(kind, kind))


def resources(spec_text: str, kinds: list[str]) -> list[tuple[str, str]]:
    """The spec's ## Resources section -> [(kind, name)]. [] means 'none'."""
    m = re.search(r"^## Resources[ \t]*\n(.*?)(?=^## |\Z)", spec_text, re.M | re.S)
    if not m:
        raise SpecError("the spec has no '## Resources' section. Add one: list each resource as "
                        "'- <kind> `<name>` — <plain words>', or write 'none'.")
    body = [l.rstrip() for l in m.group(1).splitlines() if l.strip()]
    body = [l for l in body if not l.lstrip().startswith(">")]          # notes may be quoted
    if len(body) >= 1 and body[0].lower().startswith("none"):
        if len(body) > 1 and any(l.startswith("- ") for l in body[1:]):
            raise SpecError("'## Resources' says none but also lists resources")
        return []
    out, seen = [], set()
    for l in body:
        if not l.startswith("- "):
            continue                                                     # prose is allowed
        mm = LINE.match(l)
        if not mm:
            raise SpecError(f"cannot read this ## Resources line: {l!r}. "
                            "Use '- <kind> `<name>` — <plain words>'.")
        kind, name = mm.groups()
        if kind not in kinds:
            raise SpecError(f"unknown resource kind '{kind}' (known: {', '.join(kinds)})")
        if (kind, name) in seen:
            raise SpecError(f"{kind} `{name}` is listed twice")
        seen.add((kind, name)); out.append((kind, name))
    if not out:
        raise SpecError("'## Resources' lists nothing. Write 'none' if the code needs no infrastructure.")
    return out


def check_build(impl: Path, wanted: list[tuple[str, str]], pol: dict) -> list[str]:
    problems: list[str] = []
    prof = pol["profile"]
    files = sorted(p for p in impl.rglob("*") if p.is_file() and not p.name.startswith("."))
    for p in files:
        for rule in pol["forbidden_files"]:
            if fnmatch.fnmatch(p.name, rule["glob"]):
                problems.append(f"{p.relative_to(impl)} is {rule['why']}")
    texts = {}
    for p in files:
        try:
            texts[p] = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
    for p, text in texts.items():
        for n, line in enumerate(text.splitlines(), 1):
            if line.lstrip().startswith("#"):
                continue
            for rule in pol["forbidden_code"]:
                if re.search(rule["re"], line):
                    problems.append(f"{p.relative_to(impl)}:{n} {rule['why']}: {line.strip()[:80]}")
    alltext = "\n".join(texts.values())
    for kind, name in wanted:
        pat = declare_pattern(prof, kind)
        if pat is None:
            problems.append(f"the active profile '{pol['active_profile']}' cannot declare a {kind}")
            continue
        hits = re.findall(pat.replace("{name}", re.escape(name)), alltext)
        if not hits:
            problems.append(f"## Resources lists {kind} `{name}`, but the code never declares it")
        elif len(hits) > 1:
            problems.append(f"{kind} `{name}` is declared {len(hits)} times; declare it once")
    aliases = prof.get("aliases", {})
    listed = set(wanted) | {(aliases[k], n) for k, n in wanted if k in aliases}
    for kind, pat in prof["declare"].items():
        for name in re.findall(pat.replace("{name}", r"[^\"']+"), alltext):
            if (kind, name) not in listed:
                problems.append(f"the code declares {kind} `{name}`, which ## Resources does not list")
    return sorted(set(problems))


def house_rules(pol: dict, wanted: list[tuple[str, str]]) -> str:
    out = [HOUSE.read_text(encoding="utf-8").rstrip(), ""]
    prof = pol["profile"]
    if wanted:
        out.append(f"Declaration syntax for this project ({pol['active_profile']}, {prof['language']}):")
        for kind, name in wanted:
            var = re.sub(r"\W", "_", name)
            if not var.isidentifier():
                var = "_" + var
            line = prof['syntax'].get(kind, '(no syntax recorded)').replace('{var}', var).replace('{name}', name)
            out.append(f"  {kind} `{name}`: {line}")
        if prof.get("testing"):
            out += ["", "How tests run for this spec: " + prof["testing"]]
    else:
        out.append("This spec's ## Resources says none: the code uses no infrastructure at all.")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--run-dir")
    ap.add_argument("--house-rules", action="store_true")
    ap.add_argument("--runner", action="store_true",
                    help="print how this spec's tests must run: 'pytest', or the profile's runner when it lists resources")
    ap.add_argument("--policy", default=str(POLICY))
    a = ap.parse_args(argv)
    pol = load_policy(Path(a.policy))
    try:
        wanted = resources(Path(a.spec).read_text(encoding="utf-8"), pol["kinds"])
    except SpecError as e:
        print(f"IFC: SPEC REFUSED — {e}")
        return 2
    if a.house_rules:
        print(house_rules(pol, wanted)); return 0
    if a.runner:
        print(pol["profile"].get("test_runner", "pytest") if wanted else "pytest"); return 0
    if not a.run_dir:
        print(f"IFC: spec ok — resources: {', '.join(f'{k} `{n}`' for k, n in wanted) or 'none'}")
        return 0
    impl = Path(a.run_dir) / "impl"
    if not impl.is_dir():
        print(f"IFC: BLOCK — no build at {impl}"); print("BUILDER: no implementation to check"); return 1
    problems = check_build(impl, wanted, pol)
    if problems:
        print(f"IFC: BLOCK — {len(problems)} breach(es) of rule 29 (infrastructure from code)")
        for p in problems:
            print(f"BUILDER: {p}")
        return 1
    print(f"IFC: PASS — profile {pol['active_profile']}; resources: "
          f"{', '.join(f'{k} `{n}`' for k, n in wanted) or 'none'}; no hand-made infrastructure")
    return 0


if __name__ == "__main__":
    sys.exit(main())
