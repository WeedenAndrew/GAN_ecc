#!/usr/bin/env bash
# gan.sh — point GAN_ecc at a codebase (Steward-Installed boxes 3-4).
#
#   & "C:\Program Files\Git\bin\bash.exe" harness/gan.sh <target>            the plan, before specs
#   & "C:\Program Files\Git\bin\bash.exe" harness/gan.sh <target> --scan     with a deprecated-call scan
#   & "C:\Program Files\Git\bin\bash.exe" harness/gan.sh <target> <spec>...  ONE run onto ONE branch
#
# The same setup as rounds.sh (the agents, the venv, Git Bash), then gan.py.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
GAN_ENTRY=gan.py exec "$HERE/rounds.sh" "$@"
