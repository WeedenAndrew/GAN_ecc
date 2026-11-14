"""mutate.py — Lottery-Ticket's bug-planter and mutation score. Standard library only.

A mutant is the known-good module with exactly ONE small planted bug:

    a < b    ->  a <= b          (and the other comparisons, one step each)
    a + b    ->  a - b           (and - * // % swapped the same way)
    x and y  ->  x or y          (and back)
    not x    ->  x
    n        ->  n + 1           (an integer literal; 0 and 1 included)
    True     ->  False           (and back)
    return x ->  return None     (a return with a value)

A test suite "kills" a mutant if at least one of its tests fails (or the run
hangs past the timeout) against it. Tests that already fail against the
original code are wrong tests: they are counted and left out first, or a
suite with one wrong test would seem to catch every bug. A suite's mutation score is mutants killed
out of mutants planted, leaving out the mutants that NO suite in the
comparison kills: those may behave exactly like the original, so no test
could tell them apart, and they are reported, not counted.
"""
from __future__ import annotations

import ast
import copy
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CMP_NEXT = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt,
            ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.Is: ast.IsNot, ast.IsNot: ast.Is,
            ast.In: ast.NotIn, ast.NotIn: ast.In}
BIN_NEXT = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.FloorDiv, ast.FloorDiv: ast.Mult,
            ast.Div: ast.Mult, ast.Mod: ast.FloorDiv, ast.BitAnd: ast.BitOr, ast.BitOr: ast.BitAnd,
            ast.LShift: ast.RShift, ast.RShift: ast.LShift}


def _sites(tree: ast.AST) -> list[tuple[int, str]]:
    """Every place one mutation can go, as (index of the node in ast.walk order, kind)."""
    out = []
    for i, n in enumerate(ast.walk(tree)):
        if isinstance(n, ast.Compare) and type(n.ops[0]) in CMP_NEXT:
            out.append((i, "compare"))
        elif isinstance(n, ast.BinOp) and type(n.op) in BIN_NEXT:
            out.append((i, "binop"))
        elif isinstance(n, ast.BoolOp):
            out.append((i, "boolop"))
        elif isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Not):
            out.append((i, "not"))
        elif isinstance(n, ast.Constant) and type(n.value) is bool:
            out.append((i, "bool"))
        elif isinstance(n, ast.Constant) and type(n.value) is int:
            out.append((i, "int"))
        elif isinstance(n, ast.Return) and n.value is not None and not (
                isinstance(n.value, ast.Constant) and n.value.value is None):
            out.append((i, "return"))
    return out


def _mutate(tree: ast.AST, index: int, kind: str) -> tuple[ast.AST, str]:
    t = copy.deepcopy(tree)
    node = list(ast.walk(t))[index]
    line = getattr(node, "lineno", "?")
    if kind == "compare":
        old = type(node.ops[0]); node.ops[0] = CMP_NEXT[old]()
        what = f"{old.__name__} -> {CMP_NEXT[old].__name__}"
    elif kind == "binop":
        old = type(node.op); node.op = BIN_NEXT[old]()
        what = f"{old.__name__} -> {BIN_NEXT[old].__name__}"
    elif kind == "boolop":
        new = ast.Or if isinstance(node.op, ast.And) else ast.And
        what = f"{type(node.op).__name__} -> {new.__name__}"; node.op = new()
    elif kind == "not":
        # replace `not x` by `x`: find the parent and swap the child
        for parent in ast.walk(t):
            for field, value in ast.iter_fields(parent):
                if value is node:
                    setattr(parent, field, node.operand)
                elif isinstance(value, list) and node in value:
                    value[value.index(node)] = node.operand
        what = "not x -> x"
    elif kind == "bool":
        what = f"{node.value} -> {not node.value}"; node.value = not node.value
    elif kind == "int":
        what = f"{node.value} -> {node.value + 1}"; node.value = node.value + 1
    elif kind == "return":
        node.value = ast.Constant(None); what = "return x -> return None"
    else:
        raise ValueError(kind)
    return ast.fix_missing_locations(t), f"line {line}: {what}"


def mutants(source: str, limit: int = 80) -> list[dict]:
    """Up to `limit` mutants, spread evenly across the module's mutation sites,
    in a fixed order (the same source always gives the same mutants)."""
    tree = ast.parse(source)
    sites = _sites(tree)
    if len(sites) > limit:
        step = len(sites) / limit
        sites = [sites[int(k * step)] for k in range(limit)]
    out = []
    for n, (index, kind) in enumerate(sites):
        t, what = _mutate(tree, index, kind)
        try:
            code = ast.unparse(t)
        except Exception:  # noqa: BLE001 - a mutation ast.unparse cannot write is skipped
            continue
        if code == ast.unparse(tree):
            continue
        out.append({"id": f"m{n:03d}", "what": what, "source": code})
    return out


def _failing(d: Path, timeout: int, python: str | None = None) -> tuple[list[str], int]:
    """The tests that fail against whatever feature.py is in `d`, by node id, and how many ran."""
    import xml.etree.ElementTree as ET
    rep = d / "original.xml"
    subprocess.run([python or sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--junitxml", str(rep),
                    "test_feature.py"], cwd=d, capture_output=True, timeout=timeout * 4,
                   env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    if not rep.is_file():
        return [], 0
    bad, n = [], 0
    for case in ET.parse(rep).getroot().iter("testcase"):
        n += 1
        if any(c.tag in ("failure", "error", "skipped") for c in case):
            cls = case.get("classname", "")
            mod = cls.split(".")[0] + ".py" if cls else "test_feature.py"
            rest = ".".join(cls.split(".")[1:])
            bad.append(f"{mod}::{rest + '::' if rest else ''}{case.get('name')}")
    return bad, n


def kills(tests: str, original: str, mutant_sources: list[str], timeout: int = 30, workers: int = 6,
          python: str | None = None) -> dict:
    """Which mutants this test suite catches. A test that already fails against
    the ORIGINAL is a wrong test: it would fail against every mutant too, so it
    is left out (deselected) and counted instead. -> {"kills": [bool per mutant],
    "wrong_tests": n, "tests": n}. `python` is the interpreter that runs the tests
    (mutation.py gives the spec's own, target.grader); None is this one."""
    python = python or sys.executable
    from concurrent.futures import ThreadPoolExecutor
    base = Path(tempfile.mkdtemp(prefix="gan-mutants-"))
    try:
        (base / "test_feature.py").write_text(tests, encoding="utf-8")
        (base / "feature.py").write_text(original, encoding="utf-8")
        wrong, ran = _failing(base, timeout, python)
        desel = [x for w in wrong for x in ("--deselect", w)]
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")

        def one(k_src):
            k, src = k_src
            d = base / f"m{k}"
            d.mkdir()
            (d / "test_feature.py").write_text(tests, encoding="utf-8")
            (d / "feature.py").write_text(src, encoding="utf-8")
            try:
                p = subprocess.run([python, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", *desel,
                                    "test_feature.py"], cwd=d, capture_output=True, timeout=timeout, env=env)
                return p.returncode not in (0, 5)       # 5: every test deselected or none collected
            except subprocess.TimeoutExpired:
                return True                               # a planted bug that hangs the code is a caught bug

        if ran - len(wrong) <= 0:
            return {"kills": [False] * len(mutant_sources), "wrong_tests": len(wrong), "tests": ran}
        with ThreadPoolExecutor(max_workers=workers) as ex:
            ks = list(ex.map(one, enumerate(mutant_sources)))
        return {"kills": ks, "wrong_tests": len(wrong), "tests": ran}
    finally:
        shutil.rmtree(base, ignore_errors=True)


def passes(tests: str, original: str, codes: list[str], timeout: int = 60, workers: int = 6) -> list[bool]:
    """Does each of `codes` pass this test suite? The suite's wrong tests (those
    that fail against the known-good ORIGINAL) are found once and left out, as
    in kills(). Faster than kills() for grading code: no mutants."""
    return [not k for k in kills(tests, original, codes, timeout=timeout, workers=workers)["kills"]]


def score(table: dict[str, list[bool]]) -> tuple[dict[str, dict], list[int]]:
    """table: suite name -> kills per mutant. -> (per suite: killed, counted, score),
    and the indexes of mutants no suite killed (left out of every denominator)."""
    n = len(next(iter(table.values()), []))
    unkilled = [i for i in range(n) if not any(k[i] for k in table.values())]
    counted = n - len(unkilled)
    out = {}
    for name, ks in table.items():
        killed = sum(1 for i, k in enumerate(ks) if k and i not in unkilled)
        out[name] = {"killed": killed, "counted": counted, "score": killed / counted if counted else 0.0}
    return out, unkilled
