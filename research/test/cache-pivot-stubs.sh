#!/usr/bin/env bash
# Queue and pivot integration drills use only the stand-in CLI.
set -uo pipefail
# Legacy single-session regression checks; chunk checks live in cache-wiring-stubs.sh.
export RESEARCH_CHUNK=0
HERE="$(cd "$(dirname "$0")/.." && pwd)"
PY="${RESEARCH_PY:-C:/Users/andre/AppData/Local/Python/pythoncore-3.15-64/python.exe}"
ROOT="$(mktemp -d)"; mkdir -p "$ROOT/runner" "$ROOT/bin" "$ROOT/stub" "$ROOT/tmp"
RUNNER="$HERE/run.sh.new"; [ -f "$RUNNER" ] || RUNNER="$HERE/run.sh"
cp "$RUNNER" "$ROOT/runner/run.sh"
cp "$HERE/models.sh" "$HERE/split.awk" "$HERE/limits.md" "$HERE/queue_core.py" "$HERE/queue_core_cli.py" "$ROOT/runner/"
cp -r "$HERE/prompts" "$ROOT/runner/"
printf '#!/usr/bin/env bash\nexec bash "%s/test/stub-agent.sh" codex "$@"\n' "$HERE" > "$ROOT/bin/codex"
chmod +x "$ROOT/bin/codex"
export CODEX_BIN="$ROOT/bin/codex" STUB_DIR="$ROOT/stub" STUB_SCAN="$ROOT/tmp" TMPDIR="$ROOT/tmp"
export RESEARCH_PY="$PY" RESEARCH_REGISTRY="$ROOT/registry.jsonl" RESEARCH_INDEX="$ROOT/index.md"
export RESEARCH_CACHE=0
: > "$STUB_DIR/log"
PASS=0 FAIL=0
check() { local label=$1; shift; if "$@"; then PASS=$((PASS+1)); echo "ok $label"; else FAIL=$((FAIL+1)); echo "FAIL $label"; fi; }
run() { bash "$ROOT/runner/run.sh" --out "$ROOT/$1" "${@:2}" > "$ROOT/$1.output" 2>&1; }
printf 'What does the documentation say?\n1. Read the json docs.\n2. Read the csv docs.\n' > "$ROOT/q.md"
run first "$ROOT/q.md"; check 'initial run succeeds' test $? = 0
calls="$(wc -l < "$STUB_DIR/log")"
run repeat "$ROOT/q.md"; check 'repeat succeeds' test $? = 0
check 'repeat served' test -s "$ROOT/repeat/served.md"
check 'repeat zero agent calls' test "$(wc -l < "$STUB_DIR/log")" = "$calls"
run fresh --fresh "$ROOT/q.md"; check 'fresh runs' test $? = 0
check 'fresh adds agent calls' test "$(wc -l < "$STUB_DIR/log")" -gt "$calls"
check 'no pivot has no second round' bash -c '! grep -q "stage=planner-round2" "$1"' _ "$ROOT/first/run.log"
export STUB_PIVOT=1
run pivot --fresh "$ROOT/q.md"; check 'pivot succeeds' test $? = 0
check 'one round2 planner' test "$(grep -c 'usage stage=planner-round2 ' "$ROOT/pivot/run.log")" = 1
check 'two round2 workers' test "$(grep -c 'usage stage=worker-round2-' "$ROOT/pivot/run.log")" = 2
check 'overview sees both rounds' grep -q '## Round 2 worker 2' "$ROOT/pivot/overview-input-a.md"
export RESEARCH_PIVOT_CEILING=1
run ceiling --fresh "$ROOT/q.md"; check 'ceiling run succeeds' test $? = 0
check 'ceiling recorded in map' grep -q 'Pivot round skipped' "$ROOT/ceiling/map.md"
unset STUB_PIVOT RESEARCH_PIVOT_CEILING
printf 'pivot: force\n' >> "$ROOT/q.md"
run forced "$ROOT/q.md"; check 'forced pivot succeeds' test $? = 0
check 'forced setting logged' grep -q 'pivot=forced' "$ROOT/forced/run.log"
check 'forced worker ends with PIVOT' bash -c 'tail -1 "$1" | grep -q "^PIVOT:"' _ "$ROOT/forced/pass-a/worker-1.md"
check 'forced coverage' grep -q 'Forced test: pivot: force' "$ROOT/forced/map.md"
export RESEARCH_PIVOT=0
run disabled --fresh "$ROOT/q.md"; check 'pivot disabled' bash -c '! grep -q "stage=planner-round2" "$1"' _ "$ROOT/disabled/run.log"
unset RESEARCH_PIVOT
export STUB_HANG=codex:planner
run live --fresh "$ROOT/q.md" & child=$!
for i in $(seq 1 100); do [ -f "$ROOT/live/queue.json" ] && break; sleep .2; done
run duplicate "$ROOT/q.md"; check 'live duplicate exits 6' test $? = 6
check 'live duplicate records no map' test ! -f "$ROOT/duplicate/map.md"
touch "$STUB_DIR/stop"; wait "$child"; unset STUB_HANG
export RESEARCH_QUEUE=0
run queueoff "$ROOT/q.md"; check 'queue opt out' test ! -f "$ROOT/queueoff/served.md"
echo "queue/pivot: $PASS/$((PASS+FAIL)); failed=$FAIL; evidence=$ROOT"
[ "$FAIL" = 0 ]
