"""Grade a Dart spec with `dart test`, and hand classify.py the JUnit it expects.

A spec opts in with a `## Language` section whose first word is `dart`. Every
other spec stays Python and never reaches this file.

Only pure Dart is graded here (package:test, no Flutter widgets): the rules a
game runs on, not its screens. The builder's file is `lib/feature.dart`, imported
as `package:feature/feature.dart`; the tester's file is `test/feature_test.dart`.

The mapping that matters is the compile error. Dart refuses to run a suite that
does not compile, so a missing name surfaces as one load failure instead of a
pytest ImportError. It is rewritten into the shapes classify.py already
understands, so contract blame is decided by the same rules for both languages:
  - the implementation does not compile, or is missing  -> DartCompileError (builder)
  - the tests use a name that does not exist             -> ImportError: cannot import
    name 'X' (the Contract decides: declared -> builder, undeclared -> tester)
  - a call does not fit a signature                       -> TypeError (spec)
  - any other compile error in the test file              -> DartCompileError (tester)

Usage:
  dart_grade.py lang --spec SPEC              prints python or dart
  dart_grade.py ifc --spec SPEC               rule 29 for Dart: Resources must be none
  dart_grade.py grade --run-dir DIR           tests/feature_test.dart + impl/feature.dart -> report.xml
  dart_grade.py convert EVENTS.jsonl OUT.xml  JSON reporter lines -> JUnit (no Dart needed)
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

PUBSPEC = """name: feature
publish_to: none
environment:
  sdk: ^3.5.0
dev_dependencies:
  test: ^1.25.0
"""

_ERROR_LINE = re.compile(r"^(?P<file>[^\n]*?\.dart):\d+:\d+: Error: (?P<msg>.*)$", re.M)
_MISSING = [
    re.compile(r"Method not found: '([A-Za-z_]\w*)'"),
    re.compile(r"Undefined name '([A-Za-z_]\w*)'"),
    re.compile(r"Getter not found: '([A-Za-z_]\w*)'"),
    re.compile(r"Type '([A-Za-z_]\w*)' not found"),
    re.compile(r"The (?:method|getter|setter) '([A-Za-z_]\w*)' isn't defined"),
    re.compile(r"Couldn't find constructor '([A-Za-z_][\w.]*)'"),
]
_SIGNATURE = re.compile(r"(Too (?:few|many) positional arguments|No named parameter|"
                        r"Required named parameter)")
_NO_IMPL = re.compile(r"Error when reading '[^']*lib[\\/]feature\.dart'|Not found: 'package:feature/")


def language(spec: str | Path) -> str:
    text = Path(spec).read_text(encoding="utf-8", errors="ignore")
    m = re.search(r"^## Language[ \t]*\n+\s*`?([A-Za-z]+)", text, re.M)
    return "dart" if m and m.group(1).lower() == "dart" else "python"


def resources_none(spec: str | Path) -> bool:
    text = Path(spec).read_text(encoding="utf-8", errors="ignore")
    m = re.search(r"^## Resources[ \t]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return bool(m) and re.match(r"\s*`?none\b", m.group(1), re.I) is not None


def _part(path: str) -> str:
    """Which side wrote the file a compile error points at: lib, test or other."""
    parts = re.split(r"[\\/]", path)
    if "lib" in parts[:-1] or parts[-1] == "feature.dart":
        return "lib"
    if "test" in parts[:-1] or parts[-1].endswith("_test.dart"):
        return "test"
    return "other"


def compile_message(text: str) -> str:
    """One classify-shaped line for a suite that did not compile."""
    if _NO_IMPL.search(text):
        return "DartCompileError (builder): the implementation is missing or unreadable"
    errors = [(m.group("file"), m.group("msg").strip()) for m in _ERROR_LINE.finditer(text)]
    if not errors:
        first = next((l.strip() for l in text.splitlines() if l.strip()), "no message")
        return f"DartCompileError (tester): the suite did not load: {first}"
    for f, msg in errors:
        if _part(f) == "lib":
            return f"DartCompileError (builder): the implementation does not compile: {msg}"
    for _, msg in errors:
        for rx in _MISSING:
            m = rx.search(msg)
            if m:
                return f"ImportError: cannot import name '{m.group(1).split('.')[0]}' from 'feature' ({msg})"
    for _, msg in errors:
        s = _SIGNATURE.search(msg)
        if s:
            phrase = "keyword argument" if "named" in s.group(1) else "positional argument"
            return f"TypeError: call does not fit the signature ({phrase}): {msg}"
    return f"DartCompileError (tester): the test file does not compile: {errors[0][1]}"


def convert(lines, out_xml: str | Path) -> dict:
    """dart test --reporter json events -> JUnit XML. Returns counts for the log."""
    names, errors, done = {}, {}, {}
    for raw in lines:
        raw = raw.strip()
        if not raw.startswith("{"):
            continue
        try:
            ev = json.loads(raw)
        except json.JSONDecodeError:
            continue
        t = ev.get("type")
        if t == "testStart":
            names[ev["test"]["id"]] = ev["test"].get("name", "")
        elif t == "error":
            errors.setdefault(ev["testID"], []).append(ev)
        elif t == "testDone":
            done[ev["testID"]] = ev
    cases, counts = [], {"passed": 0, "failure": 0, "error": 0}
    for tid, ev in done.items():
        name = names.get(tid, f"test {tid}")
        loading = name.startswith("loading ")
        if ev.get("hidden") and ev.get("result") == "success":
            continue
        if ev.get("skipped"):
            continue
        errs = errors.get(tid, [])
        attrs = f'classname="feature_test" name={quoteattr(name)}'
        if ev.get("result") == "success" and not errs:
            cases.append(f"<testcase {attrs}/>"); counts["passed"] += 1
        elif loading:
            # The whole file failed, like a pytest collection error: no classname,
            # so ratchet.py treats it as the module (unit "") and asks for a whole-file rewrite.
            text = "\n".join(e.get("error", "") for e in errs)
            msg = compile_message(text)
            attrs = 'classname="" name="feature_test"'
            cases.append(f"<testcase {attrs}><error message={quoteattr(msg)}>{escape(text)}</error></testcase>")
            counts["error"] += 1
        else:
            e = errs[0] if errs else {"error": "failed with no message", "isFailure": True}
            first = next((l.strip() for l in e.get("error", "").splitlines() if l.strip()), "no message")
            kind = "AssertionError" if e.get("isFailure") else "DartRuntimeError"
            body = e.get("error", "") + "\n" + e.get("stackTrace", "")
            cases.append(f"<testcase {attrs}><failure message={quoteattr(f'{kind}: {first}')}>"
                         f"{escape(body)}</failure></testcase>")
            counts["failure"] += 1
    total = sum(counts.values())
    Path(out_xml).write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n<testsuites><testsuite name="dart" '
        f'tests="{total}" failures="{counts["failure"]}" errors="{counts["error"]}">\n'
        + "\n".join(cases) + "\n</testsuite></testsuites>\n", encoding="utf-8")
    return counts


def _dart() -> list[str]:
    exe = os.environ.get("DART_BIN") or shutil.which("dart") or shutil.which("dart.bat")
    if not exe:
        raise SystemExit("dart not found on PATH (set DART_BIN). Not graded.")
    return [exe]


def grade(run_dir: str | Path) -> int:
    run = Path(run_dir).resolve()
    pkg = run / "dart_pkg"
    (pkg / "lib").mkdir(parents=True, exist_ok=True)
    (pkg / "test").mkdir(parents=True, exist_ok=True)
    (pkg / "pubspec.yaml").write_text(PUBSPEC, encoding="utf-8")
    impl, tests = run / "impl" / "feature.dart", run / "tests" / "feature_test.dart"
    if impl.is_file():
        shutil.copyfile(impl, pkg / "lib" / "feature.dart")
    shutil.copyfile(tests, pkg / "test" / "feature_test.dart")
    dart = _dart()
    shell = os.name == "nt" and dart[0].lower().endswith(".bat")
    got = subprocess.run(dart + ["pub", "get", "--offline"], cwd=pkg, capture_output=True, text=True, shell=shell)
    if got.returncode != 0:
        got = subprocess.run(dart + ["pub", "get"], cwd=pkg, capture_output=True, text=True, shell=shell)
    if got.returncode != 0:
        print(got.stdout[-2000:], got.stderr[-2000:], sep="\n")
        print("   dart pub get failed. Not graded.", file=sys.stderr)
        return 3
    res = subprocess.run(dart + ["test", "--reporter", "json"], cwd=pkg, capture_output=True,
                         text=True, encoding="utf-8", errors="replace", shell=shell, timeout=900)
    (run / "dart-events.jsonl").write_text(res.stdout, encoding="utf-8")
    counts = convert(res.stdout.splitlines(), run / "report.xml")
    print(f"   dart test: {counts['passed']} passed, {counts['failure']} failed, {counts['error']} did not load")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) >= 3 and argv[0] == "lang" and argv[1] == "--spec":
        print(language(argv[2])); return 0
    if len(argv) >= 3 and argv[0] == "ifc" and argv[1] == "--spec":
        if resources_none(argv[2]):
            print("ok   Dart spec: ## Resources is none (rule 29 holds; no declared infrastructure)")
            return 0
        print("FAIL Dart specs must declare `## Resources` as none: infrastructure from code "
              "is not wired for Dart yet")
        return 1
    if len(argv) >= 3 and argv[0] == "grade" and argv[1] == "--run-dir":
        return grade(argv[2])
    if len(argv) == 3 and argv[0] == "convert":
        print(convert(Path(argv[1]).read_text(encoding="utf-8").splitlines(), argv[2])); return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
