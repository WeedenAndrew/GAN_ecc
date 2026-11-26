#!/usr/bin/env bash
# research/test/gate.sh — one command for a handoff part's test gate (Claude, 2026-11-22; v2 23:5x).
# Usage: bash test/gate.sh baseline|after [part-label]
# Runs the six research suites, cache-unit-tests.py and quality-score pytest, each with its env,
# keeps full logs under _to_delete/scratch/gate-<part>-<label>/, and prints a table plus every failed
# check. With "after", it names checks that fail now but did not fail at baseline.
# v2: only stubs.sh and watch-stubs.sh get RESEARCH_QUEUE=0/RESEARCH_CACHE=0 (v1 gave them to all,
#     which hung cache-pivot-stubs); reads "label: P/T" summaries as well as "RESULT:" lines;
#     takes the unit-test count from "Ran N tests" only.
set -uo pipefail
# The gate always tests the shipped models.sh, never a machine's temporary models.local.sh.
export RESEARCH_IGNORE_LOCAL=1
export RESEARCH_CLAUDE_PREFLIGHT=0  # stub claudes print no stream-json init; the preflight is proven on the PC instead
HERE="$(cd "$(dirname "$0")/.." && pwd)"; cd "$HERE"
LABEL="${1:?baseline or after}"; PART="${2:-part}"
OUT="$HERE/_to_delete/scratch/gate-$PART-$LABEL"
[ -e "$OUT" ] && mv "$OUT" "$OUT.old-$(date +%s)"; mkdir -p "$OUT"; : > "$OUT/failed.txt"
OLDENV=(env LC_ALL=C RESEARCH_QUEUE=0 RESEARCH_CACHE=0 RESEARCH_REGISTRY=_to_delete/scratch/test-registry.jsonl)
T="${GATE_TIMEOUT:-900}"
PY=""; for c in "${PYTHON:-}" "py -3" python3; do [ -n "$c" ] && $c -c 'import sys' 2>/dev/null && { PY="$c"; break; }; done
printf 'suite | passed | failed\n'
for s in ${GATE_SUITES:-stubs watch-stubs cache-pivot-stubs cache-watcher-stubs cache-wiring-stubs handoff-watch-stubs}; do
  case "$s" in stubs|watch-stubs) pre=("${OLDENV[@]}") ;; *) pre=(env) ;; esac
  st="$T"; [ "$s" = cache-wiring-stubs ] && st="${GATE_TIMEOUT_WIRING:-1800}"   # 118 checks took ~810s of 900 on 2026-11-25
  "${pre[@]}" timeout "$st" bash "test/$s.sh" > "$OUT/$s.log" 2>&1; rc=$?
  [ "$rc" = 124 ] && echo "  FAIL $s: timed out after ${st}s" >> "$OUT/$s.log"
  r="$(grep -E '^RESULT: [0-9]+ passed, [0-9]+ failed' "$OUT/$s.log" | tail -1)"
  if [ -n "$r" ]; then p="$(sed -E 's/^RESULT: ([0-9]+) passed.*/\1/' <<<"$r")"; f="$(sed -E 's/.* ([0-9]+) failed.*/\1/' <<<"$r")"
  else r="$(grep -E ': [0-9]+/[0-9]+' "$OUT/$s.log" | tail -1)"
    if [ -n "$r" ]; then p="$(sed -E 's/.*: ([0-9]+)\/([0-9]+).*/\1/' <<<"$r")"; t="$(sed -E 's/.*: ([0-9]+)\/([0-9]+).*/\2/' <<<"$r")"; f=$((t-p))
    else p="?"; f="no summary line (exit $rc)"; echo "  $s: no summary line (exit $rc)" >> "$OUT/failed.txt"; fi
  fi
  printf '%s | %s | %s\n' "$s" "$p" "$f"
  grep -E '^ *FAIL ' "$OUT/$s.log" | sed -E "s/^ *FAIL +/  $s: FAIL /" | tee -a "$OUT/failed.txt"
done
if [ -n "$PY" ]; then
  timeout "$T" $PY test/cache-unit-tests.py > "$OUT/cache-unit-tests.log" 2>&1; rc=$?
  n="$(grep -E '^Ran [0-9]+ tests?' "$OUT/cache-unit-tests.log" | tail -1 | sed -E 's/^Ran ([0-9]+) .*/\1/')"
  if [ -z "$n" ]; then printf 'cache-unit-tests | ? | crashed before running (exit %s): %s\n' "$rc" "$(tail -1 "$OUT/cache-unit-tests.log" | cut -c1-100)"
    echo "  cache-unit-tests: crashed: $(tail -1 "$OUT/cache-unit-tests.log" | cut -c1-100)" >> "$OUT/failed.txt"
  else bad=0; for k in $(grep -E '^FAILED \(' "$OUT/cache-unit-tests.log" | tail -1 | grep -oE '[0-9]+'); do bad=$((bad+k)); done
    [ "$rc" != 0 ] && [ "$bad" = 0 ] && bad="exit $rc"
    printf 'cache-unit-tests | %s | %s\n' "$n" "$bad"
    grep -E '^(FAIL|ERROR): ' "$OUT/cache-unit-tests.log" | sed 's/^/  cache-unit-tests: /' | tee -a "$OUT/failed.txt"; fi
  PYTHONDONTWRITEBYTECODE=1 timeout "$T" $PY -m pytest -q -p no:cacheprovider test/test_quality_score.py > "$OUT/quality-score.log" 2>&1; rc=$?
  r="$(grep -E '[0-9]+ (passed|failed|error)' "$OUT/quality-score.log" | tail -1)"
  p="$(grep -oE '[0-9]+ passed' <<<"$r" | cut -d' ' -f1)"
  printf 'quality-score | %s | %s\n' "${p:-0}" "$([ "$rc" = 0 ] && echo 0 || echo "exit $rc")"
  if [ "$rc" != 0 ]; then
    echo "  quality-score: exit $rc: ${r:-no summary line}" | tee -a "$OUT/failed.txt"
    grep -E '^(FAILED|ERROR) ' "$OUT/quality-score.log" | sed 's/^/  quality-score: /' | tee -a "$OUT/failed.txt"
  fi
else
  printf 'cache-unit-tests | ? | no python found (set PYTHON)\n'; echo "  cache-unit-tests: no python" >> "$OUT/failed.txt"
  printf 'quality-score | ? | no python found (set PYTHON)\n'; echo "  quality-score: no python" >> "$OUT/failed.txt"
fi
if [ "$LABEL" = after ]; then B="$HERE/_to_delete/scratch/gate-$PART-baseline/failed.txt"
  if [ -f "$B" ]; then n="$(grep -vxF -f "$B" "$OUT/failed.txt")"
    [ -z "$n" ] && echo "NEW FAILURES: none" || { echo "NEW FAILURES (this part's bugs):"; printf '%s\n' "$n"; }
  else echo "NEW FAILURES: unknown (no baseline for $PART)"; fi
fi
echo "logs: $OUT"
