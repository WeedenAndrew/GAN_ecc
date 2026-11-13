> **Historical (pruning audit F03, 2026-11-12):** this was the plan for steps
> 0–1 and is not the current plan. What GAN_ecc does now is in `README.md`;
> what is left is the Finish Definition of Done in the vault note `GAN_ecc.md`.

# Build plan — Steps 0–1 only

**Scope:** the vault layout and the `/grill-me` interview, producing approved
feature lists with contracts. Nothing else.

**Language:** Python (only for one validator script — see Piece 3).

**Pace:** 1–2 days a week. Estimated **5–7 working days**, so roughly **4–6
weeks**.

---

## 1. What you are NOT building

Parked until you decide to go further. None of this blocks steps 0–1, and
none of it needs thinking about now:

- Containers, mounts, write-jails
- Token counting, caps, the invisible buffer
- Escalation, retries, resets
- The Standards Classifier and the difficulty ladders
- The event ledger
- Mission Control, herdr, the launcher
- Codex and Claude Code running as agents at all
- Every open question from the last round — ladder speed, difficulty floors,
  rollback, Codex seeing its own rung

Those notes stay in the vault as design. You are not implementing them.

**One thing worth knowing:** step 1 is barely a program. It's mostly templates
and a prompt, plus one small Python script. Don't let the architecture docs make
it feel bigger than it is.

---

## 2. What "done" looks like

You can sit down, run `/grill-me`, describe an idea in a sentence, get
interviewed one question at a time, approve features as they're proposed, and
end up with:

- `features-list.md` — every feature with a status, requirements, a Do Not list,
  the four-element frame, and a contract
- `spec.md` — the same content in requirement form
- a validator that says **pass** on all of it

And it's useful to you immediately, whether or not you ever build step 2.

---

## 3. The four pieces

### Piece 1 — Templates (~half a day)

Write out the *shape* of the documents before writing anything that generates
them. These are just markdown files with the fields blank.

`vault/_templates/feature-entry.md`:

```markdown
## [ ] <feature name>

**Status:** proposed | approved | rejected
**Decided:** <date>

### Goal
What this feature is for, in one sentence.

### Context
What already exists that this fits into.

### Constraints
What it must work within.

### Done when
The specific, checkable condition. Not "it works."

### Functional requirements
- What it must do. Inputs, outputs, behaviour.

### Non-functional requirements
- Speed, limits, reliability, security. What "good enough" means.

### Do Not
- Scope this deliberately excludes
- Libraries or patterns it must not introduce
- Files or folders it must not touch

### Contract
- **Module:** `package.module_name`
- **Public names:** `function_one`, `ClassTwo`
- **Signatures:** `function_one(a: str, b: int = 0) -> bool`
- **Raises:** `ValueError` when a is empty
- **Side effects:** writes `./output/log.jsonl`; reads env `API_KEY`
- **Frozen:** yes | amendable
```

Getting this right is most of the value. Everything else just fills it in.

### Piece 2 — `do-not-global.md` (~1 hour)

You don't have one yet, and the per-feature Do Not lists are supposed to narrow
it. Create `vault/style-reference/do-not-global.md` with the standing rules that
apply to every app. Start small — five or six lines:

```markdown
- Never touch paths listed in .aiignore
- Never add a dependency that isn't already in the approved list
- Never write real credential values; escalate for them instead
- Never add suppression comments (# noqa, # nosec, # type: ignore)
- Never edit files outside the current feature's directory
```

### Piece 3 — The `/grill-me` skill (~1–2 days)

A Claude Code skill — a markdown file of instructions, not a program.
`.claude/skills/grill-me/SKILL.md`.

What it needs to do:

1. Ask **one** question at a time. Never a wall of questions.
2. Say out loud what it's assuming, before proceeding on the assumption.
3. Propose **one** feature. Wait for approve / edit / reject.
4. On approval, fill in the template and append it to `features-list.md`.
5. Author the Do Not list and the Contract at that same moment, while the scope
   is fresh — not later.
6. Only then move to the next feature.

7. When something is genuinely unclear, **ask rather than resolving it quietly**
   — but always say what you'd assume if there's no answer. "I'll take 'handles
   bad input gracefully' to mean log and skip rather than raise. Correct me, or
   I proceed." Never block on a question.
8. When you get an answer, work out what it means for the *plan*, then update
   the documents. Don't just patch the one feature.

The hardest part is the Contract, because it's the one field that requires
actually deciding something rather than describing it. Expect to iterate on how
you prompt for it.

Points 7 and 8 are the kickup behaviour, and they're what makes the project plan
"living" — a clarification about one feature often means a contract wants
tightening or a boundary wants redrawing. An answer that goes into the plan
helps every feature after it; an answer that just fixes one task is spent.

The "say what you'd assume" half of point 7 is doing more work than it looks
like. It means a question never blocks anything, so questions can pile up and
wait for you instead of stopping the run. It also keeps the volume down on its
own — writing a defensible default is effort, so it won't ask about things it
doesn't actually care about.

### Piece 4 — The validator (~1–2 days)

**Not one script — four small modules**, because these are the first real pieces
of the harness rather than a prototype. See `01-Implementation-Map` in the vault
for the full graph and the data shapes.

| Module | Does |
|---|---|
| `plan/schema.py` | Parses `features-list.md` into `Feature` objects |
| `plan/validate.py` | Hard checks — these fail the run |
| `plan/kickup.py` | Soft checks — these ask you a question |
| `policy.py` (stub) | Loads thresholds from config, so no number is hardcoded |

**`plan/schema.py` is worth building properly rather than quickly.** Every later
component needs it — the graders need a feature's requirements, the supervisor
needs its contract, the ratchet needs its history. It's the foundation the rest
of the harness stands on, and it's the one piece of phase 1 you definitely won't
throw away.

No framework. `python-frontmatter` at most.

It reads `features-list.md` and checks:

**Hard checks** — these fail the run:

| Check | Fails if |
|---|---|
| Four-element frame | Any feature missing Goal, Context, Constraints, or Done when |
| Do Not present | Any approved feature with no Do Not list |
| Contract present | Any approved feature with no Contract, or a Contract missing Module / Public names / Signatures |
| Do Not narrowing | A feature's Do Not line contradicts `do-not-global.md` |
| Guidelines length | `guidelines.md` is much longer than it was last run |

**Kickup checks** — these don't fail, they collect a question for you. See
[[Kickup]] in the vault.

| Check | Asks you when |
|---|---|
| Done-when isn't checkable | No number, comparison, named file, or named error in it. "Works reliably" asks; "writes one JSON line per round to `transitions.jsonl`" doesn't |
| Contract has holes | Missing types, `TBD`, placeholder names |
| Too many public names | Contract declares more than ~6 |
| Spans too much | Feature touches more than ~3 modules |
| Thin requirements | Long prose description, very few concrete requirements |

The size ones matter most — they're the "should this be cut or split?" question,
and a feature you delete costs nothing to build.

Exit non-zero on hard checks. Print kickups as a list at the end. A few hundred
lines total.

**On the "Do Not narrowing" check:** don't over-engineer it. Start with an exact
string comparison and flag anything that looks like it *permits* something the
global list forbids. If it's ambiguous, print it and let a human look. That's
what the vault already says should happen.

---

## 4. Week by week

| Week | Do this |
|---|---|
| 1 | Piece 1 and Piece 2 — templates and `do-not-global.md`. Pure writing, no code |
| 2 | Piece 3 — the `/grill-me` skill. Test it on a throwaway idea, not the real one |
| 3 | Piece 4 — the validator |
| 4 | Run it properly on the Markov app. Fix whatever breaks |
| 5–6 | Buffer. It will need it |

---

## 5. First thing to do

**Write `feature-entry.md` by hand for one feature of the Markov app** — the
recording stage from README §6, the one that just logs tuples and changes
nothing.

Fill in every field manually, including the Contract. Don't automate anything
yet.

You'll learn two things immediately: whether the template has the right fields,
and how hard the Contract actually is to write. Both of those change everything
downstream, and both are cheap to find out on day one.

---

## 6. What to reassess at the end

When steps 0–1 are done, the question isn't "should I keep going" in general.
It's specifically:

**Did the interview produce a features list you'd actually be willing to hand to
a builder?**

If yes, step 2 is worth it. If the specs come out vague, or the contracts are
painful to write, that's telling you something real about the design — and
you'll have found it out in five working days instead of five months.
