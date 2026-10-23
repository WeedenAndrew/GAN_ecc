# Isolation evidence — 2026-10-17

Live Claude Code sessions (`claude -p`, v2.1.302) against a **scratch copy** of
`scripts/scope-guard.js` and `policy/scopes.json` from the working tree at
`91944ba`. Subagents named `gan-generator` / `gan-verifier`. Every guard call
was logged by a wrapper that passes the guard's answer through unchanged.
Nothing in the repository was modified to produce this.

| run | setup | result |
|---|---|---|
| 1 | repo policy and matcher, unmodified | **every subagent Read denied**, spec included: `Unable to resolve active role from payload identity.` |
| 2 | (not saved) repo agent prompts | generator *declined on its own instructions* — tests nothing about the wall; verifier wrote outside the project tree, unchecked |
| 3 | policy reads `agent_type` first; neutral probe agents | reads correct both ways, reason text reaches the agent verbatim; **both writes to the other side's directory succeeded** |
| 4 | + matcher adds `Write\|Edit\|MultiEdit` | all four writes decided correctly (see `run4-guard.log`) |

## Why run 1 fails

Claude Code sends `agent_id` as an opaque instance id (`af4db21b067994da4`) and
the agent's name in **`agent_type`** (`gan-verifier`). The policy reads
`agent_id`, finds no `agent_map` entry, and fails closed. Safe, but unusable:
the payload path has never worked, and this is the first time it ran.

## Two fixes, both data/config, guard code untouched

1. `policy/scopes.json` → `role_resolution.order[0].fields`: `["agent_type", "agent_id", "agentId"]`
2. `.claude/settings.json` (and `hooks/hooks.json`) matcher: `Read|Grep|Glob|Bash|Write|Edit|MultiEdit`

## Still open

- Bash for grader/reviewer: every Bash call is denied ("no usable path"), so the
  grader cannot run pytest under the hook. Untested live.
- Write denials reuse the read reason text ("cannot read tests").
- Uppercase / case-variant paths fall to default-deny (safe, not explicit).

## Run 5 — fixes applied to the repository, re-run against its own files

Staged `scripts/scope-guard.js`, `policy/scopes.json` and `.claude/settings.json`
straight from the working tree after the fix. The only change made for the run
was routing the registered command through the logging wrapper. Result: **8 of 8
calls decided correctly** — each role reads the spec, writes its own side, and
is refused reading or writing the other side, with the policy's reason text.
See `run5-guard.log`.

Regression tests 15–17 in `scripts/scope-guard.test.js` encode the live payload
shape and the matcher coverage. Each was checked to fail with its bug restored.
