#!/usr/bin/env python3
"""anchors.py — the spec's own worked examples, read in one strict form (Quest-Checks).

A spec lists its examples under `## Examples`, one per line, in one of two forms:

    - `<call>` → `<value>`
    - `<call>` raises `<Error>`

(`->` is read as `→`.) `<call>` is a Python expression that calls the Contract's
**Public** names, with literals only: no other names, so the line means the same
thing to everyone who reads it. `<value>` is a Python literal. `<Error>` is a
built-in exception, or an exception the Contract makes public.

Anything else under `## Examples` is refused, naming its line in spec.md: an
example is never skipped because it could not be read. Box 1 of [[Quest-Checks]]
reads and checks the examples; box 2 turns them into a fixed test file and runs it
against the accepted code, the way the loop grades (rounds.py grade()):

    python harness/anchors.py --spec specs/<name>/spec.md --impl specs/<name>/run/impl/feature.py

Exit 0: every anchor passed. Exit 1: an anchor failed (each is named by its spec.md
line and its example, never by pytest's generated comparison). Exit 2: the examples
could not be read, or the anchors could not run. No model is called.
"""
from __future__ import annotations

import argparse
import ast
import builtins
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import target  # noqa: E402  (the spec's own interpreter)
import dart_grade  # noqa: E402  (a `## Language` dart spec)

# Errors a Dart example may name in `raises`, beside the Contract's own Public names.
DART_ERRORS = {"ArgumentError", "StateError", "RangeError", "FormatException", "UnsupportedError",
               "UnimplementedError", "Exception", "Error", "TypeError", "AssertionError",
               "ConcurrentModificationError", "IntegerDivisionByZeroException"}
_DART_WORDS = re.compile(r"(\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*')|\b(true|false|null)\b")


def dart_to_python_literal(text: str) -> str:
    """`true`/`false`/`null` outside strings -> True/False/None, so one strict literal check serves both."""
    return _DART_WORDS.sub(lambda m: m.group(1) or {"true": "True", "false": "False", "null": "None"}[m.group(2)], text)

FORM = "- `<call>` → `<value>`  or  - `<call>` raises `<Error>`"
ARROW_RE = re.compile(r"^\s*[-*]\s+`([^`]+)`\s*(?:→|->)\s*`([^`]*)`\s*$")
RAISES_RE = re.compile(r"^\s*[-*]\s+`([^`]+)`\s+raises\s+`([A-Za-z_]\w*)`\s*$")
PUBLIC_RE = re.compile(r"^\s*[-*]\s*\*\*Public:?\*\*\s*(.+)$", re.M)


class ExampleError(ValueError):
    """A spec whose examples cannot be read; the message names what is wrong."""


@dataclass(frozen=True)
class Example:
    line: int            # its line in spec.md (1-based)
    call: str            # the Python expression
    value: str | None    # the expected literal, as written; None when it raises
    raises: str | None   # the exception name; None when it returns


def section_lines(text: str, name: str) -> list[tuple[int, str]] | None:
    """The lines under `## <name>` with their spec.md line numbers, or None if there is none."""
    lines = text.splitlines()
    start = next((i for i, ln in enumerate(lines) if re.fullmatch(rf"## {re.escape(name)}[ \t]*", ln)), None)
    if start is None:
        return None
    out = []
    for i in range(start + 1, len(lines)):
        if lines[i].startswith("## "):
            break
        out.append((i + 1, lines[i]))
    return out


def public_names(text: str) -> set[str]:
    m = PUBLIC_RE.search(text)
    if not m:
        return set()
    return set(re.findall(r"`([A-Za-z_]\w*)`", m.group(1))) or set(re.findall(r"[A-Za-z_]\w*", m.group(1)))


def _check_call(src: str, public: set[str]) -> str | None:
    try:
        tree = ast.parse(src, mode="eval")
    except SyntaxError:
        return "is not a Python expression"
    if not any(isinstance(n, ast.Call) for n in ast.walk(tree)):
        return "calls nothing"
    for n in ast.walk(tree):
        if isinstance(n, ast.Name) and n.id not in public:
            return (f"uses `{n.id}`, which is not a **Public** name of the Contract "
                    f"({', '.join(sorted(public)) or 'none declared'}); use literals and Public names only")
        if isinstance(n, (ast.Lambda, ast.NamedExpr, ast.Await, ast.Yield, ast.YieldFrom,
                          ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            return "holds code, not a plain call with literals"
    return None


def examples(text: str, dart: bool = False) -> list[Example]:
    """Every example under `## Examples`. Raises ExampleError, naming the first problem.
    With dart=True, values may use true/false/null and `raises` may name a Dart core error."""
    body = section_lines(text, "Examples")
    if body is None:
        raise ExampleError(f"missing ## Examples section: list the worked examples, one per line, as {FORM}")
    convert_literal, core_errors = dart_to_python_literal, DART_ERRORS
    if dart and section_lines(text, "Edit") is not None:
        import adapters
        adapter = adapters.load("dart")
        core_errors = set(adapter.call("literals")["errors"])
        convert_literal = lambda value: adapter.call("literals", text=value)["text"]
    public = public_names(text)
    out: list[Example] = []
    seen: dict[str, Example] = {}
    for num, ln in body:
        if not ln.strip():
            continue
        m, r = ARROW_RE.match(ln), RAISES_RE.match(ln)
        if not (m or r):
            raise ExampleError(f"## Examples line {num} `{ln.strip()[:120]}` is not in the form {FORM}")
        call = (m or r).group(1).strip()
        if dart:
            call = convert_literal(call)
        why = _check_call(call, public)
        if why:
            raise ExampleError(f"## Examples line {num}: `{call}` {why}")
        if m:
            value = m.group(2).strip()
            if dart:
                value = convert_literal(value)
            try:
                ast.literal_eval(value)
            except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
                raise ExampleError(f"## Examples line {num}: the result `{value}` is not a Python literal")
            ex = Example(num, call, value, None)
        else:
            err = r.group(2)
            known = getattr(builtins, err, None)
            if dart and not (err in public or err in core_errors):
                raise ExampleError(f"## Examples line {num}: `{err}` is not a Dart core error or a "
                                   f"**Public** name of the Contract")
            if not dart and not (err in public or (isinstance(known, type) and issubclass(known, BaseException))):
                raise ExampleError(f"## Examples line {num}: `{err}` is not a built-in exception or a "
                                   f"**Public** name of the Contract")
            ex = Example(num, call, None, err)
        key = ast.dump(ast.parse(call, mode="eval"))       # the same call however it is spaced
        if key in seen and (seen[key].value, seen[key].raises) != (ex.value, ex.raises):
            raise ExampleError(f"## Examples line {num}: `{call}` is also on line {seen[key].line} "
                               f"with a different result")
        seen.setdefault(key, ex)
        out.append(ex)
    if not out:
        raise ExampleError(f"## Examples lists nothing: give at least one example, as {FORM}")
    return out


# --- box 2: the anchors as a fixed test file, run against the accepted code ---------------

def render(exs: list[Example], public: set[str], spec_name: str = "spec.md") -> str:
    """The examples as pytest tests, one per example, named by its spec.md line. Written by
    code, from the spec alone. A coroutine is run to its end (the async specs' pattern:
    the event loop is set before the module is imported)."""
    used = set()
    for ex in exs:
        used |= {n.id for n in ast.walk(ast.parse(ex.call, mode="eval")) if isinstance(n, ast.Name)}
        if ex.raises and ex.raises in public:
            used.add(ex.raises)
    out = [f'"""Generated by harness/anchors.py from {spec_name}: the spec\'s own worked examples."""',
           "import asyncio", "import inspect", "", "import pytest", "",
           "LOOP = asyncio.new_event_loop()", "asyncio.set_event_loop(LOOP)", ""]
    if used:
        out.append(f"from feature import {', '.join(sorted(used))}")
    out += ["", "", "def _done(value):", "    return LOOP.run_until_complete(value) if inspect.isawaitable(value) else value", ""]
    for ex in exs:
        said = f"{spec_name} line {ex.line}: {ex.call} " + (f"-> {ex.value}" if ex.raises is None else f"raises {ex.raises}")
        out += ["", f"def test_anchor_line_{ex.line}():"]
        if ex.raises is None:
            out.append(f"    assert _done({ex.call}) == {ex.value}, {said!r}")
        else:
            out += [f"    with pytest.raises({ex.raises}):", f"        _done({ex.call})"]
    return "\n".join(out) + "\n"


@dataclass
class Result:
    total: int = 0
    failed: list[Example] = field(default_factory=list)
    problem: str = ""          # why the anchors could not be read or run; "" when they ran

    @property
    def ok(self) -> bool:
        return not self.problem and not self.failed and self.total > 0


def to_dart(node: ast.AST) -> str:
    """A checked example expression (Python form) as Dart source."""
    if isinstance(node, ast.Expression):
        return to_dart(node.body)
    if isinstance(node, ast.Constant):
        v = node.value
        if isinstance(v, bool):
            return "true" if v else "false"
        if v is None:
            return "null"
        if isinstance(v, str):
            esc = v.replace("\\", "\\\\").replace("'", "\\'").replace("$", "\\$").replace("\n", "\\n")
            return f"'{esc}'"
        return repr(v)
    if isinstance(node, (ast.List, ast.Tuple)):
        return "[" + ", ".join(to_dart(e) for e in node.elts) + "]"
    if isinstance(node, ast.Set):
        return "{" + ", ".join(to_dart(e) for e in node.elts) + "}"
    if isinstance(node, ast.Dict):
        return "{" + ", ".join(f"{to_dart(k)}: {to_dart(v)}" for k, v in zip(node.keys, node.values)) + "}"
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return "-" + to_dart(node.operand)
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{to_dart(node.value)}.{node.attr}"
    if isinstance(node, ast.Call):
        args = [to_dart(a) for a in node.args] + [f"{k.arg}: {to_dart(k.value)}" for k in node.keywords]
        return f"{to_dart(node.func)}({', '.join(args)})"
    raise ExampleError(f"`{ast.unparse(node)}` has no Dart form here")


def render_dart(exs: list[Example], spec_name: str = "spec.md") -> str:
    """The examples as package:test tests, one per example, named `anchor line N`."""
    out = [f"// Generated by harness/anchors.py from {spec_name}: the spec's own worked examples.",
           "import 'package:feature/feature.dart';", "import 'package:test/test.dart';", "", "void main() {"]
    for ex in exs:
        call = to_dart(ast.parse(ex.call, mode="eval"))
        if ex.raises:
            out.append(f"  test('anchor line {ex.line}', () {{ expect(() async => await Future.value({call}), "
                       f"throwsA(isA<{ex.raises}>())); }});")
        else:
            value = to_dart(ast.parse(ex.value, mode="eval"))
            out.append(f"  test('anchor line {ex.line}', () async {{ expect(await Future.value({call}), {value}); }});")
    out.append("}")
    return "\n".join(out) + "\n"


def run_dart(spec: Path, impl: Path, text: str) -> "Result":
    try:
        exs = examples(text, dart=True)
        tests = render_dart(exs, spec.name)
    except ExampleError as exc:
        return Result(problem=str(exc))
    if not impl.is_file():
        return Result(total=len(exs), problem=f"no accepted code at {impl}")
    by_line = {ex.line: ex for ex in exs}
    with tempfile.TemporaryDirectory(prefix="anchors-") as d:
        rdir = Path(d)
        (rdir / "impl").mkdir()
        (rdir / "tests").mkdir()
        shutil.copyfile(impl, rdir / "impl" / "feature.dart")
        (rdir / "tests" / "feature_test.dart").write_text(tests, encoding="utf-8")
        rc = dart_grade.grade(rdir)
        report = rdir / "report.xml"
        if rc != 0 or not report.is_file():
            return Result(total=len(exs), problem="the anchors could not run (dart pub get or dart test failed)")
        cases = list(ET.parse(report).getroot().iter("testcase"))
    seen, failed = set(), []
    for c in cases:
        if c.find("error") is not None and not c.get("classname"):
            return Result(total=len(exs), problem="the accepted code does not compile against the anchors: "
                          + (c.find("error").get("message") or "")[:200])
        m = re.search(r"anchor line (\d+)", c.get("name", ""))
        if not m:
            continue
        seen.add(int(m.group(1)))
        if c.find("failure") is not None or c.find("error") is not None:
            failed.append(by_line[int(m.group(1))])
    failed += [ex for ln, ex in by_line.items() if ln not in seen]
    return Result(total=len(exs), failed=sorted(failed, key=lambda e: e.line))


def runner(spec: Path) -> str:
    """The same runner choice as the loop: plain pytest, or pytest inside `nitric start`.
    No --project is passed: how the tests run depends on the spec alone, never on a
    project's rule 29 exception, and this call does not gate anything."""
    r = subprocess.run([sys.executable, str(HERE / "ifc_check.py"), "--spec", str(spec), "--runner"],
                       capture_output=True, text=True)
    return r.stdout.strip()


def run(spec: Path, impl: Path) -> Result:
    text = spec.read_text(encoding="utf-8")
    if dart_grade.language(spec) == "dart":
        return run_dart(spec, impl, text)
    try:
        exs = examples(text)
    except ExampleError as exc:
        return Result(problem=str(exc))
    if not impl.is_file():
        return Result(total=len(exs), problem=f"no accepted code at {impl}")
    by_line = {ex.line: ex for ex in exs}
    # the spec's own interpreter, as the loop grades (target.grader): the target's venv for a ## Target spec
    in_nitric = runner(spec) == "nitric"
    g = target.grader(spec, nitric=in_nitric)
    if g["problem"]:
        return Result(total=len(exs), problem=g["problem"])
    with tempfile.TemporaryDirectory(prefix="anchors-") as d:
        rdir = Path(d)
        (rdir / "impl").mkdir()
        (rdir / "tests").mkdir()
        shutil.copyfile(impl, rdir / "impl" / "feature.py")
        (rdir / "tests" / "test_anchors.py").write_text(render(exs, public_names(text), spec.name), encoding="utf-8")
        if in_nitric:
            p = subprocess.run([sys.executable, str(HERE / "nitric_pytest.py"), "--run-dir", "."]
                               + (["--python", g["python"]] if g["own"] else []), cwd=rdir,
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
        else:
            env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(rdir / "impl"), str(HERE / "ifc")]))
            p = subprocess.run([g["python"], "-m", "pytest", "tests/", "--junit-xml=report.xml", "-q",
                                "-p", "no:cacheprovider", "--basetemp", str(rdir / ".pytest-tmp")],
                               cwd=rdir, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
        report = rdir / "report.xml"
        if not report.is_file():
            tail = " / ".join((p.stdout + p.stderr).strip().splitlines()[-3:])[:300]
            return Result(total=len(exs), problem=f"the anchors could not run: {tail}")
        cases = list(ET.parse(report).getroot().iter("testcase"))
    seen, failed = set(), []
    for c in cases:
        m = re.search(r"test_anchor_line_(\d+)", c.get("name", ""))
        if not m:
            continue
        seen.add(int(m.group(1)))
        if c.find("failure") is not None or c.find("error") is not None:
            failed.append(by_line[int(m.group(1))])
    failed += [ex for ln, ex in by_line.items() if ln not in seen]      # never collected: it did not pass
    return Result(total=len(exs), failed=sorted(failed, key=lambda e: e.line))


def describe(ex: Example) -> str:
    call = ex.call if len(ex.call) <= 160 else ex.call[:157] + "..."
    return f"line {ex.line}: `{call}` " + (f"raises `{ex.raises}`" if ex.raises else "-> its expected value")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--spec", type=Path, required=True)
    ap.add_argument("--impl", type=Path, required=True)
    a = ap.parse_args(argv)
    try:
        r = run(a.spec, a.impl)
    except OSError as exc:
        r = Result(problem=f"the spec could not be read: {exc}")
    if r.problem:
        print(f"REFUSED: {r.problem}")
        return 2
    for ex in r.failed:
        print(f"ANCHOR FAILED: {describe(ex)}")
    print(f"anchors: {r.total - len(r.failed)} of {r.total} passed")
    return 0 if r.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
