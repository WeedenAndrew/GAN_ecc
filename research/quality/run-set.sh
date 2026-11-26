#!/usr/bin/env bash
# research/quality/run-set.sh — queue the fixed cases and score watcher results.
# Usage: bash research/quality/run-set.sh [--yes] [--reuse-plan] [CASE...]
# Set RESEARCH_PY to the research Python executable when it is not on PATH.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUNS="${RESEARCH_RUNS:-$HERE/../runs}"
YES=0 REUSE=0
CASES=()
usage() { echo 'usage: run-set.sh [--yes] [--reuse-plan] [CASE...]' >&2; exit 2; }
while [ $# -gt 0 ]; do
  case "$1" in
    --yes) YES=1 ;;
    --reuse-plan) REUSE=1 ;;
    -*) usage ;;
    *) CASES+=("$1") ;;
  esac
  shift
done
if [ "${#CASES[@]}" = 0 ]; then
  for path in "$HERE"/cases/*; do
    [ ! -d "$path" ] || CASES+=("$(basename "$path")")
  done
fi
[ "${#CASES[@]}" -gt 0 ] || { echo 'no quality cases found' >&2; exit 2; }
for name in "${CASES[@]}"; do
  case "$name" in ''|*[!A-Za-z0-9._-]*|.|..) usage ;; esac
  [ -f "$HERE/cases/$name/question.md" ] && [ -f "$HERE/cases/$name/facts.tsv" ] || {
    echo "unknown or incomplete case: $name" >&2; exit 2;
  }
done
printf 'Quality cases (reuse-plan=%s):\n' "$REUSE"
printf '  %s\n' "${CASES[@]}"
# Refusal precedes even inbox creation: listing cases must never spend usage.
[ "$YES" = 1 ] || { echo 'refusing: this spends Codex usage; pass --yes to queue these cases' >&2; exit 2; }

PY="${RESEARCH_PY:-python}"
if command -v cygpath >/dev/null 2>&1; then PY="$(cygpath -u "$PY")"; fi
"$PY" -c 'import sys' || exit 2
native() {
  if command -v cygpath >/dev/null 2>&1; then cygpath -m "$1"; else printf '%s\n' "$1"; fi
}
mkdir -p "$RUNS/_inbox" || exit 2
RUNS="$(cd "$RUNS" && pwd)"
STAMP="$(date +%Y%m%d-%H%M%S)-$$"
RESULT=0 INDEX=0
for name in "${CASES[@]}"; do
  INDEX=$((INDEX + 1))
  job="$name-quality-$STAMP-$INDEX"
  pending="$RUNS/_inbox/$job.pending"
  { cat "$HERE/cases/$name/question.md"; [ "$REUSE" = 0 ] || printf '\nreuse-plan: auto\n'; } > "$pending" || exit 2
  # Rename only a whole question, so the watcher cannot take a partial write.
  mv "$pending" "$RUNS/_inbox/$job.md" || exit 2
  printf 'waiting: %s\n' "$job"
  line=""
  while [ -z "$line" ]; do
    if [ -f "$RUNS/_watch.log" ]; then
      line="$(awk -F ' \\| ' -v job="$job" '$2 == job { print; exit }' "$RUNS/_watch.log")"
    fi
    [ -n "$line" ] || sleep "${RESEARCH_WATCH_POLL:-5}"
  done
  IFS='|' read -r finished logged out status <<< "$line"
  out="${out# }"; out="${out% }"; status="${status%$'\r'}"
  if [ "$status" != ' exit 0' ]; then
    echo "watcher failed: $line" >&2; exit 2
  fi
  "$PY" "$(native "$HERE/score.py")" "$(native "$out")" "$name"
  rc=$?
  case "$rc" in 0) ;; 1) RESULT=1 ;; *) exit 2 ;; esac
done
exit "$RESULT"
