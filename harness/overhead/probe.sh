#!/usr/bin/env bash
# probe.sh — CLI-Overhead's probe, with the loop's exact setup (rounds.sh): the same
# agent commands as the baseline, the same venv, Git Bash. Then probe.py.
#
#   & "C:\Program Files\Git\bin\bash.exe" harness/overhead/probe.sh harness/specs/<name> \
#       --known-tests <file> --known-impl <file> [--repeat 2] [--only tester|builder]
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
GAN_ENTRY=overhead/probe.py exec "$HERE/../rounds.sh" "$@"
