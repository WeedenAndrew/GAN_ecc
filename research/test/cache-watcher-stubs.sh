#!/usr/bin/env bash
set -uo pipefail
# Legacy queue/depth regressions; chunking is covered by cache-wiring-stubs.sh.
export RESEARCH_CHUNK=0
HERE="$(cd "$(dirname "$0")/.." && pwd)"
ROOT="$(mktemp -d)"; R="$ROOT/research"
mkdir -p "$R" "$ROOT/bin" "$ROOT/stub" "$ROOT/tmp" "$ROOT/runs/_inbox"
RUNNER="$HERE/run.sh.new"; [ -f "$RUNNER" ] || RUNNER="$HERE/run.sh"
cp "$RUNNER" "$R/run.sh"
cp "$HERE/models.sh" "$HERE/split.awk" "$HERE/limits.md" "$HERE/queue_core.py" "$HERE/queue_core_cli.py" "$HERE/watch.sh" "$HERE/trail.sh" "$R/"
cp -r "$HERE/prompts" "$R/"
printf '#!/usr/bin/env bash\nexec bash "%s/test/stub-agent.sh" codex "$@"\n' "$HERE" > "$ROOT/bin/codex"
chmod +x "$ROOT/bin/codex"
export CODEX_BIN="$ROOT/bin/codex" STUB_DIR="$ROOT/stub" STUB_SCAN="$ROOT/tmp" TMPDIR="$ROOT/tmp"
export RESEARCH_PY='C:/Users/andre/AppData/Local/Python/pythoncore-3.15-64/python.exe'
export RESEARCH_INDEX="$ROOT/index.md" RESEARCH_QUEUE=1 RESEARCH_CACHE=0 RESEARCH_RUNS="$ROOT/runs" RESEARCH_REGISTRY="$ROOT/runs/_registry.jsonl" RESEARCH_TRAIL=0
: > "$STUB_DIR/log"
printf 'What does the small documentation say?\n' > "$ROOT/runs/_inbox/first.md"
cp "$ROOT/runs/_inbox/first.md" "$ROOT/runs/_inbox/second.md"
bash "$R/watch.sh" --once > "$ROOT/watch.log" 2>&1
PASS=0 FAIL=0
check() { local label=$1; shift; if "$@"; then PASS=$((PASS+1)); echo "ok $label"; else FAIL=$((FAIL+1)); echo "FAIL $label"; fi; }
check 'two watcher completions' test "$(find "$ROOT/runs" -name watch.exit | wc -l)" = 2
check 'one repeat served' test "$(find "$ROOT/runs" -name served.md | wc -l)" = 1
check 'only one planner' test "$(grep -c '|planner|' "$STUB_DIR/log")" = 1
check 'both exits zero' bash -c '! grep -v "^0$" "$1"/*/watch.exit' _ "$ROOT/runs"
# Depth reruns use the real queue adapter with stub agents.
mkdir -p "$ROOT/runs/depth-old" "$ROOT/runs/depth-new" "$ROOT/runs/unrelated"
printf 'Depth fixture question\n' > "$ROOT/runs/depth-old/question.md"
cp "$ROOT/runs/depth-old/question.md" "$ROOT/runs/depth-new/question.md"
printf 'Different question\n' > "$ROOT/runs/unrelated/question.md"
printf 'OLDER MAP [unverified] old gap\n' > "$ROOT/runs/depth-old/map.md"
printf 'DEPTH MAP [unverified] unique missing fact\nnot found: evidence\ncut short by step cap\n' > "$ROOT/runs/depth-new/map.md"
printf 'UNRELATED MAP\n' > "$ROOT/runs/unrelated/map.md"
touch -t 202001010000 "$ROOT/runs/depth-old"
touch -t 202101010000 "$ROOT/runs/depth-new"
printf 'Depth fixture question\ndepth: rerun depth-new\n' > "$ROOT/depth.md"
for name in depth-first depth-repeat; do
  bash "$R/run.sh" --out "$ROOT/runs/$name" "$ROOT/depth.md" > "$ROOT/$name.log" 2>&1
  check "$name succeeds" test $? = 0
  check "$name not served" test ! -f "$ROOT/runs/$name/served.md"
  check "$name claimed queue" test -s "$ROOT/runs/$name/queue.json"
  check "$name logs origin" grep -q 'depth=rerun of .*/depth-new$' "$ROOT/runs/$name/run.log"
done
check 'earlier map attached and read' grep -q 'DEPTH MAP.*unique missing fact' "$STUB_DIR"/calls/*worker*
check 'planner targets prior gaps' grep -q 'Aim at what that map marked' "$STUB_DIR"/calls/*planner*
check 'default depth budget saved' grep -q '^RESEARCH_DEPTH_PAGES=8$' "$ROOT/runs/depth-repeat/depth.env"
# The latest completed depth run becomes the implicit prior map.
touch -t 202201010000 "$ROOT/runs/depth-first"
touch -t 202301010000 "$ROOT/runs/depth-repeat"
printf 'Depth fixture question\r\ndepth: rerun\r\n' > "$ROOT/depth-auto.md"
RESEARCH_DEPTH_PAGES=11 bash "$R/run.sh" --out "$ROOT/auto" "$ROOT/depth-auto.md" > "$ROOT/auto.log" 2>&1
check 'implicit rerun succeeds' test $? = 0
check 'newest same question selected' grep -q 'depth=rerun of .*/depth-repeat$' "$ROOT/auto/run.log"
check 'custom depth budget saved' grep -q '^RESEARCH_DEPTH_PAGES=11$' "$ROOT/auto/depth.env"
calls_before="$(wc -l < "$STUB_DIR/log")"
printf 'Depth fixture question\ndepth: rerun missing-folder\n' > "$ROOT/missing.md"
bash "$R/run.sh" --out "$ROOT/missing" "$ROOT/missing.md" > "$ROOT/missing.log" 2>&1
check 'unknown folder exit 2' test $? = 2
check 'unknown folder clear message' grep -q 'refusing: depth rerun folder has no map.md: missing-folder' "$ROOT/missing.log"
check 'unknown folder no agent call' test "$(wc -l < "$STUB_DIR/log")" = "$calls_before"
printf 'No matching question\ndepth: rerun\n' > "$ROOT/no-match.md"
bash "$R/run.sh" --out "$ROOT/no-match" "$ROOT/no-match.md" > "$ROOT/no-match.log" 2>&1
check 'no matching prior map exit 2' test $? = 2
check 'no matching map no agent call' test "$(wc -l < "$STUB_DIR/log")" = "$calls_before"
RESEARCH_DEPTH=0 bash "$R/run.sh" --out "$ROOT/depth-off" "$ROOT/missing.md" > "$ROOT/off.log" 2>&1
check 'depth opt out ignores directive' test $? = 0
check 'depth opt out no metadata' test ! -f "$ROOT/depth-off/depth.env"

echo "queue watcher: $PASS/$((PASS+FAIL)); evidence=$ROOT"
[ "$FAIL" = 0 ]
