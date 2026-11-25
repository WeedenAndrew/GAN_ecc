#!/usr/bin/env bash
set -uo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
export KEEP=1 PYTHONIOENCODING=utf-8
export TMPDIR="$HERE/_to_delete/test-temp"
mkdir -p "$TMPDIR" "$HERE/test/cache-expand-results"
# Retain test and runner scratch instead of deleting it.
export RETAIN_ROOT="$HERE/_to_delete"
rm() {
  local item target
  for item in "$@"; do
    case "$item" in -*) continue;; esac
    [ -e "$item" ] || [ -L "$item" ] || continue
    target="$(mktemp -d "$RETAIN_ROOT/retained-XXXXXXXX")" || return 1
    mv -- "$item" "$target/" || return 1
  done
}
export -f rm
for suite in stubs watch-stubs cache-pivot-stubs cache-watcher-stubs cache-wiring-stubs; do
  log="$HERE/test/cache-expand-results/$suite.log"
  bash "$HERE/test/$suite.sh" > "$log" 2>&1
  rc=$?
  tail -n 3 "$log"
  if grep -iE 'sandbox.*(error|denied)|CreateProcess|cannot fork|fork: retry|Resource temporarily unavailable' "$log"; then exit 90; fi
  [ "$rc" = 0 ] || exit "$rc"
done
"C:/Users/andre/AppData/Local/Python/pythoncore-3.15-64/python.exe" "$HERE/test/cache-unit-tests.py" > "$HERE/test/cache-expand-results/cache-unit.log" 2>&1
rc=$?
tail -n 8 "$HERE/test/cache-expand-results/cache-unit.log"
exit "$rc"
