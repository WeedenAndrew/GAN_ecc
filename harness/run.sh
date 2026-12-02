#!/usr/bin/env bash
# v0 harness — prove the core bet with no infrastructure.
#
#   One agent writes tests from spec.md alone.
#   A different agent writes code from spec.md alone.
#   Neither ever sees the other's output.
#   Tooling decides who was right.
#
# Isolation here is real and does not need a sandbox: each agent is invoked as
# a one-shot process that reads a prompt on stdin and writes to stdout. It is
# given no file access, so it *cannot* look at the other side's work. This
# script owns all file I/O.
#
# Usage:
#   ./run.sh specs/wordcount              run for real (needs the CLIs)
#   ./run.sh specs/wordcount --stub       no CLIs; use canned files to prove
#                                         the plumbing and the classifier
set -uo pipefail
# PowerShell's `bash` is WSL: it hands /mnt/c/... paths to Windows python, which
# cannot open them. Stop with the right command instead of a confusing error.
if grep -qi microsoft /proc/version 2>/dev/null; then
  echo "This is WSL (PowerShell's \`bash\`), not Git Bash. From PowerShell run:" >&2
  echo "  & \"C:\\Program Files\\Git\\bin\\bash.exe\" harness/$(basename "$0") ${*}" >&2
  exit 2
fi

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Prefer the local venv if one exists, so pytest is guaranteed present.
#
# The -x test alone is not enough. On a Windows filesystem mounted under Linux
# (WSL, a container bind-mount), .venv/Scripts/python.exe passes -x and then
# dies with "Exec format error" because it is a PE binary. Found by running
# this harness on Linux against a venv created on Windows.
runnable() { [[ -x "$1" ]] && "$1" -c "import sys" >/dev/null 2>&1; }

if runnable "$HERE/.venv/Scripts/python.exe"; then
  PYBIN="$HERE/.venv/Scripts/python.exe"      # Windows
elif runnable "$HERE/.venv/bin/python"; then
  PYBIN="$HERE/.venv/bin/python"              # macOS / Linux
else
  PYBIN="$(command -v python3 || command -v python)"
fi
PYBIN="${PYBIN_OVERRIDE:-$PYBIN}"

SPEC_DIR="${1:-}"
MODE="${2:-real}"

if [[ -z "$SPEC_DIR" ]]; then
  echo "usage: $0 <spec-dir> [--stub]" >&2
  exit 2
fi
SPEC_DIR="$(cd "$SPEC_DIR" 2>/dev/null && pwd)" || { echo "no such spec dir: ${1}" >&2; exit 2; }
SPEC="$SPEC_DIR/spec.md"
[[ -f "$SPEC" ]] || { echo "no spec.md in $SPEC_DIR" >&2; exit 2; }

RUN_DIR="$SPEC_DIR/run"
LANGUAGE="$("$PYBIN" "$HERE/adapter_grade.py" lang "$SPEC")" || exit 2
LANGUAGE="${LANGUAGE%$'\r'}"
ADAPTER=0
if [[ "$LANGUAGE" == dart || "$LANGUAGE" == python ]]; then
  rm -rf "$RUN_DIR"
else
  ADAPTER=1
  layout="$("$PYBIN" "$HERE/adapter_grade.py" preflight "$SPEC" "$MODE")" || exit 2
  mapfile -t fields <<< "$(printf '%s\n' "$layout" | tr -d '\r')"
  printf '   %s\n' "${fields[0]}"
fi
# Rule 29 (infrastructure from code): a spec must say what infrastructure the
# code may use, before any agent runs. ifc_check.py refuses it otherwise.
# A spec with a ## Target needs a current steward plan, made before it was written (target.py).
"$PYBIN" "$HERE/target.py" --spec "$SPEC" || exit 2
# The project is the codebase the spec's ## Target names (target.py --root prints its folder,
# or nothing). Its AGENTS.md may hold a rule 29 exception block, which ifc_check.py reads.
# A spec without ## Target builds inside GAN_ecc: no project, and the gate is as strict as ever.
PROJECT="$("$PYBIN" "$HERE/target.py" --spec "$SPEC" --root 2>/dev/null)"; PROJECT="${PROJECT%$'\r'}"
IFC_PROJECT=(); [[ -n "$PROJECT" ]] && IFC_PROJECT=(--project "$PROJECT")
IFC_SPEC="$("$PYBIN" "$HERE/ifc_check.py" --spec "$SPEC" ${IFC_PROJECT[@]+"${IFC_PROJECT[@]}"})" || { echo "$IFC_SPEC" >&2; exit 2; }
HOUSE_RULES="$("$PYBIN" "$HERE/ifc_check.py" --spec "$SPEC" --house-rules ${IFC_PROJECT[@]+"${IFC_PROJECT[@]}"})" || { echo "house rules failed: $HOUSE_RULES" >&2; exit 2; }

mkdir -p "$RUN_DIR/tests" "$RUN_DIR/impl"

if [[ "$LANGUAGE" == dart ]]; then
  LANG_NAME="Dart"; EXT="dart"; TEST_FILE="feature_test.dart"; IMPL_FILE="feature.dart"
  TEST_ASK="Write Dart tests with package:test for the specification below."
  TEST_IMPORT="Import the library exactly as the Contract gives it (package:feature/feature.dart) and use only the names it declares."
  BUILD_ASK="Implement the specification below in pure Dart: no Flutter, dart:io, network or file access."
  # Rule 29 for Dart: no declared infrastructure, so the house rules are the plain ones.
  HOUSE_RULES="House rules: pure Dart only. Use no infrastructure: no files, network, databases, timers that outlive a call, or platform channels."
elif [[ "$LANGUAGE" == python ]]; then
  LANG_NAME="Python"; EXT="py"; TEST_FILE="test_feature.py"; IMPL_FILE="feature.py"
  TEST_ASK="Write pytest tests for the specification below."
  TEST_IMPORT="Import exactly the module path and names given in the Contract section."
  BUILD_ASK="Implement the specification below."
else
  LANG_NAME="${fields[1]}"; IMPL_FILE="${fields[2]}"; TEST_FILE="${fields[3]}"
  TEST_ASK="${fields[4]}"; BUILD_ASK="${fields[5]}"
  TEST_IMPORT="Import exactly the module path and names in the Contract section."
fi

# --- the two agent commands ----------------------------------------------
# Both read a prompt on stdin and must print ONLY code to stdout.
# Verified 2026-10-17 against claude 2.1.302 and codex-cli 0.163.0.
# `codex exec --full-auto -` no longer parses on 0.163.0: "unexpected argument
# '--full-auto'", exit 2. Codex builds, Claude tests; the sides bind to
# these two variables and nothing else.
#
# Isolation, measured rather than assumed. Both CLIs carry file tools, so
# "a one-shot process with no file access" was never true by itself. What
# holds instead: neither side's output exists on disk while the other runs.
# The tester's output is held in memory until the builder has finished, and
# each agent starts in an empty directory of its own. The tester's file tools
# are also switched off, and --strict-mcp-config with no config loads no MCP
# servers (a user-level filesystem MCP was found loading on 2026-10-23;
# --disallowedTools does not cover MCP tools). Residual: anything already on disk elsewhere (old
# evidence, stub files) is reachable by a determined agent; a new spec has none.
# Models and effort are pinned in models.sh, one place for every role.
source "$HERE/models.sh"
TESTER_CMD=${TESTER_CMD:-"claude -p --model $TESTER_MODEL --effort $TESTER_EFFORT --strict-mcp-config --disallowedTools Read Write Edit Bash Glob Grep NotebookEdit WebFetch WebSearch Agent Task"}
# An older codex can sit earlier on PATH than npm's current one (Andrew's
# machine: 0.153.4 shadowed 0.164.0). The old one sends `gpt-6.1-sol` in a
# way the service rejects ("not supported when using Codex with a ChatGPT
# account"), while the same model worked through npm's copy in the research
# run. So prefer npm's copy, as research/run.sh does. CODEX_BIN overrides.
if [[ -z "${CODEX_BIN:-}" ]]; then
  CODEX_BIN=codex
  if np="$(npm prefix -g 2>/dev/null)" && [[ -n "$np" ]]; then
    command -v cygpath >/dev/null 2>&1 && np="$(cygpath -u "$np")"
    for c in "$np/codex" "$np/bin/codex"; do [[ -x "$c" ]] && { CODEX_BIN="$c"; break; }; done
  fi
fi
BUILDER_CMD=${BUILDER_CMD:-"$CODEX_BIN exec -m $BUILDER_MODEL -c model_reasoning_effort=$BUILDER_EFFORT --sandbox read-only --skip-git-repo-check --ephemeral -"}

strip_fences() {
  # Agents wrap code in ```python fences even when told not to.
  sed -e '/^[[:space:]]*```/d'
}

banner() { printf '\n\033[1m== %s ==\033[0m\n' "$1"; }

# Run one agent from an empty directory. Prompt on stdin, code on stdout.
# Stderr is captured in memory too, so nothing of one side lands on disk.
run_agent() {  # run_agent <cmd> ; prints "<stdout>\x1e<stderr>"
  local box out err rc
  box="$(mktemp -d)"
  out="$( cd "$box" && $1 2>"$box/.err" )"; rc=$?
  err="$(cat "$box/.err" 2>/dev/null)"
  rm -rf "$box"
  printf '%s\x1e%s\x1e%s' "$out" "$err" "$rc"
}

if [[ "$MODE" != "--stub" ]]; then
  echo "   tester  $TESTER_MODEL ($TESTER_EFFORT)    builder $BUILDER_MODEL ($BUILDER_EFFORT)"
  echo "   builder CLI: ${CODEX_BIN:-from BUILDER_CMD}"
fi

# --- phase A: tests, from the spec only ----------------------------------
banner "A  tester  (sees spec.md only — never the implementation)"

if [[ "$MODE" == "--stub" ]]; then
  if [[ "$ADAPTER" == 1 ]]; then
    TESTS_OUT="$(cat "$SPEC_DIR/stub/test_stub.${TEST_FILE##*.}")"; TESTS_RC=$?; TESTS_ERR=""
  else
    TESTS_OUT="$(cat "$SPEC_DIR/stub/test_stub.$EXT")"; TESTS_ERR=""; TESTS_RC=0
  fi
  echo "   [stub] canned tests held in memory"
else
  RES="$( {
    echo "$TEST_ASK"
    echo "Print ONLY $LANG_NAME code. No prose, no markdown fences, no explanation."
    echo "$TEST_IMPORT"
    echo
    printf '%s\n\n' "$HOUSE_RULES"
    cat "$SPEC"
  } | run_agent "$TESTER_CMD" )"
  IFS=$'\x1e' read -r -d '' TESTS_OUT TESTS_ERR TESTS_RC <<< "$RES"
  TESTS_RC="${TESTS_RC%$'\n'}"   # <<< appends a newline; "0\n" != 0
  echo "   tester exit ${TESTS_RC}; output held in memory, not on disk"
fi

# --- phase B: implementation, from the spec only -------------------------
banner "B  builder  (fresh process — the tests do not exist on disk yet)"

if [[ "$MODE" == "--stub" ]]; then
  if [[ "$ADAPTER" == 1 ]]; then
    IMPL_OUT="$(cat "$SPEC_DIR/stub/impl_stub.${IMPL_FILE##*.}")"; IMPL_RC=$?; IMPL_ERR=""
  else
    IMPL_OUT="$(cat "$SPEC_DIR/stub/impl_stub.$EXT")"; IMPL_ERR=""; IMPL_RC=0
  fi
  echo "   [stub] canned implementation held in memory"
else
  RES="$( {
    echo "$BUILD_ASK"
    echo "Print ONLY $LANG_NAME code. No prose, no markdown fences, no explanation."
    echo "Use exactly the module path, names and signatures in the Contract section."
    echo
    printf '%s\n\n' "$HOUSE_RULES"
    cat "$SPEC"
  } | run_agent "$BUILDER_CMD" )"
  IFS=$'\x1e' read -r -d '' IMPL_OUT IMPL_ERR IMPL_RC <<< "$RES"
  IMPL_RC="${IMPL_RC%$'\n'}"   # <<< appends a newline; "0\n" != 0
  echo "   builder exit ${IMPL_RC}"
fi

# Both sides are done. Only now does either reach the disk.
printf '%s\n' "$TESTS_OUT" | strip_fences > "$RUN_DIR/tests/$TEST_FILE"
printf '%s\n' "$TESTS_ERR" > "$RUN_DIR/tests/.err"
printf '%s\n' "$IMPL_OUT"  | strip_fences > "$RUN_DIR/impl/$IMPL_FILE"
printf '%s\n' "$IMPL_ERR"  > "$RUN_DIR/impl/.err"
echo "   wrote tests $(wc -l < "$RUN_DIR/tests/$TEST_FILE") lines, impl $(wc -l < "$RUN_DIR/impl/$IMPL_FILE") lines"
if [[ "${TESTS_RC:-0}" != 0 || "${IMPL_RC:-0}" != 0 ]]; then
  echo "   AGENT FAILURE — tester exit ${TESTS_RC}, builder exit ${IMPL_RC}. See .err files. Not graded." >&2
  exit 3
fi

# --- rule 29 gate: infrastructure from code, before any grading ------------
banner "IFC  infrastructure gate  (rule 29 — tooling only)"
if [[ "$LANGUAGE" == dart ]]; then
  IFC_OUT="$("$PYBIN" "$HERE/dart_grade.py" ifc --spec "$SPEC")"; IFC_RC=$?
else
  IFC_OUT="$("$PYBIN" "$HERE/ifc_check.py" --spec "$SPEC" --run-dir "$RUN_DIR" ${IFC_PROJECT[@]+"${IFC_PROJECT[@]}"})"; IFC_RC=$?
fi
printf '%s\n' "$IFC_OUT" | tee "$RUN_DIR/ifc.txt" | sed 's/^/   /'
if [[ $IFC_RC -ne 0 ]]; then
  echo "   BLOCKED by rule 29 — blame: builder. Not graded." >&2
  exit 4
fi

# --- phase C: tooling decides -------------------------------------------
banner "C  grading  (tooling only — no model has a vote)"

cd "$RUN_DIR" || exit 2
# no --project here: how the tests run depends on the spec alone, never on an exception
RUNNER=python
[[ "$LANGUAGE" == dart || "$ADAPTER" == 1 ]] || RUNNER="$("$PYBIN" "$HERE/ifc_check.py" --spec "$SPEC" --runner)"
if [[ "$ADAPTER" == 1 ]]; then
  "$PYBIN" "$HERE/adapter_grade.py" grade "$SPEC" || exit 3
elif [[ "$LANGUAGE" == dart ]]; then         # pure Dart: dart test, converted to JUnit
  "$PYBIN" "$HERE/dart_grade.py" grade --run-dir . 2>&1 | tail -20
  [[ -f report.xml ]] || { echo "   could not grade with dart test (see above). Not graded." >&2; exit 3; }
elif [[ "$RUNNER" == nitric ]]; then        # spec lists resources: grade inside `nitric start`
  "$PYBIN" "$HERE/nitric_pytest.py" --run-dir . 2>&1 | tail -20
  [[ -f report.xml ]] || { echo "   could not grade inside nitric start (see above). Not graded." >&2; exit 3; }
else
  PYTHONPATH="$RUN_DIR/impl:$HERE/ifc" "$PYBIN" -m pytest tests/ \
    --junit-xml=report.xml -q 2>&1 | tail -20
fi

"$PYBIN" "$HERE/classify.py" report.xml "$SPEC"
CLASSIFY_EXIT=$?

banner "artefacts"
echo "   tests   $RUN_DIR/tests/$TEST_FILE"
echo "   impl    $RUN_DIR/impl/$IMPL_FILE"
echo "   report  $RUN_DIR/report.xml"

exit $CLASSIFY_EXIT
