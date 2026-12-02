#!/usr/bin/env bash
# quest.sh — the Gated Quest: push a run only if it earned it.
#
#   ./quest.sh specs/<name>                  check the latest run, push on pass
#   ./quest.sh specs/<name> --dry-run        check, show what would be pushed
#   ./quest.sh --run-dir DIR --spec FILE --dry-run --no-selfcheck --no-publish
#                                           judge an arbitrary graded run dir on
#                                           its verdict alone (used by drill.sh;
#                                           both flags refuse to run without
#                                           --dry-run)
#
# Steps, all hard stops. Anything missing is a failure, never a pass.
#   1  harness self-check  guard suite passes; wordcount stub is exactly 4/1/2
#   2a infra gate          rule 29: spec has ## Resources; build declares exactly
#                          those, and makes no infrastructure by hand (ifc_check.py)
#   2b run verdict         report.xml exists, has tests, classify.py says clean
#   3  spec anchors        the spec's ## Examples, run as fixed tests on the code (anchors.py)
#   4  mutation score      planted bugs the tester's tests must catch, at or above the bar (mutation.py)
#   5  publish             evidence -> commit on quest/<spec>-<stamp> -> push
#
# Where it pushes: a branch, never main. main and the working tree are never
# touched — the commit is built in a temporary index. A human merges. That is
# the last grader, and 24-Project-Index's rule survives in that form.
#
# Step 3 grades the code against the spec's own examples, which neither agent
# wrote. Step 4 grades the tests: bugs planted in the code must be caught.
set -uo pipefail
# PowerShell's `bash` is WSL: it hands /mnt/c/... paths to Windows python, which
# cannot open them. Stop with the right command instead of a confusing error.
if grep -qi microsoft /proc/version 2>/dev/null; then
  echo "This is WSL (PowerShell's \`bash\`), not Git Bash. From PowerShell run:" >&2
  echo "  & \"C:\\Program Files\\Git\\bin\\bash.exe\" harness/$(basename "$0") ${*}" >&2
  exit 2
fi

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"

runnable() { [[ -x "$1" ]] && "$1" -c "import sys" >/dev/null 2>&1; }
if runnable "$HERE/.venv/Scripts/python.exe"; then PYBIN="$HERE/.venv/Scripts/python.exe"
elif runnable "$HERE/.venv/bin/python"; then PYBIN="$HERE/.venv/bin/python"
else PYBIN="$(command -v python3 || command -v python)"; fi
PYBIN="${PYBIN_OVERRIDE:-$PYBIN}"

SPEC_DIR=""; RUN_DIR=""; SPEC=""; DRY=0; SELFCHECK=1; PUBLISH=1
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) DRY=1 ;;
    --no-selfcheck) SELFCHECK=0 ;;
    --no-publish) PUBLISH=0 ;;
    --run-dir) RUN_DIR="$2"; shift ;;
    --spec) SPEC="$2"; shift ;;
    -*) echo "unknown option $1" >&2; exit 2 ;;
    *) SPEC_DIR="$1" ;;
  esac
  shift
done

say()  { printf '  %-22s %s\n' "$1" "$2"; }
fail() { say "$1" "FAIL — $2"; echo; echo "QUEST: BLOCKED. Nothing was committed or pushed."; exit 1; }

if [[ ( $SELFCHECK -eq 0 || $PUBLISH -eq 0 ) && $DRY -eq 0 ]]; then
  echo "--no-selfcheck and --no-publish are only allowed with --dry-run" >&2; exit 2
fi
if [[ -n "$SPEC_DIR" ]]; then
  SPEC_DIR="$(cd "$SPEC_DIR" 2>/dev/null && pwd)" || { echo "no such spec dir" >&2; exit 2; }
  RUN_DIR="$SPEC_DIR/run"; SPEC="$SPEC_DIR/spec.md"
fi
[[ -n "$RUN_DIR" && -n "$SPEC" ]] || { echo "usage: quest.sh specs/<name> [--dry-run]" >&2; exit 2; }

echo "== gated quest: $(basename "$(dirname "$SPEC")") $( [[ $DRY -eq 1 ]] && echo '(dry run)')"
ADAPTER_CHECK="$("$PYBIN" "$HERE/adapter_grade.py" quest "$SPEC" "$RUN_DIR" 2>&1)" \
  || fail "0 preflight" "$ADAPTER_CHECK"
# A `## Language` dart spec is graded as pure Dart (dart_grade.py); every other spec is Python.
LANGUAGE="$("$PYBIN" "$HERE/dart_grade.py" lang --spec "$SPEC" 2>/dev/null)"; LANGUAGE="${LANGUAGE%$'\r'}"
if [[ "$LANGUAGE" == dart ]]; then IMPL_FILE=feature.dart; TEST_FILE=feature_test.dart
else IMPL_FILE=feature.py; TEST_FILE=test_feature.py; fi

# --- 0 preflight: say what is missing instead of failing somewhere later ----
# PowerShell's `bash` is usually WSL, which does not see Windows node, python
# or the harness venv. Run from Git Bash: & "C:\Program Files\Git\bin\bash.exe"
HINT="run from Git Bash, not PowerShell's bash (that one is usually WSL)"
[[ -n "$PYBIN" ]] && "$PYBIN" -c "import sys" >/dev/null 2>&1 || fail "0 preflight" "no working python ($HINT)"
# A spec with a ## Target needs a current steward plan, made before it was written (target.py).
TCHK="$("$PYBIN" "$HERE/target.py" --spec "$SPEC" 2>&1)" || fail "0 preflight" "$TCHK"
if [[ $SELFCHECK -eq 1 ]]; then
  command -v node >/dev/null 2>&1 || fail "0 preflight" "node not found on PATH ($HINT)"
  "$PYBIN" -c "import pytest" >/dev/null 2>&1 || fail "0 preflight" "pytest not importable by $PYBIN ($HINT)"
fi
say "0 preflight" "python $("$PYBIN" -c 'import platform; print(platform.python_version())'), node $( command -v node >/dev/null 2>&1 && node --version || echo 'n/a (dry run)')"

# --- 1 harness self-check ---------------------------------------------------
if [[ $SELFCHECK -eq 1 ]]; then
  GUARD_OUT="$(node --test "$REPO/scripts/scope-guard.test.js" 2>&1)" \
    || fail "1 guard suite" "scripts/scope-guard.test.js does not pass: $(printf '%s\n' "$GUARD_OUT" | grep -m1 -E '^not ok|Error|error' || printf '%s\n' "$GUARD_OUT" | tail -1)"
  say "1 guard suite" "pass"
  STUB_TMP="$(mktemp -d)"; cp -r "$HERE/specs/wordcount" "$STUB_TMP/"
  STUB_OUT="$(cd "$HERE" && bash run.sh "$STUB_TMP/wordcount" --stub 2>&1)"; rm -rf "$STUB_TMP"
  counts="$(printf '%s\n' "$STUB_OUT" | awk '($1=="passed"||$1=="contract"||$1=="behaviour") && $2~/^[0-9]+$/ {printf "%s/", $2}')"
  [[ "$counts" == "4/1/2/" ]] || fail "1 stub baseline" "wordcount stub gave ${counts:-nothing}, expected 4/1/2/"
  say "1 stub baseline" "4/1/2"
  IFC_T="$("$PYBIN" -m pytest "$HERE/test_ifc_check.py" -q -p no:cacheprovider 2>&1)" \
    || fail "1 infra gate tests" "harness/test_ifc_check.py does not pass: $(printf '%s\n' "$IFC_T" | tail -1)"
  say "1 infra gate tests" "$(printf '%s\n' "$IFC_T" | tail -1 | sed 's/ in .*//')"
  if [[ "$LANGUAGE" == dart ]]; then
    command -v dart >/dev/null 2>&1 || fail "1 dart stub baseline" "dart not found on PATH"
    STUB_TMP="$(mktemp -d)"; cp -r "$HERE/specs/wordcount-dart" "$STUB_TMP/"
    STUB_OUT="$(cd "$HERE" && bash run.sh "$STUB_TMP/wordcount-dart" --stub 2>&1)"; rm -rf "$STUB_TMP"
    counts="$(printf '%s\n' "$STUB_OUT" | awk '($1=="passed"||$1=="contract"||$1=="behaviour") && $2~/^[0-9]+$/ {printf "%s/", $2}')"
    [[ "$counts" == "4/0/1/" ]] || fail "1 dart stub baseline" "wordcount-dart stub gave ${counts:-nothing}, expected 4/0/1/"
    say "1 dart stub baseline" "4/0/1"
  fi
else
  say "1 self-check" "skipped (dry run only)"
fi

# --- 2a infra gate (rule 29) -------------------------------------------------
[[ -f "$SPEC" ]] || fail "2a infra gate" "no spec at $SPEC"
# The project is the codebase the spec's ## Target names (target.py --root prints its folder,
# or nothing). Its AGENTS.md may hold a rule 29 exception block, which ifc_check.py reads.
# A spec without ## Target builds inside GAN_ecc: no project, and the gate is as strict as ever.
PROJECT="$("$PYBIN" "$HERE/target.py" --spec "$SPEC" --root 2>/dev/null)"; PROJECT="${PROJECT%$'\r'}"
IFC_PROJECT=(); [[ -n "$PROJECT" ]] && IFC_PROJECT=(--project "$PROJECT")
if [[ "$LANGUAGE" == dart ]]; then
  IFC="$("$PYBIN" "$HERE/dart_grade.py" ifc --spec "$SPEC" 2>&1)"; IFC_RC=$?
else
  IFC="$("$PYBIN" "$HERE/ifc_check.py" --spec "$SPEC" --run-dir "$RUN_DIR" ${IFC_PROJECT[@]+"${IFC_PROJECT[@]}"} 2>&1)"; IFC_RC=$?
fi
[[ $IFC_RC -eq 0 ]] || fail "2a infra gate" "$(printf '%s\n' "$IFC" | head -1 | sed 's/^IFC: //'); $(printf '%s\n' "$IFC" | sed -n 's/^BUILDER: //p' | paste -sd';' -)"
say "2a infra gate" "$(printf '%s\n' "$IFC" | sed 's/^IFC: //')"

# --- 2b run verdict ---------------------------------------------------------
[[ -f "$RUN_DIR/report.xml" ]] || fail "2b run verdict" "no report.xml — the run never reached grading"
CLS="$("$PYBIN" "$HERE/classify.py" "$RUN_DIR/report.xml" "$SPEC" 2>&1)"; CLS_RC=$?
read -r P C B < <(printf '%s\n' "$CLS" | awk '$2!~/^[0-9]+$/{next} $1=="passed"{p=$2} $1=="contract"{c=$2} $1=="behaviour"{b=$2} END{print p+0, c+0, b+0}')
[[ $((P + C + B)) -gt 0 ]] || fail "2b run verdict" "report contains no tests"
[[ $CLS_RC -eq 0 ]] || fail "2b run verdict" "passed $P / contract $C / behaviour $B"
say "2b run verdict" "clean ($P passed)"

# --- 3 spec anchors (Quest-Checks box 2) -------------------------------------
ANC="$("$PYBIN" "$HERE/anchors.py" --spec "$SPEC" --impl "$RUN_DIR/impl/$IMPL_FILE" 2>&1)"; ANC_RC=$?
[[ $ANC_RC -eq 0 ]] || fail "3 spec anchors" "$(printf '%s\n' "$ANC" | grep -E '^(REFUSED|ANCHOR FAILED): ' | sed -E 's/^(REFUSED|ANCHOR FAILED): //' | paste -sd';' -)$( [[ $ANC_RC -eq 1 ]] && printf ' (%s)' "$(printf '%s\n' "$ANC" | tail -1)")"
say "3 spec anchors" "$(printf '%s\n' "$ANC" | tail -1 | sed 's/^anchors: //')"
# --- 4 mutation score (Quest-Checks box 3) -----------------------------------
MUT="$("$PYBIN" "$HERE/mutation.py" --spec "$SPEC" --run-dir "$RUN_DIR" 2>&1)"; MUT_RC=$?
MUT_LINE="$(printf '%s\n' "$MUT" | grep -E '^(mutation score|REFUSED: )' | tail -1 | sed 's/^REFUSED: //')"
[[ $MUT_RC -eq 0 ]] || fail "4 mutation score" "${MUT_LINE:-$(printf '%s\n' "$MUT" | tail -1)}"
say "4 mutation score" "${MUT_LINE#mutation score }"

# --- 5 publish --------------------------------------------------------------
if [[ $PUBLISH -eq 0 ]]; then
  echo; echo "QUEST: PASS on verdict (dry run, publish not evaluated)."; exit 0
fi
cd "$REPO" || fail "5 publish" "cannot enter repo"
HARNESS="harness/run.sh harness/models.sh harness/models-apply.sh harness/classify.py harness/quest.sh harness/ifc_check.py harness/test_ifc_check.py harness/nitric_pytest.py harness/ifc scripts policy hooks .claude/settings.json"
if [[ -n "$(git status --porcelain -- $HARNESS 2>/dev/null)" ]]; then
  fail "5 publish" "harness has uncommitted changes; evidence from it could not be reproduced from any commit. Commit the harness first."
fi
NAME="$(basename "$(dirname "$SPEC")")"
STAMP="$(date +%Y%m%d-%H%M%S)"
BRANCH="quest/$NAME-$STAMP"
EV="harness/evidence/$NAME-$STAMP"
SHA="$(git rev-parse --short HEAD)"

if [[ $DRY -eq 1 ]]; then
  say "5 publish" "would commit $EV and $(realpath --relative-to="$REPO" "$SPEC" 2>/dev/null || echo spec) to $BRANCH (from $SHA) and push it"
  echo; echo "QUEST: PASS (dry run). Nothing was committed or pushed."; exit 0
fi

# Evidence is assembled in a scratch tree, not the working tree: the repo's
# checked-out files stay exactly as they were.
STAGE="$(mktemp -d)"; SPEC_REL="$(realpath --relative-to="$REPO" "$SPEC")"
mkdir -p "$STAGE/$EV/impl" "$STAGE/$EV/tests" "$STAGE/$(dirname "$SPEC_REL")"
cp "$SPEC" "$STAGE/$SPEC_REL"
cp "$RUN_DIR/report.xml" "$STAGE/$EV/"
printf '%s\n' "$IFC" > "$STAGE/$EV/ifc.txt"
cp "$RUN_DIR/impl/$IMPL_FILE" "$STAGE/$EV/impl/"; cp "$RUN_DIR/tests/$TEST_FILE" "$STAGE/$EV/tests/"
for f in impl/.err tests/.err; do [[ -f "$RUN_DIR/$f" ]] && cp "$RUN_DIR/$f" "$STAGE/$EV/$f"; done
printf '%s\n' "$CLS" > "$STAGE/$EV/classify.txt"
printf '%s\n' "$ANC" > "$STAGE/$EV/anchors.txt"
cp "$RUN_DIR/mutation.json" "$STAGE/$EV/mutation.json"
printf 'Published by quest.sh (Gated Quest) from %s at %s.\nSteps passed: 1 self-check, 2a infra gate, 2b verdict clean, 3 spec anchors, 4 mutation score.\n%s\n' "$SHA" "$STAMP" "$MUT_LINE" > "$STAGE/$EV/QUEST.txt"

IDX="$(mktemp)"; rm -f "$IDX"
export GIT_INDEX_FILE="$IDX"
git read-tree HEAD || fail "5 publish" "cannot read HEAD"
git --work-tree="$STAGE" add -f -- "$EV" "$SPEC_REL" || fail "5 publish" "cannot stage evidence"
TREE="$(git write-tree)"; unset GIT_INDEX_FILE; rm -f "$IDX"; rm -rf "$STAGE"
MSG="Quest pass: $NAME ($P passed)

Steps passed: harness self-check, infra gate (rule 29), clean verdict, spec anchors,
mutation score ($MUT_LINE).
Evidence: $EV"
COMMIT="$(git commit-tree "$TREE" -p HEAD -m "$MSG")" || fail "5 publish" "commit-tree failed"
git update-ref "refs/heads/$BRANCH" "$COMMIT" || fail "5 publish" "cannot create $BRANCH"
say "5 commit" "$BRANCH -> $(git rev-parse --short "$COMMIT")"
git push origin "$BRANCH" >/dev/null 2>&1 || fail "5 push" "push of $BRANCH failed (the branch exists locally; main is untouched)"
say "5 push" "origin/$BRANCH"
echo; echo "QUEST: PASS. Pushed $BRANCH. main is unchanged — merge it if you agree."
