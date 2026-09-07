# v0 — prove the idea before building anything

**Supersedes `BUILD-NOW.md` as the active plan.** That plan was fine; this one is
smaller and answers the important question sooner.

**Time: about two weeks at 1–2 days a week. Code written: roughly none.**

---

## The question v0 answers

> If one agent writes tests from a spec, and a different agent writes code from
> the same spec without ever seeing those tests, **does working software come
> out?**

That is the entire bet. Everything in the vault — jails, ladders, ledgers,
classifiers, kickups — is machinery for running that loop *reliably at scale*.
None of it matters if the loop itself doesn't produce working code.

**You can test it with no harness at all.**

---

## The trick that makes this free

**Separate chat sessions are already a write-jail.** Claude genuinely does not
share context between sessions. So:

| The design says | v0 does instead | Real? |
|---|---|---|
| Claude is black-box against the spec | Session A writes tests, sees only `spec.md` | Yes |
| Codex never sees the tests | Session B is fresh, sees only spec + contract | Yes |
| Write-jail keeps them apart | Different sessions, you hold the files | Yes |
| Tooling grades, not a model | You run pytest and a linter | Yes |
| Human approves before work starts | You wrote the spec | Yes |

Five of the core properties, zero infrastructure.

What you *don't* get: caps, escalation, diagnosis, ratcheting, the ledger. Those
are for when it runs unattended. It isn't running unattended yet.

---

## Steps

### 1. Pick a boring feature (~1 hour)

**Not the Markov layer.** It modifies the harness that builds it, so a failure
is ambiguous between three causes and you'll waste the experiment debugging
which.

Pick something with obvious right-and-wrong. A parser, a small CLI, a data
transform. 3–5 functions.

### 2. Write the spec by hand (~half a day)

One markdown file. Two sections:

```markdown
## What it must do
- Functional requirements, concrete enough to test
- Named edge cases
- Performance budget if any

## Contract
- Module: package.module_name
- Public: function_one, function_two
- Signatures: function_one(a: str, b: int = 0) -> bool
- Raises: ValueError when a is empty
- Side effects: writes ./out.json
```

**The Contract section is the part that matters.** It's the fix for the biggest
gap found in the design, and this is where you find out how hard it is to write.

### 3. Session A — tests (~1 hour)

Fresh session. Paste the spec. Ask for tests against it. **Do not paste any
implementation, and do not discuss implementation.** Save to `tests/`. Close it.

### 4. Session B — implementation (~1 hour)

**New session.** Paste the spec and contract only. Ask for the implementation.
Save to `impl/`. Close it.

### 5. Run it (~30 min)

```bash
pytest tests/ -v
ruff check impl/
```

### 6. Write down what happened (~1 hour)

This is the actual deliverable. For each failure:

- Was it a **contract problem** (wrong name, wrong signature — errors, not
  assertion failures)?
- Was it a **real bug**?
- Was it a **bad test** — the spec was ambiguous and the test picked a different
  reading?

**That breakdown is your answer.** Mostly contract problems means the contract
format needs work. Mostly real bugs is normal and fine. Mostly bad tests means
the specs need to be more precise, which is a much bigger finding.

### 7. Repeat twice more

Three features total, ideally with the spec format improving between them.

---

## What you'll know at the end

- Whether spec-only building produces working code
- How much a contract actually has to contain
- Which failure type dominates — which tells you what to automate first
- Roughly what a feature costs in tokens and wall-clock

**Then, and only then**, automate the part that hurt most.

---

## What NOT to build yet

Everything below is designed, reasoned-through, and should stay unbuilt:

Difficulty rungs · Fresh Reader · Kickups · Event ledger · Branch model ·
Standards Classifier ratcheting · Skill mastery · herdr · Mission Control ·
Hermes · LangGraph · RAG/Analogy · the Markov layer · the write-jail ·
containers · caps · escalation · the whole harness

None of it is wrong. All of it is optimisation of a loop that hasn't run.

**The vault is design, not a backlog.** Not building it is not falling behind.

---

## What you have to write yourself

Claude can't do these, and pretending otherwise is how projects fail:

| Yours | Why |
|---|---|
| **The features and what they do** | It's your project. Claude will happily invent plausible requirements that aren't what you wanted |
| **`baseline.md`** | Your conventions. Claude doesn't know them and will guess |
| **`do-not-global.md`** | Your rules about what's off-limits |
| **Every approve/reject** | The entire point of the design |
| **When to stop** | Claude has no sense of when enough is enough |
| **Judging whether a spec is good** | Claude wrote it; it's the worst judge of it |

## What Claude is genuinely reliable for

Anything where the output can be checked mechanically:

- Parsers and validators — testable
- Tests from a written spec
- Refactoring with tests already passing
- Boilerplate, config, glue
- Explaining code that already exists

The pattern: **reliable where a machine can check it, unreliable where only
judgment can.** Structure the work so the checkable parts are Claude's.
