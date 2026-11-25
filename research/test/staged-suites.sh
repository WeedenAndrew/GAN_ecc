#!/usr/bin/env bash
# Run the existing suites unchanged against the staged runner, outside the workspace.
set -uo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
ROOT="$(mktemp -d)"
mkdir -p "$ROOT/research"
RUNNER="$HERE/run.sh.new"; [ -f "$RUNNER" ] || RUNNER="$HERE/run.sh"
cp "$RUNNER" "$ROOT/research/run.sh"
cp "$HERE/models.sh" "$HERE/watch.sh" "$HERE/trail.sh" "$HERE/split.awk" "$HERE/limits.md" "$HERE/queue_core.py" "$HERE/queue_core_cli.py" "$ROOT/research/"
cp -r "$HERE/prompts" "$HERE/test" "$ROOT/research/"
export RESEARCH_REGISTRY="$ROOT/registry.jsonl"
# Legacy tests deliberately repeat questions; queue behavior is checked separately.
export RESEARCH_QUEUE=0
export LC_ALL=C
bash "$ROOT/research/test/${1:-stubs.sh}"
