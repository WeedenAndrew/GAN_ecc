#!/usr/bin/env python3
"""detect.py — the deprecation steward's detector. No model is called.

    python steward/detect.py                 pins, CLIs and models, then a report
    python steward/detect.py --warnings      also run each covered test suite and
                                             record every deprecation-type warning
    python steward/detect.py --full-tests    the same, with the slow suites too

It reads what `steward/coverage.toml` lists, checks each item against its own
source, gives every finding one verdict from `steward/policy.toml`, and writes
`steward/reports/<date>.md` and `.json`. It changes nothing; a hit becomes an
UPDATE NOTE through `steward/note.py`.

Sources, per kind:
  installed     every package each covered venv really holds, read by the venv's own
                Python (installed.py): a pin that differs is drifted, and any package,
                pinned or pulled in, with known vulnerabilities is reported with who
                pulled it in and whether its parent lets it move
  library pin   PyPI: the latest version, whether the pinned release was pulled
                (yanked), its known vulnerabilities, and the project's status
                (PEP 792: active / deprecated / archived / quarantined)
  CLI           the installed version against npm's or GitHub's latest release
  model         the provider's own deprecation page, read as markdown tables

Verdicts (DoD box 3), worst first:
  out of support            pulled, vulnerable, or the project itself is deprecated/archived
  drifted                   the venv holds a different version than the pin says
  will break at <version>   deprecated, and the latest release removes it
  deprecated (still works)  a deprecation warning or notice, not yet removed
  behind                    a newer release exists; nothing deprecated seen
  current
  could not check           a source did not answer: never read as current

Exit 0 when every finding is current; 1 when anything else was found; 2 on a
usage error.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAN = HERE.parent
UA = "GAN_ecc-steward/0.1 (local deprecation check)"
WIN = os.name == "nt"

VERDICTS = ["out of support", "drifted", "will break", "deprecated (still works)", "behind", "current", "could not check"]


@dataclass
class Finding:
    codebase: str
    kind: str                 # library | cli | model
    name: str
    pinned: str               # the pinned / installed / effective value
    where: str                # file (and line) it came from
    latest: str = ""
    verdict: str = ""
    why: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    breaks_at: str = ""
    blocked: bool | None = None   # a dependency: can it move (False), or does a parent hold it back (True)?
    moves: dict = field(default_factory=dict)   # a movable dependency: package -> version, itself and any parents


# --- versions -----------------------------------------------------------------------------

def vtuple(v: str) -> tuple[int, ...]:
    """'46.0.7' -> (46, 0, 7). Pre-release tails are ignored: the steward compares releases."""
    nums = re.findall(r"\d+", v.split("+")[0])
    return tuple(int(n) for n in nums[:4]) or (0,)


def first_version(text: str) -> str:
    m = re.search(r"\d+\.\d+(?:\.\d+)*", text)
    return m.group(0) if m else ""


# --- the network, behind one small seam so the tests can replay recorded answers -----------

class Net:
    def text(self, url: str) -> str:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/markdown, text/plain, */*"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read(5_000_000).decode("utf-8", errors="replace")

    def json(self, url: str, accept: str = "application/json") -> dict:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read(20_000_000))


# --- reading the pins -------------------------------------------------------------------------

REQ = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\]]*\])?\s*==\s*([^\s;#]+)")
MODEL_ENV = re.compile(r'^\s*(\w+_MODEL)="?\$\{\1:-([^}]+)\}"?', re.M)
MODEL_PLAIN = re.compile(r"(?<![\w$])(\w+_MODEL)=([A-Za-z0-9][\w.-]*)")


def read_requirements(path: Path) -> list[tuple[str, str, int]]:
    out = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        m = REQ.match(line)
        if m:
            out.append((m.group(1).lower(), m.group(2), n))
    return out


def read_models_sh(path: Path, environ: dict) -> list[tuple[str, str, str]]:
    """-> [(variable, effective model, how)]. A `${VAR:-default}` line is
    overridable from the environment, so the model in effect is checked."""
    text, out, seen = path.read_text(encoding="utf-8"), [], set()
    for var, default in MODEL_ENV.findall(text):
        seen.add(var)
        eff = environ.get(var) or default
        out.append((var, eff, f"{var} overridden by the environment" if environ.get(var) else "default"))
    for var, value in MODEL_PLAIN.findall(text):
        if var not in seen:
            seen.add(var)
            out.append((var, value, "fixed"))
    return out


def read_toml_key(path: Path, key: str) -> str | None:
    node = tomllib.loads(path.read_text(encoding="utf-8"))
    for part in key.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node if isinstance(node, str) else None


def collect(coverage: dict, environ: dict, base: Path = GAN) -> tuple[list[Finding], list[str]]:
    findings, problems = [], []
    for cb in coverage.get("codebase", []):
        root = (base / cb["root"]).resolve()
        if not root.is_dir():
            problems.append(f"{cb['name']}: folder not found: {root}")
            continue
        for rel in cb.get("requirements", []):
            p = root / rel
            if not p.is_file():
                problems.append(f"{cb['name']}: {rel} not found"); continue
            for name, ver, line in read_requirements(p):
                findings.append(Finding(cb["name"], "library", name, ver, f"{cb['name']}/{rel}:{line}"))
        for pat in cb.get("pin_patterns", []):
            p = root / pat["file"]
            m = re.search(pat["regex"], p.read_text(encoding="utf-8")) if p.is_file() else None
            if not m:
                problems.append(f"{cb['name']}: no pin matching {pat['regex']!r} in {pat['file']}"); continue
            r = REQ.match(m.group("pin"))
            if r:
                findings.append(Finding(cb["name"], "library", r.group(1).lower(), r.group(2), f"{cb['name']}/{pat['file']}"))
        for rel in cb.get("models_sh", []):
            p = root / rel
            if not p.is_file():
                problems.append(f"{cb['name']}: {rel} not found"); continue
            for var, model, how in read_models_sh(p, environ):
                f = Finding(cb["name"], "model", model, model, f"{cb['name']}/{rel} {var} ({how})")
                findings.append(f)
        for tm in cb.get("toml_models", []):
            p = root / tm["file"]
            v = read_toml_key(p, tm["key"]) if p.is_file() else None
            if v:
                findings.append(Finding(cb["name"], "model", v, v, f"{cb['name']}/{tm['file']} {tm['key']}"))
            else:
                problems.append(f"{cb['name']}: {tm['file']} has no {tm['key']}")
    return dedupe_models(findings), problems


def venv_pins(cb: dict, root: Path, venv: dict) -> dict[str, tuple[str, str]]:
    """The pins that apply to one venv: name -> (version, where)."""
    out = {}
    for rel in venv.get("pins", []):
        p = root / rel
        if not p.is_file():
            continue
        pats = [x for x in cb.get("pin_patterns", []) if x["file"] == rel]
        if pats:
            for pat in pats:
                m = re.search(pat["regex"], p.read_text(encoding="utf-8"))
                r = REQ.match(m.group("pin")) if m else None
                if r:
                    out[r.group(1).lower()] = (r.group(2), f"{cb['name']}/{rel}")
        else:
            for name, ver, line in read_requirements(p):
                out[name] = (ver, f"{cb['name']}/{rel}:{line}")
    return out


def merge_rows(findings: list[Finding]) -> list[Finding]:
    """Report cleanup: the same pin read from two files of one codebase is one row."""
    out, by = [], {}
    for f in findings:
        if f.kind != "library":
            out.append(f); continue
        k = (f.codebase, f.name, f.pinned, f.verdict)
        if k in by:
            if f.where not in by[k].where:
                by[k].where += "; " + f.where
        else:
            by[k] = f; out.append(f)
    return out


def group_warnings(warnings: dict | None) -> dict | None:
    """Report cleanup: one warning seen in several venvs is ONE entry, with every place listed."""
    if warnings is None:
        return None
    out = {}
    for key, ws in warnings.items():
        seen = {}
        for w in ws:
            k = (w["category"], w["message"])
            if k in seen:
                seen[k]["places"].append(w["where"])
            else:
                seen[k] = {**w, "places": [w["where"]]}
        out[key] = list(seen.values())
    return out


def dedupe_models(findings: list[Finding]) -> list[Finding]:
    """One finding per model per codebase, listing every place it is set."""
    out, by = [], {}
    for f in findings:
        if f.kind != "model":
            out.append(f); continue
        k = (f.codebase, f.name)
        if k in by:
            by[k].where += "; " + f.where
        else:
            by[k] = f; out.append(f)
    return out


# --- checking libraries -----------------------------------------------------------------------

def check_library(f: Finding, net: Net) -> dict:
    """Facts only; the verdict is decided later, from policy."""
    facts = {"vulns": [], "yanked": False, "yanked_reason": "", "status": "", "latest": ""}
    base = f"https://pypi.org/pypi/{f.name}"
    info = net.json(f"{base}/json")
    facts["latest"] = info["info"]["version"]
    pinned = net.json(f"{base}/{f.pinned}/json")
    facts["yanked"] = bool(pinned["info"].get("yanked"))
    facts["yanked_reason"] = pinned["info"].get("yanked_reason") or ""
    facts["vulns"] = [{"id": v.get("id"), "fixed_in": v.get("fixed_in") or []} for v in pinned.get("vulnerabilities", [])]
    simple = net.json(f"https://pypi.org/simple/{f.name}/", accept="application/vnd.pypi.simple.v1+json")
    facts["status"] = (simple.get("project-status") or {}).get("status", "")
    f.sources += [f"{base}/json", f"{base}/{f.pinned}/json", f"https://pypi.org/simple/{f.name}/"]
    return facts


# --- checking CLIs ------------------------------------------------------------------------------

def npm_global_bin(name: str) -> str | None:
    npm = shutil.which("npm")
    if not npm:
        return None
    r = subprocess.run([npm, "prefix", "-g"], capture_output=True, text=True, timeout=60)
    prefix = r.stdout.strip()
    for c in ([f"{prefix}\\{name}.cmd", f"{prefix}\\{name}"] if WIN else [f"{prefix}/bin/{name}", f"{prefix}/{name}"]):
        if prefix and Path(c).is_file():
            return c
    return None


def installed_cli(cli: dict) -> tuple[str, str]:
    """-> (version, which binary). ('', why) if it cannot be run."""
    exe = (npm_global_bin(cli["name"]) if cli.get("prefer_npm_global") else None) or shutil.which(cli["version"][0])
    if not exe:
        return "", f"{cli['version'][0]} is not installed or not on PATH"
    try:
        r = subprocess.run([exe, *cli["version"][1:]], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        return "", f"{exe}: {e}"
    return first_version(r.stdout + r.stderr), exe


def latest_cli(spec: str, net: Net) -> tuple[str, str]:
    kind, _, what = spec.partition(":")
    if kind == "npm":
        url = f"https://registry.npmjs.org/{what}/latest"
        return net.json(url)["version"], url
    if kind == "github":
        url = f"https://api.github.com/repos/{what}/releases/latest"
        return first_version(net.json(url, accept="application/vnd.github+json")["tag_name"]), url
    raise ValueError(f"unknown latest source {spec!r}")


# --- checking models -----------------------------------------------------------------------------

def md_tables(text: str) -> list[list[list[str]]]:
    """Every markdown table: [header, row, row, ...], each a list of cells."""
    tables, cur = [], []
    for line in text.splitlines() + [""]:
        s = line.strip()
        if s.startswith("|") and s.endswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if all(re.fullmatch(r":?-+:?", c) for c in cells if c):
                continue                                    # the separator row
            cur.append(cells)
        elif cur:
            tables.append(cur); cur = []
    return [t for t in tables if len(t) >= 2]


def model_ids(cell: str) -> list[str]:
    ids = re.findall(r"`([^`]+)`", cell)
    if ids:
        return ids
    bare = cell.strip()
    return [bare] if re.fullmatch(r"[a-z0-9][a-z0-9.\-]+", bare) else []


def model_entries(page: str, url: str) -> dict[str, dict]:
    """id -> {state, date, replacement, url} from the page's tables. Only the
    column that names the deprecated / listed model counts, never the
    replacement column (gpt-6-luna is a *replacement* on OpenAI's page)."""
    out: dict[str, dict] = {}
    for table in md_tables(page):
        head = [h.lower() for h in table[0]]
        mcol = next((i for i, h in enumerate(head) if "model" in h and "replacement" not in h), None)
        if mcol is None:
            continue
        scol = next((i for i, h in enumerate(head) if "state" in h or "status" in h), None)
        dcol = next((i for i, h in enumerate(head) if "retirement" in h or "shutdown" in h), None)
        rcol = next((i for i, h in enumerate(head) if "replacement" in h), None)
        for row in table[1:]:
            if mcol >= len(row):
                continue
            state = row[scol] if scol is not None and scol < len(row) else "Deprecated"
            for mid in model_ids(row[mcol]):
                entry = {"state": state, "date": row[dcol] if dcol is not None and dcol < len(row) else "",
                         "replacement": " ".join(model_ids(row[rcol])) if rcol is not None and rcol < len(row) else "",
                         "url": url}
                # The status table (it has a state column) decides the state; a
                # history table can still supply the replacement and the date.
                old = out.get(mid)
                if old is None:
                    out[mid] = entry
                elif scol is not None:
                    out[mid] = {**entry, "replacement": entry["replacement"] or old["replacement"],
                                "date": entry["date"] or old["date"]}
                else:
                    old["replacement"] = old["replacement"] or entry["replacement"]
                    old["date"] = old["date"] or entry["date"]
    return out


def provider(model: str) -> str | None:
    if model.startswith("claude-"):
        return "anthropic"
    if model.startswith(("gpt-", "o1", "o3", "o4", "codex-", "tts-", "whisper-")):
        return "openai"
    return None


# --- verdicts (DoD box 3) ----------------------------------------------------------------------

def load_policy(path: Path = HERE / "policy.toml") -> dict:
    return tomllib.loads(path.read_text(encoding="utf-8"))


def breaks_at(rule: str, pinned: str) -> str:
    """The earliest release that may remove something deprecated in `pinned`.

    next-major: (P+1).0.  x+3: a warning at P means deprecated at P-1 or P-2,
    removed at P+1 or P+2, so (P+1).0 at the earliest.  at:V: V.
    """
    p = vtuple(pinned)[0]
    if rule.startswith("at:"):
        return rule[3:]
    return f"{p + 1}.0"


def decide_library(f: Finding, facts: dict, warnings: list[dict], policy: dict) -> None:
    f.latest = facts["latest"]
    rule = policy.get("package", {}).get(f.name, {}).get("breaks") or policy["default"]["breaks"]
    if facts["vulns"]:
        ids = ", ".join(v["id"] for v in facts["vulns"])
        fixed = sorted({x for v in facts["vulns"] for x in v["fixed_in"]}, key=vtuple)
        f.verdict = "out of support"
        f.why.append(f"{len(facts['vulns'])} known vulnerabilities in {f.pinned} ({ids})"
                     + (f"; fixed in {', '.join(fixed)}" if fixed else ""))
    if facts["yanked"]:
        f.verdict = "out of support"
        f.why.append(f"{f.pinned} was pulled from PyPI" + (f": {facts['yanked_reason']}" if facts["yanked_reason"] else ""))
    if facts["status"] in ("deprecated", "archived", "quarantined"):
        f.verdict = "out of support"
        f.why.append(f"the project's PyPI status is '{facts['status']}' (PEP 792)")
    if warnings:
        f.breaks_at = breaks_at(rule, f.pinned)
        f.why.append(f"{len(warnings)} deprecation warning(s) at test time; under its rule ({rule}) "
                     f"removal can come at {f.breaks_at}")
        if not f.verdict:
            f.verdict = "will break" if vtuple(f.latest) >= vtuple(f.breaks_at) else "deprecated (still works)"
    if not f.verdict:
        if vtuple(f.pinned) < vtuple(f.latest):
            gap = vtuple(f.latest)[0] - vtuple(f.pinned)[0]
            f.verdict = "behind"
            f.why.append(f"{f.latest} is out" + (f" ({gap} major release{'s' if gap != 1 else ''} ahead)" if gap else ""))
        else:
            f.verdict = "current"
    elif vtuple(f.pinned) < vtuple(f.latest):
        f.why.append(f"latest is {f.latest}")


def decide_model(f: Finding, entries: dict[str, dict], checked: bool) -> None:
    if not checked:
        f.verdict = "could not check"; return
    e = entries.get(f.name)
    if e is None:
        f.verdict = "current"
        f.why.append("not listed as deprecated on the provider's deprecation page")
        return
    f.sources.append(e["url"])
    state = e["state"].lower()
    if state.startswith("active"):
        f.verdict = "current"
        f.why.append(f"Active; retirement {e['date'] or 'not announced'}")
    elif state.startswith("legacy"):
        f.verdict = "behind"
        f.why.append("Legacy: no longer updated, may be deprecated later")
    elif state.startswith("retired"):
        f.verdict = "will break"
        f.breaks_at = e["date"]
        f.why.append(f"Retired ({e['date']}): requests fail" + (f"; replacement {e['replacement']}" if e["replacement"] else ""))
    else:
        f.verdict = "deprecated (still works)"
        f.breaks_at = e["date"]
        f.why.append(f"Deprecated; shuts down {e['date'] or 'on a date to be announced'}"
                     + (f"; replacement {e['replacement']}" if e["replacement"] else ""))


def decide_cli(f: Finding) -> None:
    if not f.pinned or not f.latest:
        f.verdict = "could not check"; return
    if vtuple(f.pinned) < vtuple(f.latest):
        f.verdict = "behind"
        f.why.append(f"{f.latest} is out")
    else:
        f.verdict = "current"


# --- the run ---------------------------------------------------------------------------------------

def run(coverage: dict, policy: dict, net: Net, environ: dict, warnings: dict[str, list[dict]] | None,
        clis: bool = True, base: Path = GAN, installed_lister=None) -> tuple[list[Finding], list[str]]:
    findings, problems = collect(coverage, environ, base)
    lib_facts: dict[tuple[str, str], dict] = {}
    for f in findings:
        if f.kind != "library":
            continue
        key = (f.name, f.pinned)
        try:
            if key not in lib_facts:
                lib_facts[key] = check_library(f, net)
            else:
                f.sources = [f"https://pypi.org/pypi/{f.name}/json"]
            decide_library(f, lib_facts[key], (warnings or {}).get(f.name, []), policy)
        except Exception as e:  # noqa: BLE001 - a source that does not answer is reported, never read as current
            f.verdict = "could not check"; f.why.append(f"{type(e).__name__}: {e}")

    pages: dict[str, dict[str, dict] | None] = {}
    for prov, url in coverage.get("models", {}).items():
        try:
            pages[prov] = model_entries(net.text(url), url)
        except Exception as e:  # noqa: BLE001
            pages[prov] = None
            problems.append(f"model page {url}: {type(e).__name__}: {e}")
    for f in findings:
        if f.kind == "model":
            prov = provider(f.name)
            decide_model(f, pages.get(prov) or {}, bool(prov and pages.get(prov) is not None))
            if not prov:
                f.why.append("no deprecation page known for this provider")

    if clis:
        for cli in coverage.get("cli", []):
            f = Finding("(machine)", "cli", cli["name"], "", "")
            f.pinned, f.where = installed_cli(cli)
            try:
                f.latest, src = latest_cli(cli["latest"], net)
                f.sources.append(src)
            except Exception as e:  # noqa: BLE001
                f.why.append(f"latest: {type(e).__name__}: {e}")
            if not f.pinned:
                f.why.append(f.where); f.where = ""
            decide_cli(f)
            findings.append(f)

    # what each venv really holds (installed.py): drifted pins and vulnerable packages
    if any(cb.get("venvs") for cb in coverage.get("codebase", [])) and installed_lister is not False:
        import installed
        kw = {"lister": installed_lister} if installed_lister else {}
        more, probs = installed.check(coverage, base, net, Finding, pins_of=venv_pins, **kw)
        problems += probs
        flagged_libs = {(f.name, f.pinned) for f in findings if f.kind == "library" and f.verdict == "out of support"}
        findings += [m for m in more if not (m.kind == "dependency" and (m.name, m.pinned) in flagged_libs)]

    warnings = group_warnings(warnings)
    # deprecation warnings whose package is not a pinned library still need a line
    pinned_names = {f.name for f in findings if f.kind == "library"}
    for pkg, ws in (warnings or {}).items():
        if pkg in pinned_names or pkg == "(not scanned)":
            continue
        if pkg.startswith("ours:"):
            f = Finding(pkg[5:], "code", f"{pkg[5:]} code", "", "; ".join(w["where"] for w in ws[:5]))
            f.why.append(f"{len(ws)} deprecated call(s) in our own code: " +
                         "; ".join(f"{w['category']}: {w['message'][:80]}" for w in ws[:3]))
        else:
            f = Finding(ws[0].get("codebase", ""), "library", pkg, "(not pinned)", ws[0].get("where", ""))
            f.why.append(f"{len(ws)} deprecation warning(s) at test time, inside {pkg}")
        f.verdict = "deprecated (still works)"
        findings.append(f)
    for w in (warnings or {}).get("(not scanned)", []):
        problems.append(w["message"])
    findings = merge_rows(findings)
    findings.sort(key=lambda f: (VERDICTS.index(f.verdict) if f.verdict in VERDICTS else 99, f.codebase, f.name))
    return findings, problems


def report_md(findings: list[Finding], problems: list[str], warnings: dict | None, when: str) -> str:
    lines = [f"# Deprecation report — {when}", "",
             "Written by `steward/detect.py`. No model was called. Verdicts follow `steward/policy.toml`.", ""]
    counts = {v: sum(f.verdict == v for f in findings) for v in VERDICTS}
    lines.append(" · ".join(f"{v}: {n}" for v, n in counts.items() if n))
    lines += ["", "| verdict | codebase | kind | name | in use | latest | why |", "|---|---|---|---|---|---|---|"]
    for f in findings:
        lines.append(f"| {f.verdict} | {f.codebase} | {f.kind} | {f.name} | {f.pinned} | {f.latest} | "
                     f"{'; '.join(f.why).replace('|', '/')} |")
    lines += ["", "## Where each came from", ""]
    for f in findings:
        lines.append(f"- **{f.name}** ({f.codebase}): {f.where or '—'}"
                     + (f" · sources: {', '.join(f.sources)}" if f.sources else ""))
    if warnings is not None:
        lines += ["", "## Deprecation warnings at test time", ""]
        if not any(warnings.values()):
            lines.append("None.")
        for pkg, ws in sorted((group_warnings(warnings) or {}).items()):
            for w in ws:
                places = w.get("places") or [w["where"]]
                lines.append(f"- `{pkg}` ({w['origin']}) {w['category']}: {w['message'][:200]}")
                lines += [f"  - {p}" for p in places]
    if problems:
        lines += ["", "## Could not read", ""] + [f"- {p}" for p in problems]
    return "\n".join(lines) + "\n"


def heads(coverage: dict, base: Path = GAN) -> dict[str, str]:
    """Each covered codebase's git HEAD, so a plan or scan can tell it is still current."""
    out = {}
    for cb in coverage.get("codebase", []):
        root = (base / cb["root"]).resolve()
        r = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True)
        out[cb["name"]] = r.stdout.strip() if r.returncode == 0 else ""
    return out


def only(coverage: dict, names: list[str] | None) -> dict:
    """The coverage cut down to some codebases (the CLIs and model pages stay)."""
    if not names:
        return coverage
    unknown = set(names) - {cb["name"] for cb in coverage.get("codebase", [])}
    if unknown:
        raise SystemExit(f"not in coverage.toml: {', '.join(sorted(unknown))}")
    return {**coverage, "codebase": [cb for cb in coverage.get("codebase", []) if cb["name"] in names]}


def save_report(out: Path, findings, problems, warnings, hd: dict, name: str) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{name}.md").write_text(report_md(findings, problems, warnings, name), encoding="utf-8")
    (out / f"{name}.json").write_text(json.dumps({"date": name, "heads": hd, "findings": [asdict(f) for f in findings],
                                                  "problems": problems, "warnings": warnings}, indent=2) + "\n",
                                      encoding="utf-8")
    return out / f"{name}.md"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--warnings", action="store_true", help="also run each covered quick test suite")
    ap.add_argument("--full-tests", action="store_true", help="with --warnings: the slow suites too")
    ap.add_argument("--only", help="comma-separated codebase names (default: all in coverage.toml)")
    ap.add_argument("--coverage", type=Path, default=HERE / "coverage.toml")
    ap.add_argument("--out", type=Path, default=HERE / "reports")
    a = ap.parse_args(argv)
    coverage = only(tomllib.loads(a.coverage.read_text(encoding="utf-8")), a.only.split(",") if a.only else None)
    warnings = None
    if a.warnings or a.full_tests:
        import warnscan
        warnings = warnscan.scan(coverage, full=a.full_tests)
    findings, problems = run(coverage, load_policy(), Net(), dict(os.environ), warnings)
    when = dt.datetime.now().strftime("%Y-%m-%d")
    path = save_report(a.out, findings, problems, warnings, heads(coverage), when)
    for f in findings:
        if f.verdict != "current":
            print(f"{f.verdict:<26} {f.codebase:<16} {f.kind:<10} {f.name} {f.pinned} -> {f.latest}  {'; '.join(f.why)}")
    for p in problems:
        print(f"could not read: {p}")
    print(f"report: {path}")
    return 0 if all(f.verdict == "current" for f in findings) and not problems else 1


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    raise SystemExit(main())
