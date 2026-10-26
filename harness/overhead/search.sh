#!/usr/bin/env bash
# search.sh — Lottery-Ticket's pruning search, with the loop's exact setup (rounds.sh):
# the baseline is the loop's own agent commands. Then search.py.
#
#   & "C:\Program Files\Git\bin\bash.exe" harness/overhead/search.sh harness/specs/<name> \
#       --known-tests <file> --known-impl <file> [--order-from <probe results.json>]
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# The baseline is the loop's PLAIN command: the tickets are what is being measured.
GAN_LEAN=0 GAN_ENTRY=overhead/search.py exec "$HERE/../rounds.sh" "$@"
