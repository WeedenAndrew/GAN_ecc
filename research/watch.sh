#!/usr/bin/env bash
# research/watch.sh — lets a chat session start research runs on this PC.
#
# Start it once, in Git Bash, and leave the window open:
#     bash research/watch.sh --pair
# A chat session then drops a question file into research/runs/_inbox/. The
# watcher runs research/run.sh on it, here, with the CLIs logged in on this
# PC, and the chat reads the result from the run folder.
#
# Usage:  research/watch.sh [--pair] [--once]
#   --pair   every run is a pair run (passed through to run.sh)
#   --once   handle what is in the inbox now, then exit (used by the tests)
#
# It runs run.sh and nothing else. A question file is never executed: it is
# only handed to run.sh as its argument. A name must be letters, digits, dot,
# dash or underscore, and end in .md; any other file is left where it is.
# Drop a question under another ending and rename it to .md once it is whole.
# Inside a question, name sources by absolute path (C:/... or /c/...).
#
# For a question <name>.md the run folder is research/runs/<name>-<stamp>/:
#   asked.md     the question file as it was dropped
#   watch.log    everything run.sh printed
#   map.md       or FAILED, written by run.sh
#   watch.exit   run.sh's exit code; written last, so it means "finished"
# research/runs/_watch.alive is rewritten every few seconds while this runs.
# research/runs/_watch.log gets one line per run.
# After a run that wrote a map, trail.sh queues ONE follow-up on its RECOMMENDED
# route (research trailing; a follow-up is never followed again; a question opts
# out with a line "trail: no"; RESEARCH_TRAIL=0 turns it off, as the tests do).
# Exit: 0 stopped normally · 2 usage · 4 another watcher is already running.

set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUNS="${RESEARCH_RUNS:-$HERE/runs}"
INBOX="$RUNS/_inbox"; LOCK="$RUNS/_watch.lock"; ALIVE="$RUNS/_watch.alive"; WLOG="$RUNS/_watch.log"
POLL="${RESEARCH_WATCH_POLL:-5}"

usage() { sed -n '10,12p' "$0" | sed 's/^# \{0,1\}//' >&2; exit 2; }
PAIRFLAG="" ONCE=0
while [ $# -gt 0 ]; do
  case "$1" in --pair) PAIRFLAG=--pair ;; --once) ONCE=1 ;; *) usage ;; esac
  shift
done

mkdir -p "$INBOX"
if ! mkdir "$LOCK" 2>/dev/null; then
  old="$(cat "$LOCK/pid" 2>/dev/null || true)"
  if [ -n "$old" ] && kill -0 "$old" 2>/dev/null; then
    echo "another watcher is already running (pid $old)" >&2; exit 4
  fi
  echo "taking over a stale lock (pid ${old:-unknown} is gone)" >&2
fi
echo $$ > "$LOCK/pid"

say() { printf '[%s] %s\n' "$(date +%H:%M:%S)" "$*"; }
# The heartbeat runs beside the loop, so it keeps going during a long run.
( while :; do
    printf '%s pid=%s flags=%s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$$" "${PAIRFLAG:-none}" > "$ALIVE"
    sleep "$POLL"
  done ) &
BEATER=$!
trap 'kill "$BEATER" 2>/dev/null; wait "$BEATER" 2>/dev/null; rm -rf "$LOCK"; rm -f "$ALIVE"' EXIT
trap 'exit 0' INT TERM HUP

run_one() {  # a question file in the inbox
  local f=$1 name out rc
  name="$(basename "$f" .md)"; out="$RUNS/$name-$(date +%Y%m%d-%H%M%S)"
  mkdir -p "$out" && mv "$f" "$out/asked.md" || { say "could not take $f"; return; }
  printf '%s\n' "$name" > "$LOCK/current"
  say "running $name -> $out"
  # shellcheck disable=SC2086  # PAIRFLAG is empty or one word
  bash "$HERE/run.sh" $PAIRFLAG --out "$out" "$out/asked.md" 2>&1 | tee "$out/watch.log"
  rc=${PIPESTATUS[0]}
  printf '%s | %s | %s | exit %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$name" "$out" "$rc" >> "$WLOG"
  if [ "$rc" = 0 ] && [ "${RESEARCH_TRAIL:-1}" = 1 ]; then   # research trailing: one follow-up per map
    local t; t="$(bash "$HERE/trail.sh" "$out" "$INBOX" 2>&1)"
    printf '%s\n' "$t" >> "$out/watch.log"; say "$t"
  fi
  printf '%s\n' "$rc" > "$out/watch.exit"
  : > "$LOCK/current"
  say "$name finished, exit $rc"
}

say "watching $INBOX (flags: ${PAIRFLAG:-none}). Leave this window open; Ctrl+C stops it."
while :; do
  for f in "$INBOX"/*.md; do
    [ -f "$f" ] || continue
    case "$(basename "$f")" in *[!A-Za-z0-9._-]*) continue ;; esac
    run_one "$f"
  done
  [ "$ONCE" = 1 ] && break
  sleep "$POLL" & wait $!
done
