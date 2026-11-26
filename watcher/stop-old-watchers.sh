#!/usr/bin/env bash
# Stops the old bash watchers (handoff, research, checks) by the pid in each one's lock, with a plain
# TERM so each runs its own EXIT trap: it removes its lock and heartbeat and stops its heartbeat loop.
# Only those three pids are touched. The universal watcher (Python) is not affected.
cd "$(dirname "$0")/.." || exit 2
for d in research/handoffs/_handoff-watch.lock research/runs/_watch.lock checks/runs/_lock; do
  pid="$(cat "$d/pid" 2>/dev/null)"
  if [ -z "$pid" ]; then echo "$d: no lock"; continue; fi
  if kill -0 "$pid" 2>/dev/null; then
    kill -TERM "$pid" && echo "$d: stopped pid $pid"
  else
    echo "$d: pid $pid is not running (stale lock; the universal watcher takes it over)"
  fi
done
sleep 3
for f in research/runs/_watch.alive checks/runs/_alive; do
  [ -e "$f" ] && echo "$f still present (written $(date -r "$f" '+%H:%M:%S'))" || echo "$f gone"
done
