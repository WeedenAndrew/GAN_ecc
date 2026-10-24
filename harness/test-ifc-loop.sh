#!/usr/bin/env bash
# test-ifc-loop.sh — proves GAN-ecc-IfC boxes 2 and 3 through the real run.sh,
# with stand-in agent commands. No model is called.
#   box 2: a spec without ## Resources is refused before any agent runs
#          (run.sh and quest.sh both)
#   box 3: the builder and the tester get the same house-rules block with the
#          spec, and the round still grades as before (wordcount stub 4/1/2)
#          and still passes the rule 29 gate
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
PASS=0 FAIL=0
check() { local what=$1; shift; if "$@"; then PASS=$((PASS+1)); echo "  ok   $what"; else FAIL=$((FAIL+1)); echo "  FAIL $what"; fi; }

cp -r "$HERE/specs/wordcount" "$T/wordcount"
cat > "$T/agent.sh" <<'A'
#!/usr/bin/env bash
# stand-in agent: record the prompt, answer with the spec's canned stub file
cat > "$CAP_DIR/$1.in"
cat "$STUB_SPEC_DIR/stub/$2"
A
export CAP_DIR="$T/cap" STUB_SPEC_DIR="$T/wordcount"; mkdir -p "$CAP_DIR"
export TESTER_CMD="bash $T/agent.sh tester test_stub.py" BUILDER_CMD="bash $T/agent.sh builder impl_stub.py"

echo "BOX 3 — both agents get the house rules with the spec"
out="$(bash "$HERE/run.sh" "$T/wordcount" 2>&1)"
counts="$(printf '%s\n' "$out" | awk '($1=="passed"||$1=="contract"||$1=="behaviour") && $2~/^[0-9]+$/ {printf "%s/", $2}')"
check "the round still grades as before: 4/1/2" [ "$counts" = "4/1/2/" ]
check "the rule 29 gate ran and passed" grep -q '^IFC: PASS' "$T/wordcount/run/ifc.txt"
for side in tester builder; do
  check "$side prompt holds the house rules" grep -q '^HOUSE RULES — apply to every agent writing code' "$CAP_DIR/$side.in"
  check "$side prompt holds the spec's ## Resources" grep -q '^## Resources' "$CAP_DIR/$side.in"
done
block() { awk '/^HOUSE RULES/{f=1} f&&/^# Feature/{exit} f' "$1"; }
check "the two house-rules blocks are identical" diff -q <(block "$CAP_DIR/tester.in") <(block "$CAP_DIR/builder.in")
check "neither prompt holds the other side's output" bash -c "! grep -q 'def test_' '$CAP_DIR/builder.in' && ! grep -q '^def count_words' '$CAP_DIR/tester.in'"

echo "BOX 2 — a spec without ## Resources is refused before any agent runs"
cp -r "$HERE/specs/wordcount" "$T/nores"; rm -rf "$T/nores/run"
python3 - "$T/nores/spec.md" <<'P'
import re,sys; p=sys.argv[1]; s=open(p).read()
s=re.sub(r"^## Resources\n.*?(?=^## )","",s,flags=re.M|re.S); open(p,"w").write(s)
P
rm -f "$CAP_DIR"/*.in
out="$(bash "$HERE/run.sh" "$T/nores" 2>&1)"; rc=$?
check "run.sh exits 2 and says why" bash -c "[ $rc = 2 ] && printf '%s' \"\$1\" | grep -q 'SPEC REFUSED — the spec has no .## Resources. section'" _ "$out"
check "no agent was called" bash -c "! ls '$CAP_DIR'/*.in >/dev/null 2>&1"
check "no run folder was made" [ ! -d "$T/nores/run" ]
mkdir -p "$T/nores/run/impl"; cp "$T/wordcount/run/impl/feature.py" "$T/nores/run/impl/"; cp "$T/wordcount/run/report.xml" "$T/nores/run/"
out="$(bash "$HERE/quest.sh" --run-dir "$T/nores/run" --spec "$T/nores/spec.md" --dry-run --no-selfcheck --no-publish 2>&1)"
check "quest.sh blocks it at step 2a" bash -c "printf '%s' \"\$1\" | grep -q '2a infra gate.*SPEC REFUSED' && printf '%s' \"\$1\" | grep -q '^QUEST: BLOCKED'" _ "$out"

echo
echo "RESULT: $PASS passed, $FAIL failed"
[ "$FAIL" = 0 ]
