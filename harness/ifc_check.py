#!/usr/bin/env python3
"""ifc_check.py — rule 29 (infrastructure from code) as a gate. No model votes.

    python ifc_check.py --spec SPEC                 check the spec's ## Resources only
    python ifc_check.py --spec SPEC --run-dir DIR   check a build in DIR/impl against it
    python ifc_check.py --spec SPEC --house-rules   print the rules block both agents get
    ... --project DIR                               the project being built into: its
                                                    DIR/AGENTS.md may hold an exception block

Exit 0 = pass. Exit 1 = BLOCK (the build broke the rule; blame: builder).
Exit 2 = the spec itself is unusable (no or malformed ## Resources), or the
project's exception block is: refused before any agent runs.

A build is blocked when it:
  1. contains an infrastructure file (policy/ifc.json "forbidden_files");
  2. makes infrastructure by hand in code ("forbidden_code");
  3. lacks a declaration for a resource that ## Resources lists; or
  4. declares a resource that ## Resources does not list.

Per-project exceptions. Andrew can make a named project an exception to parts
of rule 29. The project says so in the AGENTS.md at its own root, in one block:

    <!-- gan-ifc-exceptions
    allow: compose, psycopg-connect, create-engine, infra-cli
    allow-undeclared: database, api
    reason: Andrew, 2026-11-04: "we can establish this project as an exception"
    -->

`allow:` names rule ids from policy/ifc.json whose matches are let through.
`allow-undeclared:` names resource kinds the build may make by hand, with no
declaration. The reason must quote Andrew and carry a date. A rule marked
"never_excepted" in the policy (anything that deploys to a cloud) cannot be
named. Without --project, or when DIR/AGENTS.md has no block, the gate is
exactly as strict as before. An exception that is applied is always named in
the PASS or BLOCK line and in the house rules; it is never silent.
"""
from __future__ import annotations

import argparse
import datetime
import fnmatch
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
POLICY = HERE.parent / "policy" / "ifc.json"
HOUSE = HERE.parent / "policy" / "house-rules.md"
LINE = re.compile(r"^-\s+([a-z]+)\s+`([A-Za-z0-9][A-Za-z0-9._-]*)`\s+[—–-]\s+\S")


BLOCK_RE = re.compile(r"<!--[ \t]*gan-ifc-exceptions\b(.*?)-->", re.S)
BLOCK_OPEN = re.compile(r"<!--[ \t]*gan-ifc-exceptions\b")
BLOCK_KEYS = ("allow", "allow-undeclared", "reason")
POINTS_6_AND_7 = ("Points 6 and 7 of rule 29 still hold, for this project as for every other: no agent "
                  "deploys to a cloud (point 7), and no store holding data is removed without Andrew's yes (point 6).")


class SpecError(Exception):
    pass


class ExceptionError(Exception):
    """The project's exception block cannot be used. Refused, exit 2."""


def load_policy(path: Path = POLICY, profile: str | None = None) -> dict:
    pol = json.loads(path.read_text(encoding="utf-8"))
    if profile:
        pol["active_profile"] = profile
    pol["profile"] = pol["profiles"][pol["active_profile"]]
    return pol


def rules(pol: dict) -> list[dict]:
    """Every forbidden-file and forbidden-code rule, in the policy's order."""
    return list(pol["forbidden_files"]) + list(pol["forbidden_code"])


def globs(rule: dict) -> list[str]:
    """A file rule has one "glob" or a list of "globs" (two spellings of one thing share an id)."""
    return list(rule.get("globs") or [rule["glob"]])


def load_exceptions(project: Path, pol: dict) -> dict | None:
    """The exception block in PROJECT/AGENTS.md, checked. None when there is no
    AGENTS.md or it holds no block: the gate then stays exactly as strict as
    without --project. Raises ExceptionError for a block that cannot be used."""
    project = Path(project)
    if not project.is_dir():
        raise ExceptionError(f"the project folder {project} does not exist")
    agents = project / "AGENTS.md"
    if not agents.is_file():
        return None
    text = agents.read_text(encoding="utf-8", errors="replace")
    opened, blocks = len(BLOCK_OPEN.findall(text)), BLOCK_RE.findall(text)
    if opened == 0:
        return None
    where = f"{project.name}/AGENTS.md"
    if opened > 1:
        raise ExceptionError(f"{where} has {opened} gan-ifc-exceptions blocks. A project has one.")
    if not blocks:
        raise ExceptionError(f"the gan-ifc-exceptions block in {where} is never closed. End it with '-->'.")
    found: dict[str, str] = {}
    for raw in blocks[0].splitlines():
        line = raw.strip()
        if not line:
            continue
        key, colon, value = line.partition(":")
        key = key.strip()
        if not colon or key not in BLOCK_KEYS:
            raise ExceptionError(f"cannot read this line of the exception block in {where}: {line!r}. "
                                 f"Each line is one of: {', '.join(k + ':' for k in BLOCK_KEYS)}")
        if key in found:
            raise ExceptionError(f"the exception block in {where} has two '{key}:' lines. Write one.")
        found[key] = value.strip()
    allow = [x.strip() for x in found.get("allow", "").split(",") if x.strip()]
    kinds = [x.strip() for x in found.get("allow-undeclared", "").split(",") if x.strip()]
    by_id = {r["id"]: r for r in rules(pol)}
    for rid in allow:
        if rid not in by_id:
            raise ExceptionError(f"the exception block in {where} names '{rid}', which is not a rule id in "
                                 f"policy/ifc.json (known: {', '.join(by_id)})")
        if by_id[rid].get("never_excepted"):
            raise ExceptionError(f"the exception block in {where} names '{rid}', which can never be excepted: "
                                 f"it {by_id[rid]['why'].split(':')[0]}, and no agent deploys to a cloud "
                                 "(rule 29, point 7)")
    for kind in kinds:
        if kind not in pol["kinds"]:
            raise ExceptionError(f"the exception block in {where} names the resource kind '{kind}', which is "
                                 f"not known (known: {', '.join(pol['kinds'])})")
    if len(set(allow)) != len(allow) or len(set(kinds)) != len(kinds):
        raise ExceptionError(f"the exception block in {where} names something twice")
    if not allow and not kinds:
        raise ExceptionError(f"the exception block in {where} lifts nothing: give it an 'allow:' or an "
                             "'allow-undeclared:' line, or take the block out")
    reason = found.get("reason", "")
    if not reason:
        raise ExceptionError(f"the exception block in {where} has no 'reason:' line. It must quote Andrew "
                             "and give the date, e.g.  reason: Andrew, 2026-11-04: \"<his words>\"")
    dates = re.findall(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)", reason)
    good = False
    for y, m, d in dates:
        try:
            datetime.date(int(y), int(m), int(d)); good = True
        except ValueError:
            pass
    if not good:
        raise ExceptionError(f"the reason in the exception block in {where} has no date. Give the day Andrew "
                             "said it, as YYYY-MM-DD.")
    if "Andrew" not in reason or not re.search(r"[\"\u201c][^\"\u201c\u201d]*\S[^\"\u201c\u201d]*[\"\u201d]", reason):
        raise ExceptionError(f"the reason in the exception block in {where} must quote Andrew: his name, "
                             "the date, and his words in double quotes")
    return {"project": project.name, "allow": allow, "undeclared": kinds, "reason": reason}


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


def check_build(impl: Path, wanted: list[tuple[str, str]], pol: dict, exc: dict | None = None) -> list[str]:
    """The breaches in a build. With `exc` (a project's exception block), the
    breaches it lifts are left out; see check_build_used for which were lifted."""
    return check_build_used(impl, wanted, pol, exc)[0]


def check_build_used(impl: Path, wanted: list[tuple[str, str]], pol: dict,
                     exc: dict | None = None) -> tuple[list[str], list[str]]:
    """(the breaches that stand, the exceptions that were used). An exception is
    'used' when it lifted at least one breach: a rule id, or 'undeclared:<kind>'."""
    found = _breaches(impl, wanted, pol)
    if not exc:
        return sorted({text for _, text in found}), []
    aliases = pol["profile"].get("aliases", {})
    lifted = set(exc["allow"]) | {f"undeclared:{k}" for k in exc["undeclared"]}
    lifted |= {f"undeclared:{aliases[k]}" for k in exc["undeclared"] if k in aliases}
    hit = {tag for tag, _ in found if tag in lifted}
    order = [r["id"] for r in rules(pol)] + [f"undeclared:{k}" for k in pol["kinds"]]
    return (sorted({text for tag, text in found if tag not in lifted}), [t for t in order if t in hit])


def _breaches(impl: Path, wanted: list[tuple[str, str]], pol: dict) -> list[tuple[str, str]]:
    """Every breach, each with what could lift it: the rule's id, or 'undeclared:<kind>'."""
    problems: list[tuple[str, str]] = []
    prof = pol["profile"]
    files = sorted(p for p in impl.rglob("*") if p.is_file() and not p.name.startswith("."))
    for p in files:
        for rule in pol["forbidden_files"]:
            if any(fnmatch.fnmatch(p.name, g) for g in globs(rule)):
                problems.append((rule["id"], f"{p.relative_to(impl)} is {rule['why']}"))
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
                    problems.append((rule["id"], f"{p.relative_to(impl)}:{n} {rule['why']}: {line.strip()[:80]}"))
    alltext = "\n".join(texts.values())
    for kind, name in wanted:
        pat = declare_pattern(prof, kind)
        if pat is None:
            problems.append((f"undeclared:{kind}",
                             f"the active profile '{pol['active_profile']}' cannot declare a {kind}"))
            continue
        hits = re.findall(pat.replace("{name}", re.escape(name)), alltext)
        if not hits:
            problems.append((f"undeclared:{kind}",
                             f"## Resources lists {kind} `{name}`, but the code never declares it"))
        elif len(hits) > 1:
            problems.append((f"undeclared:{kind}", f"{kind} `{name}` is declared {len(hits)} times; declare it once"))
    aliases = prof.get("aliases", {})
    listed = set(wanted) | {(aliases[k], n) for k, n in wanted if k in aliases}
    for kind, pat in prof["declare"].items():
        for name in re.findall(pat.replace("{name}", r"[^\"']+"), alltext):
            if (kind, name) not in listed:
                problems.append((f"undeclared:{kind}",
                                 f"the code declares {kind} `{name}`, which ## Resources does not list"))
    return problems


def exceptions_named(output: str) -> list[str]:
    """The exceptions a PASS or BLOCK line says were used: what rounds.py keeps in the round's record."""
    for line in output.splitlines():
        m = re.match(r"IFC: (?:PASS|BLOCK)\b.*?; exceptions from [^:;]+: ([^;]*)", line)
        if m:
            return [x.strip() for x in m.group(1).split(",") if x.strip() and x.strip() != "none used"]
    return []


def exception_rules(pol: dict, exc: dict) -> list[str]:
    """The block that tells both agents what this project's exception lifts, and what it never does."""
    by_id = {r["id"]: r for r in rules(pol)}
    out = ["", f"EXCEPTION — this project ({exc['project']}) is an exception to parts of the rule above.",
           f"The reason, from {exc['project']}/AGENTS.md: {exc['reason']}"]
    if exc["allow"]:
        out.append("- These rules are lifted for this project (what each one normally blocks):")
        out += [f"    {rid}: {by_id[rid]['why']}" for rid in exc["allow"]]
    if exc["undeclared"]:
        out.append("- A resource of these kinds may be made by hand, with no declaration: "
                   + ", ".join(exc["undeclared"]) + ".")
    out += ["- Everything else in the rule above still applies and is still checked: the spec's ## Resources",
            "  section, every rule not named here, and every kind of resource not named here.",
            POINTS_6_AND_7]
    return out


def house_rules(pol: dict, wanted: list[tuple[str, str]], exc: dict | None = None) -> str:
    out = [HOUSE.read_text(encoding="utf-8").rstrip(), ""]
    prof = pol["profile"]
    if wanted:
        out.append(f"Declaration syntax for this project ({pol['active_profile']}, {prof['language']}):")
        for kind, name in wanted:
            var = re.sub(r"\W", "_", name)
            if not var.isidentifier():
                var = "_" + var
            if exc and kind in exc["undeclared"]:
                out.append(f"  {kind} `{name}`: may be made by hand in this project (see EXCEPTION below); "
                           "no declaration is needed")
                continue
            line = prof['syntax'].get(kind, '(no syntax recorded)').replace('{var}', var).replace('{name}', name)
            out.append(f"  {kind} `{name}`: {line}")
        if prof.get("testing"):
            out += ["", "How tests run for this spec: " + prof["testing"]]
    else:
        out.append("This spec's ## Resources says none: the code uses no infrastructure at all.")
    if exc:
        out += exception_rules(pol, exc)
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--run-dir")
    ap.add_argument("--house-rules", action="store_true")
    ap.add_argument("--runner", action="store_true",
                    help="print how this spec's tests must run: 'pytest', or the profile's runner when it lists resources")
    ap.add_argument("--policy", default=str(POLICY))
    ap.add_argument("--project",
                    help="the project being built into; DIR/AGENTS.md may hold a gan-ifc-exceptions block. "
                         "Without this, or without a block there, the gate is as strict as ever")
    a = ap.parse_args(argv)
    pol = load_policy(Path(a.policy))
    exc = None
    if a.project:
        try:
            exc = load_exceptions(Path(a.project), pol)
        except ExceptionError as e:
            print(f"IFC: EXCEPTION REFUSED — {e}")
            return 2
    try:
        wanted = resources(Path(a.spec).read_text(encoding="utf-8"), pol["kinds"])
    except SpecError as e:
        print(f"IFC: SPEC REFUSED — {e}")
        return 2
    if a.house_rules:
        print(house_rules(pol, wanted, exc)); return 0
    if a.runner:
        print(pol["profile"].get("test_runner", "pytest") if wanted else "pytest"); return 0
    if not a.run_dir:
        print(f"IFC: spec ok — resources: {', '.join(f'{k} `{n}`' for k, n in wanted) or 'none'}"
              + (f"; {exc['project']} is an exception (rules: {', '.join(exc['allow']) or 'none'}; "
                 f"undeclared kinds: {', '.join(exc['undeclared']) or 'none'})" if exc else ""))
        return 0
    impl = Path(a.run_dir) / "impl"
    if not impl.is_dir():
        print(f"IFC: BLOCK — no build at {impl}"); print("BUILDER: no implementation to check"); return 1
    problems, used = check_build_used(impl, wanted, pol, exc)
    # An exception is never silent: the line names the project and what it lifted in this build.
    named = f"; exceptions from {exc['project']}: {', '.join(used) or 'none used'}" if exc else ""
    if problems:
        print(f"IFC: BLOCK — {len(problems)} breach(es) of rule 29 (infrastructure from code){named}")
        for p in problems:
            print(f"BUILDER: {p}")
        return 1
    print(f"IFC: PASS — profile {pol['active_profile']}{named}; resources: "
          f"{', '.join(f'{k} `{n}`' for k, n in wanted) or 'none'}; "
          + ("no other hand-made infrastructure" if used else "no hand-made infrastructure"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
