#!/usr/bin/env bash
# Proves dart_grade.py against the real Dart SDK: four fixture runs, each graded
# by `dart test` and classified. No model is called. Needs `dart` on PATH.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="${PYBIN:-}"
for c in "$HERE/.venv/Scripts/python.exe" "$HERE/.venv/bin/python" python3 python; do
  [[ -z "$PY" ]] && command -v "$c" >/dev/null 2>&1 && PY="$c"
done
SPEC="$HERE/specs/wordcount-dart/spec.md"
IMPL="$HERE/specs/wordcount-dart/stub/impl_stub.dart"
TESTS="$HERE/specs/wordcount-dart/stub/test_stub.dart"
WORK="$(mktemp -d)"; pass=0; fail=0

case_run() {  # case_run <name> <impl-file-or-empty> <tests-file> <expect regex in classify output>
  local d="$WORK/$1"; mkdir -p "$d/impl" "$d/tests"
  [[ -n "$2" ]] && cp "$2" "$d/impl/feature.dart"
  cp "$3" "$d/tests/feature_test.dart"
  "$PY" "$HERE/dart_grade.py" grade --run-dir "$d" >"$d/grade.txt" 2>&1
  out="$("$PY" "$HERE/classify.py" "$d/report.xml" "$SPEC" 2>&1)"
  if grep -Eq "$4" <<<"$out"; then echo "  ok   $1"; pass=$((pass+1))
  else echo "  FAIL $1 (wanted /$4/)"; cat "$d/grade.txt"; echo "$out" | tail -20; fail=$((fail+1)); fi
}

echo "dart: $(dart --version 2>&1 | head -1)"
case_run clean-stub "$IMPL" "$TESTS" "passed +4|4 passed|PASS.*4"
sed 's/countWords/wordCounts/' "$TESTS" > "$WORK/invented.dart"
case_run tester-invents-name "$IMPL" "$WORK/invented.dart" "TESTER"
sed 's/Map<String, int> countWords/Map<String, int> countWordz/' "$IMPL" > "$WORK/renamed.dart"
case_run builder-misses-name "$WORK/renamed.dart" "$TESTS" "BUILDER"
sed 's/return counts;/return counts/' "$IMPL" > "$WORK/broken.dart"
case_run builder-does-not-compile "$WORK/broken.dart" "$TESTS" "BUILDER"
case_run builder-wrote-nothing "" "$TESTS" "BUILDER"
echo "dart grade cases: $pass passed, $fail failed"
[[ $fail -eq 0 ]]
