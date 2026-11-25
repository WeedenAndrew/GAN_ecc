#!/usr/bin/env bash
# The Gated Quest on a Dart spec, with canned agents and real `dart test`. No model is called.
# One clean run.sh round on a copy of specs/wordcount-dart (correct code, the stub's tests),
# then: anchors on the correct code (all pass), anchors on the buggy stub code (line 25 fails),
# the mutation score, and quest.sh --dry-run --no-selfcheck --no-publish end to end.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY=""; for c in "$HERE/.venv/Scripts/python.exe" "$HERE/.venv/bin/python" python3 python; do
  [[ -z "$PY" ]] && command -v "$c" >/dev/null 2>&1 && PY="$c"; done
WORK="$(mktemp -d)"; pass=0; fail=0
ok()  { echo "  ok   $1"; pass=$((pass+1)); }
bad() { echo "  FAIL $1"; echo "$2" | tail -15; fail=$((fail+1)); }
cp -r "$HERE/specs/wordcount-dart" "$WORK/spec"; rm -rf "$WORK/spec/run"
GOOD="$HERE/drills/rounds-dart/pass/builder_1.dart"; TESTS="$HERE/specs/wordcount-dart/stub/test_stub.dart"
OUT="$(cd "$HERE" && TESTER_CMD="cat $TESTS" BUILDER_CMD="cat $GOOD" bash run.sh "$WORK/spec" 2>&1)"
grep -Eq 'passed +5' <<<"$OUT" && ok "clean round: 5 passed" || bad "clean round" "$OUT"
A="$("$PY" "$HERE/anchors.py" --spec "$WORK/spec/spec.md" --impl "$WORK/spec/run/impl/feature.dart" 2>&1)"; rc=$?
[[ $rc -eq 0 ]] && grep -q 'anchors: 5 of 5 passed' <<<"$A" && ok "anchors pass on correct code" || bad "anchors on correct code (rc $rc)" "$A"
A="$("$PY" "$HERE/anchors.py" --spec "$WORK/spec/spec.md" --impl "$HERE/specs/wordcount-dart/stub/impl_stub.dart" 2>&1)"; rc=$?
[[ $rc -eq 1 ]] && grep -q 'ANCHOR FAILED: line 25' <<<"$A" && ok "anchors catch the buggy code (line 25)" || bad "anchors on buggy code (rc $rc)" "$A"
M="$("$PY" "$HERE/mutation.py" --spec "$WORK/spec/spec.md" --run-dir "$WORK/spec/run" 2>&1)"; rc=$?
echo "     $(grep -E '^(mutation score|REFUSED)' <<<"$M")"
grep -Eq '^mutation score [0-9.]+: [0-9]+ of [1-9][0-9]* planted' <<<"$M" && [[ $rc -le 1 ]] && ok "mutation score measured" || bad "mutation score (rc $rc)" "$M"
Q="$(cd "$HERE" && bash quest.sh "$WORK/spec" --dry-run --no-selfcheck --no-publish 2>&1)"; rc=$?
echo "$Q" | grep -E '^\s*(2a|2b|3|4) ' | sed 's/^/     /'
grep -q '3 spec anchors' <<<"$Q" && grep -q '4 mutation score' <<<"$Q" && ! grep -q 'FAIL — .*\(anchors\|infra\|verdict\)' <<<"$Q" \
  && ok "quest.sh dry run reaches step 4 (rc $rc)" || bad "quest.sh dry run (rc $rc)" "$Q"
echo "quest dart cases: $pass passed, $fail failed"
[[ $fail -eq 0 ]]
