"""Dart test files, read the way ratchet.py reads Python ones: no Dart SDK needed.

A Dart test file for this loop is one `main()` whose body is a list of
top-level `test('<name>', () { ... });` calls: no `group()`s, every name unique
and written as a plain string literal (the tester is told so). A unit is one
such call, named by its string. That is what the ratchet freezes, hashes and
splices, exactly as it does a Python `def test_x`.

The scanner understands Dart's lexical shape only: comments, strings (single,
double, triple, raw) and bracket depth. It does not parse Dart, so anything it
cannot account for (an unclosed string or bracket) yields no units, the same
way an unparseable Python file does.
"""
from __future__ import annotations

import re

_TEST_CALL = re.compile(r"(?<![\w.$])test\s*\(")


def _scan(src: str):
    """Yield (index, char) for code characters only, plus string spans.

    Returns (code_mask, strings): code_mask[i] is True when src[i] is code;
    strings is a list of (start, end, text, plain) for each literal, where
    plain means no interpolation (`$x` or `${...}`) in a non-raw string.
    Raises ValueError on an unterminated string or comment.
    """
    n, i = len(src), 0
    code = [True] * n
    strings = []
    while i < n:
        c = src[i]
        if src.startswith("//", i):
            j = src.find("\n", i)
            j = n if j == -1 else j
            for k in range(i, j):
                code[k] = False
            i = j
            continue
        if src.startswith("/*", i):
            depth, j = 1, i + 2
            while j < n and depth:
                if src.startswith("/*", j):
                    depth, j = depth + 1, j + 2
                elif src.startswith("*/", j):
                    depth, j = depth - 1, j + 2
                else:
                    j += 1
            if depth:
                raise ValueError("unterminated comment")
            for k in range(i, j):
                code[k] = False
            i = j
            continue
        raw = c in "rR" and i + 1 < n and src[i + 1] in "'\"" and (i == 0 or not (src[i - 1].isalnum() or src[i - 1] in "_$"))
        if c in "'\"" or raw:
            start = i
            if raw:
                i += 1
            q = src[i]
            triple = src.startswith(q * 3, i)
            delim = q * 3 if triple else q
            j = i + len(delim)
            text, plain = [], True
            while True:
                if j >= n:
                    raise ValueError("unterminated string")
                if src.startswith(delim, j):
                    break
                ch = src[j]
                if not triple and ch == "\n":
                    raise ValueError("unterminated string")
                if not raw and ch == "\\" and j + 1 < n:
                    esc = src[j + 1]
                    text.append({"n": "\n", "t": "\t", "r": "\r"}.get(esc, esc))
                    j += 2
                    continue
                if not raw and ch == "$":
                    plain = False
                    if j + 1 < n and src[j + 1] == "{":
                        depth, j = 1, j + 2
                        while j < n and depth:
                            depth += {"{": 1, "}": -1}.get(src[j], 0)
                            j += 1
                        continue
                text.append(ch)
                j += 1
            end = j + len(delim)
            for k in range(start, end):
                code[k] = False
            strings.append((start, end, "".join(text), plain))
            i = end
            continue
        i += 1
    return code, strings


def string_literals(src: str) -> set[str]:
    """Every plain string literal (no interpolation): the Dart twin of ratchet.string_literals."""
    try:
        _, strings = _scan(src)
    except ValueError:
        return set()
    return {t for _, _, t, plain in strings if plain}


def _units_with_offsets(src: str) -> dict[str, tuple[int, int]]:
    code, strings = _scan(src)
    by_start = {s: (e, t, p) for s, e, t, p in strings}
    units: dict[str, tuple[int, int]] = {}
    for m in _TEST_CALL.finditer(src):
        if not code[m.start()]:
            continue
        j = m.end()
        while j < len(src) and src[j].isspace():
            j += 1
        if j not in by_start:
            continue                      # name is not a literal: not a unit we can track
        _, name, plain = by_start[j]
        if not plain:
            continue
        depth, k = 1, m.end()
        while k < len(src) and depth:
            if code[k]:
                depth += {"(": 1, ")": -1}.get(src[k], 0)
            k += 1
        if depth:
            raise ValueError("unclosed test call")
        while k < len(src) and src[k] in " \t":
            k += 1
        if k < len(src) and src[k] == ";":
            k += 1
        if name in units:
            raise ValueError(f"duplicate test name: {name}")
        units[name] = (m.start(), k)
    return units


def _line(src: str, offset: int) -> int:
    return src.count("\n", 0, offset) + 1


def test_units(src: str) -> dict[str, tuple[int, int]]:
    """unit -> (first line, last line), 1-based. {} when the file cannot be read."""
    try:
        units = _units_with_offsets(src)
    except ValueError:
        return {}
    return {u: (_line(src, a), _line(src, b - 1)) for u, (a, b) in units.items()}


def splice(src: str, unit: str, replacement: str) -> str:
    """Replace one test call with `replacement`, which must be exactly one test call of that name."""
    try:
        rep = _units_with_offsets(replacement)
    except ValueError as e:
        raise ValueError(f"the replacement is not one readable test call: {e}")
    if list(rep) != [unit]:
        raise ValueError(f"the replacement must be exactly one test('{unit}', ...) call")
    a, b = rep[unit]
    if replacement[:a].strip() or replacement[b:].strip():
        raise ValueError(f"the replacement must be exactly one test('{unit}', ...) call")
    lines = test_units(src)
    if unit not in lines:
        raise ValueError(f"no test named {unit!r} in the file")
    first, last = lines[unit]
    old = src.splitlines()
    # keep the original indentation of the call's first line
    indent = re.match(r"\s*", old[first - 1]).group(0)
    new = [indent + l if l.strip() else l for l in replacement.strip("\n").splitlines()]
    return "\n".join(old[:first - 1] + new + old[last:]) + "\n"


_CHECKS = re.compile(r"(?<![\w.$])(expect|expectLater|fail)\s*\(")


def asserts_something(replacement: str) -> bool:
    """Does this test check anything: an expect/expectLater, or fail()?"""
    try:
        code, _ = _scan(replacement)
    except ValueError:
        return False
    return any(code[m.start()] for m in _CHECKS.finditer(replacement))


def is_dart(src: str) -> bool:
    """A Dart test file, as opposed to a Python one."""
    return bool(re.search(r"^\s*import\s+['\"](package|dart):", src, re.M)) or "void main(" in src
