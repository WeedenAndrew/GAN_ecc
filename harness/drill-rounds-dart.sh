#!/usr/bin/env bash
# drill-rounds-dart.sh — the round loop's Dart drill, with stub agents and real `dart test`.
#
#   & "C:\Program Files\Git\bin\bash.exe" harness/drill-rounds-dart.sh
#
# Runs the Dart unit tests (dart_grade, dart_units, the ratchet's Dart path) and
# test_rounds_dart.py (drills/rounds-dart: pass, fix, invented) from the loop's venv.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
"$HERE/rounds.sh" --make-venv-only || exit 2
VPY="$HERE/.venv-rounds/Scripts/python.exe"; [[ -x "$VPY" ]] || VPY="$HERE/.venv-rounds/bin/python"
[[ -x "$VPY" ]] || { echo "the loop's venv is missing; run harness/rounds.sh once" >&2; exit 2; }
GAN_BASH="${BASH:-bash}"
command -v cygpath >/dev/null 2>&1 && GAN_BASH="$(cygpath -w "$GAN_BASH")"
export GAN_BASH PYTHONUTF8=1
cd "$HERE/.." && exec "$VPY" -m pytest -p no:cacheprovider harness/test_dart_grade.py harness/test_dart_units.py \
  harness/test_ratchet.py harness/test_rounds_dart.py "$@"
