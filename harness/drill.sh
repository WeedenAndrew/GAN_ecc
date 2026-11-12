#!/usr/bin/env bash
# drill.sh — deliberately break one side at a time and watch what the gate does.
#
#   ./drill.sh drills/vincheck-normalize
#
# Each case directory holds a feature.py, a test_feature.py, `expect` (the
# predicted verdict and gate decision) and `why` (what was broken). The cases
# are built from a real run's evidence, changed in one place. No agent is
# called: this tests the grading and the gate, not the models.
#
# Prints, per case: the classifier's counts, who it blames, the Gated Quest's
# decision, and whether all three matched the prediction. A SURPRISE is the point
# of the exercise, not a failure of it.
set -uo pipefail
# PowerShell's `bash` is WSL: it hands /mnt/c/... paths to Windows python, which
# cannot open them. Stop with the right command instead of a confusing error.
if grep -qi microsoft /proc/version 2>/dev/null; then
  echo "This is WSL (PowerShell's \`bash\`), not Git Bash. From PowerShell run:" >&2
  echo "  & \"C:\\Program Files\\Git\\bin\\bash.exe\" harness/$(basename "$0") ${*}" >&2
  exit 2
fi
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
runnable() { [[ -x "$1" ]] && "$1" -c "import sys" >/dev/null 2>&1; }
if runnable "$HERE/.venv/Scripts/python.exe"; then PYBIN="$HERE/.venv/Scripts/python.exe"
elif runnable "$HERE/.venv/bin/python"; then PYBIN="$HERE/.venv/bin/python"
else PYBIN="$(command -v python3 || command -v python)"; fi
PYBIN="${PYBIN_OVERRIDE:-$PYBIN}"

"$PYBIN" -c "import pytest" >/dev/null 2>&1 || {
  echo "drill: pytest is not importable by '$PYBIN'." >&2
  echo "Run from Git Bash, not PowerShell's bash (that one is usually WSL):" >&2
  echo '  & "C:\Program Files\Git\bin\bash.exe" drill.sh drills/<spec>' >&2
  exit 2; }

DRILL_DIR="$(cd "${1:?usage: drill.sh drills/<spec>}" && pwd)"
# A drill may carry its own copy of the spec (with ## Examples, for the anchors);
# otherwise its cases are graded against the real spec.
SPEC="$DRILL_DIR/spec.md"; [[ -f "$SPEC" ]] || SPEC="$HERE/specs/$(basename "$DRILL_DIR")/spec.md"
[[ -f "$SPEC" ]] || { echo "no spec at $SPEC" >&2; exit 2; }
# no --project here: how the tests run depends on the spec alone, never on an exception
RUNNER="$("$PYBIN" "$HERE/ifc_check.py" --spec "$SPEC" --runner)" || { echo "$RUNNER" >&2; exit 2; }
[[ "$RUNNER" == nitric ]] && echo "(this spec lists resources: each case is graded inside \`nitric start\` — Docker Desktop must be running)"

# The project is the codebase the spec's ## Target names (target.py --root prints its folder,
# or nothing). Its AGENTS.md may hold a rule 29 exception block, which ifc_check.py reads.
# A spec without ## Target builds inside GAN_ecc: no project, and the gate is as strict as ever.
PROJECT="$("$PYBIN" "$HERE/target.py" --spec "$SPEC" --root 2>/dev/null)"; PROJECT="${PROJECT%$'\r'}"
IFC_PROJECT=(); [[ -n "$PROJECT" ]] && IFC_PROJECT=(--project "$PROJECT")

printf '\n%-28s %-12s %-9s %-8s %-7s %s\n' CASE "P/C/B" VERDICT BLAME QUEST "MATCH"
printf '%s\n' "--------------------------------------------------------------------------"
surprises=0
for case in "$DRILL_DIR"/*/; do
  [[ -f "$case/expect" ]] || continue
  name="$(basename "$case")"
  run="$(mktemp -d)"; mkdir -p "$run/impl" "$run/tests"
  cp "$case/feature.py" "$run/impl/"; cp "$case/test_feature.py" "$run/tests/"
  if [[ "$RUNNER" == nitric ]]; then   # a spec with resources: pytest runs inside `nitric start`
    py_out="$( cd "$run" && "$PYBIN" "$HERE/nitric_pytest.py" --run-dir . 2>&1 )"
  else
    py_out="$( cd "$run" && PYTHONPATH="$run/impl:$HERE/ifc" "$PYBIN" -m pytest tests/ -q -p no:cacheprovider \
        --junit-xml=report.xml 2>&1 )"
  fi
  gate_out="$(bash "$HERE/quest.sh" --run-dir "$run" --spec "$SPEC" --dry-run --no-selfcheck --no-publish 2>&1)"
  cls="$("$PYBIN" "$HERE/classify.py" "$run/report.xml" "$SPEC" 2>&1)"
  ifc="$("$PYBIN" "$HERE/ifc_check.py" --spec "$SPEC" --run-dir "$run" ${IFC_PROJECT[@]+"${IFC_PROJECT[@]}"} 2>&1)"   # rule 29 blame counts too
  read -r P C B < <(printf '%s\n' "$cls" | awk '$2!~/^[0-9]+$/{next} $1=="passed"{p=$2} $1=="contract"{c=$2} $1=="behaviour"{b=$2} END{print p+0, c+0, b+0}')
  if   [[ ! -f "$run/report.xml" || $((P + C + B)) -eq 0 ]]; then verdict=NO-RUN
  elif [[ $C -gt 0 ]]; then verdict=contract
  elif [[ $B -gt 0 ]]; then verdict=behaviour
  else verdict=clean; fi
  if printf '%s' "$gate_out" | grep -q '^QUEST: PASS'; then gate=pass; else gate=block; fi
  blame="$(printf '%s\n%s\n' "$cls" "$ifc" | awk '$1=="BUILDER:"||$1=="TESTER:"{sub(":","",$1); print tolower($1)}' | sort -u | paste -sd+ -)"
  blame="${blame:-none}"
  expect="$(cat "$case/expect")"
  if [[ "$expect" == *"verdict=$verdict"* && "$expect" == *"gate=$gate"* && "$expect" == *"blame=$blame"* ]]; then m=yes; else m=SURPRISE; surprises=$((surprises+1)); fi
  [[ "$expect" == *HOLE* && "$gate" == pass ]] && m="$m — HOLE: wrong code passes"
  printf '%-28s %-12s %-9s %-8s %-7s %s\n' "$name" "$P/$C/$B" "$verdict" "$blame" "$gate" "$m"
  [[ "$verdict" == NO-RUN ]] && printf '      pytest: %s\n' "$(printf '%s\n' "$py_out" | tail -1)"
  printf '%s\n' "$ifc" | grep -q '^IFC: BLOCK' && printf '%s\n' "$ifc" | sed -n 's/^BUILDER: /      rule 29: /p'
  rm -rf "$run"
done
echo
echo "BLAME none on a behaviour failure means the classifier cannot say whether"
echo "the code or the test is wrong. Quest step 3 (spec anchors) blocks wrong code"
echo "that a spec example catches, and step 4 (mutation score) blocks tests that catch"
echo "too few planted bugs; saying who was wrong is Wrong-Tests' work."
echo "$surprises surprise(s). Read each case's 'why' for what was broken."
