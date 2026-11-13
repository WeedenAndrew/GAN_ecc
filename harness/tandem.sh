#!/usr/bin/env bash
# tandem.sh — two GAN_ecc runs at the same time, each with its own state, branch and log.
#
#   & "C:\Program Files\Git\bin\bash.exe" harness/tandem.sh <spec-dir> <spec-dir>
#
# Each spec folder is one run: a spec with a ## Target runs as `gan.sh <codebase> <spec>`,
# a spec without one as `rounds.sh <spec>`. Both start now; this waits for both and prints
# each one's log file and exit code. Neither run has a terminal, so a run that reaches a
# sign-off stops there and is continued on its own with --resume. See tandem.py.
set -uo pipefail
if grep -qi microsoft /proc/version 2>/dev/null; then
  echo "This is WSL (PowerShell's \`bash\`), not Git Bash. From PowerShell run:" >&2
  echo "  & \"C:\\Program Files\\Git\\bin\\bash.exe\" harness/$(basename "$0") ${*}" >&2
  exit 2
fi
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
[[ $# -eq 2 ]] || { echo "usage: $0 <spec-dir> <spec-dir>" >&2; exit 2; }
# rounds.sh makes the loop's venv; do it once here, so the two runs do not both try to.
"$HERE/rounds.sh" --make-venv-only || exit 2
VPY="$HERE/.venv-rounds/Scripts/python.exe"; [[ -x "$VPY" ]] || VPY="$HERE/.venv-rounds/bin/python"
[[ -x "$VPY" ]] || { echo "the loop's venv is missing; run harness/rounds.sh once" >&2; exit 2; }
GAN_BASH="${BASH:-bash}"
command -v cygpath >/dev/null 2>&1 && GAN_BASH="$(cygpath -w "$GAN_BASH")"
export GAN_BASH PYTHONUTF8=1
exec "$VPY" "$HERE/tandem.py" "$@"
