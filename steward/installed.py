"""installed.py — what each covered venv really holds (Steward-Installed, DoD box 1).

The detector's first version read only pins. Two gaps followed from that
(Projects/Deprecation-Steward.md, 2026-10-25):

  drifted     a pin says one version and the venv holds another. After the
              cryptography merge, the pin said 50.0.2 while the venv still
              held 46.0.7: rounds.sh makes a missing venv, it never upgrades one.
  transitive  what a pin pulls in was never checked. protobuf 4.23.3 sits
              under the Nitric SDK, which requires it exactly, and PyPI lists
              known vulnerabilities for it.

So each covered venv is read with ITS OWN Python (its own installed
packages, and what each one requires), and every installed package is
checked on PyPI, not only the pinned ones.
"""
from __future__ import annotations

import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

LISTER = r'''
import json
from importlib.metadata import distributions
out = []
for d in distributions():
    name = d.metadata["Name"]
    if name:
        out.append({"name": name, "version": d.version, "requires": list(d.requires or [])})
print(json.dumps(out))
'''

REQ_LINE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(\[[^\]]*\])?\s*\(?([^;()]*)\)?\s*(;.*)?$")


def canon(name: str) -> str:
    """PyPI's normalised name (PEP 503): case and the separators -, _ and . are the same."""
    return re.sub(r"[-_.]+", "-", name).lower()


def read_venv(python: str) -> list[dict]:
    """The venv's own packages, listed by the venv's own Python."""
    r = subprocess.run([python, "-c", LISTER], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError(f"{python}: {(r.stderr or r.stdout).strip()[-300:]}")
    return json.loads(r.stdout)


def venv_python(root: Path, candidates: list[str]) -> str | None:
    for c in candidates:
        p = root / c
        if p.is_file():
            return str(p)
    return None


def parse_requirement(line: str) -> tuple[str, str] | None:
    """'protobuf==4.23.3' -> ('protobuf', '==4.23.3'). A requirement that only
    applies to an extra (`; extra == "dev"`) is not installed by default: None."""
    m = REQ_LINE.match(line)
    if not m:
        return None
    if m.group(4) and "extra" in m.group(4):
        return None
    return canon(m.group(1)), (m.group(3) or "").strip()


def allows(spec: str, version: str) -> bool:
    """Does a requirement's specifier allow `version`? packaging when present,
    else the one case that matters most: an exact `==` pin."""
    if not spec:
        return True
    try:
        from packaging.specifiers import SpecifierSet
        return SpecifierSet(spec).contains(version, prereleases=True)
    except ImportError:
        exact = re.fullmatch(r"\s*==\s*([^\s,]+)\s*", spec)
        return exact is None or exact.group(1) == version
    except Exception:
        return True


def _v(v: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", v)[:4]) or (0,)


def fixes_all(c: str, vulns: list[dict]) -> bool:
    """Does version `c` fix every vulnerability? A vulnerability's `fixed_in`
    can name one fix per release line (4.25.8, 5.29.5, 6.31.1), so `c` is fixed
    by a fix on its own major, or by being at or past the highest."""
    def one(vuln):
        fx = vuln.get("fixed_in") or []
        if not fx:
            return False
        same = [f for f in fx if _v(f)[0] == _v(c)[0]]
        return any(_v(c) >= _v(f) for f in same) or _v(c) >= max(_v(f) for f in fx)
    return all(one(v) for v in vulns)


def fixing_versions(vulns: list[dict], extra: tuple[str, ...] = ()) -> list[str]:
    """Versions that fix EVERY listed vulnerability, lowest first: the listed
    fixes, plus any `extra` candidates (a parent's latest exact pin, say)."""
    cands = {f for v in vulns for f in v.get("fixed_in") or []} | set(extra)
    return sorted((c for c in cands if fixes_all(c, vulns)), key=_v)


def pulled_in_by(name: str, pkgs: list[dict], pinned: set[str]) -> list[tuple[str, str, str]]:
    """Who requires `name` in this venv: [(parent, parent version, its requirement on name)]."""
    out = []
    for p in pkgs:
        for line in p.get("requires", []):
            r = parse_requirement(line)
            if r and r[0] == name:
                out.append((canon(p["name"]), p["version"], r[1]))
    return out


def chain_to_pin(name: str, pkgs: list[dict], pinned: set[str], limit: int = 6) -> list[str]:
    """One path from a pinned package down to `name`, e.g. ['nitric', 'protobuf']."""
    parents = {}
    for p in pkgs:
        for line in p.get("requires", []):
            r = parse_requirement(line)
            if r:
                parents.setdefault(r[0], []).append(canon(p["name"]))
    path, seen = [name], {name}
    while path[0] not in pinned and len(path) < limit:
        up = [x for x in parents.get(path[0], []) if x not in seen]
        if not up:
            break
        nxt = next((x for x in up if x in pinned), up[0])
        path.insert(0, nxt); seen.add(nxt)
    return path


def pypi_facts(net, name: str, version: str) -> dict:
    j = net.json(f"https://pypi.org/pypi/{name}/{version}/json")
    return {"yanked": bool(j["info"].get("yanked")), "yanked_reason": j["info"].get("yanked_reason") or "",
            "vulns": [{"id": v.get("id"), "fixed_in": v.get("fixed_in") or []} for v in j.get("vulnerabilities") or []]}


def check(coverage: dict, base: Path, net, Finding, lister=read_venv, pins_of=None) -> tuple[list, list[str]]:
    """-> (findings, problems). Only what is NOT fine becomes a finding: a
    drifted pin, or an installed package with a pulled release or known
    vulnerabilities. Everything else is counted in the problems-free summary."""
    findings, problems = [], []
    todo: dict[tuple[str, str], list[dict]] = {}       # (name, version) -> where it is installed
    for cb in coverage.get("codebase", []):
        root = (base / cb["root"]).resolve()
        for venv in cb.get("venvs", []):
            label = f"{cb['name']}/{venv['name']}"
            py = venv_python(root, venv.get("python", []))
            if not py:
                problems.append(f"{label}: no venv yet at {venv.get('python')} (made on first use)")
                continue
            try:
                pkgs = lister(py)
            except Exception as e:  # noqa: BLE001
                problems.append(f"{label}: could not list its packages: {e}")
                continue
            have = {canon(p["name"]): p["version"] for p in pkgs}
            pins = pins_of(cb, root, venv) if pins_of else {}
            for name, (ver, where) in pins.items():
                got = have.get(canon(name))
                if got != ver:
                    f = Finding(cb["name"], "library", canon(name), ver, where)
                    f.verdict = "drifted"
                    f.latest = got or ""
                    f.why.append(f"the pin says {ver}, but {label} holds {got}" if got else
                                 f"the pin says {ver}, but {label} does not have it installed")
                    f.why.append("reinstall: <venv python> -m pip install -r <its requirements>")
                    findings.append(f)
            pinned = {canon(n) for n in pins}
            for p in pkgs:
                todo.setdefault((canon(p["name"]), p["version"]), []).append(
                    {"label": label, "codebase": cb["name"], "pkgs": pkgs, "pinned": pinned})

    def one(key):
        try:
            return key, pypi_facts(net, *key), None
        except Exception as e:  # noqa: BLE001
            return key, None, f"{type(e).__name__}: {e}"

    with ThreadPoolExecutor(max_workers=8) as ex:
        results = list(ex.map(one, sorted(todo)))
    unchecked = [f"{k[0]} {k[1]}" for k, facts, err in results if facts is None]
    if unchecked:
        problems.append(f"could not check {len(unchecked)} installed package(s) on PyPI: {', '.join(unchecked[:10])}"
                        + (" ..." if len(unchecked) > 10 else ""))
    for (name, version), facts, err in results:
        if not facts or not (facts["vulns"] or facts["yanked"]):
            continue
        places = todo[(name, version)]
        first = places[0]
        f = Finding(first["codebase"], "dependency", name, version, "; ".join(p["label"] for p in places))
        f.verdict = "out of support"
        f.sources.append(f"https://pypi.org/pypi/{name}/{version}/json")
        if facts["vulns"]:
            f.why.append(f"{len(facts['vulns'])} known vulnerabilities in {version} "
                         f"({', '.join(v['id'] for v in facts['vulns'])})")
        if facts["yanked"]:
            f.why.append(f"{version} was pulled from PyPI" + (f": {facts['yanked_reason']}" if facts["yanked_reason"] else ""))
        is_pin = name in first["pinned"]
        parents = [] if is_pin else pulled_in_by(name, first["pkgs"], first["pinned"])
        fixes = fixing_versions(facts["vulns"]) if facts["vulns"] else []
        f.latest = fixes[0] if fixes else ""
        if not is_pin:
            chain = chain_to_pin(name, first["pkgs"], first["pinned"])
            f.why.append("pulled in by " + " → ".join(chain) if len(chain) > 1 else "installed, not pinned")
            reqs = "; ".join(f"{p} {pv} requires {name}{s or ' (any version)'}" for p, pv, s in parents)
            if reqs:
                f.why.append(reqs)
            ok = [c for c in fixes if all(allows(s, c) for _, _, s in parents)]
            if fixes and not ok:
                # Who stands in the way, and would their own latest release let it move?
                blockers = []
                for p, pv, s in parents:
                    if all(allows(s, c) for c in fixes[:1]):
                        continue
                    kind = "pinned" if p in first["pinned"] else "pulled in"
                    try:
                        lat = net.json(f"https://pypi.org/pypi/{p}/json")
                        lv = lat["info"]["version"]
                        lspec = next((r[1] for r in (parse_requirement(x) for x in lat["info"].get("requires_dist") or [])
                                      if r and r[0] == name), "")
                        f.sources.append(f"https://pypi.org/pypi/{p}/json")
                    except Exception:  # noqa: BLE001
                        lv, lspec = "?", None
                    blockers.append((p, pv, s, kind, lv, lspec))
                # a parent's latest exact pin can itself be a fix (otel-sdk's latest pins ==1.45.1)
                extra = tuple(m.group(1) for *_, ls in blockers if ls
                              for m in [re.fullmatch(r"\s*==\s*([^\s,]+)\s*", ls)] if m)
                cands = fixing_versions(facts["vulns"], extra)

                def feasible(c):   # every parent allows c now, or in its latest release
                    return all(allows(s, c) for p, _, s in parents
                               if p not in {b[0] for b in blockers}) and \
                        all(lspec is not None and (allows(s, c) or allows(lspec, c)) for _, _, s, _, _, lspec in blockers)
                good = next((c for c in cands if feasible(c)), None)
                if good is None:
                    c = cands[0]
                    hard = [f"{p} {pv} ({kind}) requires {name}{s}, and even its latest release, {lv}, "
                            f"requires {name}{lspec}" if lspec is not None else
                            f"{p} {pv} ({kind}) requires {name}{s}; its latest release could not be read"
                            for p, pv, s, kind, lv, lspec in blockers
                            if lspec is None or not (allows(s, c) or allows(lspec, c))]
                    soft = [f"{p} ({kind}) {pv} → {lv}, whose latest allows {name}{lspec or ' (any)'}"
                            for p, pv, s, kind, lv, lspec in blockers
                            if lspec is not None and not allows(s, c) and allows(lspec, c)]
                    f.why.append(f"BLOCKED: the first fixed version is {c}. " + "; ".join(hard))
                    if soft:
                        f.why.append("would also need to move: " + "; ".join(soft))
                    f.blocked = True
                else:
                    moves = [f"{p} ({kind}) {pv} → {lv}" for p, pv, s, kind, lv, lspec in blockers if not allows(s, good)]
                    f.why.append(f"can move only together with its parents: {name}=={good}, and " + "; ".join(moves))
                    f.blocked = False
                    f.latest = good
                    f.moves = {name: good, **{p: lv for p, pv, s, kind, lv, lspec in blockers if not allows(s, good)}}
            elif ok:
                f.why.append(f"can move: {name}=={ok[0]} fixes them, and its parents allow it")
                f.blocked = False
                f.latest = ok[0]
                f.moves = {name: ok[0]}
            else:
                f.why.append("no fixed version is listed")
                f.blocked = True
        findings.append(f)
    return findings, problems
