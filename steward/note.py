#!/usr/bin/env python3
"""note.py — turn one hit from a report into an UPDATE NOTE and a steward branch (DoD box 4).

    python steward/note.py --report steward/reports/2026-10-24.json --pick cryptography
    python steward/note.py ... --branch           also make steward/<package>-<version>
    python steward/note.py ... --branch --gate    and run the codebase's gate on that branch

  1. The facts come from the report (no model): what, why, where, sources.
  2. "What changed and what to do" is ONE model call: docs_Chatbot's pinned
     model, given the package's release notes between the two versions (fetched
     from the changelog PyPI lists for it) and the lines of our code that use
     it. Every link it writes must be a page that was fetched; any other is
     removed and listed.
  3. --branch: a pin-only fix is committed to a new branch
     `steward/<package>-<version>`, built straight from HEAD with git's own
     plumbing. The working folder and `main` are never touched; Andrew merges.
  4. --gate: the branch is checked out in a temporary worktree and the
     codebase's gate commands (steward/coverage.toml) run there, with fresh
     venvs installed from the branch's own pins. The result is appended to the
     note.

A fix that needs code changes is not built here: the note says so and
becomes a GAN_ecc spec for the loop. Nothing here runs on a schedule.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html.parser
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent
GAN = HERE.parent
sys.path.insert(0, str(HERE))
import detect  # noqa: E402

URL = re.compile(r"https?://[^\s)\]>\"'`]+")
CHANGELOG_KEYS = ("changelog", "changes", "release notes", "release-notes", "history", "news", "whatsnew")

SYSTEM = """You write one section of an UPDATE NOTE for a dependency upgrade, for Andrew.
Use ONLY the release-note excerpt and the code lines given below. Do not use tools, search,
or your memory of the package. If the excerpt does not say something, write "not in the
release notes I was given".

Write these parts, as markdown headings:
### WHAT CHANGED          the changes between the two versions that matter here, one line each
### DOES OUR CODE NEED TO CHANGE   yes or no first, then why, naming the code lines given
### WHAT ELSE TO UPDATE   docs, other pins, or settings the change touches
Cite the release-notes URL in parentheses after each claim, copied exactly from the excerpt header."""


class _Text(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(); self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "nav", "footer"):
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style", "nav", "footer") and self.skip:
            self.skip -= 1
        if tag in ("p", "div", "li", "h1", "h2", "h3", "h4", "pre", "tr", "br", "section"):
            self.out.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def as_text(body: str) -> str:
    if body.lstrip()[:200].lower().startswith(("<!doctype", "<html")) or "<body" in body[:5000].lower():
        p = _Text(); p.feed(body)
        return re.sub(r"\n\s*\n+", "\n\n", "".join(p.out))
    return body


def between(text: str, newer: str, older: str, cap: int = 30000) -> str:
    """The release notes from `newer` down to (not including) `older`."""
    lines = text.splitlines()
    head = lambda v: re.compile(rf"^\W*v?{re.escape(v)}(?![\d.])")  # noqa: E731
    start = next((i for i, l in enumerate(lines) if head(newer).match(l)), None)
    end = next((i for i, l in enumerate(lines) if head(older).match(l) and (start is None or i > start)), None)
    if start is None:
        return "\n".join(lines)[:cap]
    return "\n".join(lines[start:end])[:cap]


def changelog_url(pypi_json: dict) -> str | None:
    urls = (pypi_json.get("info") or {}).get("project_urls") or {}
    for k, v in urls.items():
        if k.strip().lower() in CHANGELOG_KEYS:
            return v
    return None


def usage_lines(root: Path, module: str, limit: int = 40) -> list[str]:
    """Where our code imports the package: the model is told exactly these lines."""
    pat = re.compile(rf"^\s*(from\s+{re.escape(module)}(\.|\s)|import\s+{re.escape(module)}\b)")
    out = []
    for p in sorted(root.rglob("*.py")):
        rel = p.relative_to(root)
        if any(part.startswith(".") or part in ("site-packages", "__pycache__", "drills", "fixtures")
               for part in rel.parts):
            continue
        try:
            for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
                if pat.match(line):
                    out.append(f"{rel.as_posix()}:{n}: {line.strip()}")
        except (OSError, UnicodeDecodeError):
            continue
    return out[:limit]


def check_citations(text: str, fetched: set[str]) -> tuple[str, list[str]]:
    flagged = []
    for u in sorted({u.rstrip(".,;:") for u in URL.findall(text)}):
        if u not in fetched:
            flagged.append(u)
            text = text.replace(u, "[unverified: not fetched]")
    return text, flagged


def docs_chatbot_model(root: Path):
    """docs_Chatbot's pinned model (pins.toml), through its own wrapper."""
    sys.path.insert(0, str(root))
    from docs_chat.models import build_model
    pins = tomllib.loads((root / "pins.toml").read_text(encoding="utf-8"))
    return build_model(pins), f"{pins['model']['kind']} {pins['model'].get('id', '')} ({pins['model'].get('effort')})"


# --- git, without touching the working folder or main ---------------------------------------------

def git(repo: Path, *args: str, env: dict | None = None, input: str | None = None, raw: bool = False) -> str:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=env, input=input,
                       encoding="utf-8")
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout if raw else r.stdout.strip()


def git_bytes(repo: Path, *args: str, env: dict | None = None, input: bytes | None = None) -> bytes:
    """git with bytes in and out. File content must never pass through text
    mode: on Windows that turns every \n into \r\n (found on Andrew's machine,
    2026-10-24, when a one-line pin change came out as a whole-file change)."""
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, env=env, input=input)
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.decode('utf-8', 'replace').strip()}")
    return r.stdout


def pin_branch(repo: Path, rel: str, line_no: int, old: str, new: str, branch: str, message: str) -> str:
    """Commit `old` -> `new` on line `line_no` of `rel` to a NEW branch from HEAD.
    Every other byte of the file, line endings included, is kept as HEAD has it."""
    if git(repo, "branch", "--list", branch):
        raise RuntimeError(f"branch {branch} already exists")
    head = git(repo, "rev-parse", "HEAD")
    content = git_bytes(repo, "show", f"HEAD:{rel}")
    lines = content.split(b"\n")
    if line_no > len(lines) or old.encode() not in lines[line_no - 1]:
        raise RuntimeError(f"{rel}:{line_no} does not hold {old!r} at HEAD (commit the pin first)")
    lines[line_no - 1] = lines[line_no - 1].replace(old.encode(), new.encode(), 1)
    with tempfile.TemporaryDirectory(prefix="steward-index-") as tmp:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / "index"))
        git(repo, "read-tree", head, env=env)
        blob = git_bytes(repo, "hash-object", "-w", "--no-filters", "--stdin", input=b"\n".join(lines)).decode().strip()
        mode = git(repo, "ls-tree", head, "--", rel).split()[0]
        git(repo, "update-index", "--add", "--cacheinfo", f"{mode},{blob},{rel}", env=env)
        tree = git(repo, "write-tree", env=env)
    commit = git_bytes(repo, "commit-tree", tree, "-p", head, input=message.encode()).decode().strip()
    git(repo, "update-ref", f"refs/heads/{branch}", commit, "")   # "" = refuse if it already exists
    return commit


def run_gate(repo: Path, branch: str, cb: dict, env: dict | None = None) -> tuple[bool, str]:
    """Check the branch out in a temporary worktree and run the gate there.

    $BASH is Git Bash on Windows; $HOST_PYTHON is this Python; $VENV_PY is the
    worktree's own .venv (made by an earlier gate command)."""
    work = Path(tempfile.mkdtemp(prefix="steward-gate-"))
    tree = work / "repo"
    git(repo, "worktree", "add", str(tree), branch)
    log = []
    ok = True
    try:
        for cmd in cb.get("gate", []):
            venv_py = str(tree / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python"))
            subst = {"$HOST_PYTHON": sys.executable, "$BASH": detect_bash(), "$VENV_PY": venv_py}
            argv = [subst.get(c, c) for c in cmd]
            log.append(f"$ {' '.join(argv)}")
            p = subprocess.run(argv, cwd=tree, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=7200, env=env)
            tail = "\n".join((p.stdout + p.stderr).strip().splitlines()[-25:])
            log.append(tail)
            log.append(f"exit {p.returncode}")
            if p.returncode != 0:
                ok = False
                break
    finally:
        try:
            git(repo, "worktree", "remove", "--force", str(tree))
        except RuntimeError as e:
            log.append(f"(could not remove the worktree {tree}: {e})")
        shutil.rmtree(work, ignore_errors=True)
    return ok, "\n".join(log)


def detect_bash() -> str:
    """Git Bash on Windows (PowerShell's `bash` is WSL, which cannot run these)."""
    for c in (r"C:\Program Files\Git\bin\bash.exe", r"C:\Program Files (x86)\Git\bin\bash.exe"):
        if Path(c).is_file():
            return c
    return shutil.which("bash") or "bash"


# --- the note --------------------------------------------------------------------------------------

def write_note(finding: dict, target: str, cb: dict, root: Path, net: detect.Net, model, model_label: str,
               when: str) -> tuple[str, dict]:
    name, pinned = finding["name"], finding["pinned"]
    facts = ["## The facts (from the report; no model)", "",
             f"- **Verdict:** {finding['verdict']}",
             f"- **Why:** {'; '.join(finding['why'])}",
             f"- **Where it is pinned:** `{finding['where']}`",
             f"- **Change:** `{name}=={pinned}` → `{name}=={target}`",
             f"- **Sources:** " + ", ".join(finding.get("sources") or ["—"])]
    info = net.json(f"https://pypi.org/pypi/{name}/json")
    cl = changelog_url(info)
    fetched, excerpt = set(), ""
    if cl:
        try:
            excerpt = between(as_text(net.text(cl)), target, pinned)
            fetched.add(cl)
        except Exception as e:  # noqa: BLE001
            facts.append(f"- **Release notes:** could not fetch {cl}: {type(e).__name__}: {e}")
    else:
        facts.append("- **Release notes:** PyPI lists no changelog link for this package")
    usage = usage_lines(root, name.replace("-", "_"))
    facts.append(f"- **Our code that uses it** ({len(usage)} line(s)):")
    facts += [f"  - `{u}`" for u in usage] or ["  - none found"]

    body = ["## What changed and what to do (one model call)", ""]
    meta = {"model": model_label, "model_called": False, "flagged": [], "release_notes": cl}
    if excerpt:
        from langchain_core.messages import HumanMessage, SystemMessage
        msgs = [SystemMessage(SYSTEM),
                HumanMessage(f"PACKAGE: {name}, from {pinned} to {target}\n\n"
                             f"=== RELEASE NOTES: {cl} ===\n{excerpt}\n\n"
                             f"=== OUR CODE THAT USES IT ===\n" + ("\n".join(usage) or "(none)"))]
        text = model.invoke(msgs).content
        meta["model_called"] = True
        text, flagged = check_citations(text, fetched)
        meta["flagged"] = flagged
        body += [f"*Written by {model_label} from the release notes only.*", "", text.strip()]
        if flagged:
            body += ["", "**Citation check:** these links were not fetched, so they were removed:"] + \
                    [f"- {u}" for u in flagged]
    else:
        body.append("No release notes were fetched, so no model was asked. Read the changelog by hand.")

    head = [f"# UPDATE NOTE — {name} {pinned} → {target} ({cb['name']})", "",
            f"Written {when} by `steward/note.py`, from the report's finding. Andrew merges; nothing here touched `main`.",
            ""]
    return "\n".join(head + facts + [""] + body) + "\n", meta


# --- a pulled-in package (Steward-Installed box 2) ---------------------------------------------------

def advisory_links(why: list[str]) -> list[str]:
    ids = sorted({i for w in why for i in re.findall(r"\b(GHSA-[\w-]+|PYSEC-\d{4}-\d+)\b", w)})
    return [f"https://osv.dev/vulnerability/{i}" for i in ids]


def constraint_places(f: dict, coverage: dict) -> tuple[list[tuple[dict, str]], list[tuple[dict, str]]]:
    """Where a constraint pin for a pulled-in package can go. A venv built from a
    requirements file takes one more line there. A venv built by code (nitric's
    SDK_PIN in nitric_pytest.py) needs a code change instead, which is a fix
    for the GAN_ecc run's plan, not a one-line pin."""
    files, code, seen = [], [], set()
    for label in f["where"].split("; "):
        cbn, _, vn = label.partition("/")
        cb = next((c for c in coverage.get("codebase", []) if c["name"] == cbn), None)
        venv = next((v for v in (cb or {}).get("venvs", []) if v["name"] == vn), None)
        for rel in (venv or {}).get("pins", []):
            if (cbn, rel) in seen:
                continue
            seen.add((cbn, rel))
            (files if rel in cb.get("requirements", []) else code).append((cb, rel))
    return files, code


def dependency_note(f: dict, coverage: dict, when: str) -> str:
    """Facts only, no model: what it is, who pulled it in, and what is possible."""
    head = [f"# UPDATE NOTE — {f['name']} {f['pinned']} (pulled in{'; BLOCKED' if f.get('blocked') else ''})", "",
            f"Written {when} by `steward/note.py`, from the report's finding. Nothing here touched `main`.", "",
            "## The facts (from the report; no model)", "",
            f"- **Verdict:** {f['verdict']}",
            f"- **Installed in:** `{f['where']}`"]
    head += [f"- {w}" for w in f["why"]]
    head += ["- **Advisories:** " + ", ".join(advisory_links(f["why"]) or ["—"]),
             "- **Sources:** " + ", ".join(f.get("sources") or ["—"]), ""]
    if f.get("blocked"):
        holder = next((m.group(1) for w in f["why"] for m in [re.search(r"BLOCKED: .*?\. (\S+) [\d.]+ \(pinned\)", w)] if m),
                      "its parent")
        head += ["## It cannot move on its own", "",
                 "Upgrading it would break the requirement shown above, so pip would refuse, or the parent would run "
                 "with a version it was never tested on. **No branch is made.**", "",
                 "## The options (Andrew decides)", "",
                 f"1. **Wait for {holder}** to release a version that allows the fix. The steward reads the "
                 "parent's latest release on every run, so this note changes on its own when that happens.",
                 f"2. **Override at our own risk:** force the fixed version under {holder}. It is untested by "
                 f"{holder}'s authors, so the full gate would have to prove it.",
                 f"3. **Move off {holder}:** replace it with something that does not hold the old version.",
                 "", "First, read the advisories above: whether they reach us depends on how we use the package."]
    else:
        files, code = constraint_places(f, coverage)
        moves = f.get("moves") or {}
        head += ["## It can move", "",
                 "Constraint pins, so the venv installs the fixed versions:", ""]
        head += [f"- `{k}=={v}`" for k, v in moves.items()]
        if files:
            head += ["", "Added to: " + ", ".join(f"`{cb['name']}/{rel}`" for cb, rel in files)]
        if code:
            head += ["", "**Needs a code change** (the venv is built by code, not a requirements file), so it goes "
                     "into the next GAN_ecc run's plan: " + ", ".join(f"`{cb['name']}/{rel}`" for cb, rel in code)]
    return "\n".join(head) + "\n"


def append_branch(repo: Path, rel: str, add: list[str], branch: str, message: str) -> str:
    """Commit `add` lines to the end of `rel` on a NEW branch from HEAD; every
    existing byte, line endings included, is kept."""
    if git(repo, "branch", "--list", branch):
        raise RuntimeError(f"branch {branch} already exists")
    head = git(repo, "rev-parse", "HEAD")
    content = git_bytes(repo, "show", f"HEAD:{rel}")
    nl = b"\r\n" if b"\r\n" in content else b"\n"
    if content and not content.endswith(b"\n"):
        content += nl
    content += nl.join(x.encode() for x in add) + nl
    with tempfile.TemporaryDirectory(prefix="steward-index-") as tmp:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / "index"))
        git(repo, "read-tree", head, env=env)
        blob = git_bytes(repo, "hash-object", "-w", "--no-filters", "--stdin", input=content).decode().strip()
        mode = git(repo, "ls-tree", head, "--", rel).split()[0]
        git(repo, "update-index", "--add", "--cacheinfo", f"{mode},{blob},{rel}", env=env)
        tree = git(repo, "write-tree", env=env)
    commit = git_bytes(repo, "commit-tree", tree, "-p", head, input=message.encode()).decode().strip()
    git(repo, "update-ref", f"refs/heads/{branch}", commit, "")
    return commit


def main_dependency(a, f: dict, coverage: dict, base: Path) -> int:
    when = dt.date.today().isoformat()
    note = dependency_note(f, coverage, when)
    if f.get("blocked"):
        if a.branch:
            print(f"{f['name']} is blocked by its parent: no branch is made (see the note)")
    elif a.branch:
        files, _ = constraint_places(f, coverage)
        moves = f.get("moves") or {}
        target = moves.get(f["name"], f.get("latest", ""))
        lines = [f"{k}=={v}   # steward: constraint, pulled in; fixes {f['name']} {f['pinned']} (see steward/notes)"
                 for k, v in moves.items()]
        for cb, rel in files:
            root = (base / cb["root"]).resolve()
            branch = f"steward/{f['name']}-{target}"
            commit = append_branch(root, rel, lines, branch,
                                   f"steward: constraint pins for {f['name']} {f['pinned']} -> {target}\n\n"
                                   + "\n".join(lines) + "\n")
            note += f"\n## The change in {cb['name']}\n\n- Branch `{branch}` at `{commit[:10]}`, {len(lines)} line(s) added to `{rel}`.\n"
            print(f"branch {branch} in {cb['name']} -> {commit[:10]}")
            if a.gate:
                gate_env = dict(os.environ, GAN_CUSTOM_DATABASE=os.environ.get(
                    "GAN_CUSTOM_DATABASE", str((GAN.parent / "custom_Database").resolve())))
                ok, log = run_gate(root, branch, cb, gate_env)
                note += f"\n### Gate: {'PASSED' if ok else 'FAILED'}\n\n```\n{log}\n```\n"
                note += (f"\nTo merge, if Andrew agrees: `git -C {root} merge --no-ff {branch}`\n" if ok
                         else "\n**Do not merge: the gate failed.**\n")
                print(f"gate {'PASSED' if ok else 'FAILED'} in {cb['name']}")
    out = HERE / "notes" / f"{when}-{f['name']}-{f['pinned']}.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text(note, encoding="utf-8")
    print(f"note: {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--report", type=Path, required=True)
    ap.add_argument("--pick", required=True, help="the package name to write a note for")
    ap.add_argument("--codebase", help="which codebase's pin, when several pin it")
    ap.add_argument("--to", help="the version to move to (default: the report's latest)")
    ap.add_argument("--branch", action="store_true")
    ap.add_argument("--gate", action="store_true", help="run the codebase's gate on the branch (new or existing)")
    ap.add_argument("--replace", action="store_true",
                    help="rebuild an existing, unmerged steward branch from HEAD (with --branch)")
    ap.add_argument("--coverage", type=Path, default=HERE / "coverage.toml")
    a = ap.parse_args(argv)
    report = json.loads(a.report.read_text(encoding="utf-8"))
    cands = [f for f in report["findings"] if f["name"] == a.pick and f["kind"] == "library"
             and (not a.codebase or f["codebase"] == a.codebase) and f["verdict"] not in ("current", "drifted")]
    deps = [f for f in report["findings"] if f["name"] == a.pick and f["kind"] == "dependency"]
    if not cands and deps:
        return main_dependency(a, deps[0], tomllib.loads(a.coverage.read_text(encoding="utf-8")), GAN)
    if len(cands) != 1:
        print(f"need exactly one non-current library finding for {a.pick}; found {len(cands)}: "
              f"{[(f['codebase'], f['verdict']) for f in cands]}", file=sys.stderr)
        return 2
    f = cands[0]
    target = a.to or f["latest"]
    coverage = tomllib.loads(a.coverage.read_text(encoding="utf-8"))
    cb = next(c for c in coverage["codebase"] if c["name"] == f["codebase"])
    root = (GAN / cb["root"]).resolve()
    dc = next(((GAN / c["root"]).resolve() for c in coverage["codebase"] if c["name"] == "docs_Chatbot"), None)
    model, label = docs_chatbot_model(dc)
    when = dt.date.today().isoformat()
    note, meta = write_note(f, target, cb, root, detect.Net(), model, label, when)

    branch = f"steward/{f['name']}-{target}"
    exists = bool(git(root, "branch", "--list", branch))
    if a.replace and exists:
        # Only the steward's own, unmerged branch: rebuilt from HEAD, so it carries
        # whatever main has gained since (a fix to the harness itself, say).
        if git(root, "branch", "--list", "--merged", "HEAD", branch):
            print(f"{branch} is already merged; not replacing it", file=sys.stderr); return 2
        git(root, "branch", "-D", branch)
        print(f"removed the old {branch}, to rebuild it from HEAD")
        exists = False
    if a.branch and not exists:
        rel_line = f["where"].split("/", 1)[1]
        rel, _, line = rel_line.rpartition(":")
        if not line.isdigit():
            print(f"the pin's line is not known ({f['where']}); edit by hand", file=sys.stderr); return 2
        commit = pin_branch(root, rel, int(line), f"{f['name']}=={f['pinned']}", f"{f['name']}=={target}", branch,
                            f"steward: {f['name']} {f['pinned']} -> {target}\n\n{'; '.join(f['why'])}\n\n"
                            f"UPDATE NOTE: steward/notes/{when}-{f['name']}-{target}.md\n")
        note += f"\n## The change\n\n- Branch `{branch}` at `{commit[:10]}`, one line: `{rel}:{line}`.\n"
        print(f"branch {branch} -> {commit[:10]} (main and the working folder untouched)")
    elif a.branch:
        print(f"{branch} already exists; pass --replace to rebuild it from HEAD, or --gate alone to re-run its gate",
              file=sys.stderr)
        return 2
    elif exists:
        commit = git(root, "rev-parse", branch)
        note += f"\n## The change\n\n- Branch `{branch}` at `{commit[:10]}` (made earlier).\n"
    gate_ok = None
    if a.gate:
        if not git(root, "branch", "--list", branch):
            print(f"no branch {branch} to gate; pass --branch", file=sys.stderr); return 2
        # The worktree sits in a temp folder, so anything found next to the repo
        # (custom_Database, for the round loop's store) is pointed at here.
        gate_env = dict(os.environ, GAN_CUSTOM_DATABASE=os.environ.get(
            "GAN_CUSTOM_DATABASE", str((GAN.parent / "custom_Database").resolve())))
        gate_ok, log = run_gate(root, branch, cb, gate_env)
        note += (f"\n## Gate: {'PASSED' if gate_ok else 'FAILED'}\n\nThe branch was checked out in a temporary "
                 f"worktree, with fresh venvs from its own pins.\n\n```\n{log}\n```\n")
        print(f"gate {'PASSED' if gate_ok else 'FAILED'}")
    if gate_ok:
        note += f"\nTo merge, if Andrew agrees:\n\n```\ngit -C {root} merge --no-ff {branch}\n```\n"
    elif gate_ok is False:
        note += "\n**Do not merge: the gate failed.** Read the failure above; fix it, then run the gate again.\n"
    elif git(root, "branch", "--list", branch):
        note += "\nThe gate has not run on this branch. Run it with `--gate` before merging.\n"
    out = HERE / "notes" / f"{when}-{f['name']}-{target}.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text(note, encoding="utf-8")
    print(f"note: {out}" + (f"  ({len(meta['flagged'])} unfetched link(s) removed)" if meta["flagged"] else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
