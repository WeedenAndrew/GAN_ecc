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


def examples(text: str) -> list[Example]:
    """Every example under `## Examples`. Raises ExampleError, naming the first problem."""
    body = section_lines(text, "Examples")
    if body is None:
        raise ExampleError(f"missing ## Examples section: list the worked examples, one per line, as {FORM}")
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
        why = _check_call(call, public)
        if why:
            raise ExampleError(f"## Examples line {num}: `{call}` {why}")
        if m:
            value = m.group(2).strip()
            try:
                ast.literal_eval(value)
            except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
                raise ExampleError(f"## Examples line {num}: the result `{value}` is not a Python literal")
            ex = Example(num, call, value, None)
        else:
            err = r.group(2)
            known = getattr(builtins, err, None)
            if not (err in public or (isinstance(known, type) and issubclass(known, BaseException))):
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


def runner(spec: Path) -> str:
    """The same runner choice as the loop: plain pytest, or pytest inside `nitric start`.
    No --project is passed: how the tests run depends on the spec alone, never on a
    project's rule 29 exception, and this call does not gate anything."""
    r = subprocess.run([sys.executable, str(HERE / "ifc_check.py"), "--spec", str(spec), "--runner"],
                       capture_output=True, text=True)
    return r.stdout.strip()


def run(spec: Path, impl: Path) -> Result:
    text = spec.read_text(encoding="utf-8")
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
