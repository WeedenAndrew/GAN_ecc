#!/usr/bin/env bash
# run.sh — the overseer takes Inbox cards to branches (Overseer, DoD boxes 1-2).
#
#   cd C:\Users\andre\Desktop\projects\GAN_ecc
#   & "C:\Program Files\Git\bin\bash.exe" overseer/run.sh                  the top Inbox card
#   & "C:\Program Files\Git\bin\bash.exe" overseer/run.sh --all            every Inbox card
#   & "C:\Program Files\Git\bin\bash.exe" overseer/run.sh answer 18 code   Andrew's answer to a card
#                                                                            in Needs you (see TABLE.md)
#
# Runs overseer/run.py with the loop's own venv (harness/.venv-rounds, made by
# harness/rounds.sh). It never pushes and never touches main; see run.py.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
GAN="$(dirname "$HERE")"
VENV="$GAN/harness/.venv-rounds"
if [[ -x "$VENV/Scripts/python.exe" ]]; then PY="$VENV/Scripts/python.exe"; else PY="$VENV/bin/python"; fi
if [[ ! -x "$PY" ]]; then
  echo "run.sh: no loop venv at $VENV. Make it first: bash harness/rounds.sh --make-venv-only" >&2
  exit 2
fi
# The bash that gan.sh must run under: this one (Git Bash), as a Windows path for Python.
if command -v cygpath >/dev/null 2>&1; then OVERSEER_BASH="$(cygpath -w "$BASH")"; else OVERSEER_BASH="$BASH"; fi
export OVERSEER_BASH
exec "$PY" "$HERE/run.py" "$@"
