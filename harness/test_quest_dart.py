"""The Gated Quest's Dart pieces without the Dart SDK: anchors rendered, bugs planted.
The real `dart test` runs are in test-quest-dart.sh."""
import ast
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import anchors  # noqa: E402
import dart_mutate  # noqa: E402

SPEC = HERE / "specs" / "wordcount-dart" / "spec.md"
GOOD = (HERE / "drills" / "rounds-dart" / "pass" / "builder_1.dart").read_text()


def test_the_dart_spec_examples_render():
    exs = anchors.examples(SPEC.read_text(encoding="utf-8"), dart=True)
    out = anchors.render_dart(exs)
    assert len(exs) == 5 and out.count("test('anchor line ") == 5
    assert "expect(await Future.value(countWords('a a a')), {'a': 3});" in out


def test_dart_words_only_outside_strings():
    assert anchors.dart_to_python_literal('f("true", true, null)') == 'f("true", True, None)'


def test_to_dart_forms():
    d = lambda s: anchors.to_dart(ast.parse(s, mode="eval"))
    assert d("f(1, n=2)") == "f(1, n: 2)"
    assert d("[True, None, -3]") == "[true, null, -3]"
    assert d("'it\\'s $5'") == "'it\\'s \\$5'"
    assert d("{1, 2}") == "{1, 2}"


def test_raises_names_a_dart_error():
    text = SPEC.read_text(encoding="utf-8").replace(
        '`countWords("...")` → `{}`', '`countWords("...")` → `{}`\n- `countWords("x")` raises `ValueError`')
    try:
        anchors.examples(text, dart=True)
    except anchors.ExampleError as e:
        assert "Dart core error" in str(e)
    else:
        raise AssertionError("a Python-only error was accepted for a Dart spec")


def test_bugs_go_into_code_only():
    src = "int f(int a) { // a < b in a comment\n  final s = 'a < b == c';\n  return a < 3 ? 1 : 0;\n}\n"
    ms = dart_mutate.mutants(src, 80)
    assert ms and all("'a < b == c'" in m["source"] and "// a < b in a comment" in m["source"] for m in ms)
    whats = {m["what"] for m in ms}
    assert "line 3: < became <=" in whats and "line 3: 3 became 4" in whats


def test_bugs_are_spread_and_capped():
    ms = dart_mutate.mutants(GOOD, 5)
    assert len(ms) == 5 and len({m["what"].split(": ", 1)[1] for m in ms}) == 5
