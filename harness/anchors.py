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
reads and checks the examples; box 2 turns them into a fixed test file.
"""
from __future__ import annotations

import ast
import builtins
import re
from dataclasses import dataclass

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
