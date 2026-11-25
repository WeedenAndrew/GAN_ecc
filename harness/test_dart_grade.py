"""dart_grade.py without Dart: canned `dart test --reporter json` events in, verdict out.

The real `dart test` run is proven separately (test-dart-grade.sh, on a machine
with the Dart SDK). These cases pin the mapping that decides blame.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import classify  # noqa: E402
import dart_grade  # noqa: E402

SPEC = HERE / "specs" / "wordcount-dart" / "spec.md"


def events(*tests):
    """tests: (name, result, error or None, is_failure, hidden)"""
    out = []
    for i, (name, result, err, is_failure, hidden) in enumerate(tests):
        out.append(json.dumps({"type": "testStart", "test": {"id": i, "name": name}}))
        if err is not None:
            out.append(json.dumps({"type": "error", "testID": i, "error": err,
                                   "stackTrace": "", "isFailure": is_failure}))
        out.append(json.dumps({"type": "testDone", "testID": i, "result": result,
                               "hidden": hidden, "skipped": False}))
    return out


def grade(tmp_path, lines):
    xml = tmp_path / "report.xml"
    counts = dart_grade.convert(lines, xml)
    return counts, classify.classify(str(xml)), classify.attribution_report(str(xml), str(SPEC))


LOAD = "loading test/feature_test.dart"


def test_pass_and_behaviour(tmp_path):
    lines = events((LOAD, "success", None, False, True),
                   ("repeats are counted", "success", None, False, False),
                   ("case-insensitive", "failure", "Expected: {'the': 3}\n  Actual: {'The': 1}", True, False))
    counts, r, _ = grade(tmp_path, lines)
    assert counts == {"passed": 1, "failure": 1, "error": 0}
    assert (len(r.passed), len(r.behaviour), len(r.contract)) == (1, 1, 0)


def test_runtime_exception_is_behaviour(tmp_path):
    lines = events((LOAD, "success", None, False, True),
                   ("throws", "error", "Bad state: No element", False, False))
    _, r, _ = grade(tmp_path, lines)
    assert (len(r.behaviour), len(r.contract)) == (1, 0)


def test_declared_name_missing_blames_builder(tmp_path):
    err = ("Failed to load \"test/feature_test.dart\":\n"
           "test/feature_test.dart:5:41: Error: Method not found: 'countWords'.\n"
           "  test('x', () => expect(countWords(''), isEmpty));")
    _, r, att = grade(tmp_path, events((LOAD, "error", err, False, False)))
    assert len(r.contract) == 1
    assert "BUILDER" in att and "countWords" in att


def test_undeclared_name_blames_tester(tmp_path):
    err = ("Failed to load \"test/feature_test.dart\":\n"
           "test/feature_test.dart:5:41: Error: Method not found: 'wordCounts'.")
    _, r, att = grade(tmp_path, events((LOAD, "error", err, False, False)))
    assert len(r.contract) == 1
    assert "TESTER" in att and "invented" in att


def test_impl_compile_error_blames_builder(tmp_path):
    err = ("Failed to load \"test/feature_test.dart\":\n"
           "lib/feature.dart:3:20: Error: Expected ';' after this.\n")
    _, r, att = grade(tmp_path, events((LOAD, "error", err, False, False)))
    assert len(r.contract) == 1 and "BUILDER" in att and "does not compile" in att


def test_missing_impl_blames_builder(tmp_path):
    err = ("Failed to load \"test/feature_test.dart\":\n"
           "test/feature_test.dart:1:8: Error: Error when reading 'lib/feature.dart': "
           "The system cannot find the file specified.")
    _, _, att = grade(tmp_path, events((LOAD, "error", err, False, False)))
    assert "BUILDER" in att


def test_test_file_syntax_error_blames_tester_own_code(tmp_path):
    err = ("Failed to load \"test/feature_test.dart\":\n"
           "test/feature_test.dart:9:1: Error: Expected ')' before this.\n")
    _, r, att = grade(tmp_path, events((LOAD, "error", err, False, False)))
    assert len(r.contract) == 1
    assert "TESTER" in att and classify.OWN_CODE in att


def test_signature_mismatch_is_contract_not_blamed(tmp_path):
    err = ("Failed to load \"test/feature_test.dart\":\n"
           "test/feature_test.dart:5:30: Error: Too few positional arguments: 1 required, 0 given.")
    _, r, att = grade(tmp_path, events((LOAD, "error", err, False, False)))
    assert len(r.contract) == 1
    assert "No attributable contract failures" in att


def test_windows_paths(tmp_path):
    err = ("Failed to load \"test\\\\feature_test.dart\":\n"
           "lib\\feature.dart:3:20: Error: Expected ';' after this.\n")
    _, _, att = grade(tmp_path, events((LOAD, "error", err, False, False)))
    assert "BUILDER" in att


def test_language_and_resources():
    assert dart_grade.language(SPEC) == "dart"
    assert dart_grade.language(HERE / "specs" / "wordcount" / "spec.md") == "python"
    assert dart_grade.resources_none(SPEC)
