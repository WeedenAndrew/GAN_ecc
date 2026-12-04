#!/usr/bin/env bash
# checks/watch.sh — lets a chat (ChatGPT, Claude) run GAN_ecc's own checks on this PC.
#
# Start it once, in Git Bash, and leave the window open:
#     & "C:\Program Files\Git\bin\bash.exe" checks/watch.sh        (from PowerShell, in GAN_ecc)
#
# A chat drops a request file into checks/runs/_inbox/. Write it as <name>.part
# and rename it to <name>.req once it is whole. A request holds only:
#     job: <one name from the list below>
#     filter: <when accepted by the selected check>
# The watcher runs that job's FIXED command here, one job at a time, and writes
# checks/runs/<name>-<stamp>/:
#     request.txt   the request as dropped
#     output.log    everything the command printed
#     exit          the command's exit code; written last, so it means "finished"
# checks/runs/_alive is rewritten every few seconds while this runs;
# checks/runs/_log gets one line per job.
#
# Safety, in plain words: nothing in a request is ever run. The job name picks a
# command from the table below, and the only other input, the filter, must match
# a strict pattern and is passed as one argument, never through a shell. No job
# deletes, merges, checks out, force-pushes or deploys; commit and push are the
# gated jobs above, and nothing else writes to git. Docker Desktop must be
# running for the drill jobs. A name that is not a letter, digit, dot, dash or
# underscore, or a request without a known job, is moved to checks/runs/_refused/
# with the reason.
#
# Gated git jobs (Andrew, 2026-11-12: "unblock commits through a gate that instills
# the watcher as the pusher"; push only when a request says so):
#   job: commit     file: <path> (one line each) · message: <subject> · body: <one line,
#                   optional> · after: <a check's run folder> (one or more) · push: yes|no
#                   Commits only those files, only when every `after` run exited 0 and
#                   started after the newest change to every listed file, only when
#                   nothing else is staged, and only when no listed text file holds
#                   invisible or bidi-control characters. Attribution trailers and
#                   invisible characters are removed from the message. Author:
#                   WeedenAndrew. Never --amend, never --no-verify.
#   job: push       git push of main to its upstream; fast-forward only, never force.
#   job: rewrite-trailers   confirm: rewrite unpushed history
#                   Removes attribution trailers from the messages of the commits not
#                   yet pushed (git filter-branch over @{u}..HEAD; every one of them gets
#                   a new hash; the old -> new list is saved as hashes.txt). Refused
#                   unless the tracked tree is clean.
#
# Usage:  checks/watch.sh [--once]      --once: handle the inbox now, then exit (tests)
# Exit: 0 stopped normally · 2 usage · 4 another checks watcher is already running.

set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="${CHECKS_ROOT:-$(dirname "$HERE")}"            # GAN_ecc
RUNS="${CHECKS_RUNS:-$HERE/runs}"
INBOX="$RUNS/_inbox"; REFUSED="$RUNS/_refused"; LOCK="$RUNS/_lock"; ALIVE="$RUNS/_alive"; WLOG="$RUNS/_log"
POLL="${CHECKS_POLL:-5}"; LIMIT="${CHECKS_LIMIT:-7200}"

ONCE=0
case "${1:-}" in "") ;; --once) ONCE=1 ;; *) sed -n '29p' "$0" >&2; exit 2 ;; esac

if grep -qi microsoft /proc/version 2>/dev/null; then
  echo "This is WSL (PowerShell's \`bash\`), not Git Bash. From PowerShell run:" >&2
  echo "  & \"C:\\Program Files\\Git\\bin\\bash.exe\" checks/watch.sh" >&2
  exit 2
fi

VPY="$ROOT/harness/.venv-rounds/Scripts/python.exe"; [[ -x "$VPY" ]] || VPY="$ROOT/harness/.venv-rounds/bin/python"

# job name -> the fixed command. Read only, or a test suite; nothing that changes a branch.
job_cmd() {
  case "$1" in
    docker)        CMD=(docker info --format "{{.ServerVersion}}") ;;
    spec-check)    CMD=("$VPY" "$ROOT/harness/spec_check.py" --spec) ;;
    tools-scan)    ;; # + harness/specs/<filter>/tools.candidates.json, added below (affirm_tools writes tools.json)
    spec-hashes)   CMD=(bash -c 'cd "$1" && sha256sum spec.md intake.md tools.json 2>/dev/null; true' _) ;;   # + harness/specs/<filter>
    pins-refresh)  CMD=("$VPY" -B "$ROOT/harness/pins.py" --all) ;;
    symbols-index) CMD=("$VPY" -B "$ROOT/harness/symbol_map.py") ;;
    # Andrew 2026-12-03: "yes stage a3 with the commit".
    fsdag-index) CMD=("$VPY" -B "$ROOT/watcher/fsdag_index.py") ;;
    # Andrew 2026-12-03 12:03 PM: "implement B2 and B3 as a dry run and gurantee A4 as a finalized check"
    fsdag-drift) CMD=("$VPY" -B "$ROOT/watcher/fsdag_drift_jobs.py" check) ;;
    cache-history-tidy) CMD=("$VPY" -B "$ROOT/watcher/cache_history_tidy.py") ;;
    vm-check)      CMD=("$ROOT/watcher/.venv/Scripts/python.exe" "$ROOT/watcher/linux_vm_mcp.py" --check) ;;   # + harness/specs/<filter>/spec.md, added below
    # Andrew 2026-12-02 3:36 PM: "give the overseer a command to restart the cache and vm from its service through a cmd".
    # watcher/restart-services.cmd refuses while any job or other lane is running, and within 10 min of the last restart.
    restart-cache) CMD=(cmd.exe //c "$(cygpath -w "$ROOT/watcher/restart-services.cmd")" cache) ;;
    restart-vm)    CMD=(cmd.exe //c "$(cygpath -w "$ROOT/watcher/restart-services.cmd")" vm) ;;
    git-status)    CMD=(git -C "$ROOT" status --short) ;;
    git-log)       CMD=(git -C "$ROOT" log --oneline -10) ;;
    git-diff-stat) CMD=(git -C "$ROOT" diff --stat) ;;
    ifc-unit)      CMD=("$VPY" -m pytest -p no:cacheprovider harness/test_ifc_check.py harness/test_spec_check.py harness/test_spec_delta.py harness/test_output_store.py -q) ;;
    ifc-loop)      CMD=(bash "$ROOT/harness/test-ifc-loop.sh") ;;
    drill-rounds)  CMD=(bash "$ROOT/harness/drill-rounds.sh") ;;
    plan-queue-check) CMD=(bash -c 'cd "$1/harness" && PY=.venv-rounds/Scripts/python.exe && "$PY" -m pytest -q -p no:cacheprovider test_plan_queue.py && n="pq-proof-$(date +%Y%m%d%H%M%S)" && "$PY" plan_queue.py split specs/goblin-dwarf-dice/spec.md --name "$n" --budget 1500 && "$PY" plan_queue.py next "$n" | head -5 && "$PY" plan_queue.py status "$n"' _ "$ROOT") ;;
    test-probe)    CMD=(bash "$ROOT/harness/overhead/test-probe.sh") ;;
    overseer)      CMD=("$VPY" -m pytest -p no:cacheprovider overseer -q) ;;
    watch-stubs)   CMD=(bash "$ROOT/research/test/watch-stubs.sh") ;;
    research-gate-baseline) CMD=(bash "$ROOT/research/test/gate.sh" baseline deep-research-fold) ;;
    research-gate-after)    CMD=(bash "$ROOT/research/test/gate.sh" after deep-research-fold) ;;
    *) return 1 ;;
  esac
}
CHECKJOBS="docker git-status git-log git-diff-stat ifc-unit ifc-loop drill-rounds test-probe overseer watch-stubs research-gate-baseline research-gate-after plan-queue-check spec-check tools-scan vm-check spec-hashes pins-refresh symbols-index fsdag-index fsdag-drift cache-history-tidy restart-cache restart-vm"
TESTJOBS="ifc-unit ifc-loop drill-rounds test-probe overseer watch-stubs research-gate-baseline research-gate-after plan-queue-check"
JOBS="$CHECKJOBS commit push rewrite-trailers"
ME_NAME="WeedenAndrew"; ME_MAIL="andrewweeden72@gmail.com"
# Attribution lines and invisible / bidi-control characters (U+00AD, U+200B-200F, U+202A-202E,
# U+2060-2064, U+FEFF), removed from every message the gate writes.
CLEAN_MSG='s/[\x{00AD}\x{200B}-\x{200F}\x{202A}-\x{202E}\x{2060}-\x{2064}\x{FEFF}]//g; $_ = "" if /^\s*(co-authored-by|claude-session|generated with|signed-off-by:.*(claude|chatgpt|openai|anthropic)|\x{1F916})/i'

msg_clean() { perl -CSD -pe "$CLEAN_MSG"; }

invisible_in() {  # files... -> "file:line" for every line with an invisible or bidi character (a BOM at the very start is allowed)
  perl -CSD -ne 'BEGIN{$/="\n"} s/^\x{FEFF}// if $.==1; print "$ARGV:$.\n" if /[\x{00AD}\x{200B}-\x{200F}\x{202A}-\x{202E}\x{2060}-\x{2064}\x{FEFF}]/; close ARGV if eof' "$@" 2>/dev/null
}

stamp_of() { printf '%s' "$1" | sed -n 's/.*-\([0-9]\{8\}\)-\([0-9]\{6\}\)$/\1\2/p'; }

git_job() {  # job request out -> runs one gated git job, prints to stdout; returns its exit code
  local job=$1 req=$2 out=$3 f a st newest m rc
  local g=(git -C "$ROOT" -c "user.name=$ME_NAME" -c "user.email=$ME_MAIL")
  export GIT_TERMINAL_PROMPT=0
  case "$job" in
  commit)
    mapfile -t FILES < <(sed -n 's/^file:[[:space:]]*//p' "$req" | tr -d '\r')
    mapfile -t AFTER < <(sed -n 's/^after:[[:space:]]*//p' "$req" | tr -d '\r')
    local subject body push
    subject="$(field "$req" message)"; body="$(field "$req" body)"; push="$(field "$req" push)"
    [ ${#FILES[@]} -gt 0 ] || { echo "REFUSED: no file: lines"; return 2; }
    [ -n "$subject" ] || { echo "REFUSED: no message:"; return 2; }
    [ ${#AFTER[@]} -gt 0 ] || { echo "REFUSED: no after: (the checks this commit rests on)"; return 2; }
    newest=0
    for f in "${FILES[@]}"; do
      if ! printf '%s' "$f" | grep -Eq '^[A-Za-z0-9_.][A-Za-z0-9._/-]*$' || [[ "$f" == *..* ]]; then
        echo "REFUSED: bad path '$f'"; return 2; fi
      [ -e "$ROOT/$f" ] || { echo "REFUSED: $f does not exist"; return 2; }
      m="$(date -r "$ROOT/$f" +%Y%m%d%H%M%S)"; [ "$m" -gt "$newest" ] && newest=$m
    done
    for a in "${AFTER[@]}"; do
      printf '%s' "$a" | grep -Eq '^[A-Za-z0-9._-]+$' || { echo "REFUSED: bad after '$a'"; return 2; }
      [ -d "$RUNS/$a" ] || { echo "REFUSED: no check run $a"; return 2; }
      [ "$(cat "$RUNS/$a/exit" 2>/dev/null)" = 0 ] || { echo "REFUSED: check run $a did not exit 0"; return 2; }
      case " $TESTJOBS " in *" $(field "$RUNS/$a/request.txt" job) "*) ;; *) echo "REFUSED: $a is not a test suite run"; return 2 ;; esac
      st="$(stamp_of "$a")"
      [ -n "$st" ] && [ "$st" -gt "$newest" ] || { echo "REFUSED: $a started before the last change to the files (newest change $newest)"; return 2; }
    done
    "${g[@]}" diff --cached --quiet || { echo "REFUSED: something else is already staged"; "${g[@]}" diff --cached --stat; return 2; }
    local bad; bad="$(cd "$ROOT" && for f in "${FILES[@]}"; do [ -d "$f" ] && continue; perl -e 'exit(-T $ARGV[0] ? 0 : 1)' "$f" && invisible_in "$f"; done)"
    [ -z "$bad" ] || { echo "REFUSED: invisible or bidi-control characters (remove them, then ask again):"; echo "$bad"; return 2; }
    { printf '%s\n' "$subject"; [ -n "$body" ] && printf '\n%s\n' "$body"; } | msg_clean > "$out/message.txt"
    "${g[@]}" add -- "${FILES[@]}" || return 1
    if ! "${g[@]}" commit -q -F "$out/message.txt"; then rc=$?; "${g[@]}" reset -q -- "${FILES[@]}"; return $rc; fi
    "${g[@]}" log --oneline -1
    if [ "$push" = yes ]; then git_job push "$req" "$out"; return $?; fi
    return 0 ;;
  push)
    [ "$("${g[@]}" rev-parse --abbrev-ref HEAD)" = main ] || { echo "REFUSED: not on main"; return 2; }
    "${g[@]}" rev-parse --abbrev-ref '@{u}' >/dev/null 2>&1 || { echo "REFUSED: main has no upstream"; return 2; }
    echo "pushing $("${g[@]}" rev-list --count '@{u}..HEAD') commit(s) to $("${g[@]}" rev-parse --abbrev-ref '@{u}')"
    "${g[@]}" push 2>&1 ;;      # a plain push: git refuses it unless it fast-forwards (no force flag is ever passed)
  rewrite-trailers)
    [ "$(field "$req" confirm)" = "rewrite unpushed history" ] || { echo "REFUSED: needs 'confirm: rewrite unpushed history'"; return 2; }
    "${g[@]}" diff --quiet && "${g[@]}" diff --cached --quiet || { echo "REFUSED: tracked files have changes; commit them first:"; "${g[@]}" status --short --untracked-files=no; return 2; }
    "${g[@]}" rev-list --reverse '@{u}..HEAD' > "$out/old.txt"
    [ -s "$out/old.txt" ] || { echo "nothing unpushed"; return 0; }
    ( cd "$ROOT" && FILTER_BRANCH_SQUELCH_WARNING=1 git filter-branch -f --msg-filter "perl -CSD -pe '$CLEAN_MSG'" -- '@{u}..HEAD' ) 2>&1 || return 1
    "${g[@]}" rev-list --reverse '@{u}..HEAD' > "$out/new.txt"
    paste -d' ' "$out/old.txt" "$out/new.txt" | while read -r o n; do printf '%s -> %s  %s\n' "${o:0:7}" "${n:0:7}" "$(git -C "$ROOT" log -1 --format=%s "$n")"; done > "$out/hashes.txt"
    cat "$out/hashes.txt"
    echo "(the old commits stay reachable as refs/original/refs/heads/main until Andrew removes that ref)" ;;
  esac
}

mkdir -p "$INBOX" "$REFUSED"
if ! mkdir "$LOCK" 2>/dev/null; then
  old="$(cat "$LOCK/pid" 2>/dev/null || true)"
  if [ -n "$old" ] && kill -0 "$old" 2>/dev/null; then
    echo "another checks watcher is already running (pid $old)" >&2; exit 4
  fi
  echo "taking over a stale lock (pid ${old:-unknown} is gone)" >&2
fi
echo $$ > "$LOCK/pid"

say() { printf '[%s] %s\n' "$(date +%H:%M:%S)" "$*"; }
( while :; do printf '%s pid=%s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$$" > "$ALIVE"; sleep "$POLL"; done ) &
BEATER=$!
trap 'kill "$BEATER" 2>/dev/null; wait "$BEATER" 2>/dev/null; rm -rf "$LOCK"; rm -f "$ALIVE"' EXIT
trap 'exit 0' INT TERM HUP

refuse() {  # file reason
  local dest="$REFUSED/$(basename "$1")-$(date +%Y%m%d-%H%M%S)"
  mv "$1" "$dest" 2>/dev/null && printf '%s\n' "$2" > "$dest.why"
  printf '%s | %s | refused: %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$(basename "$1")" "$2" >> "$WLOG"
  say "refused $(basename "$1"): $2"
}

field() {  # file key -> the value of the one "key: value" line (CR stripped)
  sed -n "s/^$2:[[:space:]]*//p" "$1" | tr -d '\r' | head -1
}

run_one() {
  local f=$1 name out job filter rc filter_done=
  name="$(basename "$f" .req)"
  job="$(field "$f" job)"; filter="$(field "$f" filter)"
  case " commit push rewrite-trailers " in
    *" $job "*)
      out="$RUNS/$name-$(date +%Y%m%d-%H%M%S)"
      mkdir -p "$out" && mv "$f" "$out/request.txt" || { say "could not take $f"; return; }
      printf '%s\n' "$name" > "$LOCK/current"
      say "running gated $job -> $out"
      git_job "$job" "$out/request.txt" "$out" > "$out/output.log" 2>&1; rc=$?
      printf '%s | %s | %s | %s | exit %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$name" "$job" "$out" "$rc" >> "$WLOG"
      printf '%s\n' "$rc" > "$out/exit"; : > "$LOCK/current"; say "$name finished, exit $rc"; return ;;
  esac
  if ! job_cmd "$job"; then refuse "$f" "unknown job '$job' (known: $JOBS)"; return; fi
  # Andrew 2026-12-03: "move forward with A". Both indexes use the map's root IDs.
  if [ "$job" = symbols-index ] || [ "$job" = fsdag-index ]; then
    local validation
    if ! validation="$("$VPY" -B "$ROOT/harness/symbol_map.py" --validate "$filter" 2>&1)"; then
      refuse "$f" "$validation"; return
    fi
    if [ "$job" = symbols-index ]; then CMD+=(--root); fi
    CMD+=("$filter"); filter_done=1
  fi
  if [ "$job" = fsdag-drift ]; then
    local handoffs="${HANDOFF_DIR:-$ROOT/research/handoffs}"
    if [ -n "$filter" ]; then
      if "$VPY" -B "$ROOT/harness/symbol_map.py" --validate "$filter" >/dev/null 2>&1; then
        [ "$filter" = GAN_ecc ] && filter=gan_ecc
        CMD+=(--root)
      elif ! [[ "$filter" =~ ^[A-Za-z0-9._-]{1,80}$ ]] || [[ "$filter" = . || "$filter" = .. ]] || [ ! -d "$handoffs/$filter" ] || [ -L "$handoffs/$filter" ]; then
        refuse "$f" "fsdag-drift filter must be an allowed root ID, an existing handoff job, or empty"; return
      fi
    fi
    CMD+=("$filter"); filter_done=1
  fi
  if [ "$job" = spec-check ] || [ "$job" = spec-hashes ]; then
    # 2026-11-30: the planning-only Overseer asks for spec checks itself; the filter names one spec folder.
    if ! printf '%s' "$filter" | grep -Eq '^[a-z0-9][a-z0-9-]{0,80}$' || [ ! -f "$ROOT/harness/specs/$filter/spec.md" ]; then
      refuse "$f" "$job needs filter: <an existing harness/specs folder name>"; return
    fi
    if [ "$job" = spec-hashes ]; then CMD+=("$ROOT/harness/specs/$filter"); else CMD+=("$ROOT/harness/specs/$filter/spec.md"); fi; filter_done=1
  fi
  if [ "$job" = tools-scan ]; then
    if ! printf '%s' "$filter" | grep -Eq '^[a-z0-9][a-z0-9-]{0,80}$' || [ ! -f "$ROOT/harness/specs/$filter/spec.md" ]; then
      refuse "$f" "tools-scan needs filter: <an existing harness/specs folder name>"; return
    fi
    CMD=("$VPY" "$ROOT/harness/scanners.py" "$ROOT/harness/specs/$filter/spec.md" --write-candidates "$ROOT/harness/specs/$filter/tools.candidates.json")
    filter_done=1
  fi
  if [ -n "$filter" ] && [ -z "${filter_done:-}" ]; then
    if [ "$job" != drill-rounds ]; then refuse "$f" "only drill-rounds, spec-check and tools-scan take a filter"; return; fi
    if ! printf '%s' "$filter" | grep -Eq '^[A-Za-z0-9_ ]{1,100}$'; then
      refuse "$f" "filter may hold only letters, digits, underscores and spaces (1-100)"; return
    fi
    CMD+=(-k "$filter")
  fi
  out="$RUNS/$name-$(date +%Y%m%d-%H%M%S)"
  mkdir -p "$out" && mv "$f" "$out/request.txt" || { say "could not take $f"; return; }
  printf '%s\n' "$name" > "$LOCK/current"
  say "running $job${filter:+ -k $filter} -> $out"
  ( cd "$ROOT" && timeout "$LIMIT" "${CMD[@]}" ) > "$out/output.log" 2>&1
  rc=$?
  # Cache is advisory: preserve the original command's output and exit status.
  case "$job" in
    spec-check|spec-hashes|tools-scan)
      "$VPY" -B "$ROOT/harness/pins.py" "$filter" >> "$out/output.log" 2>&1 ;;
  esac
  printf '%s | %s | %s | %s | exit %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$name" "$job" "$out" "$rc" >> "$WLOG"
  printf '%s\n' "$rc" > "$out/exit"
  : > "$LOCK/current"
  say "$name finished, exit $rc"
}

say "watching $INBOX for check requests (jobs: $JOBS). Leave this window open; Ctrl+C stops it."
while :; do
  for f in "$INBOX"/*; do
    [ -f "$f" ] || continue
    case "$(basename "$f")" in
      *.part) continue ;;                                   # still being written
      *[!A-Za-z0-9._-]*) refuse "$f" "bad file name"; continue ;;
      *.req) run_one "$f" ;;
      *) refuse "$f" "a request must end in .req" ;;
    esac
  done
  [ "$ONCE" = 1 ] && break
  sleep "$POLL" & wait $!
done
