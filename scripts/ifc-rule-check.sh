#!/usr/bin/env bash
# ifc-rule-check.sh — is rule 29 (infrastructure from code) in front of every
# agent that writes code? GAN-ecc-IfC DoD box 1.
#
#   bash scripts/ifc-rule-check.sh [projects-root]
#
# Lists every agent instruction file (AGENTS.md, CLAUDE.md, .claude/CLAUDE.md,
# and one folder deeper, e.g. harness/AGENTS.md) in every repository under the
# projects root, plus the vault's agent contract, and looks for the rule's
# marker line. A short CLAUDE.md that only points at its AGENTS.md counts as
# covered when that AGENTS.md has the rule, because that repo keeps one copy
# on purpose. Third-party reference copies (_reference/) are skipped, and so is
# network_Basilisk, which is off-limits and never read. The projects root's
# own CLAUDE.md, read by any session started there, is checked too.
# Exit 0 when nothing is missing.
set -uo pipefail
ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
MARK='<!-- rule-29:infrastructure-from-code -->'
missing=0
printf '%-62s %s\n' FILE STATUS
while IFS= read -r f; do
  rel="${f#"$ROOT"/}"
  if grep -qF "$MARK" "$f" && grep -q 'nitric up' "$f"; then st="has the rule and the deploy ban"
  elif grep -qF "$MARK" "$f"; then st="MISSING the deploy ban (nitric up)"; missing=$((missing+1))
  elif [ "$(basename "$f")" = CLAUDE.md ] && [ "$(wc -l < "$f")" -le 10 ] && grep -q 'AGENTS\.md' "$f" \
       && grep -qF "$MARK" "$(dirname "$f")/AGENTS.md" 2>/dev/null; then st="covered — points at its AGENTS.md, which has the rule"
  else st="MISSING"; missing=$((missing+1)); fi
  printf '%-62s %s\n' "$rel" "$st"
done < <(find "$ROOT" -mindepth 1 -maxdepth 4 \( -name AGENTS.md -o -name CLAUDE.md \) \
           -not -path '*/network_Basilisk*' \
           -not -path '*/_reference/*' -not -path '*/node_modules/*' -not -path '*/.git/*' \
           -not -path '*/research/runs/*' -not -path '*/evidence/*' | sort)
vault="$(find "$ROOT" -maxdepth 4 -path '*/Instructions/22-Agent-Contract.md' | head -1)"
if [ -z "$vault" ]; then printf '%-62s %s\n' "vault agent contract" "MISSING (not found under $ROOT)"; missing=$((missing+1))
elif grep -qF "$MARK" "$vault"; then printf '%-62s %s\n' "${vault#"$ROOT"/}" "has the rule"
else printf '%-62s %s\n' "${vault#"$ROOT"/}" MISSING; missing=$((missing+1)); fi
[ -d "$ROOT/network_Basilisk" ] && printf '%-62s %s\n' "network_Basilisk/" "skipped — off-limits (GAN_ecc CLAUDE.md); not read"
for d in "$ROOT"/*/; do
  case "$d" in */network_Basilisk/) continue ;; esac
  [ -d "$d/.git" ] || continue
  [ -f "$d/AGENTS.md" ] || [ -f "$d/CLAUDE.md" ] || [ -f "$d/.claude/CLAUDE.md" ] || printf '%-62s %s\n' "$(basename "$d")/" "no agent file — nothing to check (excluded by the DoD)"
done
echo
[ "$missing" = 0 ] && echo "RULE 29: in front of every code agent." || echo "RULE 29: $missing file(s) MISSING the rule."
[ "$missing" = 0 ]
