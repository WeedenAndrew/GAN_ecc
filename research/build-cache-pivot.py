from pathlib import Path
p = Path(__file__).resolve().parent
s = (p / 'run.sh').read_text(encoding='utf-8')
s = s.replace('PAIR=0 OUT="" MAPTO="" Q="" RONLY=""', 'PAIR=0 OUT="" MAPTO="" Q="" RONLY="" FRESH=0')
s = s.replace('    --pair)   PAIR=1 ;;', '    --fresh) FRESH=1 ;;\n    --pair)   PAIR=1 ;;')
anchor = '# ---------- sources -> sections -> catalog ----------'
queue = r'''
# Queue failures must never prevent research. The adapter serializes decisions.
QUEUE_CLAIMED=0 QUEUE_RESULT=failed QUEUE_HB=""
REGISTRY="${RESEARCH_REGISTRY:-${RESEARCH_RUNS:-$HERE/runs}/_registry.jsonl}"
RESEARCH_PY="${RESEARCH_PY:-${FETCH_EXE:-}}"
if [ -z "$RESEARCH_PY" ] && [ -f "$HERE/queue_core_cli.py" ]; then
  if [ -n "${RESEARCH_FETCH_PYTHONS:-}" ]; then IFS=';' read -ra FETCH_PYTHONS <<< "$RESEARCH_FETCH_PYTHONS"; fi
  for cand in "${FETCH_PYTHONS[@]}"; do
    read -ra cmd <<< "$cand"
    RESEARCH_PY="$(timeout 30 "${cmd[@]}" -c 'import sys; print(sys.executable)' < /dev/null 2>/dev/null | tr -d '\r' | tail -1)" || RESEARCH_PY=""
    [ -z "$RESEARCH_PY" ] || break
  done
fi
queue_cleanup() {
  local rc=$?
  [ -z "$QUEUE_HB" ] || { kill "$QUEUE_HB" 2>/dev/null; wait "$QUEUE_HB" 2>/dev/null; }
  if [ "$QUEUE_CLAIMED" = 1 ]; then
    [ ! -s "$OUT/map.md" ] || QUEUE_RESULT=map
    "$RESEARCH_PY" "$HERE/queue_core_cli.py" finish --registry "$REGISTRY" --out "$OUT" --outcome "$QUEUE_RESULT" || echo 'queue: failed to release claim' >&2
  fi
  rm -rf "$WORK"
  return "$rc"
}
trap queue_cleanup EXIT
if [ "${RESEARCH_QUEUE:-1}" != 0 ] && [ -z "$RONLY" ]; then
  if [ -n "$RESEARCH_PY" ] && [ -f "$HERE/queue_core_cli.py" ]; then
    qargs=(); [ "$FRESH" = 0 ] || qargs+=(--fresh)
    "$RESEARCH_PY" "$HERE/queue_core_cli.py" start --registry "$REGISTRY" --question "$Q" --out "$OUT" --pid "$$" "${qargs[@]}" > "$WORK/queue-result"
    qrc=$?; log "queue: $(cat "$WORK/queue-result")"
    case "$qrc" in
      6) mkdir -p "$OUT"; cp "$LOGF" "$OUT/run.log"; cat "$WORK/queue-result"; exit 6 ;;
      10) cp "$LOGF" "$OUT/run.log"; [ -z "$MAPTO" ] || cp "$OUT/map.md" "$MAPTO"; cat "$WORK/queue-result"; exit 0 ;;
      0) QUEUE_CLAIMED=1
         (while sleep 30; do "$RESEARCH_PY" "$HERE/queue_core_cli.py" heartbeat --registry "$REGISTRY" --out "$OUT" || break; done) &
         QUEUE_HB=$! ;;
      *) log 'queue skipped: adapter unavailable' ;;
    esac
  else
    log 'queue skipped: no Python or queue adapter found'
  fi
fi
PIVOT_FORCE=0
if grep -qiE '^pivot:[[:space:]]*force[[:space:]]*$' "$Q"; then
  PIVOT_FORCE=1; log 'pivot=forced'
fi
'''
s = s.replace(anchor, queue + '\n' + anchor)
s = s.replace('  trap - HUP INT TERM', '  QUEUE_RESULT=interrupted\n  trap - HUP INT TERM')
# A heartbeat is a background job too, so wait only for the workers here.
s = s.replace('  for i in $(seq 1 "$N"); do\n    { cat "$HERE/prompts/worker.md"', '  local pids=()\n  for i in $(seq 1 "$N"); do\n    { cat "$HERE/prompts/worker.md"')
s = s.replace("      printf '\\n\\n# YOUR SECTION\\n\\n';", "      if [ \"${RESEARCH_PIVOT:-1}\" != 0 ]; then\n        printf '\\nYou may end with at most one final line: PIVOT: <what changes the plan> — <the one lookup that settles it>. Do so only when needed.\\n'\n        [ \"$PIVOT_FORCE\" = 0 ] || [ \"$i\" != 1 ] || printf '\\nFORCED PIVOT TEST: You must end with one PIVOT: line naming one follow-up lookup.\\n'\n      fi\n      printf '\\n\\n# YOUR SECTION\\n\\n';")
s = s.replace('      echo $? > "$P/w$i.rc" ) &\n  done\n  wait', '      echo $? > "$P/w$i.rc" ) &\n    pids+=("$!")\n  done\n  for pid in "${pids[@]}"; do wait "$pid"; done')
pivot = r'''
  # One optional planner call, with at most two lean tasks. No recursive pivot.
  local pivots="" input_tokens first_brief="$BRIEF" first_n="$N" first_sec="$SEC" first_nq="$NQ" first_max="$MAX_WORKERS"
  for i in $(seq 1 "$N"); do
    line="$(printf '%s\n' "${ANS[$side:$i]}" | sed '/^[[:space:]]*$/d' | tail -1)"
    case "$line" in PIVOT:\ *) pivots+="$line"$'\n' ;; esac
  done
  if [ "$PIVOT_FORCE" = 1 ]; then printf '\nForced test: pivot: force requested for worker 1.\n' >> "$WORK/coverage.md"; fi
  if [ "${RESEARCH_PIVOT:-1}" != 0 ] && [ -n "$pivots" ]; then
    input_tokens="$(usage_total | sed -n 's/.* in=\([0-9]*\).*/\1/p')"; input_tokens="${input_tokens:-0}"
    if [ "$input_tokens" -gt "${RESEARCH_PIVOT_CEILING:-400000}" ]; then
      log "pivot skipped: ceiling input=$input_tokens"
      printf '\nPivot round skipped: round 1 input tokens %s exceeded the ceiling %s.\n' "$input_tokens" "${RESEARCH_PIVOT_CEILING:-400000}" >> "$WORK/coverage.md"
    else
      mkdir -p "$WORK/pivot-sections"; : > "$WORK/pivot-sections/catalog.tsv"
      { cat "$HERE/prompts/planner.md"
        printf '\n# QUESTION\n%s\n# CATALOG\n(no attached files)\n# FIRST BRIEF\n%s\n# PIVOTS\n%s\n' "$QTEXT" "$BRIEF" "$pivots"
        printf '\nROUND 2: Return at most two Worker sections, with Owns: (none). Only settle the pivot lookups. Do not repeat the original research. You may return no workers. No further pivot round is possible.\n'
      } > "$WORK/planner-round2.in"
      BRIEF="$(run_stage planner-round2 "$PLANNER_CLI" "$PLANNER_MODEL" "$PLANNER_EFFORT" web "$WORK" < "$WORK/planner-round2.in" 2> "$WORK/planner-round2.err")" || fail planner-round2 "$(cat "$WORK/planner-round2.err")"
      split_brief
      SEC="$WORK/pivot-sections"; NQ=0; MAX_WORKERS=2
      if [ "$N" != 0 ]; then
        check_brief > "$WORK/problems"
        [ ! -s "$WORK/problems" ] || fail planner-round2 "invalid pivot brief: $(tr '\n' ';' < "$WORK/problems")"
      fi
      log "pivot round=2 workers=$N attachments=0"
      for i in $(seq 1 "$N"); do
        { cat "$HERE/prompts/worker.md"
          printf '\n# QUESTION\n%s\n# YOUR SECTION\n' "$QTEXT"; cat "$WORK/wsec$i"
          printf '\n# BRIEF\n%s\n# YOUR SOURCE SECTIONS\n(none; round 2 has no attached files)\nNo more pivot rounds are permitted.\n' "$BRIEF"
        } > "$P/round2-$i.in"
        ANS[$side:round2-$i]="$(run_stage "worker-round2-$side$i" "${!wc}" "${!wm}" "${!we}" web "$P" < "$P/round2-$i.in" 2> "$P/round2-$i.err")" || fail "worker-round2-$side$i" "$(cat "$P/round2-$i.err")"
      done
      printf '%s\n' "$BRIEF" > "$OUT/brief-round2.md"
      printf '\nPivot round: %s workers, no attached files.\n' "$N" >> "$WORK/coverage.md"
      BRIEF="$first_brief"; N="$first_n"; SEC="$first_sec"; NQ="$first_nq"; MAX_WORKERS="$first_max"
    fi
  fi
'''
s = s.replace('  { cat "$HERE/prompts/synth.md"', pivot + '\n  { cat "$HERE/prompts/synth.md"')
s = s.replace("    printf '\\n\\n# PRIOR RESEARCH\\n\\n%s\\n\\n# KNOWN CONCEPTS\\n\\n%s\\n' \"$PRIOR\" \"$KNOWN\"\n  } > \"$P/synth.in\"", "    for i in 1 2; do [ -z \"${ANS[$side:round2-$i]:-}\" ] || printf '\\n## Round 2 worker %s\\n%s\\n' \"$i\" \"${ANS[$side:round2-$i]}\"; done\n    printf '\\n\\n# PRIOR RESEARCH\\n\\n%s\\n\\n# KNOWN CONCEPTS\\n\\n%s\\n' \"$PRIOR\" \"$KNOWN\"\n  } > \"$P/synth.in\"\n  mkdir -p \"$OUT\"; cp \"$P/synth.in\" \"$OUT/overview-input-$side.md\"")
# Keep generated round-2 brief available even when the queue is disabled.
s = s.replace('      printf \'%s\\n\' "$BRIEF" > "$OUT/brief-round2.md"', '      mkdir -p "$OUT"; printf \'%s\\n\' "$BRIEF" > "$OUT/brief-round2.md"')
(p / 'run.sh.new').write_text(s, encoding='utf-8', newline='\n')
