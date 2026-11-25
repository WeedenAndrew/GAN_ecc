"""dart_units.py and ratchet.py's Dart path, without the Dart SDK."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import dart_grade  # noqa: E402
import dart_units  # noqa: E402
import ratchet  # noqa: E402

SRC = """import 'package:feature/feature.dart';
import 'package:test/test.dart';

void main() {
  // test('commented out', () {});
  test('one', () {
    expect(countWords('a'), {'a': 1}, reason: 'a single word');
  });
  test("two", () => expect(countWords("a a"), {"a": 2}));
  test('''three''', () {
    final s = 'has ) and ( and test( inside';
    expect(countWords(s).isNotEmpty, isTrue);
  });
}
"""


def test_units_and_spans():
    assert ratchet.test_units(SRC) == {"one": (6, 8), "two": (9, 9), "three": (10, 13)}


def test_commented_and_string_test_calls_are_ignored():
    assert "commented out" not in dart_units.test_units(SRC)


def test_literals_skip_interpolation():
    src = "void main() { test('x', () { var n = 1; expect(n, 1, reason: 'plain'); print('n is $n'); }); }"
    lits = ratchet.string_literals(src)
    assert "plain" in lits and not any("n is" in l for l in lits)


def test_freeze_and_splice_keep_the_others():
    frozen = ratchet.unit_hashes(SRC)
    out = ratchet.splice(SRC, "two", "test('two', () {\n  expect(countWords('b b'), {'b': 2});\n});")
    assert ratchet.check_freeze({k: v for k, v in frozen.items() if k != "two"}, out) == []
    assert "two" in ratchet.check_freeze(frozen, out)
    assert set(ratchet.test_units(out)) == {"one", "two", "three"}


def test_splice_refuses_a_wrong_replacement():
    for bad in ["test('other', () { expect(1, 1); });",
                "test('two', () { expect(1, 1); }); test('extra', () {});",
                "void helper() {}"]:
        try:
            ratchet.splice(SRC, "two", bad)
        except ValueError:
            continue
        raise AssertionError(f"accepted {bad!r}")


def test_asserts_something():
    assert ratchet.asserts_something("test('t', () { expect(f(), 1); });")
    assert ratchet.asserts_something("test('t', () { fail('no'); });")
    assert not ratchet.asserts_something("test('t', () { f(); });")
    assert not ratchet.asserts_something("test('t', () { // expect(f(), 1);\n });")


def test_unreadable_or_duplicate_files_have_no_units():
    assert ratchet.test_units("void main() { test('x', () { expect(1, 1); ") == {}
    assert ratchet.test_units("void main() { test('x', () {}); test('x', () {}); }") == {}


def test_python_is_untouched():
    py = "import feature\n\ndef test_a():\n    assert feature.f() == 1\n"
    assert ratchet.test_units(py) == {"test_a": (3, 4)}
    assert ratchet.asserts_something("def test_a():\n    assert 1\n")


def test_outcomes_from_a_dart_report(tmp_path):
    import json
    ev = [{"type": "testStart", "test": {"id": 0, "name": "one"}},
          {"type": "testDone", "testID": 0, "result": "success", "hidden": False},
          {"type": "testStart", "test": {"id": 1, "name": "two"}},
          {"type": "error", "testID": 1, "error": "Expected: <2>\n  Actual: <1>", "isFailure": True},
          {"type": "testDone", "testID": 1, "result": "failure", "hidden": False}]
    xml = tmp_path / "report.xml"
    dart_grade.convert([json.dumps(e) for e in ev], xml)
    got = {o.unit: o.kind for o in ratchet.outcomes(str(xml), str(HERE / "specs/wordcount-dart/spec.md"))}
    assert got == {"one": "pass", "two": "behaviour"}


def test_a_dart_load_failure_is_the_whole_module(tmp_path):
    import json
    err = "test/feature_test.dart:9:1: Error: Expected ')' before this."
    ev = [{"type": "testStart", "test": {"id": 0, "name": "loading test/feature_test.dart"}},
          {"type": "error", "testID": 0, "error": err, "isFailure": False},
          {"type": "testDone", "testID": 0, "result": "error", "hidden": False}]
    xml = tmp_path / "report.xml"
    dart_grade.convert([json.dumps(e) for e in ev], xml)
    (o,) = ratchet.outcomes(str(xml), str(HERE / "specs/wordcount-dart/spec.md"))
    assert o.unit == "" and o.kind == "contract-tester" and ratchet.own_code(o)
