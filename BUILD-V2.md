---
project: GAN_ecc
document_type: build-plan
status: draft-for-review
version: 2.0
date: 2026-09-02
supersedes_partially: BUILD-V1.md orchestration, STRUCTURE-v2.md §2.1 upper layer
---

# GAN_ecc — Build V2

**Decision: stop building the harness. Build the layer.**

[ECC](https://github.com/affaan-m/ECC) is MIT, actively maintained, and its
enforcement mechanism is better than the one this project planned. Its policy
model is not. That asymmetry is the whole plan.

Everything below was read from source at `_reference/ecc/`, not from the README.

---

# 1. What ECC actually provides

Verified, with file references.

| Capability | Where | State |
|---|---|---|
| `PreToolUse` deny **with a reason** | `scripts/hooks/gateguard-fact-force.js:1158-1173` | `denyResult()` — `hookSpecificOutput.permissionDecision: 'deny'` plus `permissionDecisionReason`, exit code 0. Re-verified 2026-09-03; the earlier `:1163` citation pointed a few lines off. |
| Agent identity in the payload | same file, `:1146-1151` | `agent_id` / `agentId` / `parent_tool_use_id`. This is how a hook resolves *who* is calling — and it settles that `PreToolUse` **does** fire inside subagents, since `:1213` and `:1235` branch on it. |
| **Bypass hint appended to every deny** | same file, `:1135` | `withRecoveryHint` adds *"run this session with `ECC_GATEGUARD=off`"*. Correct for a cooperative-user guard, **fatal for adversarial isolation**. Do not copy. This is policy wearing a mechanism's clothes, and the clearest single example of the asymmetry this project is built on. |
| Matchers over the bypass routes | `hooks/hooks.json` | `Bash`, `Write`, `Edit`, `MultiEdit`, and two `.*` |
| Heredoc guard | `scripts/hooks/gateguard-heredoc.js` | the `echo > ../tests/x.py` route |
| Hook-bypass guard | `scripts/hooks/block-no-verify.js`, 564 lines | stops `--no-verify` |
| Config tamper guard | `scripts/hooks/config-protection.js` | the monitor's own tamper-proof property |
| **Per-agent tool allowlist** | `agents/*.md` frontmatter — `tools: Read, Grep, Glob, Bash` | a capability that never exists cannot be misused |
| Plugin packaging | `.claude-plugin/plugin.json` | `skills`, `commands`, `userConfig`, MCP servers |
| Skill format | `skills/<name>/SKILL.md` | frontmatter `name`, `description`, `metadata` |

53 hook scripts, 11,412 lines. This is not a thing worth reimplementing.

## What it does not provide

**A declarative policy.** `gateguard-fact-force.js` reads per-session state
files and is toggled by `ECC_GATEGUARD`; its rules are compiled into 1,300 lines
of JavaScript. `config/` holds two JSON files, neither about access control.

It enforces *ECC's* invariants — verify before you claim. It is not a
configurable reference monitor, and nothing in it needs one agent to be unable
to see another's work.

**That gap is this project.**

---

# 2. Three enforcement layers, not two

`STRUCTURE-v2.md` §2.1 specified two. Reading ECC's agent format revealed a
cheaper one above both.

| Layer | Mechanism | Catches | Owner |
|---|---|---|---|
| **Capability** | `tools:` allowlist in agent frontmatter | A Verifier with no `Bash` cannot `cat` the implementation. The route does not exist. | ECC format, our config |
| **Policy** | `PreToolUse` hook reading a scope file | Permitted tools aimed at forbidden paths | **ours** |
| **Boundary** | container mounts, `rw` on the feature dir | Anything escaping both. Fails closed. | ours, deferred |

The first layer is free and was not in the design. Prefer removing a capability
over guarding it: a tool the agent cannot call needs no rule.

The third is now **conditional**. ECC's Bash matcher plus the heredoc guard may
already close the OS route. Measure before building it.

---

# 3. What stays invariant

Non-negotiable, and none of it comes from ECC.

**Nothing grades its own work.** An agent that made a change does not audit it.

**Nothing sees what it is graded against.** Stronger than ECC's fresh-context
review, which still hands the reviewer the same materials. Agreement between two
passes is only signal if neither could see the other.

**Passing tests freeze.** Never regenerated, never deleted. Only added. Without
the ratchet, "regenerate what failed" converges on an empty suite that passes.

**A behaviour failure regenerates the code, never the test.** Regenerating a
test because it failed feeds implementation behaviour back to the test author.

**Policy is versioned data; the monitor is code.** They change independently and
a policy change needs no code review. This is the line ECC does not draw.

**The grader calls no model.** Tooling only.

---

# 4. Shape

```
gan-ecc/
  .claude-plugin/plugin.json      manifest, per ECC's schema
  agents/
    generator.md                  tools: Read, Write        — no Bash, no Grep
    verifier.md                   tools: Read, Write        — no Bash, no Grep
  hooks/hooks.json                PreToolUse -> scope-guard
  scripts/scope-guard.js          reads policy, emits ECC's deny shape
  policy/scopes.json              THE ARTIFACT. versioned, declarative
  skills/gan-loop/SKILL.md        the round protocol
```

`classify.py` does **not** live here. See Phase 2.

`scope-guard.js` is a policy interpreter, not an enforcement engine. It speaks a
protocol someone else already debugged. Estimated at low hundreds of lines
against ECC's 1,300 — and if it grows past that, something has been
misunderstood.

---

# 5. Phases

## Phase 1 — the policy layer

**Deliverable:** `policy/scopes.json` and `scripts/scope-guard.js`.

A scope entry names a role, a path glob, a mode, and the tools it applies to.
The hook resolves the active role, matches the requested path, and either stays
silent or emits a deny carrying a reason the agent can act on.

**Done when:** a Verifier asked to read `run/impl/` is refused *and told why*,
and the same read by a Generator succeeds. Both proven from a real session
transcript, not reasoning.

A silent empty read is indistinguishable from an empty file. The reason field is
not decoration — it is the difference between a gate and a mystery.

## Phase 2 — extract the classifier

**Deliverable:** `classify.py` as a standalone package, out of `harness/`.

It reads JUnit XML and returns CONTRACT / BEHAVIOUR / PASS with attribution. It
depends on nothing in this repository, nothing in ECC, and nothing in a harness.
It is the only component here with no counterpart in 3,520 ECC files.

It is also the piece most likely to outlive whatever substrate this runs on,
which is the argument for moving it out rather than in.

**Second deliverable, added 2026-09-03: the report never crosses raw.**

`report.xml` contains the tests. Measured, not suspected — `<failure>` carries
the assertion source line *and* pytest's generated value comparison, so the
artifact the classifier consumes is also a copy of the suite, one failing test
at a time.

This is the gap the three-layer model does not reach. Capability, Policy and
Boundary all answer *may this role touch this path*. Nothing in them answers
*what is inside the thing being handed across legitimately*. Access control and
information flow are different questions, and §2 only had the first.

The classifier does not need the leaky parts: CONTRACT versus BEHAVIOUR turns
on the exception **type**. So it emits a feedback artifact carrying exactly
three fields — test name, exception type, and the verifier's **authored**
assertion message — and the raw report never leaves the grader.

Authored is the operative word. A hand-written message is spec language;
pytest's comparison is implementation values. `harness/AGENTS.md` now requires
every assertion to carry one, and a bare assertion crosses as name and type
alone.

**Done when:** (a) it installs and runs against a JUnit file with no GAN_ecc
present, and (b) a report containing a known assertion string is passed
through, and that string is asserted **absent** from the feedback artifact.

(b) is the gate that matters. (a) can pass while the leak is intact.

## Phase 3 — the protocol

**Deliverable:** `skills/gan-loop/SKILL.md` and the round loop.

Rounds, the frozen-test ratchet, the information budget from
`harness/AGENTS.md`. ECC agents are the L3 processes; the policy layer keeps
them apart; the classifier decides what a failure means.

**Done when:** round 1 reproduces the recorded v0 result — `passed 4 / contract
1 / behaviour 2` — and round 2 regenerates only code.

Round 1 stays a v0 run. Record it before any feedback flows: that is the
spec-quality number, and it is gone once the sides stop being independent.

## Phase 4 — the boundary, if measurement demands it

Container mounts. Only after Phase 1 shows whether ECC's Bash matcher and
heredoc guard already close the OS route.

Do not build this on suspicion.

---

# 6. What is given up

Honest ledger.

**A dependency on someone else's roadmap.** ECC ships weekly. Hook schemas can
change. Mitigation: the policy file is ours and portable; only
`scope-guard.js` speaks their protocol, and it is the smallest replaceable piece.

**"A config for ECC."** If the whole project became agent definitions and a JSON
file, the idea would stop looking like a thing. It does not, because the policy
model and the classifier are both absent from ECC — but the packaging has to
make that legible.

**Verification depth.** `agents/` and `skills/` were sampled, not read
exhaustively — 68 and 286 files. Any claim above about what ECC lacks is
bounded by that.

---

# 7. Log

- **2026-09-02** — ECC read at `ecc-reference/`. Deny mechanism confirmed at
  source. Three-layer model replaces §2.1's two. Decision: adopt their
  enforcement, keep our policy, protocol, and classifier.
