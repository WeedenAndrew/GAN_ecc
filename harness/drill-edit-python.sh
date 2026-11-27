#!/usr/bin/env bash
# Canned agents exercise the Python adapter in isolated fixture repositories.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="$HERE/.venv-rounds/Scripts/python.exe"; [[ -x "$PY" ]] || PY="$HERE/.venv-rounds/bin/python"
[[ -x "$PY" ]] || { echo "harness/.venv-rounds is missing" >&2; exit 2; }
GAN_BASH="${BASH:-bash}"
command -v cygpath >/dev/null 2>&1 && GAN_BASH="$(cygpath -w "$GAN_BASH")"
export GAN_BASH PYTHONUTF8=1
cd "$HERE/.." && exec "$PY" -m pytest -p no:cacheprovider harness/test_python_adapter.py harness/test_edit_python.py "$@"
