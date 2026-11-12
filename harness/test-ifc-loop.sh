#!/usr/bin/env bash
# test-ifc-loop.sh — proves GAN-ecc-IfC boxes 2 and 3 through the real run.sh,
# with stand-in agent commands. No model is called.
#   box 2: a spec without ## Resources is refused before any agent runs
#          (run.sh and quest.sh both)
#   box 3: the builder and the tester get the same house-rules block with the
#          spec, and the round still grades as before (wordcount stub 4/1/2)
#          and still passes the rule 29 gate
#   exceptions: a project Andrew has made an exception (a block in its own
#          AGENTS.md) passes the gate with a compose file in its build, and
#          the gate's line names the exception; without the block the same
#          run is blocked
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
# Drop the ## Resources section with awk, not a bare `python3`: on Windows that name is the
# Microsoft Store alias, which prints "Python was not found" and leaves the spec unchanged.
awk '/^## Resources/{skip=1; next} /^## /{skip=0} !skip' "$T/nores/spec.md" > "$T/nores/spec.tmp" && mv "$T/nores/spec.tmp" "$T/nores/spec.md"
rm -f "$CAP_DIR"/*.in
out="$(bash "$HERE/run.sh" "$T/nores" 2>&1)"; rc=$?
check "run.sh exits 2 and says why" bash -c "[ $rc = 2 ] && printf '%s' \"\$1\" | grep -q 'SPEC REFUSED — the spec has no .## Resources. section'" _ "$out"
check "no agent was called" bash -c "! ls '$CAP_DIR'/*.in >/dev/null 2>&1"
check "no run folder was made" [ ! -d "$T/nores/run" ]
mkdir -p "$T/nores/run/impl"; cp "$T/wordcount/run/impl/feature.py" "$T/nores/run/impl/"; cp "$T/wordcount/run/report.xml" "$T/nores/run/"
out="$(bash "$HERE/quest.sh" --run-dir "$T/nores/run" --spec "$T/nores/spec.md" --dry-run --no-selfcheck --no-publish 2>&1)"
check "quest.sh blocks it at step 2a" bash -c "printf '%s' \"\$1\" | grep -q '2a infra gate.*SPEC REFUSED' && printf '%s' \"\$1\" | grep -q '^QUEST: BLOCKED'" _ "$out"

echo "EXCEPTIONS — a project's own AGENTS.md can lift a rule; without the block the same build is blocked"
# The fixture, all inside the temp folder: a project (its own small git repository) with a valid
# exception block, the coverage that names it, the steward plan target.py asks for, and a spec
# whose ## Target names the project. The stand-in builder's build also holds a docker-compose.yml.
W() { if command -v cygpath >/dev/null 2>&1; then cygpath -m "$1"; else printf '%s' "$1"; fi; }   # a path Windows python can open
mkdir -p "$T/excproj" "$T/plans/excproj"
cat > "$T/excproj/AGENTS.md" <<'A'
# excproj — a fixture project

<!-- gan-ifc-exceptions
allow: compose
reason: Andrew, 2026-11-04: "we can establish this project as an exception"
-->
A
git init -q "$T/excproj"
git -C "$T/excproj" -c core.autocrlf=false add -A
git -C "$T/excproj" -c user.name=t -c user.email=t@t -c commit.gpgsign=false commit -qm base
printf '{"target": "excproj", "head": "%s"}\n' "$(git -C "$T/excproj" rev-parse HEAD)" > "$T/plans/excproj/plan.json"
printf '{"codebase": [{"name": "excproj", "root": "excproj"}]}\n' > "$T/coverage.json"
cp -r "$HERE/specs/wordcount" "$T/exc"; rm -rf "$T/exc/run"
printf '\n## Target\n\n- codebase `excproj`\n- path `wordcount.py`\n\n## Steward\n\n- plan `plans/excproj/plan.json`\n' >> "$T/exc/spec.md"
cat > "$T/agent-compose.sh" <<'A'
#!/usr/bin/env bash
# stand-in builder: record the prompt, put a compose file in the build, answer with the canned code
cat > "$CAP_DIR/$1.in"
printf 'services: {}\n' > "$EXC_IMPL/docker-compose.yml"
cat "$STUB_SPEC_DIR/stub/$2"
A
export EXC_IMPL="$T/exc/run/impl"
exc_run() { GAN_COVERAGE="$(W "$T/coverage.json")" GAN_BASE="$(W "$T")" \
            BUILDER_CMD="bash $T/agent-compose.sh builder impl_stub.py" bash "$HERE/run.sh" "$T/exc" 2>&1; }

out="$(exc_run)"
check "the build holds a compose file" [ -f "$T/exc/run/impl/docker-compose.yml" ]
check "with the block, the gate passes" grep -q '^IFC: PASS' "$T/exc/run/ifc.txt"
check "the gate's line names the exception used" grep -q '^IFC: PASS .*; exceptions from excproj: compose; ' "$T/exc/run/ifc.txt"
counts="$(printf '%s\n' "$out" | awk '($1=="passed"||$1=="contract"||$1=="behaviour") && $2~/^[0-9]+$/ {printf "%s/", $2}')"
check "the round is then graded as usual: 4/1/2" [ "$counts" = "4/1/2/" ]

printf '# excproj — a fixture project\n\nNo exception here.\n' > "$T/excproj/AGENTS.md"     # the block removed
out="$(exc_run)"; rc=$?
check "without the block, run.sh stops at the gate (exit 4)" [ "$rc" = 4 ]
check "the gate blocks the compose file" bash -c "grep -q '^IFC: BLOCK' '$T/exc/run/ifc.txt' && grep -q '^BUILDER: docker-compose.yml is a compose file' '$T/exc/run/ifc.txt'"
check "and names no exception" bash -c "! grep -q 'exceptions from' '$T/exc/run/ifc.txt'"
check "the blocked build was not graded" [ ! -f "$T/exc/run/report.xml" ]

echo
echo "RESULT: $PASS passed, $FAIL failed"
[ "$FAIL" = 0 ]
