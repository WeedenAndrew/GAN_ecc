#!/usr/bin/env bash
# drill-scanners.sh — the codebase-chunker and the scanners, plus the round loop with GAN_SCANNERS=1.
#
#   & "C:\Program Files\Git\bin\bash.exe" harness/drill-scanners.sh [extra pytest args]
#
# Stub agents only, no model. Extra arguments go to pytest (check-scanners.cmd adds the
# legacy round drill so nothing that passed before can break unseen).
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
"$HERE/rounds.sh" --make-venv-only || exit 2
VPY="$HERE/.venv-rounds/Scripts/python.exe"; [[ -x "$VPY" ]] || VPY="$HERE/.venv-rounds/bin/python"
[[ -x "$VPY" ]] || { echo "the loop's venv is missing; run harness/rounds.sh once" >&2; exit 2; }
GAN_BASH="${BASH:-bash}"
command -v cygpath >/dev/null 2>&1 && GAN_BASH="$(cygpath -w "$GAN_BASH")"
export GAN_BASH PYTHONUTF8=1
cd "$HERE/.." && exec "$VPY" -m pytest -p no:cacheprovider harness/test_chunker.py harness/test_scanners.py \
  harness/test_rounds_scanners.py "$@"
