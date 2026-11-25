#!/usr/bin/env bash
# drill-edit-dart.sh — edit mode's tests and drills, with stub agents and real `dart test`.
#
#   & "C:\Program Files\Git\bin\bash.exe" harness/drill-edit-dart.sh
#
# Runs test_edit_slice (slice extractor, slice gate), test_edit_cache (blind-spot
# map, body refusal, chunks), test_edit_rounds (inside, outside, missed-caller
# widening, frozen regression) and test_edit_cleanup (cleanup commit: green
# commits once, a broken re-grade commits nothing). No model is called.
# Plain pytest runs from harness/.venv; the end-to-end drills start the loop's
# own venv (harness/.venv-rounds) themselves, so make it first.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
"$HERE/rounds.sh" --make-venv-only || exit 2
PY="$HERE/.venv/Scripts/python.exe"; [[ -x "$PY" ]] || PY="$HERE/.venv/bin/python"
[[ -x "$PY" ]] || { echo "harness/.venv is missing" >&2; exit 2; }
GAN_BASH="${BASH:-bash}"
command -v cygpath >/dev/null 2>&1 && GAN_BASH="$(cygpath -w "$GAN_BASH")"
export GAN_BASH PYTHONUTF8=1
cd "$HERE/.." && exec "$PY" -m pytest -p no:cacheprovider harness/test_edit_slice.py harness/test_edit_cache.py \
  harness/test_edit_rounds.py harness/test_edit_cleanup.py "$@"
