#!/usr/bin/env bash
# Stand-in for the claude and codex CLIs, used only by test/stubs.sh.
# Usage (via wrapper): stub-agent.sh <claude|codex> <the CLI's own args...>
# Env: STUB_DIR (records, outside every scanned dir), STUB_SCAN (dirs to scan
# for the other pass's output), STUB_FAIL=cli:role, STUB_NOCALL=cli:role,
# STUB_CONCEPT=name.
cli=$1; shift
in="$(cat)"
role="$(printf '%s\n' "$in" | sed -n 's/^ROLE: //p' | head -1)"
model="" effort="" web=noweb ofile=""
while [ $# -gt 0 ]; do
  case "$1" in
    --model|-m) model=$2; shift ;;
    --effort)   effort=$2; shift ;;
    -c) case "$2" in model_reasoning_effort=*) effort=${2#*=} ;; esac; shift ;;
    -o) ofile=$2; shift ;;
    --search) web=web ;;
    --allowedTools) shift; while [ $# -gt 0 ] && [[ $1 != -* ]]; do [ "$1" = WebSearch ] && web=web; shift; done; continue ;;
  esac
  shift
done
mkdir -p "$STUB_DIR/calls"
rec="$(mktemp "$STUB_DIR/calls/$cli-$role.XXXX")"; printf '%s' "$in" > "$rec"
echo "$cli|$role|$model|$effort|$web|$PWD" >> "$STUB_DIR/log"

# isolation probe: while a pass's worker or synth runs, the other pass's output must not be on disk
other=claude; [ "$cli" = claude ] && other=codex
if [ "$role" = worker ] || [ "$role" = synth ]; then
  hits="$(grep -rls "MARK-PASS-$other" $STUB_SCAN | tr '\n' ' ')"
  [ -z "$hits" ] || echo "LEAK $cli $role saw MARK-PASS-$other in $hits" >> "$STUB_DIR/log"
  [ -z "$(ls -A "$PWD")" ] || echo "DIRTY-CWD $cli $role $(ls -A "$PWD" | tr '\n' ' ')" >> "$STUB_DIR/log"
fi

# STUB_HANG=cli:role: stay "running" until the test drops a stop file
if [ "${STUB_HANG:-}" = "$cli:$role" ]; then
  echo "HANGING $cli $role" >> "$STUB_DIR/log"
  while [ ! -e "$STUB_DIR/stop" ]; do sleep 0.2; done
fi
[ "${STUB_FAIL:-}" = "$cli:$role" ] && { echo "stub: injected failure in $cli:$role" >&2; exit 1; }

call="## YOUR CALL
Which route, in your own words?"
[ "${STUB_NOCALL:-}" = "$cli:$role" ] && call=""
case "$role" in
  planner)
    # Own the CATALOG's sections round-robin between the two workers. If there
    # are more than three, the last one goes under "Sections not needed".
    # STUB_OWN breaks it on purpose: gap | double | hog fail on the first
    # brief only (the retry is good); bad fails every time.
    ids=($(printf '%s\n' "$in" | awk '/^# CATALOG/{f=1;next} /^# /{f=0} f && /^\| F[0-9]/ {print $2}'))
    retry=0; printf '%s' "$in" | grep -q '^# YOUR FIRST BRIEF WAS REJECTED' && retry=1
    mode="${STUB_OWN:-good}"; [ "$retry" = 1 ] && [ "$mode" != bad ] && mode=good
    A=() B=() NN=()
    for k in "${!ids[@]}"; do
      id="${ids[$k]}"
      if [ "${#ids[@]}" -gt 3 ] && [ "$k" = $(( ${#ids[@]} - 1 )) ] && [ "$mode" != hog ]; then NN+=("$id"); continue; fi
      if [ "$mode" = hog ] || [ $((k % 2)) = 0 ]; then A+=("$id"); else B+=("$id"); fi
    done
    case "$mode" in
      gap|bad) [ "${#A[@]}" -gt 0 ] && A=("${A[@]:1}") ;;
      double)  [ "${#A[@]}" -gt 0 ] && B+=("${A[0]}") ;;
    esac
    own() { local IFS=,; [ $# -gt 0 ] && echo "$*" || echo "(none)"; }
    nn=""; for id in "${NN[@]}"; do nn+="- $id — boilerplate, nothing about the task"$'\n'; done
    out="## Task
stub task
## Worker briefs
### Worker A — GROUND · GATES · FIT
- **Owns:** $(own "${A[@]}")
- **Q1:** where does it stand?
### Worker B — PITFALLS · PROOF
- **Owns:** $(own "${B[@]}")
- **Q1:** what broke for others?
## Known tool limits
- none
## Sections not needed
${nn:-(none)}
## Return format, for every worker
Q1: <facts> — <URL>" ;;
  worker) out="Q1: stub fact from $cli — https://example.com/claude-and-codex-docs
MARK-PASS-$cli
Uncertain: none" ;;
  synth|reader) out="## WHERE IT STANDS
- stub, written by $cli on $model, with help from Claude, Codex and gpt-6-luna — question.md
## THE MAP
task -> route 1
## ROUTES
1. Route one (an OpenAI or Anthropic tool, Haiku or Sonnet tier)
## VECTORS
| vector | route 1 |
|---|---|
| GROUND | stub |
## RECOMMENDED
Route one.
## SOURCES
- https://docs.claude.com/en/docs and https://openai.com/codex
## CONCEPTS
\`\`\`concepts
${STUB_CONCEPT:-stub-concept}: stub finding from $cli $role
\`\`\`
$call
MARK-PASS-$cli" ;;
  *) echo "stub: no ROLE line in the prompt" >&2; exit 4 ;;
esac
if [ -n "$ofile" ]; then printf '%s\n' "$out" > "$ofile"; echo "codex progress chatter"; else printf '%s\n' "$out"; fi
