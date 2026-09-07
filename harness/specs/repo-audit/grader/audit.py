#!/usr/bin/env python3
"""Mechanical audit of the auto_Interner repository. Tooling decides.

Standard library only. Verifies structure, secrets, documentation coherence,
and — the part that matters — whether the claims the README makes to a stranger
are actually true.

    python audit.py ../../../../auto_Interner

Exit codes mirror classify.py:  0 pass · 1 behaviour · 2 contract
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

CHECKS: list[tuple[str, bool, str, str]] = []


def record(cid: str, ok: bool, detail: str, kind: str = "") -> None:
    """kind: '' infers behaviour on failure; 'contract' marks unassessable."""
    CHECKS.append((cid, ok, detail, kind or ("pass" if ok else "behaviour")))


def git(repo: Path, *args: str) -> str:
    try:
        r = subprocess.run(["git", "-C", str(repo), *args],
                           capture_output=True, text=True, timeout=60)
        return r.stdout
    except Exception:
        return ""


SECRET = re.compile(r"(?i)(^|/)\.env$|secret|credential|\.key$|\.pem$|service-account")


def audit(repo: Path) -> int:
    if not repo.is_dir():
        print(f"  CONTRACT  no repository at {repo}")
        return 2
    src = repo / "src" / "auto_interner"
    if not (src / "__init__.py").is_file():
        print(f"  CONTRACT  no package at src/auto_interner/")
        return 2

    # Preflight. Grading a >=3.12 package on 3.10 produces import errors that
    # look like failures and are not. Say so before anything else.
    pyproject_early = (repo / "pyproject.toml")
    if pyproject_early.is_file():
        m = re.search(r'requires-python\s*=\s*">=(\d+)\.(\d+)', pyproject_early.read_text(encoding="utf-8"))
        if m and sys.version_info[:2] < (int(m.group(1)), int(m.group(2))):
            print(f"  PREFLIGHT  running {sys.version_info.major}.{sys.version_info.minor}, "
                  f"project needs >={m.group(1)}.{m.group(2)}")
            print("             CLAIMS results will be CONTRACT, not BEHAVIOUR.\n")

    # ---- structure ----------------------------------------------------
    record("S1", True, "src/auto_interner/ package present")

    tests = repo / "tests"
    test_files = list(tests.rglob("test_*.py")) if tests.is_dir() else []
    record("S2", bool(test_files), f"{len(test_files)} test modules")

    stale = [n for n in ("tests/conftest.py", ".__writetest",
                         "finalize.sh", "restructure.sh") if (repo / n).exists()]
    record("S3", not stale, "no stale artifacts" if not stale else f"stale: {', '.join(stale)}")

    gi = (repo / ".gitignore").read_text(encoding="utf-8") if (repo / ".gitignore").is_file() else ""
    missing = [p for p in (".claude", ".venv", ".env") if p not in gi]
    record("S4", not missing, "gitignore covers agent state, venv, secrets"
           if not missing else f"gitignore missing: {', '.join(missing)}")

    docs = repo / "docs"
    root_docs = len(list(docs.glob("*.md"))) if docs.is_dir() else 0
    record("S5", root_docs <= 6, f"{root_docs} md files at docs/ root (max 6)")

    # ---- security -------------------------------------------------------
    tracked = [l for l in git(repo, "ls-files").splitlines() if l]
    leaked = [f for f in tracked if SECRET.search(f) and not f.endswith(".env.example")]
    record("X1", not leaked, "no secret tracked" if not leaked else f"TRACKED: {leaked}")

    ever = git(repo, "log", "--all", "--pretty=format:", "--name-only", "--diff-filter=A")
    hist = sorted({f for f in ever.splitlines()
                   if f and SECRET.search(f) and not f.endswith(".env.example")})
    record("X2", not hist, "no secret in history" if not hist else f"IN HISTORY: {hist}")

    record("X3", ".env.example" in tracked and ".env" not in tracked,
           ".env.example tracked, .env not")

    # ---- claims ---------------------------------------------------------
    readme = (repo / "README.md").read_text(encoding="utf-8") if (repo / "README.md").is_file() else ""

    n_tests = sum(len(re.findall(r"^\s*def test_", f.read_text(encoding="utf-8", errors="ignore"), re.M))
                  for f in test_files)
    claimed = re.search(r"(\d+)\+?\s*tests", readme)
    want = int(claimed.group(1)) if claimed else 0
    record("K1", n_tests >= want, f"README claims {want}+, found {n_tests} test functions")

    pyproject = (repo / "pyproject.toml").read_text(encoding="utf-8") if (repo / "pyproject.toml").is_file() else ""
    deps = re.search(r"^dependencies\s*=\s*\[(.*?)\]", pyproject, re.S | re.M)
    n_deps = len([d for d in re.findall(r'"([^"]+)"', deps.group(1))]) if deps else -1
    record("K2", n_deps == 1, f"{n_deps} runtime dependency (README claims one)")

    # K3/K4 require the tests to RUN, not merely exist. A truthfulness
    # guarantee backed by a skipped test is not a guarantee.
    #
    # But a test that could not be COLLECTED asserted nothing, and reporting
    # that as a failed claim is the exact mistake classify.py was written to
    # prevent: CONTRACT is not BEHAVIOUR, and it counts against nobody.
    def run_tests(path: str, label: str) -> tuple[str, str]:
        """Returns ('pass' | 'behaviour' | 'contract', detail)."""
        if not (repo / path).is_file():
            return "contract", f"{label}: test file missing"
        r = subprocess.run([sys.executable, "-m", "pytest", path, "-q"],
                           cwd=repo, capture_output=True, text=True,
                           env={**__import__("os").environ, "PYTHONPATH": "src"}, timeout=300)
        out = r.stdout + r.stderr
        tail = (r.stdout.strip().splitlines() or ["no output"])[-1][:60]
        if r.returncode == 0:
            return "pass", f"{label}: {tail}"
        # Import/collection error -> nothing ran -> CONTRACT.
        if ("ImportError" in out or "ModuleNotFoundError" in out
                or "error during collection" in out or "errors during collection" in out):
            return "contract", f"{label}: could not collect - {tail}"
        return "behaviour", f"{label}: {tail}"

    k3, d3 = run_tests("tests/unit/test_rewriting.py", "rewrite validator")
    k4, d4 = run_tests("tests/unit/test_assembler.py", "PII boundary")
    record("K3", k3 == "pass", f'"cannot lie about you" - {d3}', k3)
    record("K4", k4 == "pass", f'"contact data never reaches the model" - {d4}', k4)

    pyver = re.search(r'requires-python\s*=\s*"([^"]+)"', pyproject)
    record("K5", bool(pyver), f"requires-python = {pyver.group(1) if pyver else 'ABSENT'}")

    record("K6", "auto-interner" in pyproject and "demo" in readme,
           "demo entry point declared and referenced")

    # ---- documentation ---------------------------------------------------
    roadmap = (repo / "docs" / "roadmap.md")
    rtext = roadmap.read_text(encoding="utf-8") if roadmap.is_file() else ""
    p8_readme = "out of scope" in readme.lower() or "deliberately out of scope" in readme.lower()
    p8_roadmap = "out of scope" in rtext.lower()
    record("D1", p8_readme and p8_roadmap, "README and roadmap agree Phase 8 is cut")

    bad = [w for w in ("remain pending", "not implemented", "planned for phase",
                       "current revision stops") if w in readme.lower()]
    record("D2", not bad, "no unfinished language in README"
           if not bad else f"found: {bad}")

    gif = repo / "docs" / "media" / "demo.gif"
    record("D3", "demo.gif" in readme and gif.is_file(),
           f"GIF referenced: {'demo.gif' in readme} · file exists: {gif.is_file()}")

    # ---- report -----------------------------------------------------------
    label = {"pass": "pass     ", "behaviour": "BEHAVIOUR", "contract": "CONTRACT "}
    section = ""
    for cid, ok, detail, kind in CHECKS:
        if cid[0] != section:
            section = cid[0]
            print({"S": "\nSTRUCTURE", "X": "\nSECURITY", "K": "\nCLAIMS", "D": "\nDOCS"}[section])
        print(f"  {cid}  {label[kind]}  {detail}")

    behaviour = [c for c, ok, _, k in CHECKS if k == "behaviour"]
    contract = [c for c, ok, _, k in CHECKS if k == "contract"]
    print()
    if contract:
        print(f"CONTRACT - {len(contract)} check(s) could not be assessed: {', '.join(contract)}")
        print("  These asserted nothing. They count against nobody - fix the environment,")
        print("  then re-run. Grading is incomplete until they resolve.")
    if behaviour:
        print(f"BEHAVIOUR - {len(behaviour)} of {len(CHECKS)} failed: {', '.join(behaviour)}")
        if "X2" in behaviour:
            print("  X2 is non-recoverable. A secret in history cannot be undone by a later commit.")
    if contract:
        return 2
    if behaviour:
        return 1
    print(f"PASS - all {len(CHECKS)} checks hold.")
    return 0


if __name__ == "__main__":
    raise SystemExit(audit(Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()))
