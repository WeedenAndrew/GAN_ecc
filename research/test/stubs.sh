#!/usr/bin/env bash
# research/test/stubs.sh — proves DoD boxes 1–4 of Research-Orchestrator
# with stand-in CLIs. No model is called, no tokens are spent.
# Run from anywhere in Git Bash:  bash research/test/stubs.sh
set -uo pipefail
# Legacy single-session regression checks; chunk checks live in cache-wiring-stubs.sh.
export RESEARCH_CHUNK=0
T="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; R="$(dirname "$T")"
ROOT="$(mktemp -d)"; [ -n "${KEEP:-}" ] && echo "kept: $ROOT" || trap 'rm -rf "$ROOT"' EXIT
mkdir -p "$ROOT/bin" "$ROOT/tmp" "$ROOT/runs"
printf '#!/usr/bin/env bash\nexec bash "%s/stub-agent.sh" claude "$@"\n' "$T" > "$ROOT/bin/claude"
printf '#!/usr/bin/env bash\nexec bash "%s/stub-agent.sh" codex "$@"\n'  "$T" > "$ROOT/bin/codex"
chmod +x "$ROOT/bin/"*
# The shipped models.sh is Codex-only and refuses --pair, so the pair-machinery
# boxes below run on a copy of the runner pinned to test/pair-pins.sh (two CLIs).
# The shipped pins are checked on their own in the SHIPPED box.
SHIP="$R"; R="$ROOT/runner"; mkdir -p "$R"
cp "$SHIP/run.sh" "$SHIP/watch.sh" "$SHIP/split.awk" "$SHIP/limits.md" "$R/"; cp -r "$SHIP/prompts" "$R/"
cp "$T/pair-pins.sh" "$R/models.sh"
source "$R/models.sh"
export CLAUDE_BIN="$ROOT/bin/claude" CODEX_BIN="$ROOT/bin/codex" TMPDIR="$ROOT/tmp"
export RESEARCH_INDEX="$ROOT/concepts.md"
unset STUB_FAIL STUB_NOCALL STUB_CONCEPT STUB_HANG STUB_OWN RESEARCH_WORKER_CAP RESEARCH_SECTION_CAP
# The boxes below were written for the old 60 000-char per-worker cap; the shipped
# default (30 000) is checked in the SHIPPED box.
export RESEARCH_WORKER_CAP=60000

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
LC_ALL=C awk -f "$R/split.awk" -v F=1 -v D="$d" -v CAP=12000 -v MD=1 -v LABEL=big.md "$big"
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

# p11 exercises the shipped ownership checker without models or network.
# Extract its functions so the assertions use the same parser as production.
(
  WORK="$ROOT/p11"; SEC="$WORK"; mkdir -p "$WORK"
  NQ=0; MAX_WORKERS=4; WORKER_CAP=60000
  source <(sed -n '/^split_brief() {/,/^plan() {/p' "$R/run.sh" | sed '$d')
  printf 'F1.S1\tfile.md\tone\t10\tx\nF1.S2\tfile.md\ttwo\t10\tx\nF1.S3\tfile.md\tthree\t10\tx\n' > "$SEC/catalog.tsv"
  base=$'## Worker briefs\n### Worker A — GROUND\n- **Owns:** F1.S1\n### Worker B — PROOF\n- **Owns:** F1.S2\n## Sections not needed\n- F1.S3 — boilerplate'
  BRIEF="$base"; split_brief; check_brief > "$WORK/problems"
  printf '%s\n' "$BRIEF" > "$WORK/original"
  check "p11-no-conflict unchanged brief and valid ownership" bash -c '[ ! -s "$1/problems" ] && cmp -s "$1/original" "$1/brief.txt" && [ "$(wc -l < "$1/owner.tsv")" = 2 ] && [ "$(wc -l < "$1/notneeded.tsv")" = 1 ] && [ ! -s "$1/brief-notes" ]' _ "$WORK"
  BRIEF="$base, duplicates F1.S1, which Worker A owns; F9.S99 is a reference"
  split_brief; check_brief > "$WORK/problems"
  check "p11-reason-ids are references not exclusions" bash -c '[ ! -s "$1/problems" ] && [ ! -s "$1/brief-notes" ] && grep -q "duplicates F1.S1" "$1/notneeded.tsv" && [ "$(wc -l < "$1/notneeded.tsv")" = 1 ]' _ "$WORK"
  BRIEF="$base"$'\n- F1.S1 — already verified'
  split_brief; check_brief > "$WORK/problems"
  check "p11-assigned-and-excluded resolves to worker" bash -c '[ ! -s "$1/problems" ] && grep -q "^F1.S1.*Worker A" "$1/owner.tsv" && ! grep -q "^F1.S1" "$1/notneeded.tsv" && grep -qx "brief: F1.S1 dropped from not-needed (claimed by Worker A)" "$1/brief-notes"' _ "$WORK"
  BRIEF="${base/Owns:\*\* F1.S2/Owns:** F1.S2, F1.S1}"$'\n- F1.S1 — already verified'
  split_brief; check_brief > "$WORK/problems"
  check "p11-two-workers still rejected even with exclusion" grep -q 'section F1.S1 is claimed more than once: by Worker A and Worker B' "$WORK/problems"
  BRIEF="${base/- F1.S3 — boilerplate/- F1.* — already verified}"
  split_brief; check_brief > "$WORK/problems"
  check "p11-wildcard exclusion keeps both worker claims" bash -c '[ ! -s "$1/problems" ] && [ "$(wc -l < "$1/brief-notes")" = 2 ] && [ "$(wc -l < "$1/notneeded.tsv")" = 1 ]' _ "$WORK"
  BRIEF="$base"$'\n- F9.S99 — unknown declaration'
  split_brief; check_brief > "$WORK/problems"
  check "p11-unknown declared id still rejected" grep -q 'unknown section id F9.S99' "$WORK/problems"
  printf '%s %s\n' "$PASS" "$FAILN" > "$ROOT/p11-counts"
)
read -r PASS FAILN < "$ROOT/p11-counts"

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



echo "DATA RUNS — a data run runs only when signed, and its data goes on the ledger first"
export RESEARCH_SIGNED="$ROOT/signed-data-runs.txt" RESEARCH_DATA_LEDGER="$ROOT/data-ledger.md"
: > "$RESEARCH_SIGNED"; rm -f "$RESEARCH_DATA_LEDGER"
QD="$(q datarun '# A data run
data-run: yes
data: FRED series UNRATE, monthly, all history
data: SEC data.sec.gov submissions for CIK 0000320193')"
fresh dr-unsigned; bash "$R/run.sh" --out "$ROOT/runs/dr-unsigned" "$QD" > "$ROOT/dr-unsigned.out" 2>&1; rc=$?
check "unsigned: exit 2, says why, no agent ran, no ledger" bash -c "[ $rc = 2 ] && grep -q 'must be signed first' '$ROOT/dr-unsigned.out' && [ ! -s '$STUB_DIR/log' ] && [ ! -e '$RESEARCH_DATA_LEDGER' ]"
QN="$(q datanodata '# A data run with no data lines
data-run: yes')"
printf '%s  datanodata\n' "$(sha256sum "$QN" | cut -d' ' -f1)" >> "$RESEARCH_SIGNED"
fresh dr-nodata; bash "$R/run.sh" --out "$ROOT/runs/dr-nodata" "$QN" > "$ROOT/dr-nodata.out" 2>&1; rc=$?
check "signed but names no data: exit 2, no agent ran" bash -c "[ $rc = 2 ] && grep -q \"must name the data\" '$ROOT/dr-nodata.out' && [ ! -s '$STUB_DIR/log' ]"
printf '%s  datarun\n' "$(sha256sum "$QD" | cut -d' ' -f1)" >> "$RESEARCH_SIGNED"
fresh dr-signed; bash "$R/run.sh" --out "$ROOT/runs/dr-signed" "$QD" > "$ROOT/dr-signed.out" 2>&1; rc=$?
check "signed: exit 0 and a map" bash -c "[ $rc = 0 ] && [ -s '$ROOT/runs/dr-signed/map.md' ]"
check "the ledger names the run, its sha256 and each data line" bash -c "grep -q \"$ROOT/runs/dr-signed\" '$RESEARCH_DATA_LEDGER' && grep -q \"question sha256 \$(sha256sum '$QD' | cut -d' ' -f1)\" '$RESEARCH_DATA_LEDGER' && grep -q '^- seen: FRED series UNRATE' '$RESEARCH_DATA_LEDGER' && grep -q '^- seen: SEC data.sec.gov' '$RESEARCH_DATA_LEDGER'"
d="$ROOT/runs/dr-fail"; fresh dr-fail; STUB_FAIL="$PLANNER_CLI:planner" bash "$R/run.sh" --out "$d" "$QD" > "$d.out" 2>&1; rc=$?
check "a signed run that fails is still on the ledger (written before any agent)" bash -c "[ $rc = 3 ] && grep -q \"$d\" '$RESEARCH_DATA_LEDGER'"
printf '\ndata: one more line added after signing\n' >> "$QD"
fresh dr-edited; bash "$R/run.sh" --out "$ROOT/runs/dr-edited" "$QD" > "$ROOT/dr-edited.out" 2>&1; rc=$?
check "edited after signing: refused (exit 2), no agent ran" bash -c "[ $rc = 2 ] && grep -q 'must be signed first' '$ROOT/dr-edited.out' && [ ! -s '$STUB_DIR/log' ]"
check "an ordinary question with no data-run line needs no signature" bash -c "[ -s '$ROOT/runs/one/map.md' ]"
unset RESEARCH_SIGNED RESEARCH_DATA_LEDGER


echo "UTF-8 — a cut catalog line or a non-UTF-8 source never reaches codex as invalid text"
( source "$SHIP/models.sh"
  python3 -c "import sys; open(sys.argv[1],'wb').write(('# Heading\\n' + 'a'*99 + '\\u2014 tail of the first line\\n').encode('utf-8'))" "$ROOT/cut.md"
  printf '# Latin-1 notes\ncaf\351 au lait\n' > "$ROOT/latin1.md"
  QU="$(q utf8 'A question whose sources are awkward
file: cut.md
file: latin1.md')"
  fresh utf8; bash "$SHIP/run.sh" --out "$ROOT/runs/utf8" "$QU" > "$ROOT/utf8.out" 2>&1; rc=$?
  check "exit 0 and a map (codex accepted every prompt)" bash -c "[ $rc = 0 ] && [ -s '$ROOT/runs/utf8/map.md' ]"
  check "the planner's catalog shows the first line cut short, with no broken character" bash -c "grep -q 'aaaaaaaa' '$STUB_DIR'/calls/codex-planner.* && cat '$STUB_DIR'/calls/codex-planner.* | perl -MEncode -e 'local \$/; Encode::decode(\"UTF-8\", <STDIN>, Encode::FB_CROAK)'"
  echo "$PASS $FAILN" > "$ROOT/utf8.counts" )
read PASS FAILN < "$ROOT/utf8.counts"

echo "USAGE — each codex stage's tokens and web sources are logged from its --json events"
( source "$SHIP/models.sh"
  fresh use; QS="$(q use 'How should we isolate research passes?
file: ctx.txt')"; d="$ROOT/runs/use"
  bash "$SHIP/run.sh" --out "$d" "$QS" > "$ROOT/use.out" 2>&1; rc=$?
  nw="$(grep -c '|worker|' "$STUB_DIR/log")"
  check "exit 0 and a map" bash -c "[ $rc = 0 ] && [ -s '$d/map.md' ]"
  check "one usage line per stage (planner + $nw workers + overview)" [ "$(grep -c ' usage stage=' "$d/run.log")" = $((nw + 2)) ]
  check "the planner's line has its tokens, one search and one page" grep -q ' usage stage=planner in=1000 cached=400 out=50 searches=1 pages=1 finds=0 mcp=0$' "$d/run.log"
  check "the overview (no web) has tokens and no searches" grep -q ' usage stage=synth-a in=1000 cached=400 out=50 searches=0 pages=0 ' "$d/run.log"
  check "run.log ends the run with a total" grep -q " usage total stages=$((nw + 2)) in=$(( (nw + 2) * 1000 )) cached=$(( (nw + 2) * 400 )) out=$(( (nw + 2) * 50 )) searches=$((nw + 1)) pages=$((nw + 1)) " "$d/run.log"
  check "the window shows the total too" grep -q '] usage: stages=' "$ROOT/use.out"
  check "sources.tsv: a header, then each stage's searches and pages" bash -c "head -1 '$d/sources.tsv' | grep -q '^stage	kind	query or url$' && grep -q '^planner	search	stub planner query$' '$d/sources.tsv' && grep -q '^worker-a1	open	https://example.com/stub-page$' '$d/sources.tsv' && [ \$(grep -c '	open	' '$d/sources.tsv') = $((nw + 1)) ]"
  check "the map holds no usage or sources text" bash -c "! grep -q 'usage stage=\|stub planner query' '$d/map.md'"
  fresh use-noo; d2="$ROOT/runs/use-noo"
  STUB_NO_O=1 bash "$SHIP/run.sh" --out "$d2" "$QS" > "$ROOT/use-noo.out" 2>&1; rc=$?
  check "codex wrote no -o file: the answers are read from the JSONL, the map is the same" bash -c "[ $rc = 0 ] && diff -q '$d/map.md' '$d2/map.md' >/dev/null && [ -s '$d2/pass-a/worker-1.md' ]"
  fresh use-fail; d3="$ROOT/runs/use-fail"
  STUB_FAIL="codex:synth" bash "$SHIP/run.sh" --out "$d3" "$QS" > "$ROOT/use-fail.out" 2>&1; rc=$?
  check "a failed run still records what it spent and searched" bash -c "[ $rc = 3 ] && grep -q ' usage total stages=$((nw + 2)) ' '$d3/run.log' && grep -q '^planner	search' '$d3/sources.tsv'"
  echo "$PASS $FAILN" > "$ROOT/use.counts" )
read PASS FAILN < "$ROOT/use.counts"

echo "QUESTIONS — every numbered question gets a worker; one retry, then the run stops"
( source "$SHIP/models.sh"
  QQ="$(q qs '# Three numbered questions
Some context first.

1. **First thing.** What is it?
2. Second thing, with a | pipe in it?
   - an indented sub-point, not a question
3) Third thing?

```
1. a numbered line inside a code fence is not a question
```')"
  fresh qs-good; d="$ROOT/runs/qs-good"
  bash "$SHIP/run.sh" --out "$d" "$QQ" > "$d.out" 2>&1; rc=$?
  check "good brief: exit 0, one planner call" bash -c "[ $rc = 0 ] && [ \$(grep -c '|planner|' '$STUB_DIR/log') = 1 ] && [ -s '$d/map.md' ]"
  check "three numbered questions found (the fenced one is not counted)" grep -q 'numbered_questions=3$' "$d/run.log"
  check "the map's COVERAGE lists each question and its worker" bash -c "grep -q '^| 1 | First thing. What is it? | Worker A |' '$d/map.md' && grep -q '^| 2 | Second thing, with a   pipe in it? | Worker B |' '$d/map.md' && grep -q '^| 3 | Third thing? | Worker A |' '$d/map.md'"
  check "the table sits inside COVERAGE, before YOUR CALL" bash -c "[ \"\$(grep '^## ' '$d/map.md' | tail -2 | tr '\n' '|')\" = '## COVERAGE|## YOUR CALL|' ]"
  check "the planner was asked for Answers lines" grep -q 'Answers:' "$STUB_DIR"/calls/codex-planner.*
  for mode in gap unknown; do
    fresh "qs-$mode"; d="$ROOT/runs/qs-$mode"
    STUB_QOWN=$mode bash "$SHIP/run.sh" --out "$d" "$QQ" > "$d.out" 2>&1; rc=$?
    check "$mode: first brief rejected, retry accepted, run finishes" bash -c "[ $rc = 0 ] && [ \$(grep -c '|planner|' '$STUB_DIR/log') = 2 ] && grep -q 'brief rejected' '$d/run.log' && [ -s '$d/map.md' ]"
  done
  check "gap: the problem named the question with no worker" grep -q 'question 1 (First thing. What is it?) has no worker' "$ROOT/runs/qs-gap/run.log"
  check "gap: the retry prompt carried that problem" bash -c "grep -l 'YOUR FIRST BRIEF WAS REJECTED' '$ROOT'/stub-qs-gap/calls/codex-planner.* | xargs grep -q 'question 1 (First thing. What is it?) has no worker'"
  check "unknown: the problem named the made-up question" grep -q 'Worker B answers question 99, but QUESTION has no numbered question 99' "$ROOT/runs/qs-unknown/run.log"
  fresh qs-bad; d="$ROOT/runs/qs-bad"
  STUB_QOWN=bad bash "$SHIP/run.sh" --out "$d" "$QQ" > "$d.out" 2>&1; rc=$?
  check "bad twice: exit 3, FAILED names the planner and the question, no map.md" bash -c "[ $rc = 3 ] && grep -q '^stage: planner' '$d/FAILED' && grep -q 'still invalid after one retry.*question 1 ' '$d/FAILED' && [ ! -e '$d/map.md' ]"
  fresh qs-none; d="$ROOT/runs/qs-none"
  bash "$SHIP/run.sh" --out "$d" "$(q qsnone 'A question with no numbered items')" > "$d.out" 2>&1; rc=$?
  check "no numbered questions: no check, no question table" bash -c "[ $rc = 0 ] && grep -q 'numbered_questions=0$' '$d/run.log' && ! grep -q 'brief rejected' '$d/run.log' && ! grep -q '| question | asks |' '$d/map.md'"
  echo "$PASS $FAILN" > "$ROOT/qs.counts" )
read PASS FAILN < "$ROOT/qs.counts"

echo "FETCH — 'tool: fetch' gives the workers, and only the workers, the MCP Fetch server"
( source "$SHIP/models.sh"
  printf '#!/usr/bin/env bash\nexit 1\n' > "$ROOT/bin/nopy"
  printf '#!/usr/bin/env bash\ncase "$*" in *"import mcp_server_fetch"*) printf "C:\\\\Fake\\\\python.exe\\r\\n"; exit 0 ;; esac; exit 1\n' > "$ROOT/bin/fakepy"
  chmod +x "$ROOT/bin/nopy" "$ROOT/bin/fakepy"
  QF="$(q fetch '# A fetch question
tool: fetch

1. What does the PyPI JSON say?')"; d="$ROOT/runs/fetch"
  fresh fetch; RESEARCH_FETCH_PYTHONS="$ROOT/bin/nopy;$ROOT/bin/fakepy" bash "$SHIP/run.sh" --out "$d" "$QF" > "$d.out" 2>&1; rc=$?
  check "exit 0 and a map" bash -c "[ $rc = 0 ] && [ -s '$d/map.md' ]"
  check "the first Python that imports mcp_server_fetch is used, and logged" grep -q 'tool=fetch python=C:\\Fake\\python.exe (workers only)' "$d/run.log"
  check "every worker call got the fetch server, pointed at that Python" bash -c "n=\$(ls '$STUB_DIR'/calls/codex-worker.* | grep -vc '\.mcp\$'); [ \$(ls '$STUB_DIR'/calls/codex-worker.*.mcp | wc -l) = \$n ] && grep -qxF \"\$1\" \$(ls '$STUB_DIR'/calls/codex-worker.*.mcp | head -1)" _ "mcp_servers.fetch.command='C:\\Fake\\python.exe'"
  check "with only the fetch tool, auto-approved, UTF-8 forced, required at startup" bash -c "f=\$(ls '$STUB_DIR'/calls/codex-worker.*.mcp | head -1); grep -qx 'mcp_servers.fetch.enabled_tools=\[\"fetch\"\]' \$f && grep -qx 'mcp_servers.fetch.default_tools_approval_mode=\"approve\"' \$f && grep -qx 'mcp_servers.fetch.env={PYTHONIOENCODING=\"utf-8\"}' \$f && grep -qx 'mcp_servers.fetch.required=true' \$f && grep -qx 'mcp_servers.fetch.args=\[\"-m\",\"mcp_server_fetch\"\]' \$f"
  check "the planner and the overview got no MCP settings" bash -c "! ls '$STUB_DIR'/calls/codex-planner.*.mcp '$STUB_DIR'/calls/codex-synth.*.mcp >/dev/null 2>&1"
  check "workers were told about the tool; the planner was told workers have it" bash -c "grep -l '^# YOUR FETCH TOOL' '$STUB_DIR'/calls/codex-worker.* | grep -q . && grep -q 'every worker also has an MCP tool' '$STUB_DIR'/calls/codex-planner.*"
  check "sources.tsv records the workers' fetch calls with status and URL" grep -q '^worker-a1	mcp	fetch.fetch \[completed\] https://pypi.org/pypi/x/json$' "$d/sources.tsv"
  check "run.log counts them" grep -q ' usage stage=worker-a1 .* mcp=1$' "$d/run.log"
  fresh fetch-none; d2="$ROOT/runs/fetch-none"
  RESEARCH_FETCH_PYTHONS="$ROOT/bin/nopy" bash "$SHIP/run.sh" --out "$d2" "$QF" > "$d2.out" 2>&1; rc=$?
  check "no Python can import it: exit 2 before any agent, says what it tried" bash -c "[ $rc = 2 ] && grep -q 'no Python here can import mcp_server_fetch (tried: $ROOT/bin/nopy)' '$d2.out' && [ ! -s '$STUB_DIR/log' ] && [ ! -e '$d2' ]"
  fresh fetch-off; d3="$ROOT/runs/fetch-off"
  RESEARCH_FETCH_PYTHONS="$ROOT/bin/nopy" bash "$SHIP/run.sh" --out "$d3" "$(q fetchoff 'A question with no tool line')" > "$d3.out" 2>&1; rc=$?
  check "a question without 'tool: fetch' needs no Python and gets no MCP settings" bash -c "[ $rc = 0 ] && ! ls '$STUB_DIR'/calls/*.mcp >/dev/null 2>&1 && ! grep -q 'tool=fetch' '$d3/run.log' && ! grep -q 'YOUR FETCH TOOL' '$STUB_DIR'/calls/codex-worker.*"
  echo "$PASS $FAILN" > "$ROOT/fetch.counts" )
read PASS FAILN < "$ROOT/fetch.counts"

echo "SHIPPED — research/models.sh: one Codex pass, 1 planner + up to $MAX_WORKERS workers + 1 overview, no Claude call"
( source "$SHIP/models.sh"
  fresh ship; QS="$(q ship 'How should we isolate research passes?
file: ctx.txt')"
  bash "$SHIP/run.sh" --out "$ROOT/runs/ship" "$QS" > "$ROOT/ship.out" 2>&1; rc=$?
  check "exit 0, map.md ends at YOUR CALL" bash -c "[ $rc = 0 ] && [ \"\$(grep '^## ' '$ROOT/runs/ship/map.md' | tail -1)\" = '## YOUR CALL' ]"
  check "pass a is pinned to codex at every stage" [ "$PLANNER_CLI$WORKER_A_CLI$SYNTH_A_CLI" = codexcodexcodex ]
  check "planner $PLANNER_MODEL $PLANNER_EFFORT web" grep -q "^codex|planner|$PLANNER_MODEL|$PLANNER_EFFORT|web|" "$STUB_DIR/log"
  check "workers $WORKER_A_MODEL $WORKER_A_EFFORT web" grep -q "^codex|worker|$WORKER_A_MODEL|$WORKER_A_EFFORT|web|" "$STUB_DIR/log"
  check "overview $SYNTH_A_MODEL $SYNTH_A_EFFORT noweb" grep -q "^codex|synth|$SYNTH_A_MODEL|$SYNTH_A_EFFORT|noweb|" "$STUB_DIR/log"
  check "no call went to claude" bash -c "! grep -q '^claude|' '$STUB_DIR/log'"
  check "one planner, one overview, at most $MAX_WORKERS workers" bash -c "[ \$(grep -c '|planner|' '$STUB_DIR/log') = 1 ] && [ \$(grep -c '|synth|' '$STUB_DIR/log') = 1 ] && [ \$(grep -c '|worker|' '$STUB_DIR/log') -le $MAX_WORKERS ]"
  check "no pass b was written" [ ! -e "$ROOT/runs/ship/pass-b" ]
  check "planner at medium, the single overview at high (2026-11-26)" [ "$PLANNER_EFFORT/$SYNTH_A_EFFORT" = medium/high ]
  check "pass b copies pass a's pins (one pass, 2026-11-26)" bash -c "source '$SHIP/models.sh'; [ -z \"\${SYNTH_B_MODEL:-}\${WORKER_B_MODEL:-}\" ]"
  check "the shipped per-worker cap is 30 000 chars" bash -c "env -u RESEARCH_WORKER_CAP bash '$SHIP/run.sh' --out '$ROOT/runs/shipcap' '$QS' >/dev/null 2>&1; grep -q 'worker_cap=30000' '$ROOT/runs/shipcap/run.log'"
  fresh shippair; bash "$SHIP/run.sh" --pair --out "$ROOT/runs/shippair" "$QS" > "$ROOT/shippair.out" 2>&1; rc=$?
  check "--pair falls back to one pass: exit 0, a note, a map, no pass b, no claude call" bash -c "[ $rc = 0 ] && grep -q 'note: --pair ignored' '$ROOT/shippair.out' && [ -s '$ROOT/runs/shippair/map.md' ] && [ ! -e '$ROOT/runs/shippair/pass-b' ] && ! grep -q '^claude|' '$STUB_DIR/log'"
  echo "$PASS $FAILN" > "$ROOT/ship.counts" )
read PASS FAILN < "$ROOT/ship.counts"

echo
echo "RESULT: $PASS passed, $FAILN failed"
[ "$FAILN" = 0 ]
