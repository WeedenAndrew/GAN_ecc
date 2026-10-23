#!/usr/bin/env bash
# research/run.sh — one /deep-research run, end to end.
#
#   PLANNER  (strongest) -> tool brief
#   WORKERS  (cheapest)  -> answers, one URL per claim       } pass a
#   SYNTH    (strongest) -> map, ending in YOUR CALL         }
#   --pair: pass b on the other CLI, from the same brief, isolated
#   READER   (fresh, strongest, wrote neither) -> merged map
#   -> concepts appended to the index -> stop at YOUR CALL
#
# Usage:  research/run.sh [--pair] [--out DIR] [--map-to FILE] <question-file>
#         research/run.sh --reader-only <run-folder> [--map-to FILE]   (redo only the merge)
#
# The question file is free markdown. Lines of the form
#   file: <path>     inline that file's text for every stage (relative to the question file)
#   dir:  <path>     inline a file listing of that folder
# Exit: 0 map written · 2 usage · 3 a stage failed (no map.md written).
#
# Isolation: every agent runs in its own empty temp dir. A pass's answers and
# map are held in memory and its temp files are deleted before the other pass
# starts, so neither pass can read the other's output from disk. Nothing is
# written to the run folder until the run ends, or fails.

set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=models.sh
source "$HERE/models.sh"
INDEX="${RESEARCH_INDEX:-$HERE/concepts.md}"

usage() { sed -n '11,17p' "$0" | sed 's/^# \{0,1\}//' >&2; exit 2; }
PAIR=0 OUT="" MAPTO="" Q="" RONLY=""
while [ $# -gt 0 ]; do
  case "$1" in
    --pair)   PAIR=1 ;;
    --out)    OUT="${2:-}"; [ -n "$OUT" ] || usage; shift ;;
    --map-to) MAPTO="${2:-}"; [ -n "$MAPTO" ] || usage; shift ;;
    --reader-only) RONLY="${2:-}"; [ -n "$RONLY" ] || usage; shift ;;
    -h|--help) usage ;;
    -*) echo "unknown flag: $1" >&2; usage ;;
    *)  [ -z "$Q" ] || usage; Q="$1" ;;
  esac
  shift
done
if [ -n "$RONLY" ]; then
  # Recovery: both passes finished and were saved, but the merge did not.
  [ -z "$Q" ] || usage
  for f in question.md brief.md pass-a/map.md pass-b/map.md; do
    [ -s "$RONLY/$f" ] || { echo "--reader-only needs $RONLY/$f (a pair run whose passes both finished)" >&2; exit 2; }
  done
  Q="$RONLY/question.md"; OUT="$(cd "$RONLY" && pwd)"; PAIR=1
fi
[ -n "$Q" ] && [ -f "$Q" ] || usage
[ -z "$MAPTO" ] || [ ! -e "$MAPTO" ] || { echo "refusing: $MAPTO already exists" >&2; exit 2; }

topath() {  # Windows paths from Git Bash -> unix form, when cygpath exists
  if command -v cygpath >/dev/null 2>&1; then cygpath -u "$1"; else printf '%s\n' "$1"; fi
}

CLAUDE_BIN="${CLAUDE_BIN:-claude}"
if [ -z "${CODEX_BIN:-}" ]; then
  # An old codex can shadow the npm one on PATH (Andrew's machine), so prefer npm's.
  CODEX_BIN=codex
  if np="$(npm prefix -g 2>/dev/null)" && [ -n "$np" ]; then
    np="$(topath "$np")"
    for c in "$np/codex" "$np/bin/codex"; do [ -x "$c" ] && { CODEX_BIN="$c"; break; }; done
  fi
fi

# ---------- inputs ----------
QDIR="$(cd "$(dirname "$Q")" && pwd)"
QTEXT="$(cat "$Q")"
FILES_TXT=""
while IFS= read -r line; do
  line="${line%$'\r'}"; kind="${line%%:*}"; p="${line#*:}"; p="${p#"${p%%[![:space:]]*}"}"
  case "$p" in /*|[A-Za-z]:*) p="$(topath "$p")" ;; *) p="$QDIR/$p" ;; esac
  if [ "$kind" = file ]; then
    [ -f "$p" ] || { echo "question names a missing file: $p" >&2; exit 2; }
    FILES_TXT+=$'\n'"=== FILE: ${line#*: } ==="$'\n'"$(head -c 20000 "$p")"$'\n'
  else
    [ -d "$p" ] || { echo "question names a missing folder: $p" >&2; exit 2; }
    FILES_TXT+=$'\n'"=== LISTING: ${line#*: } ==="$'\n'"$(cd "$p" && find . -maxdepth 3 -not -path '*/.git*' | sort | head -300)"$'\n'
  fi
done < <([ -n "$RONLY" ] || grep -E '^(file|dir):' "$Q" || true)   # --reader-only needs no files
[ "${#FILES_TXT}" -le 120000 ] || { echo "inlined files exceed 120000 chars; point at fewer files" >&2; exit 2; }

STAMP="$(date +%Y%m%d-%H%M%S)"
SLUG="$(grep -m1 -v '^[[:space:]]*$' "$Q" | sed 's/^#* *//' | tr 'A-Z' 'a-z' | tr -cs 'a-z0-9' '-' | sed 's/^-*//; s/-*$//' | cut -c1-40)"
OUT="${OUT:-$HERE/runs/${SLUG:-run}-$STAMP}"
[ ! -e "$OUT/map.md" ] || { echo "refusing: $OUT already holds a map.md" >&2; exit 2; }

WORK="$(mktemp -d "${TMPDIR:-/tmp}/research.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT
LOGF="$WORK/run.log"
[ -z "$RONLY" ] || [ ! -f "$OUT/run.log" ] || cat "$OUT/run.log" > "$LOGF"
log() { printf '%s %s\n' "$(date +%H:%M:%S)" "$*" >> "$LOGF"; }
exec 3>&2   # progress goes here, so a long run never looks frozen
say() { printf '[%s] %s\n' "$(date +%H:%M:%S)" "$*" >&3; }
say "run folder: $OUT"
log "question=$Q pair=$PAIR out=$OUT"

# ---------- concept index ----------
prior_rows() {
  [ -f "$INDEX" ] || return 0
  printf '%s\n' "$QTEXT" | tr 'A-Z' 'a-z' | tr -cs 'a-z0-9' '\n' | awk 'length($0)>=4' | sort -u > "$WORK/qwords"
  awk -F'|' 'NR==FNR { q[$0]=1; next }
    /^\| [a-z0-9]/ && $2 !~ /^ *concept *$/ {
      c=$2; gsub(/ /,"",c); n=split(c,part,"-")
      for (i=1;i<=n;i++) if (length(part[i])>=4 && (part[i] in q)) { print; if (++k>=20) exit; break }
    }' "$WORK/qwords" "$INDEX"
}
known_concepts() {
  [ -f "$INDEX" ] || return 0
  awk -F'|' '/^\| [a-z0-9]/ && $2 !~ /^ *concept *$/ { gsub(/ /,"",$2); print $2 }' "$INDEX" | sort -u | tr '\n' ' '
}
PRIOR="$(prior_rows)"; KNOWN="$(known_concepts)"
[ -n "$PRIOR" ] || PRIOR="(none)"; [ -n "$KNOWN" ] || KNOWN="(none yet)"
log "prior_rows=$( [ "$PRIOR" = "(none)" ] && echo 0 || printf '%s\n' "$PRIOR" | wc -l | tr -d ' ')"

update_index() {  # $1 map text, $2 map path as recorded
  local today n=0 line c f
  today="$(date +%Y-%m-%d)"
  [ -f "$INDEX" ] || printf '%s\n' "# Concept index" "" \
    "One row per concept per finished map. Written by research/run.sh; edit by hand only to fix a wrong row." \
    "A run whose question shares a word (4+ letters) with a concept name gets that row as prior research." "" \
    "| concept | map | date | finding |" "|---|---|---|---|" > "$INDEX"
  while IFS= read -r line; do
    c="$(printf '%s' "${line%%:*}" | tr -d ' ' | tr 'A-Z' 'a-z')"
    f="$(printf '%s' "${line#*:}" | sed 's/^[[:space:]]*//; s/|/\//g')"
    if [[ "$line" != *:* || ! "$c" =~ ^[a-z0-9][a-z0-9-]*$ ]]; then log "concept line skipped: $line"; continue; fi
    grep -qF "| $c | $2 |" "$INDEX" || { printf '| %s | %s | %s | %s |\n' "$c" "$2" "$today" "$f" >> "$INDEX"; n=$((n+1)); }
  done < <(printf '%s\n' "$1" | awk '/^```concepts/{f=1; next} f && /^```/{exit} f && NF')
  log "concepts_indexed=$n"
  [ "$n" -gt 0 ] || echo "warning: the map had no concepts block; the index was not updated" >&2
}

# ---------- one agent call ----------
NOFILE="Read Write Edit Bash Glob Grep NotebookEdit Agent Task"
run_stage() {  # NAME CLI MODEL EFFORT web|noweb PARENT ; prompt on stdin -> answer on stdout
  # The agent runs in $dir/cwd, which is empty. Its answer and stderr are
  # captured beside it in $dir, never inside the folder the agent can see.
  local name=$1 cli=$2 model=$3 effort=$4 web=$5 parent=$6 dir rc t0
  dir="$(mktemp -d "$parent/$name.XXXX")"; mkdir "$dir/cwd"; t0=$(date +%s)
  say "$name running ($cli $model, $effort effort)..."
  case "$cli" in
    claude)
      if [ "$web" = web ]; then
        (cd "$dir/cwd" && "$CLAUDE_BIN" -p --model "$model" --effort "$effort" --strict-mcp-config \
          --allowedTools WebSearch WebFetch --disallowedTools $NOFILE) > "$dir/answer.md" 2> "$dir/err"
      else
        (cd "$dir/cwd" && "$CLAUDE_BIN" -p --model "$model" --effort "$effort" --strict-mcp-config \
          --disallowedTools $NOFILE WebSearch WebFetch) > "$dir/answer.md" 2> "$dir/err"
      fi; rc=$? ;;
    codex)
      local search=(); [ "$web" = web ] && search=(--search)
      (cd "$dir/cwd" && "$CODEX_BIN" "${search[@]}" exec -m "$model" -c model_reasoning_effort="$effort" \
        --sandbox read-only --skip-git-repo-check --ephemeral -o "$dir/answer.md" -) > "$dir/stdout" 2> "$dir/err"
      rc=$? ;;
    *) echo "unknown CLI '$cli' in models.sh" > "$dir/err"; rc=9 ;;
  esac
  log "stage=$name cli=$cli model=$model effort=$effort $web rc=$rc secs=$(( $(date +%s) - t0 ))"
  if [ "$rc" -eq 0 ]; then say "$name done in $(( $(date +%s) - t0 ))s"; else say "$name FAILED (exit $rc)"; fi
  if [ "$rc" -ne 0 ]; then echo "exit $rc: $(tail -c 600 "$dir/err" | tr '\n' ' ')" >&2; rm -rf "$dir"; return 1; fi
  if [ ! -s "$dir/answer.md" ]; then echo "empty answer" >&2; rm -rf "$dir"; return 1; fi
  cat "$dir/answer.md"; rm -rf "$dir"
}

# ---------- held results, written only at the end (or on failure) ----------
BRIEF="" READER_IN="" FINAL=""
declare -A ANS MAPS NW
write_held() {
  mkdir -p "$OUT"
  [ "$Q" -ef "$OUT/question.md" ] || cp "$Q" "$OUT/question.md"
  [ -z "$BRIEF" ] || printf '%s\n' "$BRIEF" > "$OUT/brief.md"
  local k side i
  for k in "${!ANS[@]}"; do side="${k%%:*}"; i="${k#*:}"; mkdir -p "$OUT/pass-$side"; printf '%s\n' "${ANS[$k]}" > "$OUT/pass-$side/worker-$i.md"; done
  for side in "${!MAPS[@]}"; do mkdir -p "$OUT/pass-$side"; printf '%s\n' "${MAPS[$side]}" > "$OUT/pass-$side/map.md"; done
  [ -z "$READER_IN" ] || printf '%s\n' "$READER_IN" > "$OUT/reader-input.md"
  cp "$LOGF" "$OUT/run.log"
}
fail() {  # STAGE REASON
  log "FAILED stage=$1 reason=$2"
  write_held
  printf 'stage: %s\nreason: %s\n' "$1" "$2" > "$OUT/FAILED"
  echo "RESEARCH FAILED at stage '$1': $2" >&2
  echo "No map.md was written. What finished is in $OUT" >&2
  exit 3
}
has_call() { printf '%s\n' "$1" | grep -q '^## YOUR CALL'; }
CUR=start
on_signal() {  # window closed, Ctrl+C, kill: save what finished, mark it, stop
  trap - HUP INT TERM
  kill $(jobs -p) 2>/dev/null
  fail "$CUR" "interrupted (window closed, Ctrl+C or kill) while '$CUR' ran"
}
trap on_signal HUP INT TERM

if [ -z "$RONLY" ]; then
# ---------- 1. planner ----------
CUR=planner
{ cat "$HERE/prompts/planner.md"
  printf '\n\n# QUESTION\n\n%s\n\n# FILES\n%s\n\n# KNOWN LIMITS\n\n' "$QTEXT" "${FILES_TXT:-(none)}"
  cat "$HERE/limits.md"
  printf '\n\n# PRIOR RESEARCH\n\n%s\n\n# KNOWN CONCEPTS\n\n%s\n' "$PRIOR" "$KNOWN"
} > "$WORK/planner.in"
BRIEF="$(run_stage planner "$PLANNER_CLI" "$PLANNER_MODEL" "$PLANNER_EFFORT" web "$WORK" < "$WORK/planner.in" 2> "$WORK/planner.err")" \
  || fail planner "$(cat "$WORK/planner.err")"

# split the brief into one section per worker
printf '%s\n' "$BRIEF" | awk -v d="$WORK" '
  /^### Worker / { n++; f=d "/sec" n; print > f; next }
  /^## / { f="" }
  f { print >> f }
  END { print n+0 > (d "/nsec") }'
N="$(cat "$WORK/nsec")"
[ "$N" -ge 1 ] || fail planner "the brief has no '### Worker' sections"
[ "$N" -le "$MAX_WORKERS" ] || fail planner "the brief asks for $N workers; MAX_WORKERS is $MAX_WORKERS"
log "workers=$N"

# ---------- 2. one pass ----------
run_pass() {  # a|b
  local side=$1 S P i rc wc wm we sc sm se
  S="$(printf '%s' "$side" | tr 'a-z' 'A-Z')"
  wc="WORKER_${S}_CLI"; wm="WORKER_${S}_MODEL"; we="WORKER_${S}_EFFORT"
  sc="SYNTH_${S}_CLI";  sm="SYNTH_${S}_MODEL";  se="SYNTH_${S}_EFFORT"
  P="$WORK/pass-$side"; mkdir -p "$P"; CUR="workers-$side"
  for i in $(seq 1 "$N"); do
    { cat "$HERE/prompts/worker.md"
      printf '\n\n# YOUR SECTION\n\n'; cat "$WORK/sec$i"
      printf '\n\n# BRIEF\n\n%s\n\n# FILES\n%s\n' "$BRIEF" "${FILES_TXT:-(none)}"
    } > "$P/w$i.in"
    ( run_stage "worker-$side$i" "${!wc}" "${!wm}" "${!we}" web "$P" < "$P/w$i.in" > "$P/w$i.out" 2> "$P/w$i.err"
      echo $? > "$P/w$i.rc" ) &
  done
  wait
  for i in $(seq 1 "$N"); do
    rc="$(cat "$P/w$i.rc")"
    [ "$rc" = 0 ] || { local why; why="$(cat "$P/w$i.err")"; rm -rf "$P"; fail "worker-$side$i" "$why"; }
    ANS[$side:$i]="$(cat "$P/w$i.out")"
  done
  { cat "$HERE/prompts/synth.md"
    printf '\n\n# QUESTION\n\n%s\n\n# FILES\n%s\n\n# BRIEF\n\n%s\n\n# WORKER ANSWERS\n' "$QTEXT" "${FILES_TXT:-(none)}" "$BRIEF"
    for i in $(seq 1 "$N"); do printf '\n## Worker %s\n\n%s\n' "$i" "${ANS[$side:$i]}"; done
    printf '\n\n# PRIOR RESEARCH\n\n%s\n\n# KNOWN CONCEPTS\n\n%s\n' "$PRIOR" "$KNOWN"
  } > "$P/synth.in"
  local map; CUR="synth-$side"
  map="$(run_stage "synth-$side" "${!sc}" "${!sm}" "${!se}" noweb "$P" < "$P/synth.in" 2> "$P/synth.err")" \
    || { local why; why="$(cat "$P/synth.err")"; rm -rf "$P"; fail "synth-$side" "$why"; }
  rm -rf "$P"   # nothing of this pass stays on disk
  has_call "$map" || { MAPS[$side]="$map"; fail "synth-$side" "the map has no '## YOUR CALL' section"; }
  MAPS[$side]="$map"
}

run_pass a
if [ "$PAIR" = 1 ]; then
  run_pass b
  # Both passes are done, so neither can read the other any more. Save them
  # now: if the merge is interrupted, `--reader-only` redoes just the merge.
  write_held
  say "both passes saved in $OUT"
fi
else
  BRIEF="$(cat "$OUT/brief.md")"; MAPS[a]="$(cat "$OUT/pass-a/map.md")"; MAPS[b]="$(cat "$OUT/pass-b/map.md")"
  [ ! -e "$OUT/FAILED" ] || mv "$OUT/FAILED" "$OUT/FAILED.before-reader-only"
  log "reader-only: merging the saved passes in $OUT"
fi

# ---------- 3. blind reader (pair runs only) ----------
if [ "$PAIR" = 1 ]; then
  CUR=reader
  scrub() {  # vendor and model names -> [model], URLs left intact
    perl -pe 's{(https?://\S+)|\b(claude|anthropic|opus|sonnet|haiku|codex|openai|chatgpt|gpt(?:-[a-z0-9.]+)*|luna|sol)\b}{defined $1 ? $1 : "[model]"}gie'
  }
  if [ $((RANDOM % 2)) -eq 0 ]; then o1=a o2=b; else o1=b o2=a; fi
  READER_IN="$( { cat "$HERE/prompts/reader.md"
      printf '\n\n# QUESTION\n\n%s\n\n# BRIEF (shared by both passes)\n\n%s\n' "$QTEXT" "$BRIEF"
      printf '\n\n# Map 1\n\n%s\n\n# Map 2\n\n%s\n' "${MAPS[$o1]}" "${MAPS[$o2]}"
      printf '\n\n# KNOWN CONCEPTS\n\n%s\n' "$KNOWN"; } | scrub )"
  FINAL="$(printf '%s\n' "$READER_IN" | run_stage reader "$READER_CLI" "$READER_MODEL" "$READER_EFFORT" web "$WORK" 2> "$WORK/reader.err")" \
    || fail reader "$(cat "$WORK/reader.err")"
  log "reader_order: Map 1 = pass-$o1, Map 2 = pass-$o2"
  has_call "$FINAL" || fail reader "the merged map has no '## YOUR CALL' section"
else
  FINAL="${MAPS[a]}"
fi
CUR=write

# ---------- 4. write, index, stop ----------
write_held
printf '%s\n' "$FINAL" > "$OUT/map.md"
case "$OUT" in "$HERE"/*) REC="research/${OUT#"$HERE"/}/map.md" ;; *) REC="$OUT/map.md" ;; esac
if [ -n "$MAPTO" ]; then
  mkdir -p "$(dirname "$MAPTO")" && cp "$OUT/map.md" "$MAPTO" && REC="$MAPTO"
fi
update_index "$FINAL" "$REC"
cp "$LOGF" "$OUT/run.log"
echo "MAP WRITTEN: $OUT/map.md${MAPTO:+ (copied to $MAPTO)}"
echo "It ends at YOUR CALL. Pick a route in your own words."
