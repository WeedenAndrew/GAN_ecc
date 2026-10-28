#!/usr/bin/env bash
# wrong_tests.sh — Wrong-Tests box 4's measurement: lean vs baseline tester ticket, same effort.
#
#   & "C:\Program Files\Git\bin\bash.exe" harness/overhead/wrong_tests.sh --dry-run   (the plan, no calls)
#   & "C:\Program Files\Git\bin\bash.exe" harness/overhead/wrong_tests.sh             (20 real runs)
#
# Each run is harness/rounds.sh on one spec, stopped at round 1's sign-off. Real agents:
# Docker Desktop running, both CLIs signed in. See wrong_tests.py.
set -uo pipefail
if grep -qi microsoft /proc/version 2>/dev/null; then
  echo "This is WSL (PowerShell's \`bash\`), not Git Bash. From PowerShell run:" >&2
  echo "  & \"C:\\Program Files\\Git\\bin\\bash.exe\" harness/overhead/$(basename "$0") ${*}" >&2
  exit 2
fi
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
"$HERE/../rounds.sh" --make-venv-only || exit 2
VPY="$HERE/../.venv-rounds/Scripts/python.exe"; [[ -x "$VPY" ]] || VPY="$HERE/../.venv-rounds/bin/python"
[[ -x "$VPY" ]] || { echo "the loop's venv is missing; run harness/rounds.sh once" >&2; exit 2; }
GAN_BASH="${BASH:-bash}"
command -v cygpath >/dev/null 2>&1 && GAN_BASH="$(cygpath -w "$GAN_BASH")"
export GAN_BASH PYTHONUTF8=1
exec "$VPY" "$HERE/wrong_tests.py" "$@"
