"""Plant single bugs in Dart code and run a Dart suite against each (Quest step 4 for Dart).

The Dart twin of overhead/mutate.py, used by mutation.py for a `## Language` dart spec.
Bugs go only into code, never into strings or comments (dart_units._scan):
a comparison one step off or flipped, == and != swapped, + and - swapped, && and ||
swapped, an integer constant +1, true and false swapped, ++ and -- swapped.

Dart refuses to run code that does not compile, so a planted bug that breaks
compilation (a `<` that was really a generic's bracket, `-` on a String) cannot
be caught or missed: it is dropped and not counted as planted. A suite that hangs
on a bug has caught it, as mutate.py counts a hang.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import dart_grade
import dart_units

TIMEOUT = 60

# (pattern, replacement, label). Order matters only for the round-robin below.
_RULES = [
    (re.compile(r"<=(?!=)"), "<", "<= became <"),
    (re.compile(r">=(?!=)"), ">", ">= became >"),
    (re.compile(r"(?<![<=>!])<(?![<=])"), "<=", "< became <="),
    (re.compile(r"(?<![<=>!=-])>(?![>=])"), ">=", "> became >="),
    (re.compile(r"==(?!=)"), "!=", "== became !="),
    (re.compile(r"!="), "==", "!= became =="),
    (re.compile(r"&&"), "||", "&& became ||"),
    (re.compile(r"\|\|"), "&&", "|| became &&"),
    (re.compile(r"(?<![+])\+(?![+=])"), "-", "+ became -"),
    (re.compile(r"(?<![-])-(?![-=>])"), "+", "- became +"),
    (re.compile(r"\+\+"), "--", "++ became --"),
    (re.compile(r"--"), "++", "-- became ++"),
    (re.compile(r"(?<![\w.$])true(?![\w$])"), "false", "true became false"),
    (re.compile(r"(?<![\w.$])false(?![\w$])"), "true", "false became true"),
]
_INT = re.compile(r"(?<![\w.$])\d+(?![\w.])")


def mutants(src: str, limit: int) -> list[dict]:
    """Up to `limit` single-bug variants of src, spread over the rule kinds."""
    code, _ = dart_units._scan(src)
    def in_code(a: int, b: int) -> bool:
        return all(code[a:b])
    line_of = lambda i: src.count("\n", 0, i) + 1
    by_rule: list[list[dict]] = []
    for rx, rep, label in _RULES:
        found = []
        for m in rx.finditer(src):
            if in_code(m.start(), m.end()):
                found.append({"source": src[:m.start()] + rep + src[m.end():],
                              "what": f"line {line_of(m.start())}: {label}"})
        by_rule.append(found)
    ints = []
    for m in _INT.finditer(src):
        if in_code(m.start(), m.end()):
            n = int(m.group(0))
            ints.append({"source": src[:m.start()] + str(n + 1) + src[m.end():],
                         "what": f"line {line_of(m.start())}: {n} became {n + 1}"})
    by_rule.append(ints)
    out, i = [], 0
    while len(out) < limit and any(i < len(r) for r in by_rule):
        for r in by_rule:
            if i < len(r) and len(out) < limit:
                out.append(r[i])
        i += 1
    return out


def _run(pkg: Path, dart: list[str], shell: bool) -> tuple[str, dict]:
    """One `dart test` of the package: ('ok' | 'load' | 'hang', {test name: passed})."""
    try:
        r = subprocess.run(dart + ["test", "--reporter", "json"], cwd=pkg, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", shell=shell, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        return "hang", {}
    names, done, load_failed = {}, {}, False
    for line in r.stdout.splitlines():
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "testStart":
            names[ev["test"]["id"]] = ev["test"].get("name", "")
        elif ev.get("type") == "testDone":
            name = names.get(ev["testID"], "")
            if name.startswith("loading "):
                load_failed |= ev.get("result") != "success"
            elif not ev.get("hidden") and not ev.get("skipped"):
                done[name] = ev.get("result") == "success"
    return ("load" if load_failed else "ok"), done


def kills(suite: str, original: str, sources: list[str]) -> dict:
    """Run the suite on the original, then on each mutant.

    Returns {"tests", "wrong_tests", "kills": [True/False/None per mutant]}: None means
    the mutant did not compile, so it is not counted. Tests that fail on the original are
    wrong tests and are left out, as mutate.py does."""
    dart = dart_grade._dart()
    shell = os.name == "nt" and dart[0].lower().endswith(".bat")
    with tempfile.TemporaryDirectory(prefix="dart-mutants-") as d:
        pkg = Path(d) / "pkg"
        (pkg / "lib").mkdir(parents=True)
        (pkg / "test").mkdir()
        (pkg / "pubspec.yaml").write_text(dart_grade.PUBSPEC, encoding="utf-8")
        (pkg / "test" / "feature_test.dart").write_text(suite, encoding="utf-8")
        lib = pkg / "lib" / "feature.dart"
        lib.write_text(original, encoding="utf-8")
        got = subprocess.run(dart + ["pub", "get", "--offline"], cwd=pkg, capture_output=True, text=True, shell=shell)
        if got.returncode != 0:
            got = subprocess.run(dart + ["pub", "get"], cwd=pkg, capture_output=True, text=True, shell=shell)
        if got.returncode != 0:
            raise RuntimeError("dart pub get failed: " + (got.stdout + got.stderr).strip()[-300:])
        status, base = _run(pkg, dart, shell)
        if status != "ok":
            raise RuntimeError("the tester's tests do not run against the accepted code")
        good = {n for n, ok in base.items() if ok}
        result = {"tests": len(base), "wrong_tests": len(base) - len(good), "kills": []}
        for src in sources:
            lib.write_text(src, encoding="utf-8")
            status, res = _run(pkg, dart, shell)
            if status == "hang":
                result["kills"].append(True)
            elif status == "load":
                result["kills"].append(None)
            else:
                result["kills"].append(any(not res.get(n, False) for n in good))
        return result
