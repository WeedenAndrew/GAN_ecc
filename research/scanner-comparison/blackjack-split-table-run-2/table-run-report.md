# Blackjack split table run 2 report

## Steps 1–6

### Step 1 — pinned inputs

Exit code: 0. All three SHA-256 values matched:

- `spec.md`: expected and actual `14c6fc0406b91f56c5335ca202fbf2ad38cf12f60f30ef82cca6ea5ace1d2ef3`
- `intake.md`: expected and actual `8e07e5584eb3901eb76e4bd8e240a0b4957acefeffdbaafdd9c888dde474c5a1`
- `tools.json`: expected and actual `7904a84478026df4d8cac1c813e44a4a905d20ec65fc91fe4233e48a0480faf4`

Output tail: all three file hashes matched their pinned values.

### Step 2 — preserved evidence

Exit code: 0. The prior report exists and contains the required builder error text: `the argument '--ignore-user-config' cannot be used multiple times`. The arm-2 manifest lists 13 files; the run directory has 13 files, all 13 listed-file SHA-256 values match, and no manifest-listed file is missing.

Output tail: `manifest_entries=13; actual_files=13; mismatches=[]; intact=True`.

### Step 3 — roles and scanner checks

Pinned `tools.json` role MCP servers: builder `[]`; tester `[]` (both empty).

`"C:\Program Files\Git\bin\bash.exe" harness/drill-scanners.sh` exit code: 0. Output tail: `24 passed in 30.68s`. Stub-agent tests passed, covering role MCP configs matching each table, empty roles producing `{"mcpServers": {}}` and no skills, and lean-ticket flags occurring once.

`"C:\Program Files\Git\bin\bash.exe" harness/rounds.sh --print-agents` exit code: 0. Output tail and command lines:

```text
   tester  claude-sonnet-5-5 (medium)    builder gpt-6.2-sol (medium)    agents: lean (overhead/tickets.toml)
tester:  claude -p --safe-mode --disable-slash-commands --system-prompt 'You are a careful Python developer working from a written specification. Follow the instructions in the user message exactly. Print only what they ask for: no prose, no markdown fences, no explanation.' --append-system-prompt 'For every limit or condition in the specification, test the exact boundary value and the values just inside and just outside it, on both the valid and the invalid side.' --model claude-sonnet-5-5 --effort medium --output-format json --strict-mcp-config --disallowedTools Read Write Edit Bash Glob Grep NotebookEdit WebFetch WebSearch Agent Task
builder: C:/Users/andre/Desktop/projects/GAN_ecc/research/runs/_tools/codex-cli-0.172.0/node_modules/@openai/codex-win32-x64/vendor/x86_64-pc-windows-msvc/bin/codex.exe exec -c 'model_instructions_file="C:/Users/andre/Desktop/projects/GAN_ecc/harness/overhead/lean-instructions.md"' --disable shell_tool --disable multi_agent --disable apps -c 'web_search="disabled"' --ignore-user-config -m gpt-6.2-sol -c model_reasoning_effort=medium --sandbox read-only --skip-git-repo-check --ephemeral --json -
```

The builder command has `--ignore-user-config` once. The tester command has `--safe-mode` once, `--strict-mcp-config` once, and `--mcp-config` zero times. No role MCP server differed from its empty table list.

### Step 4 — spec check

Exact command: `harness\.venv-rounds\Scripts\python.exe harness\spec_check.py --spec harness\specs\blackjack-split\spec.md`

Exit code: 0. Output tail: (no output).

### Step 5 — run

Command: `harness/rounds.sh harness/specs/blackjack-split` via Git Bash, with `BUILDER_MODEL=gpt-6.1-sol`; `GAN_SCANNERS` and `CODEX_BIN` were not set by this invocation. Exit code: 0. No sign-off was requested.

Output tail:

```text
   reviewer: no change proposed [9.5s]
== PASS  every test green in round 1 ==
   tests    C:\Users\andre\Desktop\projects\GAN_ecc\harness\specs\blackjack-split\run\tests\test_feature.py
   impl     C:\Users\andre\Desktop\projects\GAN_ecc\harness\specs\blackjack-split\run\impl\feature.py
   summary  C:\Users\andre\Desktop\projects\GAN_ecc\harness\specs\blackjack-split\run\rounds.json
   ledger   C:\Users\andre\Desktop\projects\GAN_ecc\harness\specs\blackjack-split\run\ledger.txt
```

The run reported tester exit 0, builder exit 0, and 395 passed in 0.46s at the IFC gate.

### Step 6 — table used

Post-run `run/preflight.json` check exit code: 0. Output tail:

```text
source: tools.json
tools_json_sha256: 7904a84478026df4d8cac1c813e44a4a905d20ec65fc91fe4233e48a0480faf4
mcp.builder: []
mcp.tester: []
sizes.builder: skills=0, mcp_servers=0, note_chars=0
sizes.tester: skills=0, mcp_servers=0, note_chars=0
note_chars.builder: 0
note_chars.tester: 0
```

No differences from the pinned table.

## Run results

- Verdict: `PASS` — `every test green in round 1`.
- Rounds to clean verdict: 1 (`rounds.json`); round 1 passed 395/395, with no failing tests.
- Input and output tokens per role from `ledger.txt`:
  - Tester: agent input (all) 7379, output 5641 (reported input_tokens 2; cache creation 3155; cache read 4222).
  - Builder: agent input (all) 10408, output 384 (reported input_tokens 10408; cached input 4864).
  - Reviewer: agent input (all) 22123, output 616 (reported input_tokens 2; cache creation 22121).
- Note sizes from `preflight.json`: builder 0 chars; tester 0 chars. Skills and MCP server counts are 0 for both roles.
- MCP tool call, web search, or skill/tool search or install command in the ledger or logs, per role: none.
- The MCP check is indirect: the harness writes each role's real MCP config to a randomly named temporary folder per call and deletes it, so this run proves the table, the stub drill and the printed commands, not the live configs.
- Run folder: `GAN_ecc\harness\specs\blackjack-split\run\`.

