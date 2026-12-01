#!/usr/bin/env bash
# research/test/handoff-watch-stubs.sh: proves handoff-watch.sh with a stand-in codex. No model calls.
set -uo pipefail
T="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; R="$(dirname "$T")"
ROOT="$(mktemp -d)"; trap 'rm -rf "$ROOT"' EXIT
mkdir -p "$ROOT/research/handoffs" "$ROOT/bin"; cp "$R/handoff-watch.sh" "$ROOT/research/"
cat > "$ROOT/bin/codex" <<'STUB'
#!/usr/bin/env bash
echo "${STUB_CLI:-base}" >> "$STUB_LOG.cli"
out=""; while [ $# -gt 0 ]; do [ "$1" = -o ] && { out=$2; shift; }; [ "$1" = --sandbox ] && echo "sandbox=$2" >> "$STUB_LOG.sb"; [ "$1" = -m ] && echo "model=$2" >> "$STUB_LOG.m"; shift; done
in="$(cat)"; part="$(printf '%s' "$in" | sed -n 's/^## \(Part [0-9]*\).*/\1/p' | head -1)"
echo "$part" >> "$STUB_LOG"
case "${STUB_MODE:-ok}:$part" in
  limit:*) echo '{"type":"error","message":"You'"'"'ve hit your usage limit. try again at 11:59 PM."}'; exit 1 ;;
  stop2:"Part 2") echo "PART RESULT: STOPPED — stub" > "$out"; exit 0 ;;
esac
echo "PART RESULT: DONE" > "$out"
STUB
chmod +x "$ROOT/bin/codex"
export CODEX_BIN="$ROOT/bin/codex" STUB_LOG="$ROOT/calls.log" HANDOFF_DIR="$ROOT/research/handoffs"
H="$HANDOFF_DIR"; W="$ROOT/research/handoff-watch.sh"
PASS=0 FAIL=0
check() { local l=$1; shift; if "$@"; then PASS=$((PASS+1)); echo "  ok   $l"; else FAIL=$((FAIL+1)); echo "  FAIL $l"; fi; }
mkjob() { mkdir -p "$H/$1"; echo "common for $1" > "$H/$1/common.md"; for n in 1 2 3; do printf '## Part %s of 3\nwork\n' "$n" > "$H/$1/part-0$n.md"; done; }
sha() { { [ ! -f "$H/$1/sandbox" ] || cat "$H/$1/sandbox"; [ ! -f "$H/$1/model" ] || { printf "model:"; cat "$H/$1/model"; }; cat "$H/$1/common.md" "$H/$1"/part-0[1-3].md; } | sha256sum | cut -d' ' -f1; }
approve() { printf '%s  %s\n' "$(sha "$1")" "$1" >> "$H/approved-jobs.txt"; }

echo "1 — a READY job that is not approved never runs"
mkjob j1; touch "$H/j1/READY"; : > "$STUB_LOG"; bash "$W" --once > /dev/null 2>&1
check "no codex call" [ ! -s "$STUB_LOG" ]
check "parked with the reason" grep -q 'not approved' "$H/j1/STOPPED"
echo "2 — an approved job runs every part, each in its own session, in order"
mkjob j2; approve j2; touch "$H/j2/READY"; : > "$STUB_LOG"; bash "$W" --once > /dev/null 2>&1
check "three calls, parts 1, 2, 3" [ "$(tr '\n' ' ' < "$STUB_LOG")" = "Part 1 Part 2 Part 3 " ]
check "each part has a .done, and the job has DONE" bash -c "[ -e '$H/j2/part-01.done' ] && [ -e '$H/j2/part-03.done' ] && [ -e '$H/j2/DONE' ]"
check "each session got common.md first" bash -c "head -1 '$H/j2/current-prompt.md' | grep -q 'common for j2'"
: > "$STUB_LOG"; bash "$W" --once > /dev/null 2>&1
check "a DONE job is not run again" [ ! -s "$STUB_LOG" ]
echo "3 — a part that stops parks the job; later parts don't run"
mkjob j3; approve j3; touch "$H/j3/READY"; : > "$STUB_LOG"; STUB_MODE=stop2 bash "$W" --once > /dev/null 2>&1
check "parts 1 and 2 ran, not 3" [ "$(tr '\n' ' ' < "$STUB_LOG")" = "Part 1 Part 2 " ]
check "STOPPED names part 2" grep -q 'stopped at part-02' "$H/j3/STOPPED"
echo "4 — a usage limit waits for the reset instead of parking, then resumes"
mkjob j4; approve j4; touch "$H/j4/READY"; : > "$STUB_LOG"; STUB_MODE=limit bash "$W" --once > "$ROOT/w4.out" 2>&1
check "not parked, part 1 not done" bash -c "[ ! -e '$H/j4/STOPPED' ] && [ ! -e '$H/j4/part-01.done' ]"
check "the log names the reset time" grep -q 'hit the usage limit; waiting until about 11:59 PM' "$H/_handoff-watch.log"
: > "$STUB_LOG"; bash "$W" --once > /dev/null 2>&1
check "the next pass resumes and finishes" bash -c "[ \"\$(tr '\n' ' ' < '$STUB_LOG')\" = 'Part 1 Part 2 Part 3 ' ] && [ -e '$H/j4/DONE' ]"
echo "5 — editing a part after approval is refused, and done parts are skipped"
mkjob j5; approve j5; echo "changed" >> "$H/j5/part-02.md"; touch "$H/j5/READY"; : > "$STUB_LOG"; bash "$W" --once > /dev/null 2>&1
check "edited job refused, no call" bash -c "[ ! -s '$STUB_LOG' ] && grep -q 'not approved' '$H/j5/STOPPED'"
mkjob j6; approve j6; echo done > "$H/j6/part-01.done"; touch "$H/j6/READY"; : > "$STUB_LOG"; bash "$W" --once > /dev/null 2>&1
check "a part already done is skipped" [ "$(tr '\n' ' ' < "$STUB_LOG")" = "Part 2 Part 3 " ]
echo "6 — a folder without READY is ignored"
mkjob j7; approve j7; : > "$STUB_LOG"; bash "$W" --once > /dev/null 2>&1
check "no call, no marker" bash -c "[ ! -s '$STUB_LOG' ] && [ ! -e '$H/j7/STOPPED' ] && [ ! -e '$H/j7/DONE' ]"
echo "7 — the sandbox file: default workspace-write, approved full access, anything else parked"
: > "$STUB_LOG.sb"; mkjob j8; approve j8; touch "$H/j8/READY"; : > "$STUB_LOG"; bash "$W" --once > /dev/null 2>&1
check "no sandbox file: workspace-write" grep -qx 'sandbox=workspace-write' "$STUB_LOG.sb"
: > "$STUB_LOG.sb"; mkjob j9; echo danger-full-access > "$H/j9/sandbox"; approve j9; touch "$H/j9/READY"; bash "$W" --once > /dev/null 2>&1
check "approved danger-full-access is used" bash -c "grep -qx 'sandbox=danger-full-access' '$STUB_LOG.sb' && [ -e '$H/j9/DONE' ]"
mkjob j10; approve j10; echo danger-full-access > "$H/j10/sandbox"; touch "$H/j10/READY"; : > "$STUB_LOG"; bash "$W" --once > /dev/null 2>&1
check "adding full access after approval is refused" bash -c "[ ! -s '$STUB_LOG' ] && grep -q 'not approved' '$H/j10/STOPPED'"
mkjob j11; echo weird > "$H/j11/sandbox"; approve j11; touch "$H/j11/READY"; : > "$STUB_LOG"; bash "$W" --once > /dev/null 2>&1
check "an unknown sandbox value is parked, no call" bash -c "[ ! -s '$STUB_LOG' ] && grep -q 'unknown sandbox' '$H/j11/STOPPED'"
echo "8 — the model file: default astra, approved terra/luna used, edits after approval and unknown models refused"
: > "$STUB_LOG.m"; mkjob j12; approve j12; touch "$H/j12/READY"; bash "$W" --once > /dev/null 2>&1
check "no model file: gpt-6-astra" grep -qx "model=gpt-6-astra" "$STUB_LOG.m"
: > "$STUB_LOG.m"; mkjob j13; echo gpt-6.1-terra > "$H/j13/model"; approve j13; touch "$H/j13/READY"; bash "$W" --once > /dev/null 2>&1
check "approved gpt-6.1-terra is used for every part" bash -c "[ \"\$(grep -cx model=gpt-6.1-terra $STUB_LOG.m)\" = 3 ] && [ -e $H/j13/DONE ]"
mkjob j14; echo gpt-6-luna > "$H/j14/model"; approve j14; echo gpt-6-astra > "$H/j14/model"; touch "$H/j14/READY"; : > "$STUB_LOG"; bash "$W" --once > /dev/null 2>&1
check "changing the model after approval is refused" bash -c "[ ! -s $STUB_LOG ] && grep -q \"not approved\" $H/j14/STOPPED"
mkjob j15; echo gpt-9-mega > "$H/j15/model"; approve j15; touch "$H/j15/READY"; : > "$STUB_LOG"; bash "$W" --once > /dev/null 2>&1
check "a model off the allowlist is parked, no call" bash -c "[ ! -s $STUB_LOG ] && grep -q allowlist $H/j15/STOPPED"
echo "9 — gpt-6.2-sol runs on the newer CLI; models.sh falls back to 6.1 without it"
CLI62_REL="runs/_tools/codex-cli-0.172.0/node_modules/@openai/codex-win32-x64/vendor/x86_64-pc-windows-msvc/bin/codex.exe"
CLI62="$ROOT/research/$CLI62_REL"; mkdir -p "$(dirname "$CLI62")"
printf '#!/usr/bin/env bash\nSTUB_CLI=newer exec "$STUB_BASE" "$@"\n' > "$CLI62"; chmod +x "$CLI62"
# Without CODEX_BIN the watcher asks npm, then PATH, for codex: both are stand-ins, never the real CLI.
printf '#!/usr/bin/env bash\nexit 1\n' > "$ROOT/bin/npm"; chmod +x "$ROOT/bin/npm"
export STUB_BASE="$ROOT/bin/codex"
nobin() { env -u CODEX_BIN PATH="$ROOT/bin:$PATH" bash "$W" --once > /dev/null 2>&1; }
calls() { [ "$(tr '\n' ' ' < "$STUB_LOG.$1")" = "$2" ]; }
: > "$STUB_LOG.cli"; : > "$STUB_LOG.m"; mkjob j16; echo gpt-6.2-sol > "$H/j16/model"; approve j16; touch "$H/j16/READY"; nobin
check "a gpt-6.2-sol job runs every part on the newer CLI" calls cli "newer newer newer "
check "  with model gpt-6.2-sol, to DONE" bash -c "[ \"\$(grep -cx model=gpt-6.2-sol $STUB_LOG.m)\" = 3 ] && [ -e $H/j16/DONE ]"
: > "$STUB_LOG.cli"; mkjob j17; echo gpt-6.1-sol > "$H/j17/model"; approve j17; touch "$H/j17/READY"; nobin
check "a gpt-6.1-sol job stays on the usual codex" calls cli "base base base "
: > "$STUB_LOG.cli"; mkjob j18; echo gpt-6.2-sol > "$H/j18/model"; approve j18; touch "$H/j18/READY"; bash "$W" --once > /dev/null 2>&1
check "a given CODEX_BIN is used even for gpt-6.2-sol" calls cli "base base base "
mkdir -p "$ROOT/no62/research"; cp "$R/models.sh" "$ROOT/research/"; cp "$R/models.sh" "$ROOT/no62/research/"
pins() { env -u CODEX_BIN "${@:2}" bash -c '. "$1"; printf "%s %s %s" "$PLANNER_MODEL" "$SYNTH_A_MODEL" "${CODEX_BIN:-none}"' _ "$1"; }
check "models.sh with the newer CLI: 6.2 pins on it" [ "$(pins "$ROOT/research/models.sh")" = "gpt-6.2-sol gpt-6.2-sol $CLI62" ]
check "models.sh without it: both pins fall back to 6.1" [ "$(pins "$ROOT/no62/research/models.sh")" = "gpt-6.1-sol gpt-6.1-sol none" ]
check "models.sh without it, CODEX_BIN given: pins stay 6.2" [ "$(pins "$ROOT/no62/research/models.sh" CODEX_BIN=given)" = "gpt-6.2-sol gpt-6.2-sol given" ]
echo; echo "RESULT: $PASS passed, $FAIL failed"; [ "$FAIL" = 0 ]
