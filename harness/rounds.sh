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
[[ -n "${GAN_TESTER_CMD:-}" ]] && GAN_TESTER_CMD_SET=1
[[ -n "${GAN_BUILDER_CMD:-}" ]] && GAN_BUILDER_CMD_SET=1
export GAN_TESTER_CMD="${GAN_TESTER_CMD:-claude -p --model $TESTER_MODEL --effort $TESTER_EFFORT --output-format json --strict-mcp-config --disallowedTools Read Write Edit Bash Glob Grep NotebookEdit WebFetch WebSearch Agent Task}"
export GAN_BUILDER_CMD="${GAN_BUILDER_CMD:-$CODEX_BIN exec -m $BUILDER_MODEL -c model_reasoning_effort=$BUILDER_EFFORT --sandbox read-only --skip-git-repo-check --ephemeral --json -}"
# Lean-Agents: unless a command was given (GAN_TESTER_CMD / GAN_BUILDER_CMD, as the drills
# do) or GAN_LEAN=0, each agent runs with its winning ticket (overhead/tickets.toml): the
# flags the Lottery-Ticket search kept. A ticket found on another CLI version is flagged.
# The installed CLI versions: checked against the tickets, and recorded by a search.
export GAN_TESTER_VERSION="${GAN_TESTER_VERSION:-$(claude --version 2>/dev/null | head -1)}"
export GAN_BUILDER_VERSION="${GAN_BUILDER_VERSION:-$("$CODEX_BIN" --version 2>/dev/null | head -1)}"
if [[ "${GAN_LEAN:-1}" != "0" ]]; then
  if [[ -z "${GAN_TESTER_CMD_SET:-}" ]]; then
    GAN_TESTER_CMD="$("$PYBIN" "$HERE/overhead/tickets.py" command tester "$GAN_TESTER_CMD")" || exit 2
    "$PYBIN" "$HERE/overhead/tickets.py" check tester "$GAN_TESTER_VERSION"
  fi
  if [[ -z "${GAN_BUILDER_CMD_SET:-}" ]]; then
    GAN_BUILDER_CMD="$("$PYBIN" "$HERE/overhead/tickets.py" command builder "$GAN_BUILDER_CMD")" || exit 2
    "$PYBIN" "$HERE/overhead/tickets.py" check builder "$GAN_BUILDER_VERSION"
  fi
  export GAN_TESTER_CMD GAN_BUILDER_CMD
  LEAN_NOTE="lean (overhead/tickets.toml)"
  GAN_TESTER_TICKET=lean
else
  LEAN_NOTE="plain baseline (GAN_LEAN=0)"
  GAN_TESTER_TICKET=baseline
fi
# Wrong-Tests box 3: each wrong test caught is recorded with the ticket of the tester that wrote it.
[[ -n "${GAN_TESTER_CMD_SET:-}" ]] && GAN_TESTER_TICKET=given
export GAN_TESTER_TICKET
# The reviewer (rounds.py, reviewer.py): once per round, after the verdict is recorded, it may
# write one file, review/<spec>/models.proposed.sh, in the empty folder it runs in. It gets the
# Write tool and nothing else (--permission-mode comes before --disallowedTools, which takes
# every word after it). Nothing it writes is applied: models-apply.sh does that, after a yes.
# GAN_REVIEWER_CMD overrides; GAN_REVIEWER=0 runs without a reviewer. When the tester's or the
# builder's command was given (as the drills do), no reviewer is added: a drill never calls a model.
if [[ -z "${GAN_REVIEWER_CMD:-}" && "${GAN_REVIEWER:-1}" != "0" && -z "${GAN_TESTER_CMD_SET:-}" && -z "${GAN_BUILDER_CMD_SET:-}" ]]; then
  _gan_reviewer_effort="--effort $REVIEWER_EFFORT"; [[ "$REVIEWER_EFFORT" == auto ]] && _gan_reviewer_effort=""   # auto: Claude Code chooses
  GAN_REVIEWER_CMD="claude -p --model $REVIEWER_MODEL $_gan_reviewer_effort --output-format json --strict-mcp-config --permission-mode acceptEdits --disallowedTools Read Edit Bash Glob Grep NotebookEdit WebFetch WebSearch Agent Task"
fi
if [[ -n "${GAN_REVIEWER_CMD:-}" && "${GAN_REVIEWER:-1}" != "0" ]]; then export GAN_REVIEWER_CMD; else unset GAN_REVIEWER_CMD; fi
# rounds.py runs each command with this same bash, never PowerShell's (WSL) one.
GAN_BASH="${BASH:-bash}"
command -v cygpath >/dev/null 2>&1 && GAN_BASH="$(cygpath -w "$GAN_BASH")"
export GAN_BASH
echo "   tester  $TESTER_MODEL ($TESTER_EFFORT)    builder $BUILDER_MODEL ($BUILDER_EFFORT)    agents: $LEAN_NOTE"
[[ -n "${GAN_REVIEWER_CMD:-}" ]] && echo "   reviewer $REVIEWER_MODEL ($REVIEWER_EFFORT): once per round, proposals only (review/<spec>/models.proposed.sh)"
if [[ "${1:-}" == "--print-agents" ]]; then        # what this run would execute, and nothing else
  printf 'tester:  %s\nbuilder: %s\n' "$GAN_TESTER_CMD" "$GAN_BUILDER_CMD"
  exit 0
fi
# gan.sh reuses this setup and runs gan.py instead (GAN_ENTRY).
exec "$PYBIN" "$HERE/${GAN_ENTRY:-rounds.py}" "$@"
