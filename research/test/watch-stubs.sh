#!/usr/bin/env bash
# research/test/watch-stubs.sh — proves research/watch.sh with stand-in CLIs.
# No model is called, no tokens are spent.
# Run from anywhere in Git Bash:  bash research/test/watch-stubs.sh
set -uo pipefail
T="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; R="$(dirname "$T")"
ROOT="$(mktemp -d)"; [ -n "${KEEP:-}" ] && echo "kept: $ROOT" || trap 'rm -rf "$ROOT"' EXIT
mkdir -p "$ROOT/bin" "$ROOT/tmp" "$ROOT/runs/_inbox"
printf '#!/usr/bin/env bash\nexec bash "%s/stub-agent.sh" claude "$@"\n' "$T" > "$ROOT/bin/claude"
printf '#!/usr/bin/env bash\nexec bash "%s/stub-agent.sh" codex "$@"\n'  "$T" > "$ROOT/bin/codex"
chmod +x "$ROOT/bin/"*
export CLAUDE_BIN="$ROOT/bin/claude" CODEX_BIN="$ROOT/bin/codex" TMPDIR="$ROOT/tmp"
export RESEARCH_INDEX="$ROOT/concepts.md" RESEARCH_RUNS="$ROOT/runs" RESEARCH_WATCH_POLL=1
export STUB_DIR="$ROOT/stub" STUB_SCAN="$ROOT/tmp"; mkdir -p "$STUB_DIR"; : > "$STUB_DIR/log"
unset STUB_FAIL STUB_NOCALL STUB_CONCEPT STUB_HANG STUB_OWN RESEARCH_WORKER_CAP RESEARCH_SECTION_CAP
IN="$ROOT/runs/_inbox"

PASS=0 FAILN=0
ok()  { PASS=$((PASS+1)); echo "  ok   $*"; }
bad() { FAILN=$((FAILN+1)); echo "  FAIL $*"; }
check() { local what=$1; shift; if "$@"; then ok "$what"; else bad "$what"; fi; }
one() { ls -d "$ROOT/runs/$1"-* 2>/dev/null | head -1; }   # the run folder of question <name>

echo "1 — an empty inbox"
bash "$R/watch.sh" --once > "$ROOT/w1.out" 2>&1; rc=$?
check "exit 0" [ "$rc" = 0 ]
check "no run folder was made" [ "$(ls "$ROOT/runs" | grep -vc '^_')" = 0 ]
check "the lock is gone after it stops" [ ! -e "$ROOT/runs/_watch.lock" ]

echo "2 — one question is run, here, by run.sh"
echo "GROUND TRUTH: text of the named source" > "$ROOT/ctx.txt"
printf 'How should a chat start a run?\nfile: %s\n' "$ROOT/ctx.txt" > "$IN/alpha.md"
bash "$R/watch.sh" --once > "$ROOT/w2.out" 2>&1; rc=$?
A="$(one alpha)"
check "exit 0" [ "$rc" = 0 ]
check "the inbox is empty again" [ -z "$(ls -A "$IN")" ]
check "the run folder is named after the question" [ -n "$A" ]
check "asked.md is the dropped file" grep -q "How should a chat start a run" "$A/asked.md"
check "map.md was written and ends at YOUR CALL" [ "$(grep '^## ' "$A/map.md" | tail -1)" = "## YOUR CALL" ]
check "watch.exit holds 0" [ "$(cat "$A/watch.exit")" = 0 ]
check "watch.log holds run.sh's output" grep -q "MAP WRITTEN" "$A/watch.log"
check "the absolute file: source reached the planner" grep -q "GROUND TRUTH" "$STUB_DIR"/calls/claude-planner.*
check "without --pair there is no pass b" [ ! -e "$A/pass-b" ]
check "_watch.log has the run's line" grep -q "| alpha | $A | exit 0" "$ROOT/runs/_watch.log"

echo "3 — --pair is passed through"
printf 'A pair run from the inbox\n' > "$IN/beta.md"
bash "$R/watch.sh" --pair --once > "$ROOT/w3.out" 2>&1
B="$(one beta)"
check "pass b ran" [ -s "$B/pass-b/map.md" ]
check "watch.exit holds 0" [ "$(cat "$B/watch.exit")" = 0 ]

echo "4 — only plain .md names are taken; nothing in a question is executed"
printf 'spaces in the name\n' > "$IN/bad name.md"
printf 'not markdown\n' > "$IN/notes.txt"
printf 'Does a command in a question run?\n$(touch %s/PWNED)\n`touch %s/PWNED`\n' "$ROOT" "$ROOT" > "$IN/gamma.md"
bash "$R/watch.sh" --once > "$ROOT/w4.out" 2>&1
check "the oddly named file is still in the inbox" [ -f "$IN/bad name.md" ]
check "the .txt file is still in the inbox" [ -f "$IN/notes.txt" ]
check "the plain one ran" [ "$(cat "$(one gamma)/watch.exit")" = 0 ]
check "the command inside the question did not run" [ ! -e "$ROOT/PWNED" ]
mv "$IN/bad name.md" "$IN/notes.txt" "$ROOT/"

echo "5 — a failed run is recorded and the next question still runs"
printf 'This one fails at the planner\n' > "$IN/d1.md"
printf 'This one names a missing file\nfile: %s/nope.txt\n' "$ROOT" > "$IN/d2.md"
STUB_FAIL=claude:planner bash "$R/watch.sh" --once > "$ROOT/w5.out" 2>&1; rc=$?
D1="$(one d1)"; D2="$(one d2)"
check "the watcher itself exits 0" [ "$rc" = 0 ]
check "d1: watch.exit holds 3 and FAILED names the planner" bash -c "[ \"\$(cat '$D1/watch.exit')\" = 3 ] && grep -q 'stage: planner' '$D1/FAILED'"
check "d1: no map.md" [ ! -e "$D1/map.md" ]
check "d2: watch.exit holds 2 and watch.log names the missing file" bash -c "[ \"\$(cat '$D2/watch.exit')\" = 2 ] && grep -q 'missing file' '$D2/watch.log'"
check "questions ran in name order" [ "$(grep -n '| d1 |' "$ROOT/runs/_watch.log" | cut -d: -f1)" -lt "$(grep -n '| d2 |' "$ROOT/runs/_watch.log" | cut -d: -f1)" ]

echo "6 — a running watcher: heartbeat, pickup, one at a time, clean stop"
bash "$R/watch.sh" > "$ROOT/w6.out" 2>&1 & WPID=$!
for i in $(seq 1 50); do [ -s "$ROOT/runs/_watch.alive" ] && break; sleep 0.1; done
check "_watch.alive is written while it runs" [ -s "$ROOT/runs/_watch.alive" ]
bash "$R/watch.sh" --once > "$ROOT/w6b.out" 2>&1; rc2=$?
check "a second watcher refuses with exit 4" [ "$rc2" = 4 ]
printf 'Dropped while the watcher was running\n' > "$IN/eps.part"; mv "$IN/eps.part" "$IN/eps.md"
for i in $(seq 1 150); do E="$(one eps)"; [ -n "$E" ] && [ -s "$E/watch.exit" ] && break; sleep 0.2; done
check "the dropped question was picked up and finished" [ "$(cat "$E/watch.exit" 2>/dev/null)" = 0 ]
kill -TERM "$WPID"; wait "$WPID" 2>/dev/null
check "after a stop the lock and the heartbeat are gone" bash -c "[ ! -e '$ROOT/runs/_watch.lock' ] && [ ! -e '$ROOT/runs/_watch.alive' ]"

echo "7 — a stale lock is taken over"
mkdir "$ROOT/runs/_watch.lock"; echo 999999 > "$ROOT/runs/_watch.lock/pid"
bash "$R/watch.sh" --once > "$ROOT/w7.out" 2>&1; rc=$?
check "exit 0, and it says so" bash -c "[ $rc = 0 ] && grep -q 'stale lock' '$ROOT/w7.out'"

echo "8 — usage"
bash "$R/watch.sh" --nope > "$ROOT/w8.out" 2>&1; rc=$?
check "an unknown flag exits 2" [ "$rc" = 2 ]

echo
echo "RESULT: $PASS passed, $FAILN failed"
[ "$FAILN" = 0 ]
