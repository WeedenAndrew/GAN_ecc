# Token-Ledger — the first real measurement, 2026-10-25

Run: `harness/rounds.sh harness/specs/prompt-compression-experiment`, by Andrew
on Windows, ~06:50. Tester `claude-sonnet-5-5` (medium), builder
`gpt-6.1-sol` (medium). PASS in round 1: 166 of 166 tests, IFC pass, the
builder ran no commands. Ledger: `ledger.json` (the run's `rounds.json`),
`ledger.txt`, and `run.txt` beside this file.

"Our prompt" is what GAN_ecc builds, counted locally with OpenAI's o200k
tokenizer. For the tester this is an estimate, since Claude's tokenizer
differs. "Agent input" is what each CLI reported reading: for Claude, its
`input_tokens` plus both cache fields; for Codex, `input_tokens`, which
already includes the cached part.

## Box 4 — tokens by agent, by round, by part

| round | agent | our prompt | of it: spec | house rules | instructions | agent input (all) | of it cached | agent output |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | tester (Claude) | 2,818 | 2,613 | 169 | 36 | 24,709 | 24,707 | 11,693 |
| 1 | builder (Codex) | 2,816 | 2,613 | 169 | 34 | 20,636 | 13,440 | 2,633 (+345 reasoning) |

The run ended in round 1, so there is no fix round: the "previous code" part
and round feedback were not measured. Claude reported its cost at $0.196.

## What the numbers say

1. **Our prompt is a small share of what each agent reads:** 11.4% of
   Claude's input and 13.6% of Codex's. The rest, about 21,900 tokens
   (tester) and 17,800 (builder), is each CLI's own system prompt and tool
   definitions, even with the harness's tool restrictions on. (The tester's
   figure is approximate: our count uses OpenAI's tokenizer.)
2. **Most of that overhead is cached.** Claude: 24,707 of 24,709, of which
   19,670 were written to its cache on this call and 5,037 read from it.
   Codex: 13,440 of 20,636 cached, 7,196 not.
3. **Within our prompt, the spec is 92.7%** (2,613 tokens); house rules are
   6.0% and the instructions about 1%.
4. **The tester's output is large:** 11,693 tokens, the 166-test file. That is
   47% as many tokens as everything it read.

## Box 5 — what to trim, and roughly how much each cut saves

Ranked by size. No cut is made in this project.

1. **The CLIs' own overhead (~18–22k tokens per call; the biggest lever).**
   Each call could lose most of its input if the CLI loaded less of its own
   setup. What can be cut has to be found and measured per CLI, and two
   limits are already known:
   - Claude's `--bare` mode skips hooks, skills, plugins, MCP servers and
     CLAUDE.md, but it requires `ANTHROPIC_API_KEY` and does not use the
     subscription login (code.claude.com/docs/en/headless). That breaks the
     loop's first condition (agents stay CLI subprocesses, no API keys). Not
     usable as it stands.
   - Claude's `--system-prompt` replaces the default system prompt. It is
     unmeasured here: it may cut thousands of tokens, but it also drops
     Claude Code's own instructions. That is a quality question as well as a
     token one.
   - For Codex, no option to shrink its base instructions has been checked.
   The next project should measure each option against the same spec, with
   this ledger.
2. **The tester's output (~11.7k tokens).** It is the largest single
   uncached item. A cap on the number of tests would cut it, but it trades
   against the ratchet, which relies on thorough tests. That is a design
   decision for Andrew, not a trim.
3. **Spec trimming (~130–235 tokens per call).** Sending agents only the
   sections they use (dropping the history preamble, `## Target`,
   `## Steward`) saves 5–9% of the spec: under 1% of the tester's input.
   It is real but small.
4. **House rules (169 tokens):** negligible.
5. **Not measured yet:** fix rounds, which resend the spec plus the previous
   code each round. A run that goes past round 1 will show whether the
   previous code becomes a large part.

Huffman coding stays dropped (+128% tokens, `grill-me-huffman-20261025`),
and R3's phrase shortening matches nothing in these prompts.
