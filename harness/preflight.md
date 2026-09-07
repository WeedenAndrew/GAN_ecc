# Preflight

Run by the harness and read by a human. **No agent loads this file**, which is
why it can name both harnesses plainly — everything below would be a leak if it
were a skill.

Runs before a round starts. Three checks, all mechanical.

---

## Why this is not a skill

It was one, briefly, and that was a mistake worth recording.

`skills/` means *loaded into an agent's context*. A preflight document has to
name both sides to be useful to the person reading it — which harness holds
which role, what each instruction file is called, how the handoff works. Put
that in a skill and the discriminator learns which model wrote the code it is
about to grade.

That is the asymmetric failure and it is worse than the symmetric one: a grader
that knows the author can grade the author, and nothing in the verdict would
show it happened.

**The rule that falls out:** a document that must describe both roles cannot
live anywhere an agent reads. It belongs to the harness.

---

## What this cannot do

**A document cannot make an agent obey its instructions, because a document is
instructions.** Asking a file to enforce a file is the move this project exists
to replace.

| question | checkable |
|---|---|
| Was the instruction file read in *this* session? | yes — canary |
| Are the two instruction files still separate? | yes — content and symlink |
| Will the agent follow what it read? | **no** — that is the scope guard's job |

A passing preflight proves the rules *arrived*. It does not prove they are
being followed, and it must never be described as though it does.

---

## Check 1 — the canary

The discriminator's instruction file carries one line:

```
<!-- preflight-canary: 7QX-4M2 -->
```

**The token rotates every run.** That is the whole design. A fixed token gets
memorised — across sessions, across compaction, across a context that was never
actually re-read — and then it proves only that the agent saw it once. A token
generated at session start can be produced only by a run that read the current
file.

The session's first message must state the current token. A wrong token, a
stale token, or a confident paraphrase all mean the same thing: **the file was
not read, and nothing downstream of it can be trusted.** Halt and restart. Do
not paste the token in and continue — that converts the test into a formality,
which is worse than not running it, because it still produces a green.

This is rule 2 of gated loop engineering pointed at configuration instead of
code: *Stage 0 carries its own expected answers.* You know the right answer
before the agent replies.

## Check 2 — the files are still two files

```
CLAUDE.md   exists · regular file · not a symlink
AGENTS.md   exists · regular file · not a symlink
```

Neither may import the other. Neither may name the other, the other's harness,
or the other's role. The rules and their reason strings are in
`policy/scopes.json` under `forbidden_patterns` — declared there because policy
is versioned data and this document is prose.

**The check most likely to fail quietly.** Every popular guide to keeping agent
files in sync recommends the import or the symlink. It arrives as
housekeeping, the repository looks tidier, nothing errors, and the wall is gone
before a single tool call is made.

## Check 3 — the roles are the way round you think

| harness | role | instruction file | skills loaded |
|---|---|---|---|
| Codex | generator | `AGENTS.md` | `skills/generator/`, `skills/shared/` |
| Claude Code | discriminator | `CLAUDE.md` | `skills/discriminator/`, `skills/shared/` |

Swapped 2026-08-31, on the observation that Claude Code grades better than it
builds. **It is allowed to swap again** — nothing in `agents/`,
`policy/scopes.json`, or the loop names a model. The roles are *generator* and
*verifier*; which harness fills each is configuration.

Any document stating the assignment is a cache and can go stale. One already
did.

---

## Passing

All three green, then the round starts. Any red halts before generation —
every artifact produced after a failed preflight came from an agent in a state
you cannot describe.
