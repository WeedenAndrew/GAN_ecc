#!/usr/bin/env python3
"""Classify pytest results into the three failure kinds from the design.

Reads a JUnit XML report and separates:

  CONTRACT  - the test could not run at all (import error, wrong name, wrong
              signature). Nothing was asserted. The names don't line up.
  BEHAVIOUR - the test ran and the answer was wrong. Either a real bug, or the
              spec was ambiguous and tester/builder read it differently.
  PASS      - it ran and was right.

The split matters because the remedies are different, and because CONTRACT
failures should not count against anyone. See the vault's Escalation-Flow and
Interface-Contracts notes.
"""

from __future__ import annotations

import re
from pathlib import Path

import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field


@dataclass
class Result:
    passed: list[str] = field(default_factory=list)
    contract: list[tuple[str, str]] = field(default_factory=list)
    behaviour: list[tuple[str, str]] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.passed) + len(self.contract) + len(self.behaviour)


def _first_line(text: str | None) -> str:
    if not text:
        return ""
    for line in text.strip().splitlines():
        line = line.strip()
        if line:
            return line[:160]
    return ""


# Exceptions that mean "the names did not line up", not "the answer was wrong".
CONTRACT_EXCEPTIONS = (
    "ImportError",
    "ModuleNotFoundError",
    "AttributeError",
    "NameError",
    "DartCompileError",   # dart_grade.py: a Dart suite that did not compile
)

# TypeError is ambiguous: it can be a signature mismatch (contract) or a real
# bug inside the function (behaviour). Only these phrasings are signature-shaped.
SIGNATURE_PHRASES = (
    "positional argument",
    "keyword argument",
    "required argument",
    "argument after",
    "takes no arguments",
)


def _is_contract_failure(detail: str) -> bool:
    """Decide whether a pytest <failure> is really a contract problem.

    Necessary because pytest only emits <error> for COLLECTION failures. An
    ImportError raised inside a test body — or a signature mismatch on the call
    — comes through as <failure>, indistinguishable by element type alone.
    Found by running this against real pytest output, not by reading docs.
    """
    head = detail.lstrip()
    exc = head.split(":", 1)[0].strip()

    if exc in CONTRACT_EXCEPTIONS:
        return True
    if exc == "TypeError":
        return any(phrase in detail for phrase in SIGNATURE_PHRASES)
    return False


_DECLARED = re.compile(r"^\s*[-*]\s*\*\*(?:Public|Module|Signature)\:?\*\*\s*(.+)$", re.M)
_MISSING_NAME = re.compile(r"cannot import name ['\"]([^'\"]+)['\"]")
# The other way Python reports a missing module-level name: `feature.X` in a
# test body raises AttributeError, not ImportError. Matched only for a module
# the Contract declares, so an AttributeError on some object inside the
# builder's own code is never mistaken for a name the tester invented.
_MISSING_ATTR = re.compile(r"module ['\"]([^'\"]+)['\"] has no attribute ['\"]([^'\"]+)['\"]")


def declared_names(spec_path: str | None) -> set[str] | None:
    """Names the Contract section actually declares. None if unknown.

    Returning None rather than an empty set matters: "no spec given" and "spec
    declares nothing" lead to different conclusions, and collapsing them would
    let the tool blame an agent on missing information.
    """
    if not spec_path or not Path(spec_path).is_file():
        return None
    text = Path(spec_path).read_text(encoding="utf-8", errors="ignore")
    start = text.find("## Contract")
    if start == -1:
        return None
    end = text.find("\n## ", start + 1)
    section = text[start : end if end != -1 else len(text)]

    names: set[str] = set()
    for value in _DECLARED.findall(section):
        names.update(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", value))
    return names or None


# The start of `why` for a failure raised by the test file's own code. rounds.py
# reads it to pick the rewrite prompt, so it is a constant, not prose to edit.
OWN_CODE = "raised by the test file's own code"

# A call that did not fit its signature: `rnd() got multiple values for keyword
# argument 'round'`. Python 3.13 names the defining module (`test_feature.rnd()`);
# older versions give the bare name.
_CALLED = re.compile(r"(?<![\w.])([A-Za-z_][\w.]*)\(\) (?:got |missing |takes )")
_NOT_DEFINED = re.compile(r"\bname ['\"]([A-Za-z_]\w*)['\"] is not defined")
# pytest ends each traceback entry with `path:line: ...`; the last is where the
# exception was raised.
_LOCATION = re.compile(r"^(\S[^\n]*?\.py):\d+: \w+\s*$", re.M)
# A file that does not parse: pytest's collection error ends with the compiler's
# `E     File "<path>", line N` and then `E   IndentationError: ...`.
_SYNTAX = re.compile(r"^E\s+(SyntaxError|IndentationError|TabError):", re.M)
_SYNTAX_FILE = re.compile(r'^E\s+File "([^"]+)", line \d+', re.M)
_TEST_MODULE = re.compile(r"^(?:test_\w*|\w+_test)$")


def test_file_defs(tests_dir: str | Path | None) -> tuple[set[str], set[str]]:
    """(module names, function and class names) of the test files in tests_dir.
    Empty when the folder is missing or a file does not parse."""
    modules: set[str] = set()
    names: set[str] = set()
    folder = Path(tests_dir) if tests_dir else None
    if not folder or not folder.is_dir():
        return modules, names
    import ast
    for f in sorted(folder.glob("*.py")):
        modules.add(f.stem)
        try:
            tree = ast.parse(f.read_text(encoding="utf-8", errors="ignore"))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.add(node.name)
    return modules, names


def _raised_in_tests(detail: str) -> bool:
    locs = _LOCATION.findall(detail)
    return bool(locs) and "tests" in re.split(r"[\\/]", locs[-1])[:-1]


def own_code_fault(detail: str, declared: set[str] | None,
                   tests: tuple[set[str], set[str]] | None = None) -> str | None:
    """The `why` when the test file's own code raised this contract failure, else None.

    Three cases, and only these, because only these cannot be the builder's:
      - a call to a function the test file defines did not fit that function's
        own signature (the real case, 2026-10-28: the helper `rnd()` was given
        `round` twice). The builder cannot call a function in the test file.
      - the test file used a name it never defined or imported (NameError, last
        frame in tests/). A name the builder fails to export is an ImportError
        or a module AttributeError, which the rules below already handle.
      - the test file itself does not parse (a SyntaxError, IndentationError or
        TabError whose file is in tests/; the real case, 2026-11-13, the first
        pairs_Tracker run). The builder cannot write the test file. Only the
        exception's type goes in the `why`, never the line pytest quotes.
    A wrong attribute on a value is NOT counted: the value may come from the
    code under test, so that stays with the old presumption.
    """
    modules, names = tests or (set(), set())
    m = _CALLED.search(detail)
    if m and "TypeError" in detail:
        mod, _, func = m.group(1).rpartition(".")
        if mod:
            base = mod.rsplit(".", 1)[-1]
            own = base in modules or bool(_TEST_MODULE.match(base))
        else:
            own = func in names and func not in (declared or set())
        if own:
            return (f"{OWN_CODE}: `{func}()` is defined by the test file, "
                    f"and the test called it in a way its own definition does not accept")
    n = _NOT_DEFINED.search(detail)
    if n and "NameError" in detail and _raised_in_tests(detail):
        return f"{OWN_CODE}: it uses `{n.group(1)}`, which the test file never defines or imports"
    s = _SYNTAX.search(detail)
    if s:
        files = _SYNTAX_FILE.findall(detail[:s.start()])
        if files and re.split(r"[\\/]", files[-1])[-2:-1] == ["tests"]:
            return f"{OWN_CODE}: the test file does not parse ({s.group(1)})"
    return None


# dart_grade.py names the side whose file did not compile; nothing else to infer.
_DART_COMPILE = re.compile(r"DartCompileError \((builder|tester)\): (.*)")


def attribute_contract(detail: str, declared: set[str] | None,
                       tests: tuple[set[str], set[str]] | None = None) -> tuple[str, str]:
    """Whose fault is this contract failure?

    classify.py originally reported every contract failure as spec ambiguity.
    The first real run disproved that: the tester imported `normalise_word`,
    a name the Contract never declared and AGENTS.md explicitly forbids
    inventing. That is not a vague spec — that is an agent ignoring a rule it
    was given, and the remedies are opposite.

    `tests` is test_file_defs() of the run's tests folder. Without it, the
    3.13 module prefix still identifies a test-file function.
    """
    d = _DART_COMPILE.match(detail.lstrip())
    if d:
        if d.group(1) == "tester":
            return "tester", f"{OWN_CODE}: the test file does not compile ({d.group(2)})"
        return "builder", f"the implementation does not compile or is missing ({d.group(2)})"
    own = own_code_fault(detail, declared, tests)
    if own:
        return "tester", own
    if declared is None:
        return "spec", "no spec supplied - cannot attribute"

    m = _MISSING_NAME.search(detail)
    if m:
        name = m.group(1)
    else:
        a = _MISSING_ATTR.search(detail)
        if not a or a.group(1) not in declared:
            return "spec", "not a missing-name failure"
        name = a.group(2)

    if name in declared:
        return "builder", f"Contract declares `{name}`; the implementation does not export it"
    return "tester", f"Contract never declares `{name}` - the tester invented it"


def classify(xml_path: str) -> Result:
    """Split every testcase in a JUnit XML report into the three buckets."""
    result = Result()
    tree = ET.parse(xml_path)

    for case in tree.iter("testcase"):
        name = f"{case.get('classname', '')}::{case.get('name', '')}".lstrip(":")

        error = case.find("error")
        failure = case.find("failure")

        if error is not None:
            # Collection-time failure: never reached a single assertion.
            detail = _first_line(error.get("message") or error.text)
            result.contract.append((name, detail))
        elif failure is not None:
            detail = _first_line(failure.get("message") or failure.text)
            if _is_contract_failure(detail):
                result.contract.append((name, detail))
            else:
                result.behaviour.append((name, detail))
        elif case.find("skipped") is not None:
            continue
        else:
            result.passed.append(name)

    return result


def report(result: Result) -> str:
    lines: list[str] = []
    add = lines.append

    add("")
    add("=" * 62)
    add("  RESULT BREAKDOWN")
    add("=" * 62)
    add(f"  passed     {len(result.passed):>3}")
    add(f"  contract   {len(result.contract):>3}   names/signatures did not line up")
    add(f"  behaviour  {len(result.behaviour):>3}   ran, but the answer was wrong")
    add(f"  total      {result.total:>3}")
    add("")

    if result.contract:
        add("-" * 62)
        add("  CONTRACT PROBLEMS — names or signatures did not line up, so")
        add("  nothing was asserted. Whose fault: see CONTRACT ATTRIBUTION")
        add("  (needs the spec). Unattributed ones are presumed spec gaps.")
        add("-" * 62)
        for name, detail in result.contract:
            add(f"    {name}")
            if detail:
                add(f"      {detail}")
        add("")

    if result.behaviour:
        add("-" * 62)
        add("  BEHAVIOUR FAILURES — read each one and decide which it is:")
        add("    (a) a real bug in the implementation")
        add("    (b) the spec was ambiguous and the two sides read it")
        add("        differently — that is a SPEC problem, not a code problem")
        add("-" * 62)
        for name, detail in result.behaviour:
            add(f"    {name}")
            if detail:
                add(f"      {detail}")
        add("")

    add("=" * 62)
    if result.total == 0:
        add("  VERDICT  no tests ran at all — check the tester output")
    elif result.contract and not result.behaviour and not result.passed:
        add("  VERDICT  pure contract failure. Nothing was asserted, so")
        add("           nothing else can be learned yet. Check attribution.")
    elif result.contract:
        add("  VERDICT  mixed. Fix the contract mismatch first, then re-run —")
        add("           behaviour results are unreliable while names mismatch.")
    elif not result.behaviour:
        add("  VERDICT  clean. Spec-only building worked for this feature.")
    else:
        add("  VERDICT  names lined up, behaviour did not. This is the")
        add("           interesting case — go read the failures.")
    add("=" * 62)
    add("")

    return "\n".join(lines)


def attribution_report(xml_path: str, spec_path: str | None) -> str:
    """Extra section printed only when --spec is supplied. Additive by design."""
    declared = declared_names(spec_path)
    if declared is None:
        return ""

    lines = ["", "-" * 62,
             "  CONTRACT ATTRIBUTION - who actually broke the contract",
             "-" * 62,
             f"    Contract declares: {', '.join(sorted(declared))}"]

    # The tests sit beside the report, as rounds.py and quest.sh lay a run out.
    tests = test_file_defs(Path(xml_path).parent / "tests")
    tree = ET.parse(xml_path)
    found = False
    for case in tree.iter("testcase"):
        node = case.find("error")
        if node is None:
            node = case.find("failure")
        if node is None:
            continue
        detail = (node.get("message") or "") + " " + (node.text or "")
        # An <error> is a collection failure: classify() already counts every
        # one as CONTRACT, so attribution must look at it too. Its message is
        # the generic "collection failure"; the name is in the traceback text.
        if node.tag != "error" and not _is_contract_failure(_first_line(detail)):
            continue
        who = node.get("gan-blame")
        if node.tag == "error" and node.get("message") == "CompileError" and who in {"builder", "tester"}:
            why = _first_line(node.text)
        else:
            who, why = attribute_contract(detail, declared, tests)
        if who == "spec":
            continue
        found = True
        name = f"{case.get('classname', '')}::{case.get('name', '')}".lstrip(":")
        lines += [f"", f"    {who.upper()}: {name}", f"      {why}"]
        if who == "tester" and why.startswith(OWN_CODE):
            lines.append("      The test is rewritten from the spec alone.")
            lines.append("      This one SHOULD count against the tester.")
        elif who == "tester":
            lines.append("      AGENTS.md: 'if the Contract does not name it, it does not exist'")
            lines.append("      This one SHOULD count against the tester.")

    if not found:
        lines.append("    No attributable contract failures.")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    # --spec is optional. Without it, output is exactly what it always was.
    if len(argv) not in (2, 3):
        print("usage: classify.py <junit-xml-path> [spec.md]", file=sys.stderr)
        return 2
    spec_path = argv[2] if len(argv) == 3 else None
    try:
        result = classify(argv[1])
    except FileNotFoundError:
        print(f"no report at {argv[1]} — did pytest run?", file=sys.stderr)
        return 2
    except ET.ParseError as exc:
        print(f"could not parse {argv[1]}: {exc}", file=sys.stderr)
        return 2

    print(report(result))
    if spec_path:
        extra = attribution_report(argv[1], spec_path)
        if extra:
            print(extra)
    return 1 if (result.contract or result.behaviour) else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
