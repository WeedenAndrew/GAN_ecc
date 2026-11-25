#!/usr/bin/env python3
"""ratchet.py — the v1 round rules (BUILD-V1.md), as plain functions.

No model and no LangGraph in this file: `rounds.py` drives the rounds and
calls these. Everything that decides what an agent may see lives here, so it
can be tested on its own.

  outcomes()          a JUnit report -> one Outcome per test, classified
  builder_feedback()  what may cross to the builder: names, exception types,
                      and a message only when its author wrote it by hand
  test_units()        the test functions in a test file, with a hash of each
  splice()            replace one test function, leaving every other byte alone
  decide()            PASS / HALT / STALL / CAP / continue
"""
from __future__ import annotations

import ast
import hashlib
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

import classify
import dart_units

CAP = 5          # BUILD-V1.md § Termination: "Cap — 5 rounds."
STALL_AFTER = 2  # "the same behaviour failure survives two consecutive builder rounds"


@dataclass
class Outcome:
    test_id: str      # classname::name, as classify.py prints it
    unit: str         # the function that holds it: "test_x" or "TestK.test_x"; "" = whole module
    kind: str         # pass | behaviour | contract-builder | contract-tester | contract-spec
    exc_type: str     # "" for a pass
    raw: str          # pytest's full message. Memory only: it may hold test values.
    why: str = ""     # attribution text for a contract failure (spec language)


# --- reading a report --------------------------------------------------------

def _unit(classname: str, name: str) -> str:
    """'tests.test_feature' + 'test_p[None]' -> 'test_p'; a class adds 'TestK.'.

    A collection error has an empty classname and the module as its name: the
    whole file failed to import, so the unit is the module ("").
    """
    if not classname:
        return ""
    func = name.split("[", 1)[0]
    parts = classname.split(".")
    if parts and parts[-1][:1].isupper():          # tests.test_feature.TestK
        return f"{parts[-1]}.{func}"
    return func


def exc_type(raw: str) -> str:
    """The exception's type only. pytest omits 'AssertionError:' on some bare
    asserts (seen inside test classes), so 'assert ...' maps to AssertionError."""
    head = raw.lstrip()
    if head.startswith("assert "):
        return "AssertionError"
    m = re.match(r"([A-Za-z_][\w.]*)\s*:", head)
    return m.group(1).rsplit(".", 1)[-1] if m else "Failure"


def outcomes(report_xml: str, spec_path: str) -> list[Outcome]:
    declared = classify.declared_names(spec_path)
    tests = classify.test_file_defs(Path(report_xml).parent / "tests")   # the run's own test files
    out: list[Outcome] = []
    for case in ET.parse(report_xml).iter("testcase"):
        classname, name = case.get("classname", ""), case.get("name", "")
        test_id = f"{classname}::{name}".lstrip(":")
        unit = _unit(classname, name)
        node = case.find("error")
        if node is None:
            node = case.find("failure")
        if node is None:
            if case.find("skipped") is None:
                out.append(Outcome(test_id, unit, "pass", "", ""))
            continue
        raw = (node.get("message") or "") + "\n" + (node.text or "")
        first = classify._first_line(node.get("message") or node.text)
        contract = node.tag == "error" or classify._is_contract_failure(first)
        if not contract:
            out.append(Outcome(test_id, unit, "behaviour", exc_type(first), raw))
            continue
        who, why = classify.attribute_contract(raw, declared, tests)
        etype = exc_type(first) if node.tag != "error" else "ImportError"
        out.append(Outcome(test_id, unit, f"contract-{who}", etype, raw, why))
    return out


def own_code(o: Outcome) -> bool:
    """A tester fault raised by the test file's own code (not an invented name)."""
    return o.kind == "contract-tester" and o.why.startswith(classify.OWN_CODE)


# --- what may cross to the builder ---------------------------------------------

def _dart(source: str) -> bool:
    """A Dart test file or a Dart test call, as opposed to Python (dart_units.py)."""
    if dart_units.is_dart(source):
        return True
    return not re.match(r"\s*(@|async\s+def\s|def\s|class\s)", source) and bool(
        re.search(r"(?<![\w.$])test\s*\(", source))


def string_literals(test_source: str) -> set[str]:
    """Every plain string literal in the test file. An f-string is not one:
    its finished text holds runtime values, so it never qualifies."""
    if _dart(test_source):
        return dart_units.string_literals(test_source)
    found: set[str] = set()
    try:
        tree = ast.parse(test_source)
    except SyntaxError:
        return found
    joined_parts = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            joined_parts.update(id(v) for v in node.values)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in joined_parts:
            found.add(node.value)
    return found


def authored_message(raw: str, literals: set[str]) -> str | None:
    """The assertion message, only if the test's author wrote it by hand.

    harness/AGENTS.md § v1 rule 3: pytest's generated comparison never
    crosses. Mechanically: the message must be an AssertionError's text AND
    appear, exactly, as a plain string literal in the test file. That rejects
    pytest's comparison, an f-string's filled-in values, and any exception
    text the implementation produced.
    """
    head = raw.lstrip()
    if not head.startswith("AssertionError: "):
        return None
    msg = head[len("AssertionError: "):].split("\n", 1)[0].strip()
    if not msg or msg.startswith("assert "):
        return None
    return msg if msg in literals else None


def base_name(test_id: str) -> str:
    """Drop the parametrize id: 'test_ttl[None]' -> 'test_ttl'. That bracket is
    generated from the test's data, the same category as pytest's comparison."""
    return test_id.split("[", 1)[0]


def check_name(o: "Outcome") -> str:
    """The name a check is shown under: its function ('test_x', 'TestK.test_x'),
    or the module for a whole-file failure. Never the parametrize id."""
    return o.unit or base_name(o.test_id)


def builder_feedback(results: list[Outcome], test_source: str) -> list[dict]:
    """One line per failing check, deduplicated, holding only what the budget allows."""
    literals = string_literals(test_source)
    seen, lines = set(), []
    for o in results:
        if o.kind == "behaviour":
            item = (check_name(o), o.exc_type, authored_message(o.raw, literals))
        elif o.kind == "contract-builder":
            item = (check_name(o), o.exc_type, o.why)   # harness text, from the Contract
        else:
            continue
        if item not in seen:
            seen.add(item)
            lines.append({"name": item[0], "type": item[1], "message": item[2]})
    return lines


# --- the freeze ---------------------------------------------------------------------

def test_units(test_source: str) -> dict[str, tuple[int, int]]:
    """unit -> (first line, last line), decorators included, 1-based.

    A file that does not parse has no units. Grading has already reported it
    as one collection error (unit ""), which goes back to the tester as a
    whole-file rewrite, and a whole-file rewrite only happens while nothing is
    frozen (decide() halts otherwise), so the freeze never meets an
    unparseable file it had units from. (2026-11-13: the
    first pairs_Tracker run crashed here instead.)"""
    if _dart(test_source):
        return dart_units.test_units(test_source)
    try:
        tree = ast.parse(test_source)
    except SyntaxError:
        return {}
    units: dict[str, tuple[int, int]] = {}

    def span(n: ast.AST) -> tuple[int, int]:
        first = min([n.lineno] + [d.lineno for d in getattr(n, "decorator_list", [])])
        return first, n.end_lineno

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
            units[node.name] = span(node)
        elif isinstance(node, ast.ClassDef):
            for sub in node.body:
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)) and sub.name.startswith("test"):
                    units[f"{node.name}.{sub.name}"] = span(sub)
    return units


def unit_hashes(test_source: str) -> dict[str, str]:
    lines = test_source.splitlines()
    return {u: hashlib.sha256("\n".join(lines[a - 1:b]).encode()).hexdigest()
            for u, (a, b) in test_units(test_source).items()}


def check_freeze(frozen: dict[str, str], test_source: str) -> list[str]:
    """Frozen units whose source changed or vanished. Must always be []."""
    now = unit_hashes(test_source)
    return [u for u, h in frozen.items() if now.get(u) != h]


def splice(test_source: str, unit: str, replacement: str) -> str:
    """Replace one top-level test function with `replacement`; nothing else moves.

    Only top-level functions are replaced (a class method would need its
    class's indentation). The replacement must define exactly that function.
    """
    if _dart(test_source):
        return dart_units.splice(test_source, unit, replacement)
    if "." in unit:
        raise ValueError(f"cannot replace a method inside a class: {unit}")
    tree = ast.parse(replacement)
    funcs = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    if len(funcs) != 1 or funcs[0].name != unit or len(tree.body) != 1:
        raise ValueError(f"the replacement must be exactly one function named {unit}")
    a, b = test_units(test_source)[unit]
    lines = test_source.splitlines()
    out = lines[:a - 1] + replacement.strip("\n").splitlines() + lines[b:]
    return "\n".join(out) + "\n"


def asserts_something(replacement: str) -> bool:
    """Does this test check anything: an assert, or a pytest.raises? A second
    reading that checks nothing would pass on any code, so it decides nothing."""
    if _dart(replacement):
        return dart_units.asserts_something(replacement)
    try:
        tree = ast.parse(replacement)
    except SyntaxError:
        return False
    for n in ast.walk(tree):
        if isinstance(n, ast.Assert):
            return True
        if isinstance(n, ast.Attribute) and n.attr == "raises" and isinstance(n.value, ast.Name) and n.value.id == "pytest":
            return True
    return False


def reading_verdict(unit: str, results: list[Outcome]) -> str:
    """A second reading's test against the same code: 'replaced' when every case of
    it passed (the original test was wrong), 'confirmed' when one failed on
    behaviour (the code is wrong), 'undecided' otherwise (it could not run)."""
    kinds = {o.kind for o in results if o.unit == unit}
    if kinds == {"pass"}:
        return "replaced"
    if "behaviour" in kinds:
        return "confirmed"
    return "undecided"


# --- deciding ---------------------------------------------------------------------------

def decide(rnd: int, results: list[Outcome], ifc_blocked: bool, frozen_units: set[str],
           streak: dict[str, int]) -> tuple[str, str]:
    """-> (verdict, reason). verdict is PASS, HALT, STALL, CAP or CONTINUE."""
    failing = [o for o in results if o.kind != "pass"]
    if not ifc_blocked and results and not failing:
        return "PASS", f"every test green in round {rnd}"
    if not ifc_blocked and not results:
        return "HALT", "no tests ran at all; check the tester output"
    spec = [o for o in failing if o.kind == "contract-spec"]
    if spec:
        return "HALT", f"spec-fault contract failure: {spec[0].test_id} - a human edits spec.md"
    for o in failing:
        if o.kind == "contract-tester" and (o.unit in frozen_units or o.unit == "" and frozen_units):
            return "HALT", f"tester-fault inside a frozen test: {o.test_id} - a human decides"
        if o.kind == "contract-tester" and "." in o.unit:
            return "HALT", f"tester-fault inside a test class, which the loop cannot rewrite: {o.test_id}"
    stalled = sorted({check_name(o) for o in failing if o.kind == "behaviour" and streak.get(o.test_id, 0) >= STALL_AFTER})
    if stalled:
        return "STALL", f"survived {STALL_AFTER} consecutive builder rounds: {', '.join(stalled)}"
    if rnd >= CAP:
        return "CAP", f"{CAP} rounds without a pass"
    return "CONTINUE", ""


def next_streak(streak: dict[str, int], results: list[Outcome], builder_reran: bool) -> dict[str, int]:
    """Count, per behaviour failure, how many builder rounds in a row it survived."""
    failing = {o.test_id for o in results if o.kind == "behaviour"}
    if not builder_reran:
        return {t: n for t, n in streak.items() if t in failing}
    return {t: streak.get(t, 0) + 1 for t in failing}


# --- what an agent did, from its own log ---------------------------------------------------

_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def codex_actions(stderr: str) -> list[str]:
    """Every command, web search, MCP call and patch the builder's CLI reports.

    `codex exec` prints, on stderr, a line "exec" and then "<command> in <cwd>"
    for each command it runs (openai/codex codex-rs/exec/src/
    event_processor_with_human_output.rs, render_item_started). Codex reads
    files only through commands, so an empty list means it read nothing from
    disk. The builder is told to print code only, so any entry is worth a look.
    """
    lines = [_ANSI.sub("", l).rstrip() for l in stderr.splitlines()]
    out = []
    for i, line in enumerate(lines):
        if line == "exec" and i + 1 < len(lines):
            out.append("exec: " + lines[i + 1][:300])
        elif line.startswith(("web search:", "mcp:")) or line == "apply patch":
            out.append(line[:300])
    return out


def prior_tests(spec_dir: Path, harness: Path) -> list[str]:
    """Test files of EARLIER runs of this spec that are still on disk under the
    harness: evidence folders, drills, stubs. The builder's sandbox can read
    them, and they test the same spec. run/ is not listed: a run wipes it."""
    name = spec_dir.name
    found = []
    for pattern in (f"evidence/{name}-*/**/test_*.py", f"drills/{name}/**/test_*.py",
                    f"evidence/{name}-*/**/*_test.dart", f"drills/{name}/**/*_test.dart"):
        found += [str(p) for p in harness.glob(pattern)]
    found += [str(p) for p in (spec_dir / "stub").glob("test_*.py")]
    found += [str(p) for p in (spec_dir / "stub").glob("test_*.dart")]
    return sorted(found)
