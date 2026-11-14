#!/usr/bin/env bash
# drill-rounds.sh — the round loop's drill (DoD boxes 2-4), with stub agents, no models.
#
#   & "C:\Program Files\Git\bin\bash.exe" harness/drill-rounds.sh
#
# Runs harness/test_rounds.py and harness/test_ratchet.py (and the rest listed below,
# among them Wrong-Tests box 4's measurement drill) from the loop's venv.
# test_tandem.py is the tandem drill: two stub runs started together (tandem.py).
# test_target_venv.py is the target-venv drill: a ## Target spec graded in the target's own venv.
# test_sql_spec.py is the database drill: a spec that declares a database, graded in a target's
# own venv (the Nitric SDK and asyncpg) inside `nitric start`. Its packages come from PyPI once.
# On this machine that means the REAL custom_Database store under `nitric start`
# (Docker Desktop must be running) and the REAL credential store for the key.
# Each save is one short `nitric start`, so this takes several minutes.
set -uo pipefail
if grep -qi microsoft /proc/version 2>/dev/null; then
  echo "This is WSL (PowerShell's \`bash\`), not Git Bash. From PowerShell run:" >&2
  echo "  & \"C:\\Program Files\\Git\\bin\\bash.exe\" harness/$(basename "$0") ${*}" >&2
  exit 2
fi
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# rounds.sh makes the venv; borrow that step without starting a run.
"$HERE/rounds.sh" --make-venv-only || exit 2
VPY="$HERE/.venv-rounds/Scripts/python.exe"; [[ -x "$VPY" ]] || VPY="$HERE/.venv-rounds/bin/python"
[[ -x "$VPY" ]] || { echo "the loop's venv is missing; run harness/rounds.sh once" >&2; exit 2; }
GAN_BASH="${BASH:-bash}"
command -v cygpath >/dev/null 2>&1 && GAN_BASH="$(cygpath -w "$GAN_BASH")"
export GAN_BASH PYTHONUTF8=1
cd "$HERE/.." && exec "$VPY" -m pytest harness/test_ratchet.py harness/test_state_store.py harness/test_gan.py harness/test_install.py harness/test_ledger.py harness/test_rounds.py harness/overhead/test_wrong_tests.py harness/test_tandem.py harness/test_target_venv.py harness/test_sql_spec.py -v "$@"
