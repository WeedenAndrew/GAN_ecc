#!/usr/bin/env bash
# research/test/stubs.sh — proves DoD boxes 1–4 of Research-Orchestrator
# with stand-in CLIs. No model is called, no tokens are spent.
# Run from anywhere in Git Bash:  bash research/test/stubs.sh
set -uo pipefail
T="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; R="$(dirname "$T")"
source "$R/models.sh"
ROOT="$(mktemp -d)"; [ -n "${KEEP:-}" ] && echo "kept: $ROOT" || trap 'rm -rf "$ROOT"' EXIT
mkdir -p "$ROOT/bin" "$ROOT/tmp" "$ROOT/runs"
printf '#!/usr/bin/env bash\nexec bash "%s/stub-agent.sh" claude "$@"\n' "$T" > "$ROOT/bin/claude"
printf '#!/usr/bin/env bash\nexec bash "%s/stub-agent.sh" codex "$@"\n'  "$T" > "$ROOT/bin/codex"
chmod +x "$ROOT/bin/"*
export CLAUDE_BIN="$ROOT/bin/claude" CODEX_BIN="$ROOT/bin/codex" TMPDIR="$ROOT/tmp"
export RESEARCH_INDEX="$ROOT/concepts.md"
unset STUB_FAIL STUB_NOCALL STUB_CONCEPT STUB_HANG STUB_OWN RESEARCH_WORKER_CAP RESEARCH_SECTION_CAP

PASS=0 FAILN=0
ok()  { PASS=$((PASS+1)); echo "  ok   $*"; }
bad() { FAILN=$((FAILN+1)); echo "  FAIL $*"; }
check() { local what=$1; shift; if "$@"; then ok "$what"; else bad "$what"; fi; }
# The leak probe scans the temp root and THIS run's out dir, so earlier test runs don't count.
fresh() { export STUB_DIR="$ROOT/stub-$1" STUB_SCAN="$ROOT/tmp $ROOT/runs/$1"; rm -rf "$STUB_DIR"; mkdir -p "$STUB_DIR"; : > "$STUB_DIR/log"; }
q() { printf '%s\n' "$2" > "$ROOT/$1.md"; echo "$ROOT/$1.md"; }
echo "GROUND TRUTH: the wording of the question that is inlined" > "$ROOT/ctx.txt"
lasthead() { grep '^## ' "$1" | tail -1; }

echo "BOX 1 — one pass writes every stage file and a map ending in YOUR CALL"
fresh one; Q1="$(q one 'How should we isolate research passes?
file: ctx.txt')"
bash "$R/run.sh" --out "$ROOT/runs/one" "$Q1" > "$ROOT/one.out" 2>&1; rc=$?
check "exit 0" [ "$rc" = 0 ]
for f in question.md brief.md pass-a/worker-1.md pass-a/worker-2.md pass-a/map.md map.md run.log; do
  check "stage file $f" [ -s "$ROOT/runs/one/$f" ]
done
check "map.md ends at YOUR CALL" [ "$(lasthead "$ROOT/runs/one/map.md")" = "## YOUR CALL" ]
check "planner saw the inlined file" grep -q "GROUND TRUTH" "$STUB_DIR"/calls/claude-planner.*
check "two workers ran, one per brief section" [ "$(grep -c '|worker|' "$STUB_DIR/log")" = 2 ]
check "no FAILED marker" [ ! -e "$ROOT/runs/one/FAILED" ]

echo "BOX 2 — --pair: isolated passes, anonymised blind reader"
fresh pair; Q2="$(q pair 'Pair run on stub tooling')"
bash "$R/run.sh" --pair --out "$ROOT/runs/pair" "$Q2" > "$ROOT/pair.out" 2>&1; rc=$?
check "exit 0" [ "$rc" = 0 ]
for f in pass-a/map.md pass-b/map.md pass-b/worker-1.md reader-input.md map.md; do check "stage file $f" [ -s "$ROOT/runs/pair/$f" ]; done
check "pass b ran on the other CLI" grep -q "^$WORKER_B_CLI|worker|" "$STUB_DIR/log"
check "no pass saw the other's output on disk (no LEAK)" bash -c "! grep -q '^LEAK' '$STUB_DIR/log'"
check "every worker and synth started in an empty dir" bash -c "! grep -q '^DIRTY-CWD' '$STUB_DIR/log'"
check "reader input has no vendor words outside URLs" bash -c \
  "! sed -E 's#https?://[^[:space:]]+##g' '$STUB_DIR'/calls/claude-reader.* | grep -Eiq '\\b(claude|anthropic|opus|sonnet|haiku|codex|openai|chatgpt|gpt|luna|sol)\\b'"
check "the probe itself works: the raw pass maps DO hold vendor words" grep -Eiq '\b(claude|codex)\b' "$ROOT/runs/pair/pass-a/map.md"
check "reader input keeps URLs intact" grep -q "https://docs.claude.com/en/docs" "$STUB_DIR"/calls/claude-reader.*
check "reader input holds Map 1 and Map 2" bash -c "grep -q '^# Map 1' '$STUB_DIR'/calls/claude-reader.* && grep -q '^# Map 2' '$STUB_DIR'/calls/claude-reader.*"
check "the saved reader-input.md matches what the reader got" diff -q "$ROOT/runs/pair/reader-input.md" <(cat "$STUB_DIR"/calls/claude-reader.*; echo)
check "run.log records the map order after the reader" grep -q "reader_order: Map 1 = pass-" "$ROOT/runs/pair/run.log"
check "merged map.md ends at YOUR CALL" [ "$(lasthead "$ROOT/runs/pair/map.md")" = "## YOUR CALL" ]

fresh leakctl; mkdir -p "$ROOT/tmp/planted"; echo "MARK-PASS-claude" > "$ROOT/tmp/planted/left-behind.md"
bash "$R/run.sh" --pair --out "$ROOT/runs/leakctl" "$Q2" > /dev/null 2>&1; rm -rf "$ROOT/tmp/planted"
check "control: a planted pass-a file on disk IS caught as a LEAK" grep -q "^LEAK codex worker saw MARK-PASS-claude in .*left-behind.md" "$STUB_DIR/log"
fresh pair2; bash "$R/run.sh" --pair --out "$ROOT/runs/pair2" "$Q2" > /dev/null 2>&1
check "and a clean pair run after it has none" bash -c "! grep -q '^LEAK' '$STUB_DIR/log'"
STUB_DIR="$ROOT/stub-pair"   # box 3a reads the first pair run's log

echo "BOX 3a — every stage's model, effort and web access come from models.sh"
pin() {  # role cli model effort web
  grep -q "^$2|$1|$3|$4|$5|" "$STUB_DIR/log"
}
check "planner  $PLANNER_CLI $PLANNER_MODEL $PLANNER_EFFORT web"   pin planner "$PLANNER_CLI" "$PLANNER_MODEL" "$PLANNER_EFFORT" web
check "worker a $WORKER_A_CLI $WORKER_A_MODEL $WORKER_A_EFFORT web" pin worker "$WORKER_A_CLI" "$WORKER_A_MODEL" "$WORKER_A_EFFORT" web
check "synth a  $SYNTH_A_CLI $SYNTH_A_MODEL $SYNTH_A_EFFORT noweb"  pin synth  "$SYNTH_A_CLI" "$SYNTH_A_MODEL" "$SYNTH_A_EFFORT" noweb
check "worker b $WORKER_B_CLI $WORKER_B_MODEL $WORKER_B_EFFORT web" pin worker "$WORKER_B_CLI" "$WORKER_B_MODEL" "$WORKER_B_EFFORT" web
check "synth b  $SYNTH_B_CLI $SYNTH_B_MODEL $SYNTH_B_EFFORT noweb"  pin synth  "$SYNTH_B_CLI" "$SYNTH_B_MODEL" "$SYNTH_B_EFFORT" noweb
check "reader   $READER_CLI $READER_MODEL $READER_EFFORT web"       pin reader "$READER_CLI" "$READER_MODEL" "$READER_EFFORT" web
check "no call used a model outside the pins" bash -c "! cut -d'|' -f3 '$STUB_DIR/log' | grep -v '^LEAK\|^DIRTY' | grep -vxE '$PLANNER_MODEL|$WORKER_A_MODEL|$SYNTH_A_MODEL|$WORKER_B_MODEL|$SYNTH_B_MODEL|$READER_MODEL'"

echo "BOX 3b — a failing stage stops the run, names it, writes no map.md"
idx_before="$(cat "$RESEARCH_INDEX")"
for spec in "$PLANNER_CLI:planner:planner" "$WORKER_A_CLI:worker:worker-a" "$SYNTH_A_CLI:synth:synth-a" \
            "$WORKER_B_CLI:worker:worker-b" "$SYNTH_B_CLI:synth:synth-b" "$READER_CLI:reader:reader"; do
  fault="${spec%:*}"; stage="${spec##*:}"; d="$ROOT/runs/fail-$stage"; fresh "f-$stage"
  STUB_FAIL="$fault" bash "$R/run.sh" --pair --out "$d" "$Q2" > "$d.out" 2>&1; rc=$?
  check "fault in $fault: exit 3, names '$stage', no map.md" bash -c \
    "[ $rc = 3 ] && grep -q \"^stage: $stage\" '$d/FAILED' && grep -q \"FAILED at stage '$stage\" '$d.out' && [ ! -e '$d/map.md' ]"
done
d="$ROOT/runs/nocall"; fresh nocall
STUB_NOCALL="$SYNTH_A_CLI:synth" bash "$R/run.sh" --out "$d" "$Q1" > "$d.out" 2>&1; rc=$?
check "a map without YOUR CALL is refused (exit 3, no map.md)" bash -c "[ $rc = 3 ] && grep -q 'no .## YOUR CALL' '$d/FAILED' && [ ! -e '$d/map.md' ]"
check "no failed run touched the concept index" [ "$(cat "$RESEARCH_INDEX")" = "$idx_before" ]

echo "BOX 4 — concept index: written by one run, handed to the next"
fresh idx1; QA="$(q idxa 'How do pair passes keep isolation from each other?')"
STUB_CONCEPT=pass-isolation bash "$R/run.sh" --out "$ROOT/runs/idx1" "$QA" > "$ROOT/idx1.out" 2>&1
check "run 1 appended its concept row" grep -q "^| pass-isolation | $ROOT/runs/idx1/map.md | " "$RESEARCH_INDEX"
fresh idx2; QB="$(q idxb 'Compare isolation approaches for agent sandboxes')"
bash "$R/run.sh" --out "$ROOT/runs/idx2" "$QB" > "$ROOT/idx2.out" 2>&1
P2="$(cat "$STUB_DIR"/calls/claude-planner.*)"
check "run 2's planner got run 1's row as prior research" bash -c "printf '%s' \"\$1\" | awk '/^# PRIOR RESEARCH/{f=1} /^# KNOWN CONCEPTS/{f=0} f' | grep -q 'pass-isolation | $ROOT/runs/idx1/map.md'" _ "$P2"
check "run 2's synthesis got it too" bash -c "cat '$STUB_DIR'/calls/claude-synth.* | grep -q 'pass-isolation | '"
check "run 2's planner was told the known concept names" bash -c "printf '%s' \"\$1\" | sed -n '/^# KNOWN CONCEPTS/,\$p' | grep -q 'pass-isolation'" _ "$P2"
fresh idx3; QC="$(q idxc 'Pick a font for the menu')"
bash "$R/run.sh" --out "$ROOT/runs/idx3" "$QC" > "$ROOT/idx3.out" 2>&1
check "an unrelated question gets no prior rows" bash -c "cat '$STUB_DIR'/calls/claude-planner.* | awk '/^# PRIOR RESEARCH/{f=1;next} /^# KNOWN/{f=0} f&&NF' | grep -qx '(none)'"
before="$(grep -c '^| pass-isolation |' "$RESEARCH_INDEX")"
fresh idx4; STUB_CONCEPT=pass-isolation bash "$R/run.sh" --out "$ROOT/runs/idx1b" "$QA" > /dev/null 2>&1
check "--map-to target refuses to overwrite" bash -c "bash '$R/run.sh' --map-to '$ROOT/runs/idx1/map.md' '$QA' 2>&1 | grep -q 'already exists'"
check "a new map with the same concept adds its own row" [ "$(grep -c '^| pass-isolation |' "$RESEARCH_INDEX")" = $((before+1)) ]

echo "ROBUSTNESS — progress, a hard kill during the merge, and recovery"
check "the pair run printed progress for every stage" bash -c "grep -q 'planner running' '$ROOT/pair.out' && grep -q 'synth-b done in' '$ROOT/pair.out' && grep -q 'reader done in' '$ROOT/pair.out'"
waitfor() { local i; for i in $(seq 1 150); do grep -q "$1" "$STUB_DIR/log" 2>/dev/null && return 0; sleep 0.1; done; return 1; }
d="$ROOT/runs/kill9"; fresh kill9
STUB_HANG="$READER_CLI:reader" bash "$R/run.sh" --pair --out "$d" "$Q2" > "$d.out" 2>&1 & pid=$!
waitfor "^HANGING $READER_CLI reader"; kill -9 "$pid" 2>/dev/null; wait "$pid" 2>/dev/null; touch "$STUB_DIR/stop"; sleep 0.3
check "after kill -9 during the merge, both passes and the brief are on disk" bash -c "[ -s '$d/pass-a/map.md' ] && [ -s '$d/pass-b/map.md' ] && [ -s '$d/brief.md' ] && [ ! -e '$d/map.md' ]"
fresh kill9r; bash "$R/run.sh" --reader-only "$d" > "$d.r.out" 2>&1; rc=$?
check "--reader-only merges the saved passes: exit 0, map.md ends at YOUR CALL" bash -c "[ $rc = 0 ] && [ \"\$(grep '^## ' '$d/map.md' | tail -1)\" = '## YOUR CALL' ]"
check "--reader-only called only the reader" [ "$(grep -c '|' "$STUB_DIR/log")" = 1 ]
check "--reader-only refuses a folder that already has a map" bash -c "bash '$R/run.sh' --reader-only '$d' 2>&1 | grep -q 'already holds a map.md'"
d="$ROOT/runs/hup"; fresh hup
STUB_HANG="$READER_CLI:reader" bash "$R/run.sh" --pair --out "$d" "$Q2" > "$d.out" 2>&1 & pid=$!
waitfor "^HANGING $READER_CLI reader"; kill -HUP "$pid"; touch "$STUB_DIR/stop"; wait "$pid"; rc=$?
check "closing the window (HUP) during the merge: exit 3, FAILED says interrupted, passes kept" bash -c "[ $rc = 3 ] && grep -q 'interrupted' '$d/FAILED' && [ -s '$d/pass-b/map.md' ] && [ ! -e '$d/map.md' ]"

echo "V1 BOX 1 — files are cut at headings; the planner sees a catalog, not the text"
# a 60 000+ char design doc: nine '##' sections, section 5 alone is ~20 000 chars,
# and a fenced '## not a heading' that must not split anything
big="$ROOT/big.md"
{ for k in 1 2 3 4 5 6 7 8 9; do
    echo "## Section $k"; echo "first line of section $k"
    n=110; [ $k = 5 ] && n=330
    for j in $(seq 1 $n); do
      [ $j = 50 ] && echo "BODY-$k-MID marker deep inside section $k"
      echo "filler text for section $k line $j, long enough to add up quickly"
    done
    [ $k = 3 ] && { echo '```'; echo "## not a heading"; echo '```'; }
    echo "END-$k last line of section $k"
  done; } > "$big"
printf '{"note": "a small non-markdown source"}\n' > "$ROOT/notes.json"
check "the test file is over 60 000 chars" [ "$(wc -c < "$big")" -gt 60000 ]
fresh v1; QV="$(q v1 'How should the spiders earn money?
file: big.md
file: notes.json')"
bash "$R/run.sh" --out "$ROOT/runs/v1" "$QV" > "$ROOT/v1.out" 2>&1; rc=$?
check "exit 0" [ "$rc" = 0 ]
PIN="$(cat "$STUB_DIR"/calls/claude-planner.*)"
check "catalog lists F1.S1..S9, with S5 cut into parts, plus F2.S1" bash -c '
  c=$(printf "%s" "$1" | grep -oE "^\| F[0-9]+\.S[0-9]+(\.[0-9]+)? " | tr -d "| " | tr "\n" " ")
  [ "$c" = "F1.S1 F1.S2 F1.S3 F1.S4 F1.S5.1 F1.S5.2 F1.S6 F1.S7 F1.S8 F1.S9 F2.S1 " ]' _ "$PIN"
check "a heading inside a code fence did not start a section" bash -c '! printf "%s" "$1" | grep -q "| not a heading |"' _ "$PIN"
check "the planner saw no section body text" bash -c '! printf "%s" "$1" | grep -q "BODY-[0-9]-MID"' _ "$PIN"
d="$ROOT/split-check"; mkdir -p "$d"
awk -f "$R/split.awk" -v F=1 -v D="$d" -v CAP=12000 -v MD=1 -v LABEL=big.md "$big"
check "rejoining the sections gives back the file byte for byte (nothing truncated)" bash -c "for id in \$(cut -f1 '$d/catalog.tsv'); do cat '$d/'\$id; done | cmp -s - '$big'"
check "no section is over the 12 000-char cap" bash -c "! awk -F'\t' '\$4 > 12000' '$d/catalog.tsv' | grep -q ."

echo "V1 BOX 3 — each worker reads only its own sections, in full"
WA="$(for f in "$STUB_DIR"/calls/claude-worker.*; do grep -A2 '^# YOUR SECTION' "$f" | grep -q 'Worker A' && cat "$f"; done)"
WB="$(for f in "$STUB_DIR"/calls/claude-worker.*; do grep -A2 '^# YOUR SECTION' "$f" | grep -q 'Worker B' && cat "$f"; done)"
# the stub planner owns round-robin: A gets S1 S3 S5.1 S6 S8 ; B gets S2 S4 S5.2 S7 S9 ; F2.S1 is "not needed"
for k in 1 3 6 8; do check "Worker A has section $k in full (BODY + END), Worker B does not" bash -c 'printf "%s" "$1" | grep -q "BODY-'$k'-MID" && printf "%s" "$1" | grep -q "END-'$k' " && ! printf "%s" "$2" | grep -q "BODY-'$k'-MID"' _ "$WA" "$WB"; done
for k in 2 4 7 9; do check "Worker B has section $k in full, Worker A does not" bash -c 'printf "%s" "$2" | grep -q "BODY-'$k'-MID" && printf "%s" "$2" | grep -q "END-'$k' " && ! printf "%s" "$1" | grep -q "BODY-'$k'-MID"' _ "$WA" "$WB"; done
check "the cut section 5 went part 1 to A (holds BODY-5) and part 2 to B (holds END-5)" bash -c 'printf "%s" "$1" | grep -q "BODY-5-MID" && printf "%s" "$2" | grep -q "END-5 " && ! printf "%s" "$1" | grep -q "END-5 "' _ "$WA" "$WB"
check "the not-needed section (notes.json) reached no worker" bash -c '! printf "%s%s" "$1" "$2" | grep -q "a small non-markdown source"' _ "$WA" "$WB"
check "the synthesis saw the catalog of owners, but no section body text" bash -c "f=\$(ls '$STUB_DIR'/calls/claude-synth.*); grep -q '| F1.S5.2 | big.md |' \$f && ! grep -q 'BODY-[0-9]-MID' \$f"

echo "V1 BOX 4 — the script writes a COVERAGE table before YOUR CALL"
M="$ROOT/runs/v1/map.md"
check "COVERAGE comes right before YOUR CALL, and YOUR CALL is last" bash -c "[ \"\$(grep '^## ' '$M' | tail -2 | tr '\n' '|')\" = '## COVERAGE|## YOUR CALL|' ]"
check "one coverage row per section (11)" [ "$(grep -cE '^\| F[0-9]+\.S' "$M")" = 11 ]
check "rows name the owner: F1.S5.2 read by Worker B" grep -q '^| F1.S5.2 | big.md | Section 5 (part 2/2) | [0-9]* | Worker B |' "$M"
check "the not-needed row carries its reason" grep -q '^| F2.S1 | notes.json | (whole file) | [0-9]* | not needed: boilerplate, nothing about the task |' "$M"
check "coverage.md and catalog.tsv are saved in the run folder" bash -c "[ -s '$ROOT/runs/v1/coverage.md' ] && [ -s '$ROOT/runs/v1/catalog.tsv' ]"

echo "V1 BOX 2 — ownership is checked; one retry, then the run stops"
for mode in gap double hog; do
  fresh "own-$mode"; d="$ROOT/runs/own-$mode"
  STUB_OWN=$mode RESEARCH_WORKER_CAP=45000 bash "$R/run.sh" --out "$d" "$QV" > "$d.out" 2>&1; rc=$?
  check "$mode: first brief rejected, retry accepted, run finishes" bash -c "[ $rc = 0 ] && [ \$(grep -c '|planner|' '$STUB_DIR/log') = 2 ] && grep -q 'brief rejected' '$d/run.log' && [ -s '$d/brief-rejected.md' ] && [ -s '$d/map.md' ]"
done
check "gap: the problem named the missing section" grep -q 'section F1.S1 (big.md — Section 1) has no owner' "$ROOT/runs/own-gap/run.log"
check "double: the problem named both claimants" grep -q 'F1.S1 is claimed more than once: by Worker A and Worker B' "$ROOT/runs/own-double/run.log"
check "hog: the problem named the per-worker cap" grep -q 'Worker A owns [0-9]* chars of sections; the per-worker cap is 45000' "$ROOT/runs/own-hog/run.log"
fresh own-bad; d="$ROOT/runs/own-bad"
STUB_OWN=bad bash "$R/run.sh" --out "$d" "$QV" > "$d.out" 2>&1; rc=$?
check "bad twice: exit 3, FAILED names the planner and the gap, no map.md" bash -c "[ $rc = 3 ] && grep -q '^stage: planner' '$d/FAILED' && grep -q 'still invalid after one retry.*has no owner' '$d/FAILED' && [ ! -e '$d/map.md' ]"

echo
echo "RESULT: $PASS passed, $FAILN failed"
[ "$FAILN" = 0 ]
