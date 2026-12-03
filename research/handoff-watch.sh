#!/usr/bin/env bash
# research/handoff-watch.sh: runs approved, chunked Codex handoff jobs on its own (Andrew, 2026-11-18:
# "establish a watcher for these handoffs to run automatically").
#
# A job is a folder research/handoffs/<job>/ holding common.md and part-NN.md files (the chunked
# format of run-parts.cmd). The watcher runs a job only when BOTH are true:
#   - the folder holds a file named READY (Claude or Andrew drops it when the job is ready), and
#   - the job's sha256 (its sandbox file if any, common.md, then every part-NN.md in order) is listed in
#     research/handoffs/approved-jobs.txt. Claude adds that line only when Andrew approves the job in
#     chat; editing any part afterwards changes the hash, and the job is refused until re-approved.
# A job runs in Codex's workspace-write sandbox unless its folder holds a file "sandbox" whose one line is
# danger-full-access (no sandbox: for jobs that must reach Docker or local services). That file is part of
# the hash, so full access only ever comes with Andrew's approval. Any other value parks the job.
# Each part runs as its own fresh codex exec session, pruned like run-parts.cmd; a part that ends
# "PART RESULT: DONE" gets a .done file. A part that hits a ChatGPT usage limit is retried after the
# reset time Codex reports (plus 2 minutes); any other stop parks the job (STOPPED file) until a human
# looks. One job at a time; the watcher never runs a job that run-parts.cmd is running (job lock).
# Usage: research/handoff-watch.sh [--once]   (--once: handle what is ready now, then exit; tests)
# Settings: HANDOFF_POLL (seconds, 30), HANDOFF_WAIT_MAX (longest usage-limit wait, seconds, 21600).
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
H="${HANDOFF_DIR:-$HERE/handoffs}"
APPROVED="${HANDOFF_APPROVED:-$H/approved-jobs.txt}"
LOG="$H/_handoff-watch.log"; ALIVE="$H/_handoff-watch.alive"; LOCK="$H/_handoff-watch.lock"
POLL="${HANDOFF_POLL:-30}"; WAIT_MAX="${HANDOFF_WAIT_MAX:-21600}"; ONCE=0
[ "${1:-}" = --once ] && ONCE=1
topath() { if command -v cygpath >/dev/null 2>&1; then cygpath -u "$1"; else printf '%s\n' "$1"; fi; }
CODEX_BIN_SET="${CODEX_BIN:-}"
# 2026-11-30 10:51 AM, Andrew: "switch all applicable sol applications to 6.2 Sol". 6.2 needs the
# newer CLI kept in research/runs/_tools (the PATH one rejects it); used only when CODEX_BIN was not given.
CODEX_62="$HERE/runs/_tools/codex-cli-0.172.0/node_modules/@openai/codex-win32-x64/vendor/x86_64-pc-windows-msvc/bin/codex.exe"
if [ -z "${CODEX_BIN:-}" ]; then
  CODEX_BIN=codex
  if np="$(npm prefix -g 2>/dev/null)" && [ -n "$np" ]; then np="$(topath "$np")"
    for c in "$np/codex" "$np/bin/codex"; do [ -x "$c" ] && { CODEX_BIN="$c"; break; }; done; fi
fi
say() { printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*" | tee -a "$LOG"; }
job_sha() { local d=$1; { [ ! -f "$d/sandbox" ] || cat "$d/sandbox"; [ ! -f "$d/model" ] || { printf "model:"; cat "$d/model"; }; cat "$d/common.md" $(ls "$d"/part-[0-9][0-9].md 2>/dev/null | sort); } 2>/dev/null | sha256sum | cut -d' ' -f1; }
job_sandbox() { local v=""; [ -f "$1/sandbox" ] && v="$(tr -d '[:space:]' < "$1/sandbox")"; printf '%s' "${v:-workspace-write}"; }
job_codex() { case "$(job_model "$1")" in gpt-6.2-*) [ -z "$CODEX_BIN_SET" ] && [ -x "$CODEX_62" ] && { printf '%s' "$CODEX_62"; return; } ;; esac; printf '%s' "$CODEX_BIN"; }
job_model() { local v=""; [ -f "$1/model" ] && v="$(tr -d '[:space:]' < "$1/model")"; printf '%s' "${v:-${HANDOFF_MODEL:-gpt-6-astra}}"; }  # optional per-job model file, part of the hash
mkdir -p "$H"
if ! mkdir "$LOCK" 2>/dev/null; then
  old="$(cat "$LOCK/pid" 2>/dev/null)"
  if [ -n "$old" ] && kill -0 "$old" 2>/dev/null; then echo "another handoff watcher is running (pid $old)" >&2; exit 2; fi
  rm -rf "$LOCK"; mkdir "$LOCK"
fi
echo $$ > "$LOCK/pid"; trap 'rm -rf "$LOCK"' EXIT
say "handoff watcher started (pid $$), watching $H"

run_part() {  # JOBDIR PART -> 0 done, 1 stopped, 2 usage limit (sets WAIT_UNTIL)
  local d=$1 p=$2 rc
  cat "$d/common.md" "$d/$p.md" > "$d/current-prompt.md"
  echo "Started $(date '+%Y-%m-%d %H:%M:%S') (handoff watcher)" > "$d/$p-launch.log"
  (cd "$HERE/../.." && "$(job_codex "$d")" exec -m "$(job_model "$d")" -c model_reasoning_effort=medium \
     -c features.unified_exec=false -c tool_output_token_limit=8000 -c model_auto_compact_token_limit=120000 \
     --sandbox "$(job_sandbox "$d")" --skip-git-repo-check --json -o "$d/$p-report.md" - \
     < "$d/current-prompt.md" > "$d/$p-events.jsonl" 2>> "$d/$p-launch.log"); rc=$?
  echo "Exit $rc $(date '+%Y-%m-%d %H:%M:%S')" >> "$d/$p-launch.log"
  if grep -q 'PART RESULT: DONE' "$d/$p-report.md" 2>/dev/null; then return 0; fi
  WAIT_UNTIL="$(grep -ho 'try again at [0-9:]\+ *[AP]M' "$d/$p-events.jsonl" "$d/$p-launch.log" 2>/dev/null | tail -1 | sed 's/try again at //')"
  [ -n "$WAIT_UNTIL" ] && return 2
  return 1
}

handle_job() {  # JOBDIR
  local d=$1 job sha p t now secs
  job="$(basename "$d")"
  [ ! -f "$d/CLAUDE-PROMPT.md" ] && [ ! -e "$d/OVERSEER-CARD" ] || return 0  # Other universal watcher lanes own these jobs.
  [ -e "$d/READY" ] && [ ! -e "$d/STOPPED" ] && [ ! -e "$d/DONE" ] || return 0
  [ -s "$d/common.md" ] && ls "$d"/part-[0-9][0-9].md >/dev/null 2>&1 || { say "$job: READY but no common.md or parts; parked"; echo "no common.md or parts" > "$d/STOPPED"; return 0; }
  sha="$(job_sha "$d")"
  grep -q "^$sha " "$APPROVED" 2>/dev/null || { say "$job: not approved (sha256 $sha is not in approved-jobs.txt); waiting for Andrew's approval"; echo "not approved: sha256 $sha" > "$d/STOPPED"; return 0; }
  case "$(job_sandbox "$d")" in workspace-write|danger-full-access) ;; *) say "$job: unknown sandbox '$(job_sandbox "$d")'; parked"; echo "unknown sandbox value" > "$d/STOPPED"; return 0 ;; esac
  # 2026-11-26 4:35 AM, Andrew chose "Add Sol to allowlist" (gpt-6.1-sol, the GAN builder model).
  # 2026-11-30 10:51 AM: gpt-6.2-sol added ("switch all applicable sol applications to 6.2 Sol").
  case "$(job_model "$d")" in gpt-6-astra|gpt-6-luna|gpt-6.1-terra|gpt-6.1-sol|gpt-6.2-sol) ;; *) say "$job: model '$(job_model "$d")' is not on the allowlist; parked"; echo "model not on allowlist" > "$d/STOPPED"; return 0 ;; esac
  mkdir "$d/.running" 2>/dev/null || { say "$job: already running elsewhere; skipped"; return 0; }
  # Andrew 2026-12-03 12:03 PM: "implement B2 and B3 as a dry run and gurantee A4 as a finalized check"
  # The universal watcher's separate drift worker consumes this signal.
  if [[ -n "${UNIVERSAL_DRIFT_DIR:-}" && "$job" =~ ^[A-Za-z0-9._-]{1,80}$ ]]; then
    ( mkdir -p "$UNIVERSAL_DRIFT_DIR" && set -o noclobber && : > "$UNIVERSAL_DRIFT_DIR/$job.released" ) 2>/dev/null || :
  fi
  for p in $(ls "$d"/part-[0-9][0-9].md | sort | xargs -n1 basename | sed 's/\.md$//'); do
    [ -e "$d/$p.done" ] && continue
    say "$job: $p running in a fresh Codex session"
    run_part "$d" "$p"; case $? in
      0) echo "done (handoff watcher $(date '+%Y-%m-%d %H:%M'))" > "$d/$p.done"; say "$job: $p done" ;;
      2) t="$(date -d "today $WAIT_UNTIL" +%s 2>/dev/null)"; now="$(date +%s)"
         [ -n "$t" ] && [ "$t" -le "$now" ] && t=$((t + 86400))
         secs=$(( ${t:-$((now + 3600))} - now + 120 )); [ "$secs" -le "$WAIT_MAX" ] || secs=$WAIT_MAX
         say "$job: $p hit the usage limit; waiting until about $WAIT_UNTIL (${secs}s), then retrying"
         rmdir "$d/.running"; [ "$ONCE" = 1 ] && return 0; sleep "$secs"; handle_job "$d"; return 0 ;;
      *) say "$job: $p did not finish (see $p-report.md); job parked until a human looks"
         echo "stopped at $p: see $p-report.md" > "$d/STOPPED"; rmdir "$d/.running"; return 0 ;;
    esac
  done
  echo "all parts done $(date '+%Y-%m-%d %H:%M')" > "$d/DONE"; rmdir "$d/.running"; say "$job: all parts done"
}

while :; do
  date '+%Y-%m-%d %H:%M:%S' > "$ALIVE"
  for d in "$H"/*/; do d="${d%/}"; [ -d "$d" ] && handle_job "$d"; done
  [ "$ONCE" = 1 ] && break
  sleep "$POLL"
done
