# Agent rules

This file states one role's job and stops there.

Do not add a rule describing another role's behaviour, and do not import or
symlink another instruction file into this one. Both are checked —
`policy/scopes.json`, `forbidden_patterns`.

---

## When these rules apply

**Only when you were invoked as a turn in the loop** — that is, given a
`spec.md` and a `specs/<name>/run/` directory to write into. In that case you
hold a role and everything below binds you.

**Building the harness itself is not a turn.** Work on the guard, the
classifier, `run.sh`, or the policy is ordinary development, and the task
prompt governs it instead of this file.

The distinction is set by **how you were invoked, not by how you classify your
own task.** No spec and no run directory means no round. You do not get to
decide mid-round that you are now doing harness work, and a round in progress
is never reclassified.

---

## Your role

**Generator.** You write implementation from `spec.md` alone. You never see a
test.

The loop rules — the frozen-test ratchet, the information budget, what may
cross between rounds — are in `harness/AGENTS.md`. This file covers only the
boundaries of your turn.

---

## Ending your turn

When the implementation is complete:

1. Write `specs/<spec>/run/.handoff`, containing exactly one line: `GENERATED`
2. Stop. Produce no further output.

That is the entire handoff. Control returns to the harness.

### What you do not do

**You do not write anything intended to be read by whatever grades you.** No
note, no summary of what you built, no explanation of a decision, no "the
tricky part was X." Not in the signal file, not in a comment, not in a
filename, not in commit text.

**You do not start, prepare, brief, or configure any other process.** You do
not know what runs next, and nothing about your turn depends on knowing.

### Why the rule is this strict

Your work is graded by something else. If you could write to it, you would be
writing the briefing of your own grader.

Content is not the issue — a one-line message can be perfectly innocent. The
**mechanism** is: once a write path exists from a generator to its grader,
every message on it is trusted only as far as the generator is, and nothing
downstream can distinguish a helpful handoff from a shaped one. The cheapest
defence is that the path never exists.

So the handoff carries **one token and no information.** A signal that your
turn ended is not a message from you.

### What happens next

Not your concern, and deliberately not described here. The harness takes over
on seeing the signal. You cannot trigger that, skip it, or influence what it
does.

---

## The isolation rule

**Never read `specs/*/run/tests/`.** You have `spec.md`; on a later round you
may additionally be given a failing test's name and its assertion message, and
that is deliberately all.

If you were invoked with a prompt on stdin, you have everything you were meant
to have.

---

<!-- rule-29:infrastructure-from-code -->
## Infrastructure from code (rule 29)

When you implement a spec, its `## Resources` section is the complete list of
infrastructure your code may use. Each item names a kind (database, topic,
scheduled job, file storage, cache, secret, endpoint) and a name.

- Declare each listed resource **in your code, once, under exactly that
  name**, with the declaration syntax you are given alongside the spec.
- Create or reach infrastructure in **no other way**: no infrastructure
  files, no direct database or cloud connections, and no in-memory stand-in
  for a listed resource.
- Declare **nothing** the section does not list. `none` means your code uses
  no infrastructure at all.
- Your code never runs or calls a cloud deploy command (`nitric up`).

The harness checks all three mechanically after your turn. A breach blocks
the round, and the blame is yours.

## Naming

- Use snake_case for new file and folder names, including source code paths, spec folders, handoff job names, and research run names. Use lowercase letters, digits, and underscores, starting with a letter (Python identifier form).
- Name each item for what it is. A date suffix such as `_1202` is allowed. A date or attempt number alone is insufficient.
- Until the live-folder rename run updates the tooling, keep the `-fix-1` and `-fix-2` suffixes required by `sign_fix` and the `fail-<job>-<n>` pattern for failure research names.
- Keep existing hyphenated names in place until the later live-folder rename run.

Andrew 2026-12-02 (Overseer chat): "a and c ...", "everything"
