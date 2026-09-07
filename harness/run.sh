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
rm -rf "$RUN_DIR"
mkdir -p "$RUN_DIR/tests" "$RUN_DIR/impl"

# --- the two agent commands ----------------------------------------------
# Both read a prompt on stdin and must print ONLY code to stdout.
# UNVERIFIED: these exact invocations have not been run — neither CLI was
# installed when this was written. If a flag is wrong, it is wrong here.
# Swapped 2026-08-25: Codex builds, Claude tests. The sides bind to these two
# variables and nothing else, so this is the entire change.
TESTER_CMD=${TESTER_CMD:-"claude -p"}
BUILDER_CMD=${BUILDER_CMD:-"codex exec --full-auto -"}

strip_fences() {
  # Agents wrap code in ```python fences even when told not to.
  sed -e '/^[[:space:]]*```/d'
}

banner() { printf '\n\033[1m== %s ==\033[0m\n' "$1"; }

# --- phase A: tests, from the spec only ----------------------------------
banner "A  tester  (sees spec.md only — never the implementation)"

if [[ "$MODE" == "--stub" ]]; then
  cp "$SPEC_DIR/stub/test_stub.py" "$RUN_DIR/tests/test_feature.py"
  echo "   [stub] copied canned tests"
else
  {
    echo "Write pytest tests for the specification below."
    echo "Print ONLY Python code. No prose, no markdown fences, no explanation."
    echo "Import exactly the module path and names given in the Contract section."
    echo
    cat "$SPEC"
  } | $TESTER_CMD > "$RUN_DIR/tests/.raw" 2>"$RUN_DIR/tests/.err"
  strip_fences < "$RUN_DIR/tests/.raw" > "$RUN_DIR/tests/test_feature.py"
  echo "   wrote $(wc -l < "$RUN_DIR/tests/test_feature.py") lines"
fi

# --- phase B: implementation, from the spec only -------------------------
banner "B  builder  (fresh process — never sees the tests above)"

if [[ "$MODE" == "--stub" ]]; then
  cp "$SPEC_DIR/stub/impl_stub.py" "$RUN_DIR/impl/feature.py"
  echo "   [stub] copied canned implementation"
else
  {
    echo "Implement the specification below."
    echo "Print ONLY Python code. No prose, no markdown fences, no explanation."
    echo "Use exactly the module path, names and signatures in the Contract section."
    echo
    cat "$SPEC"
  } | $BUILDER_CMD > "$RUN_DIR/impl/.raw" 2>"$RUN_DIR/impl/.err"
  strip_fences < "$RUN_DIR/impl/.raw" > "$RUN_DIR/impl/feature.py"
  echo "   wrote $(wc -l < "$RUN_DIR/impl/feature.py") lines"
fi

# --- phase C: tooling decides -------------------------------------------
banner "C  grading  (tooling only — no model has a vote)"

cd "$RUN_DIR" || exit 2
PYTHONPATH="$RUN_DIR/impl" "$PYBIN" -m pytest tests/ \
  --junit-xml=report.xml -q 2>&1 | tail -20

"$PYBIN" "$HERE/classify.py" report.xml "$SPEC"
CLASSIFY_EXIT=$?

banner "artefacts"
echo "   tests   $RUN_DIR/tests/test_feature.py"
echo "   impl    $RUN_DIR/impl/feature.py"
echo "   report  $RUN_DIR/report.xml"

exit $CLASSIFY_EXIT
