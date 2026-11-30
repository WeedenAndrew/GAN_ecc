#!/usr/bin/env bash
# Offline regression for evidence packet mode.
set -euo pipefail
TEST="$(cd "$(dirname "$0")" && pwd)"
RESEARCH="$(dirname "$TEST")"
ROOT="$(mktemp -d)"
trap 'rm -rf "$ROOT"' EXIT
mkdir -p "$ROOT/runner" "$ROOT/stub"
cp "$RESEARCH/run.sh" "$ROOT/runner/run.sh"
cp "$RESEARCH"/{models.sh,split.awk,limits.md} "$ROOT/runner/"
cp -r "$RESEARCH/prompts" "$ROOT/runner/"
printf '#!/usr/bin/env bash\nexec bash "%s/stub-agent.sh" codex "$@"\n' "$TEST" > "$ROOT/codex"
chmod +x "$ROOT/codex"
export STUB_DIR="$ROOT/stub" STUB_SCAN="$ROOT/stub-empty" CODEX_BIN="$ROOT/codex"
export RESEARCH_QUEUE=0 RESEARCH_INDEX="$ROOT/concepts.md" RESEARCH_PLAN_DIR="$ROOT/plans"
export RESEARCH_CHUNK=1 RESEARCH_CACHE=1 RESEARCH_PIVOT=1
mkdir -p "$STUB_SCAN"
printf '# Packet\n\nevidence: packet\nfile: source.md\ntool: fetch\n' > "$ROOT/question.md"
printf '# First\n\nSOURCE_A https://example.test/a\n\n# Second\n\nSOURCE_B https://example.test/b\n' > "$ROOT/source.md"
bash "$ROOT/runner/run.sh" "$ROOT/question.md" --out "$ROOT/out"
test -s "$ROOT/out/map.md"
test "$(grep -c 'packet worker-.*prompt_bytes=' "$ROOT/out/run.log")" -eq 2
test "$(grep -c '|worker|.*|noweb|' "$STUB_DIR/log")" -eq 2
if grep -q '|scout|' "$STUB_DIR/log"; then exit 1; fi
if grep -q 'mcp_servers.fetch' "$STUB_DIR"/calls/*.mcp; then exit 1; fi
worker_a="$(grep -l SOURCE_A "$STUB_DIR"/calls/codex-worker.*)"
worker_b="$(grep -l SOURCE_B "$STUB_DIR"/calls/codex-worker.*)"
test -f "$worker_a"
test -f "$worker_b"
test "$worker_a" != "$worker_b"
printf 'Packet isolation and disabled tool checks passed.\n'
