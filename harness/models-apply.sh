#!/usr/bin/env bash
# models-apply.sh — apply a reviewer's model/effort proposal, after a human
# has seen it.
#
#   ./models-apply.sh review/<spec>/models.proposed.sh
#
# The reviewer may not edit models.sh (policy/scopes.json says why). It writes
# a proposal instead: lines of the form
#
#   TESTER_EFFORT=high      # why: two behaviour failures on the merge rule
#
# This script NEVER sources or executes the proposal. models.sh is sourced by
# run.sh, so anything copied into it becomes code. Every line is parsed
# against an allowlist: a known variable name, a value of plain characters,
# and an effort from a fixed set. Anything else rejects the whole proposal.
# Then it shows the change and asks. Nothing is committed: that is yours.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET="$HERE/models.sh"
PROPOSAL="${1:?usage: models-apply.sh review/<spec>/models.proposed.sh}"
[[ -f "$PROPOSAL" ]] || { echo "no proposal at $PROPOSAL" >&2; exit 2; }

MODEL_VARS="BUILDER_MODEL TESTER_MODEL REVIEWER_MODEL"
EFFORT_VARS="BUILDER_EFFORT TESTER_EFFORT REVIEWER_EFFORT"
EFFORTS="auto none minimal low medium high xhigh max"

declare -A NEW=() WHY=()
n=0
while IFS= read -r line || [[ -n "$line" ]]; do
  n=$((n+1))
  line="${line%$'\r'}"
  [[ -z "${line//[[:space:]]/}" || "$line" =~ ^[[:space:]]*# ]] && continue
  if [[ "$line" =~ ^([A-Z_]+)=([A-Za-z0-9._-]+)[[:space:]]*(#[[:space:]]*why:[[:space:]]*(.+))?$ ]]; then
    var="${BASH_REMATCH[1]}"; val="${BASH_REMATCH[2]}"; why="${BASH_REMATCH[4]:-}"
  else
    echo "REJECTED: line $n is not VAR=value [# why: reason]: $line" >&2; exit 1
  fi
  if [[ " $MODEL_VARS " == *" $var "* ]]; then :
  elif [[ " $EFFORT_VARS " == *" $var "* ]]; then
    [[ " $EFFORTS " == *" $val "* ]] || { echo "REJECTED: line $n: '$val' is not an effort ($EFFORTS)" >&2; exit 1; }
    [[ "$val" != auto || "$var" == REVIEWER_EFFORT ]] || { echo "REJECTED: line $n: auto is for REVIEWER_EFFORT only" >&2; exit 1; }
  else
    echo "REJECTED: line $n: '$var' is not a role setting ($MODEL_VARS $EFFORT_VARS)" >&2; exit 1
  fi
  [[ -n "$why" ]] || { echo "REJECTED: line $n: every change needs '# why: <reason>'" >&2; exit 1; }
  NEW[$var]="$val"; WHY[$var]="$why"
done < "$PROPOSAL"
[[ ${#NEW[@]} -gt 0 ]] || { echo "proposal changes nothing" >&2; exit 1; }

current() { sed -n "s/^$1=\"\${$1:-\([^}]*\)}\"$/\1/p" "$TARGET"; }
echo "Proposed by the reviewer ($PROPOSAL):"
for var in "${!NEW[@]}"; do
  old="$(current "$var")"
  [[ -n "$old" ]] || { echo "REJECTED: $var not found in models.sh in the expected form" >&2; exit 1; }
  printf '  %-16s %s -> %s\n      why: %s\n' "$var" "$old" "${NEW[$var]}" "${WHY[$var]}"
done
read -r -p "Apply to harness/models.sh? [y/N] " ok
[[ "$ok" == y || "$ok" == Y ]] || { echo "Not applied."; exit 0; }

tmp="$(mktemp)"; cp "$TARGET" "$tmp"
for var in "${!NEW[@]}"; do
  sed -i "s|^$var=\"\${$var:-[^}]*}\"$|$var=\"\${$var:-${NEW[$var]}}\"|" "$tmp"
done
mv "$tmp" "$TARGET"
echo "Applied. Review with 'git diff harness/models.sh' and commit it yourself;"
echo "the Gated Quest will not publish while it is uncommitted."
