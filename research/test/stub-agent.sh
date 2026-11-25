#!/usr/bin/env bash
# Stand-in for the claude and codex CLIs, used only by test/stubs.sh.
# Usage (via wrapper): stub-agent.sh <claude|codex> <the CLI's own args...>
# Env: STUB_DIR (records, outside every scanned dir), STUB_SCAN (dirs to scan
# for the other pass's output), STUB_FAIL=cli:role, STUB_NOCALL=cli:role,
# STUB_CONCEPT=name, STUB_QOWN=gap|bad|unknown (Answers lines), STUB_NO_O=1
# (codex --json writes no -o file, so the runner must read the JSONL).
cli=$1; shift
in="$(cat)"
# Like the real codex CLI (2026-11-17): a prompt that is not valid UTF-8 is refused.
if [ "$cli" = codex ] && ! printf '%s' "$in" | perl -MEncode -e 'local $/; my $s = <STDIN>; eval { Encode::decode("UTF-8", $s, Encode::FB_CROAK); 1 } or exit 1'; then
  echo "Failed to read prompt from stdin: input is not valid UTF-8" >&2; exit 1
fi
role="$(printf '%s\n' "$in" | sed -n 's/^ROLE: //p' | head -1)"
model="" effort="" web=noweb ofile="" json=0 mcp=""
while [ $# -gt 0 ]; do
  case "$1" in
    --model|-m) model=$2; shift ;;
    --effort)   effort=$2; shift ;;
    -c) case "$2" in model_reasoning_effort=*) effort=${2#*=} ;; mcp_servers.*|web_search=*) mcp+="$2"$'\n' ;; esac; shift ;;
    -o) ofile=$2; shift ;;
    --search) web=web ;;
    --json) json=1 ;;
    --allowedTools) shift; while [ $# -gt 0 ] && [[ $1 != -* ]]; do [ "$1" = WebSearch ] && web=web; shift; done; continue ;;
  esac
  shift
done
mkdir -p "$STUB_DIR/calls"
rec="$(mktemp "$STUB_DIR/calls/$cli-$role.XXXX")"; printf '%s' "$in" > "$rec"
echo "$cli|$role|$model|$effort|$web|$PWD" >> "$STUB_DIR/log"
[ -z "$mcp" ] || printf '%s' "$mcp" > "$rec.mcp"   # the MCP settings this call was given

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
    # numbered questions round-robin: A gets 1 3 5 ..., B gets 2 4 6 ...
    qn=($(printf '%s\n' "$in" | awk '/^# QUESTION/{f=1;next} /^# CATALOG/{f=0} f && /^[[:space:]]*```/ {c=!c; next} f && !c && /^[0-9]+[.)][[:space:]]/ {sub(/[.)].*/,""); print}'))
    qmode="${STUB_QOWN:-good}"; [ "$retry" = 1 ] && [ "$qmode" != bad ] && qmode=good
    QA=() QB=()
    for k in "${!qn[@]}"; do
      { [ "$qmode" = gap ] || [ "$qmode" = bad ]; } && [ "$k" = 0 ] && continue
      if [ $((k % 2)) = 0 ]; then QA+=("${qn[$k]}"); else QB+=("${qn[$k]}"); fi
    done
    [ "$qmode" = unknown ] && QB+=(99)
    ans() { local IFS=,; [ $# -gt 0 ] && echo "$*" || echo "(none)"; }
    nn=""; for id in "${NN[@]}"; do nn+="- $id — boilerplate, nothing about the task"$'\n'; done
    out="## Task
stub task
## Worker briefs
### Worker A — GROUND · GATES · FIT
- **Owns:** $(own "${A[@]}")
- **Answers:** $(ans "${QA[@]}")
- **Q1:** where does it stand?
### Worker B — PITFALLS · PROOF
- **Owns:** $(own "${B[@]}")
- **Answers:** $(ans "${QB[@]}")
- **Q1:** what broke for others?
## Known tool limits
- none
## Sections not needed
${nn:-(none)}
## Return format, for every worker
Q1: <facts> — <URL>" ;;
  scout)
    out="Uncertain: not found"
    if [ -n "${STUB_P2_MANIFEST_LATER:-}" ] && printf '%s\n' "$in" | grep -q 'No more pivot rounds are permitted'; then
      out="$(cat "$STUB_P2_MANIFEST_LATER")"
    elif [ -n "${STUB_P2_MANIFEST:-}" ]; then
      out="$(cat "$STUB_P2_MANIFEST")"
    elif [ "${STUB_SCOUT_EMPTY:-0}" = blank ]; then
      out=""
    elif [ "${STUB_SCOUT_EMPTY:-0}" != 1 ]; then
      out=""
      for ((j=1;j<=${STUB_SCOUT_URLS:-2};j++)); do
        q=$(( (j-1)%2+1 ))
        out+="URL | https://docs.python.org/page$j | Q$q | find PAGE_${j}_ONLY evidence"$'\n'
      done
      out+="URL | https://docs.python.org/page1 | Q1 | duplicate"$'\n'
      out+="URL | file:///private | Q1 | invalid"$'\n'
    fi ;;
  page-reader)
    mkdir -p "$STUB_DIR/active/$$"
    active=$(find "$STUB_DIR/active" -mindepth 1 -maxdepth 1 -type d | wc -l)
    echo "$active" >> "$STUB_DIR/concurrency"
    sleep .3
    rmdir "$STUB_DIR/active/$$"
    url=$(printf '%s\n' "$in" | sed -n 's/^Read exactly this one page, then stop: //p')
    out="Q1: fact from $url — $url
Uncertain: none"
    if [ "${STUB_PIVOT:-0}" = 1 ]; then out+=$'\nPIVOT: premise needs checking — read the exception'; fi ;;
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
if [ "$role" = worker ] && { [ "${STUB_PIVOT:-0}" = 1 ] || printf '%s' "$in" | grep -q '^FORCED PIVOT TEST:'; }; then
  out+=$'\nPIVOT: the premise needs checking — read the documented exception'
fi
if [ "$json" = 1 ]; then
  # like codex exec --json: a JSONL event stream on stdout, the last message also in -o
  [ -n "$ofile" ] && [ -z "${STUB_NO_O:-}" ] && printf '%s\n' "$out" > "$ofile"
  txt="$(printf '%s' "$out" | perl -0777 -pe 's/\\/\\\\/g; s/"/\\"/g; s/\t/\\t/g; s/\n/\\n/g')"
  echo '{"type":"thread.started","thread_id":"stub"}'
  echo '{"type":"turn.started"}'
  if [ "$web" = web ]; then
    echo "{\"type\":\"item.completed\",\"item\":{\"id\":\"item_1\",\"type\":\"web_search\",\"query\":\"stub $role query\",\"action\":{\"type\":\"search\",\"query\":\"stub $role query\"}}}"
    echo '{"type":"item.completed","item":{"id":"item_2","type":"web_search","query":"","action":{"type":"open_page","url":"https:\/\/example.com\/stub-page"}}}'
  fi
  [ -z "$mcp" ] || echo '{"type":"item.completed","item":{"id":"item_m","type":"mcp_tool_call","server":"fetch","tool":"fetch","arguments":{"url":"https:\/\/pypi.org\/pypi\/x\/json"},"status":"completed"}}'
  echo "{\"type\":\"item.completed\",\"item\":{\"id\":\"item_3\",\"type\":\"agent_message\",\"text\":\"$txt\"}}"
  echo '{"type":"turn.completed","usage":{"input_tokens":1000,"cached_input_tokens":400,"output_tokens":50}}'
elif [ -n "$ofile" ]; then printf '%s\n' "$out" > "$ofile"; echo "codex progress chatter"; else printf '%s\n' "$out"; fi
