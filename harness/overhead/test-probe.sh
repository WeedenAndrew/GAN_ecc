#!/usr/bin/env bash
# test-probe.sh — the drills for the probe (CLI-Overhead) and the pruning search (Lottery-Ticket): a fake CLI, no model.
#
#   & "C:\Program Files\Git\bin\bash.exe" harness/overhead/test-probe.sh
#
# Sets GAN_BASH to this Git Bash, as drill-rounds.sh does: from PowerShell,
# Python's plain `bash` is WSL's, which cannot run the fake CLI's Windows path.
set -uo pipefail
if grep -qi microsoft /proc/version 2>/dev/null; then
  echo "This is WSL (PowerShell's \`bash\`), not Git Bash. From PowerShell run:" >&2
  echo "  & \"C:\\Program Files\\Git\\bin\\bash.exe\" harness/overhead/$(basename "$0")" >&2
  exit 2
fi
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VPY="$HERE/../.venv-rounds/Scripts/python.exe"; [[ -x "$VPY" ]] || VPY="$HERE/../.venv-rounds/bin/python"
GAN_BASH="${BASH:-bash}"
command -v cygpath >/dev/null 2>&1 && GAN_BASH="$(cygpath -w "$GAN_BASH")"
export GAN_BASH PYTHONUTF8=1
cd "$HERE/../.." && exec "$VPY" -m pytest -q -p no:cacheprovider harness/overhead/test_probe.py harness/overhead/test_search.py harness/overhead/test_tickets.py "$@"
