#!/usr/bin/env bash
# rounds.sh — v1: the round loop (rounds.py, on LangGraph). run.sh stays v0.
#
#   & "C:\Program Files\Git\bin\bash.exe" harness/rounds.sh harness/specs/<name>
#
# This wrapper only sets things up: the agent commands (the same strings
# run.sh uses), the shell that runs them, and the loop's venv. rounds.py
# does the rest.
set -uo pipefail
if grep -qi microsoft /proc/version 2>/dev/null; then
  echo "This is WSL (PowerShell's \`bash\`), not Git Bash. From PowerShell run:" >&2
  echo "  & \"C:\\Program Files\\Git\\bin\\bash.exe\" harness/$(basename "$0") ${*}" >&2
  exit 2
fi
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
[[ $# -ge 1 ]] || { echo "usage: $0 <spec-dir>" >&2; exit 2; }

runnable() { [[ -x "$1" ]] && "$1" -c "import sys" >/dev/null 2>&1; }
VENV="$HERE/.venv-rounds"
vpy() { if [[ -x "$VENV/Scripts/python.exe" ]]; then echo "$VENV/Scripts/python.exe"; else echo "$VENV/bin/python"; fi; }
if ! runnable "$(vpy)" || ! "$(vpy)" -c "import langgraph" >/dev/null 2>&1; then
  echo "   making the loop's venv: $VENV"
  made=""
  for c in "py -3.13" "py -3.12" "py -3.11" python3.13 python3.12 python3.11 python3 python; do
    command -v ${c%% *} >/dev/null 2>&1 || continue
    $c -c "import sys; assert sys.version_info[:2] >= (3, 11)" >/dev/null 2>&1 || continue
    $c -m venv "$VENV" && made=1 && break
  done
  [[ -n "$made" ]] || { echo "no Python 3.11+ found" >&2; exit 2; }
  "$(vpy)" -m pip install -q --disable-pip-version-check -r "$HERE/requirements-rounds.txt" || { echo "pip install failed" >&2; exit 2; }
fi
PYBIN="${PYBIN_OVERRIDE:-$(vpy)}"
[[ "$1" == "--make-venv-only" ]] && exit 0     # drill-rounds.sh uses this

# The agent commands: run.sh's, plus each CLI's JSON output (Token-Ledger), so every call
# reports its own token use; rounds.py and gan.py unwrap it (ledger.unwrap) to the text.
# --output-format sits before --disallowedTools, which takes every word after it.
# GAN_TESTER_CMD / GAN_BUILDER_CMD override.
source "$HERE/models.sh"
if [[ -z "${CODEX_BIN:-}" ]]; then
  CODEX_BIN=codex
  if np="$(npm prefix -g 2>/dev/null)" && [[ -n "$np" ]]; then
    command -v cygpath >/dev/null 2>&1 && np="$(cygpath -u "$np")"
    for c in "$np/codex" "$np/bin/codex"; do [[ -x "$c" ]] && { CODEX_BIN="$c"; break; }; done
  fi
fi
export GAN_TESTER_CMD="${GAN_TESTER_CMD:-claude -p --model $TESTER_MODEL --effort $TESTER_EFFORT --output-format json --strict-mcp-config --disallowedTools Read Write Edit Bash Glob Grep NotebookEdit WebFetch WebSearch Agent Task}"
export GAN_BUILDER_CMD="${GAN_BUILDER_CMD:-$CODEX_BIN exec -m $BUILDER_MODEL -c model_reasoning_effort=$BUILDER_EFFORT --sandbox read-only --skip-git-repo-check --ephemeral --json -}"
# rounds.py runs each command with this same bash, never PowerShell's (WSL) one.
GAN_BASH="${BASH:-bash}"
command -v cygpath >/dev/null 2>&1 && GAN_BASH="$(cygpath -w "$GAN_BASH")"
export GAN_BASH
echo "   tester  $TESTER_MODEL ($TESTER_EFFORT)    builder $BUILDER_MODEL ($BUILDER_EFFORT)"
# gan.sh reuses this setup and runs gan.py instead (GAN_ENTRY).
exec "$PYBIN" "$HERE/${GAN_ENTRY:-rounds.py}" "$@"
