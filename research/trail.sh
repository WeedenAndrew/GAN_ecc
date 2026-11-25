#!/usr/bin/env bash
# research/trail.sh — research trailing (Andrew, 2026-11-17: "establish research
# trailing similar to following a lead after the run"; he chose the recommended
# route as the lead, and one follow-up per map, then stop for his call).
#
# After a run that wrote a map, queue ONE follow-up question that digs into the
# map's RECOMMENDED route. A script, not a model: trailing itself costs no call;
# the follow-up is an ordinary run. watch.sh calls this after each run.
#
# Usage:  research/trail.sh <run-folder> <inbox>
# It queues nothing, and says why, when:
#   - the run has no map.md (it failed);
#   - the question has no line "trail: yes". Since 2026-11-18 trailing is off
#     unless a question asks for it (Andrew: "I'm not trying to burn through
#     tokens"; a follow-up roughly doubled a run's cost). A follow-up carries
#     "trail: from <run>", so it is never followed again (depth 1);
#   - the map has no non-empty RECOMMENDED section;
#   - a follow-up for this run is already in the inbox or has already run.
# The follow-up keeps the parent's "**Hard limit:**" paragraph and "Out of scope:"
# line, attaches the parent's map, and keeps the parent's file:/dir: sources.
# It is written as <name>.md.part, then renamed, so the watcher never sees half a file.
# Exit: 0 always (a trail that cannot be written is reported, not fatal), 2 usage.

set -uo pipefail
[ $# = 2 ] || { echo "usage: research/trail.sh <run-folder> <inbox>" >&2; exit 2; }
run=$1 inbox=$2
q="$run/asked.md"; [ -f "$q" ] || q="$run/question.md"
map="$run/map.md"
[ -s "$map" ] || { echo "trail: no map.md, so no follow-up"; exit 0; }
[ -f "$q" ] || { echo "trail: no question file in $run, so no follow-up"; exit 0; }
if ! grep -qiE '^trail:[[:space:]]*yes[[:space:]]*$' "$q"; then
  if grep -qiE '^trail:[[:space:]]*from' "$q"; then echo "trail: this run was a follow-up, so no follow-up"
  elif grep -qiE '^trail:' "$q"; then echo "trail: the question opted out (a trail: line other than 'trail: yes'), so no follow-up"
  else echo "trail: off unless the question has a 'trail: yes' line, so no follow-up"; fi
  exit 0
fi
rec="$(awk '/^## RECOMMENDED[[:space:]]*$/{f=1; next} f && /^## /{exit} f' "$map")"
if [ -z "$(printf '%s' "$rec" | tr -d '[:space:]')" ]; then
  echo "trail: the map has no RECOMMENDED section, so no follow-up"; exit 0
fi
base="$(basename "$run")"; name="$base-trail"
case "$name" in *[!A-Za-z0-9._-]*) echo "trail: run folder name '$base' is not a safe question name, so no follow-up"; exit 0 ;; esac
dest="$inbox/$name.md"
if [ -e "$dest" ] || ls -d "$(dirname "$run")/$name-"* >/dev/null 2>&1; then
  echo "trail: a follow-up for $base is already queued or has run"; exit 0
fi
title="$(grep -m1 -v '^[[:space:]]*$' "$q" | sed 's/^#* *//')"
limit="$(awk '/^\*\*Hard limit:\*\*/{f=1} f && /^[[:space:]]*$/{exit} f' "$q")"
scope="$(grep -m1 '^Out of scope:' "$q" || true)"
mkdir -p "$inbox"
{
  printf '# Follow-up: the recommended route of "%s"\n\n' "$title"
  printf 'trail: from %s\n\n' "$run"
  printf '%s\n\n' "This is an automatic follow-up (research trailing: one per map, then Andrew's call). The earlier run's map is attached as a source. Its RECOMMENDED section said:"
  printf '%s\n' "$rec" | sed 's/^/> /'
  printf '\n'
  [ -z "$limit" ] || printf '%s\n\n' "$limit"
  cat <<'EOT'
Follow that recommended route only, one level deeper than the earlier map did. From primary sources first, with the date each was read:

1. **Settle its open facts.** Confirm or refute each claim the route rests on that the earlier map marked [unverified], not found, or only from a secondary source. Say which changed and which still stand.
2. **What it needs.** The data (source, price, history, terms), the tools, the costs, and the account or setup it needs, each as of now.
3. **How it would be tested.** The single signed test that would judge it: the one statistic, the windows, the trial count, and its power over the data that exists.
4. **What would kill it.** The strongest evidence or reason against the route, and whether that sinks it.

End at YOUR CALL: Andrew decides what follows. This follow-up is not followed again.
EOT
  printf '\n'
  [ -z "$scope" ] || printf '%s\n\n' "$scope"
  printf 'file: %s\n' "$map"
  grep -E '^(file|dir):' "$q" || true
} > "$dest.part" && mv "$dest.part" "$dest" || { echo "trail: could not write $dest"; rm -f "$dest.part"; exit 0; }
echo "trail: queued $name (the recommended route of $base)"
