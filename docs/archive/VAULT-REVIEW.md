---
project: GAN_ecc
document_type: review
status: draft-for-review
version: 0.1
date: 2026-08-08
reviews: C:\Users\andre\Desktop\projects\~~vaults~~\GAN_ecc
supersedes_partially: PROJECT_PLAN.md §4.3, §4.8, §9 D7
---

# GAN_ecc — Contract Layer + Vault Review

Part 1 expands the third blocker from `PROJECT_PLAN.md` §4.3. Part 2 reviews the vault
as it now stands.

---

# Part 1 — The Contract Layer

## 1.1 The claim, restated precisely

Codex and Claude Code build against the same document without seeing each other. That
document — `spec.md` — currently specifies **behavior** (functional / non-functional
requirements) and **scope** (Do Not lists, four-element task frame). It does not specify
**interface**: module paths, exported symbol names, call signatures, types, raised error
types.

A test cannot be written without an interface. So Codex must invent one. Claude Code,
reading the same document, invents a different one. Neither is wrong; the document
underdetermined both.

This is not a probability. **It is structurally guaranteed by the visibility rule.** Two
processes with no channel between them, deriving a shared symbol namespace from a
document that doesn't contain it, will not converge. `Eyes-On-Your-Own-Plate.md` is
doing exactly what it's designed to do, and this is the cost.

## 1.2 What it looks like

Codex writes:

```python
from markov.transitions import record_transition
record_transition(state=("Read", "claude-code"), action="Edit", outcome="pass")
```

Claude Code, from the same spec, builds `markov/transition_log.py` exposing
`log(tuple)`. Correct code. Correct behavior. Every test in the file errors before a
single assertion runs.

The rubric's Spec axis reports 0/N. The Standards axis reports clean — the
implementation is well-structured, decoupled, secure. Per `Quality-Rubric.md`'s own
interpretation table, "Spec axis fails, Standards clean → behavior's wrong, code's fine,
patch the logic."

**The behavior is not wrong. The rubric's own remedy-mapping points at the wrong repair.**

## 1.3 Why the escalation machinery cannot converge on this

Trace it through `Escalation-Flow.md` as written.

1. Task caps out. Trigger fires mechanically off the test result. Correct.
2. Hardcoded layer diagnoses. Error surface is not shrinking — it is *identical*
   `ImportError` on every attempt. Diagnosis: **spec problem**.
3. Claude Code is handed the specific failed case plus a fix diagnosis. The failed case
   is an import error, so the handback necessarily discloses the expected module path.
   Claude Code renames the module. That interface element is now fixed.

Step 3 is the important one, and it's why this failure is insidious rather than obvious:
**the system does limp forward.** Each escalation leaks exactly one interface element
through the failure handback and repairs it. The loop is not deadlocked. It converges —
at a cost of roughly one escalation per interface element.

Now apply the ceilings. A feature with 4 tasks and ~3 interface elements per task needs
~12 disclosures. The ceilings are:

| Ceiling | Value | Reached after |
|---|---|---|
| Escalations per task | 2 | ~2 interface elements |
| Team Lead resets per feature | 2 | — |
| Occurrences before `project-plan.md` is discarded | 3 | — |

You are handed the feature manually on element #3. If instead the repeat-spec-problem
path fires first, Team Lead resets, resets again, and on the third occurrence **discards
`project-plan.md` and restarts from a fresh `/grill-me` pass.**

**The fresh Intake pass produces a new spec with the same gap** — because Intake, as
specified in `Team-Lead.md`, authors functional requirements, non-functional
requirements, Do Not lists, and the four-element frame. It does not author interfaces.
The regenerated plan underdetermines the namespace exactly as the discarded one did.

That is the actual finding, and it is stronger than "this will be expensive":

> **The reset machinery has no fixed point for this failure class.** Every remedy the
> system can apply — patch, rebuild, rework the plan, discard the plan, re-interview —
> operates on behavior or scope. None of them add an interface. The loop restarts into
> the same failure with a fresh context and no memory of why.

A system designed to never hand you a polished abstraction over a real failure would, in
this specific case, hand you a fresh project plan over a naming mismatch.

## 1.4 The discriminator is nearly free

Contract failures are mechanically separable from behavioral failures by one property:
**they fail before any assertion executes.**

Every mainstream test runner already reports this distinction, because it needs it for
its own output formatting:

| Runner | Contract failure | Behavioral failure |
|---|---|---|
| pytest | `ERROR` (collection / import / fixture) | `FAILED` (assertion) |
| Jest / Vitest | suite-level failure, 0 tests run | test-level failure |
| Go | build failure, non-zero before `--- FAIL` | `--- FAIL` |
| JUnit XML (universal) | `<error>` element | `<failure>` element |

The JUnit XML row is the one to build against — nearly everything emits it, and the
`error` vs `failure` element distinction is exactly the discriminator.

```
errors > 0 and failures == 0   →  CONTRACT problem
failures > 0                   →  behavioral outcome (time or spec)
```

Add three signature checks for the cases that slip past collection — `TypeError` on
arity or unexpected keyword, `AttributeError` on a module object, and any exception
raised from within an import statement — and coverage is essentially complete.

**Zero model calls. Fixed scale. No judgment.** This sits in the hardcoded layer beside
the existing error-surface check, and unlike that check (which `PROJECT_PLAN.md` §4.4
argues is a heuristic wearing a lab coat), this one genuinely is deterministic.

## 1.5 Three-way diagnosis

`Escalation-Flow.md` step 3 becomes:

| Diagnosis | Signal | Remedy | Counts toward ceilings? | Logged as Fail? |
|---|---|---|---|---|
| **Contract** | errors > 0, failures == 0 | Hardcoded layer amends the contract from the observed mismatch; both agents re-inherit | **No** | **No** |
| **Time** | failures > 0, distinct signatures shrinking | More budget | Yes (escalation) | Yes |
| **Spec** | failures > 0, same signatures recurring | Redefinition | Yes (escalation + reset counter) | Yes |

The contract row is cheap enough to run without an escalation at all. A mismatch between
a declared contract and an observed import is a mechanical repair: the contract is the
authority, so whichever side deviates from it is corrected, and the loop resumes without
consuming a human gate.

**Contract amendments do consume a budget** — just a separate, larger one (suggest ~5
per feature). If a feature burns through that, the contract was never adequately
specified, and *that* escalates to you as a genuine planning failure rather than
masquerading as a build failure.

## 1.6 What a contract contains

Per feature, authored into `spec.md` as a distinct block:

- **Module path** — importable path, exactly as written in an import statement
- **Exported symbols** — names, and only these are public
- **Signatures** — parameter names, order, types, defaults, return type
- **Error types** — which exceptions are raised, under which conditions
- **Side-effect surface** — files written, env vars read, network calls made. Required
  for Codex's non-functional tests, which currently have no way to know what to observe
- **Stability marker** — frozen vs. amendable-during-build

The side-effect line is worth calling out separately: `Codex.md` requires
non-functional tests covering "performance budget, security constraints, reliability
under retry/failure, resource limits." Several of those are unobservable black-box
without knowing what the implementation is *allowed* to touch. Today Codex would have to
guess. That's a second, quieter instance of the same gap.

## 1.7 Ownership and lifecycle

Consistent with the vault's existing write tiers — no new authority is introduced:

- **Authored** by Team Lead's model layer during `/grill-me`, at the same moment it
  authors the Do Not list. Same reasoning the vault already gives for Do Not lists:
  written at approval time, when scope is freshest.
- **Frozen** at features-list approval, alongside everything else you approve.
- **Amended** only through the contract-problem path — hardcoded layer, no model call,
  logged to `fold-queue.md` as a routine entry.
- **Inherited one-way** by Codex and Claude Code, exactly like `spec.md` today.
- **Optionally**, the hardcoded layer generates a signature-only stub from the contract.
  That stub — names and types, no bodies — becomes the only implementation-shaped
  artifact Codex may read.

The stub is **not** a visibility violation. `Eyes-On-Your-Own-Plate.md`'s rule is that
Codex must not read Claude Code's *logic*, so that tests derive from spec behavior
rather than from what the code happens to do. A signature stub generated from a
Team-Lead-authored contract carries no logic and never passed through Claude Code at
all. It's a downward read of a planning artifact, which is what the rule already permits.

## 1.8 The new consequence — contract failures poison the Markov transition data

This is the part that changed after reading the vault, and it's why this can't be
deferred past the first app.

`Intake-Waypoint.md` settles the first build as a Markov layer over
**(tool/action, agent, outcome) → next action** tuples, logged every round by the
hardcoded layer, with a per-round scalar driving keep-or-discard.

Every contract failure emits a tuple whose outcome is `Fail` and whose action is
**causally unrelated to that outcome**. Claude Code chose a reasonable action, wrote
correct code, and the outcome was Fail because a name didn't match somewhere it cannot
see.

Early in a build, before the handback loop has leaked the namespace into alignment,
contract failures will be a *large fraction* of all Fail outcomes — plausibly the
majority of the first feature's rounds. The transition model is trained on that. It
learns that actions taken during early feature work lead to failure, which is true and
useless, and it learns nothing about which tool sequences actually work.

**The three-way diagnosis is therefore not only an escalation fix. It is a data-quality
prerequisite for the first app.** Contract-diagnosed rounds must be tagged and excluded
from the transition corpus, or the first thing this system learns about itself is an
artifact of a missing document section.

The Intake already has the right seam for this — the per-round tuple is written by the
hardcoded layer, which is the same layer that would run the error/failure
discriminator. The tag costs one field.

## 1.9 Vault changes this implies

| File | Change |
|---|---|
| **New:** `Systems/Contract-Layer.md` | The above, as a first-class mechanism note |
| `Vault/Vault-Structure.md` | `spec.md` schema gains the Contract block |
| `Systems/Escalation-Flow.md` | Step 3 becomes three-way; contract row exempt from ceilings |
| `Roles/Codex.md` | "never opens Claude Code's source" → "reads the generated signature stub only; never the implementation" |
| `Systems/Eyes-On-Your-Own-Plate.md` | One line: the stub is a downward read of a planning artifact, not an upward read of implementation |
| `Roles/Team-Lead.md` | Intake authors the contract alongside the Do Not list |
| `Systems/Plan-Self-Audit.md` | Mechanical check: every feature entry has a complete contract, same rejection rule as a missing "Done when" |
| `apps/.../Intake-Waypoint.md` | Q4's per-round metric — see Part 2, Finding 2 |

The Plan Self-Audit row is the cheapest high-value one. It already rejects a task
missing "Done when" before Codex sees it. A feature missing a contract is the same class
of defect and the same check catches it.

---

# Part 2 — Vault Review

## 2.1 What's materially stronger than `multi_Model.md`

Real improvements, not reorganization:

- **The canvas resolves an ambiguity the prose couldn't.** Team Lead and the vault
  outside the VM group; Codex, Claude Code, Hermes inside; Pass/Fail edges crossing the
  boundary. `Escalation-Flow.md` and `Vault-Structure.md` both now derive a genuine
  architectural consequence from it — the vault is the *only* channel across the sandbox
  boundary, which is why deep storage has to be Team-Lead-owned rather than that being a
  convenience. That's a real argument the original doc didn't have.
- **The GAN framing earns its name.** Generator (Claude Code + Hermes attached),
  Discriminator (Codex), Team Lead as inter-round gate. Folding Hermes into the
  generator rather than making it a fourth node is the right call and incidentally
  resolves most of `PROJECT_PLAN.md` §4.5 — Hermes as *attached context for one node* is
  coherent in a way that Hermes as a peer role was not.
- **Q2's answer is the best decision in the vault.** Hardcoded layer every round, model
  layer only at finalized forms. It makes the inter-round gate nearly free and preserves
  "the model layer never grades."
- **`RAG-Continuous-Learning.md`'s exclusion list is genuinely well-reasoned.** Blocking
  retrieval from `run-log.md` and the log files because they'd let Claude Code *infer*
  test boundaries without seeing a test is a subtle read-side leak, correctly caught.
  Denying Codex retrieval on discriminator grounds is also right.
- **The correction logs work.** `00-Overview.md`'s `[Corrected — ...]` marker and
  `Intake-Waypoint.md`'s turn-by-turn log caught a wrong premise that had already
  propagated through two turns. Keep this practice; it's the thing that makes the vault
  self-correcting rather than accreting.

## 2.2 Findings, ranked

### Finding 1 — The first app is self-referential, and the loop closes on its own builder

`Intake-Waypoint.md` resolves the Markov layer as **(a) a System-level mechanism layered
onto the existing loop**, not a standalone app. Correct call. But it still lives in
`/apps/` and will be built *by* that loop, and Q3 settles on **active feedback** —
biasing what gets tried next.

So the system builds a feature that modifies the system, while the system runs. Three
consequences:

- A failure is ambiguous three ways, not two: harness broken / Markov code broken /
  Markov code working correctly and changing harness behavior as designed.
- The build target's correctness depends on the harness, whose behavior the target
  changes. There is no fixed reference to debug against.
- `PROJECT_PLAN.md` §9 D7 argued the first app should have boring, unambiguous
  correctness. This one is *less* separable than the autocompletion engine it replaced,
  not more.

**Recommendation — split the feature at a seam the Intake has already found.** Q2
established two granularities: per-round logging (hardcoded, cheap) and finalized-form
checkpoint (model layer, expensive). Ship them as two features, in order:

1. **Passive instrumentation.** Log the tuples. Compute nothing. Change nothing. Output
   is an append-only file. Correctness is trivially checkable — did the right tuples
   land — and the harness behaves identically with it on or off.
2. **Offline analysis.** Read the corpus, produce transition statistics, surface them at
   the checkpoint. Still changes nothing about what gets tried.
3. **Active feedback.** Only after 1 and 2 have run across at least one full app and the
   corpus has been eyeballed.

Never close the loop in the same feature that writes the logger. Steps 1 and 2 are also
the ones that pay for themselves immediately — a transition corpus is useful to *you*
whether or not anything ever consumes it automatically.

### Finding 2 — Test-pass-rate is the wrong per-round scalar, and it's the one quantity that gets hacked

`Intake-Waypoint.md` Q4 proposes **test-pass-rate** as the per-round keep-or-discard
metric, explicitly flagged "assumption stated, not yet confirmed... open to correction."
This is the correction.

The GAN framing is load-bearing now, so its failure modes apply. In a real GAN both
networks learn, and the adversarial pressure is what prevents either from collapsing.
Here:

- **The discriminator does not learn.** Codex is fixed-rule, black-box against spec. It
  cannot adapt to a generator that finds a shortcut.
- **The generator does learn**, once the Markov layer biases what Claude Code tries.

A learning generator against a static grader, optimizing the grader's own score, is not
adversarial training. **It is reward hacking with extra steps.** The thing being
optimized is "what passes Codex," which is only a proxy for "what is good," and the
whole system exists because that proxy is gameable.

The vault's existing defense — Codex retires a test the instant Claude Code sees it and
writes a fresh one — is the right instinct and genuinely prevents memorizing a *specific
assertion*. It does not prevent converging on *test-shaped behavior in general*, which
is precisely what a transition model optimizing pass-rate would learn to do.

**Recommendation: the per-round scalar should be a quantity the generator cannot
influence through code content.** The natural candidate is **cost-to-outcome** — tokens
or turns consumed to reach whatever outcome was reached.

This is strictly better on four counts:

- **Orthogonal to the grade.** You cannot lower your token cost by writing
  test-shaped code. The optimization pressure points at loop efficiency, not at the
  grader.
- **Already measured.** The caps machinery in `Anti-Sweating-Design.md` and
  `Estimation.md` counts tokens and time per task today. Zero new computation — the same
  property that made pass-rate attractive.
- **It's the thing you actually want to learn.** The stated goal is agents getting
  "better at using their own tools and context." That is a statement about efficiency of
  action selection, not about pass rates. Pass-rate is the *constraint*; cost is the
  *objective*.
- **It composes with pass/fail rather than replacing it.** Keep outcome as a categorical
  field on the tuple; use cost as the scalar. "Which action sequences reach Pass most
  cheaply" is a well-posed question. "Which action sequences maximize pass-rate" is an
  invitation to find the cheapest way to look correct.

One caveat, stated plainly: cost-to-outcome has its own degenerate optimum — give up
immediately, spend nothing. Guard it by only counting rounds that terminated in `Pass`,
so cost is minimized *conditional on* success rather than in place of it.

### Finding 3 — MCP scoping does not constrain the shell, and the Sandbox note just widened this

You've confirmed the MCP plan, and it's right. One boundary needs stating precisely so
it isn't over-trusted.

**A scoped filesystem MCP server constrains MCP tool calls. It does not constrain shell
writes.** A shell command writes through the OS, not through MCP. The two paths are
unrelated, and scoping one says nothing about the other.

Your correction narrows this usefully — a deterministic Codex that blocks on Claude
Code's output and refuses joint shell calls removes one of the two surfaces. But it
removes the one that mattered less. The remaining surface is Claude Code, and Claude
Code is:

- the agent that *needs* command execution (`Sandbox.md` now explicitly grants network
  access and `pip`/`npm` dependency installation), and
- the agent whose write-jail is the load-bearing one — it's the side jailed *out of*
  `tests/`.

So the one agent that must have a shell is the one whose escaping it would break the
core guarantee. `Sandbox.md`'s reasoning that "package installation is already inside
project-scope confinement... same as any other write" holds only if confinement is
enforced below the shell. Under MCP-only enforcement, it isn't — `pip install` writes to
site-packages by way of the OS, and so does `echo > ../tests/test_foo.py`.

**Recommendation — MCP for the tool path, OS mounts for the shell path.** They're
complementary, not alternatives:

| Path | Mechanism | Enforces |
|---|---|---|
| MCP tool calls | Per-agent scoped filesystem server | Read/write scope, allowlist, invocation logging, caps |
| Shell | Container mounts: feature dir rw, everything else ro | The actual boundary |

Since dependency installation is now in scope, a virtualenv or container-local package
root inside the writable mount handles `pip` without opening the jail. This is the
Layer-3 option from `PROJECT_PLAN.md` §3, and the Sandbox note's new grants promote it
from "later, at container migration" to **required at Phase 2**.

### Finding 4 — `apps/markov-tool-context-learning/project-plan.md` is stale, and it's baseline

Concrete and worth fixing before anything else in the vault:

- Line 12–13 still reads *"A Markov-chain-based code autocompletion engine, trained
  per-repo with a shared fallback model."* That is the premise `00-Overview.md` and
  `Intake-Waypoint.md` both explicitly corrected.
- The heading still reads `# project-plan.md — markov-autocomplete`, though the folder
  was renamed.
- `Intake-Waypoint.md`'s correction log records the fix landing in `00-Overview` and
  `External-Tooling` — `project-plan.md` isn't listed, and indeed wasn't updated.

Under `Vault-Structure.md`'s own rules this file is **top of the hierarchy** — the
baseline that changes flow downward from, and the thing Team Lead reworks from on a
reset. It is one-way-inherited by Codex and Claude Code as authoritative.

This is the exact failure class the system is built to prevent, occurring in the
system's own vault, and it survived a correction pass that fixed two other files. That's
not an argument against the design — it's a fairly strong argument *for* the Plan
Self-Audit's mechanical half, and specifically for a staleness check: **flag any
planning doc whose last-modified predates a correction-log entry that names it.**

Also: `[[features-list]]` is linked from `00-Overview`, `project-plan.md`, and
`Intake-Waypoint.md`, but no `features-list.md` exists. Expected mid-Intake, but it's
the file Codex gates on, and `Plan-Self-Audit.md`'s checks all target it.

### Finding 5 — Team Lead is on both sides of the VM boundary, and the canvas shows one node

Q2 puts the hardcoded layer's scope check **inside every round**. The canvas, and both
`Escalation-Flow.md` and `Team-Lead.md`, put Team Lead **outside** the VM, reading the
loop only through the fold-queue.

Both are right about their own half; the vault just hasn't split the node:

- **Hardcoded layer → inside the sandbox.** Runs per round, enforces the jail, logs the
  tuple. Must be inside, since that's where the loop is.
- **Model layer → outside.** Never watches the loop, reads only the vault. Survives
  sandbox reset.

This isn't pedantry — it has a direct consequence for the first app. Per-round tuples
are written by an inside-the-VM component, and `Sandbox.md` gives the hardcoded layer
authority to reset the VM between builds. **Anything the transition log holds inside the
sandbox is destroyed by a reset unless it crossed the vault boundary first.**

And the obvious fix is worse than the problem: `Vault-Structure.md` says every vault
write is a commit. Per-round tuples at one commit each would produce thousands of
commits per feature and make the git history useless for its actual purpose.

**Recommendation:** per-round tuples append to `transitions.jsonl` in the app working
tree (sandbox-side, cheap, no commit), batch-flushed to the vault at feature boundaries
or on a size threshold — the same "enqueue mechanically, drain on cadence" pattern the
fold-queue already uses. Then split the canvas node into `Team-Lead (hardcoded)` inside
the VM group and `Team-Lead (model)` outside it, so the diagram stops implying the
enforcement layer lives where it can't.

### Finding 6 — LangGraph is being adopted before the loop is proven

`Runtime-Abstraction-LangGraph.md` reasons well and reaches the right conclusion on its
own open question: the hardcoded layer should stay *outside* the graph, not become
deterministic nodes within it. Strongly agree, and there's a concrete reason worth
adding — **LangGraph's checkpointer persists graph state.** If caps and jail state live
in graph state, a checkpoint restore restores the budget too, and a crash-restore
resurrects a stale cap. Enforcement needs its own store with its own lifecycle.

The larger point is sequencing. The note's stated benefit is swapping a role's model
without touching its rules. That benefit is real and it is also entirely available from
an adapter interface plus a config dict — perhaps 100 lines. LangGraph earns its
complexity when there's real routing and concurrent branching, which per
`Forward-Looking.md` is explicitly not built yet.

**Recommendation:** keep the note, keep the principle, defer the dependency. Build the
adapter interface at Phase 1 — it costs almost nothing and it's what makes
`PROJECT_PLAN.md` §4.8's vendor-swap experiment possible. Adopt LangGraph when parallel
feature building lands and there's actual graph structure to express. Its checkpointing
is genuinely attractive, but it's attractive for a problem you don't have yet.

### Finding 7 — Accepted leak, worth naming: `style-reference/internal/`

`RAG-Continuous-Learning.md` sets a high bar — retrieval blocked from reading test files
because otherwise "the write-jail's whole point erodes from the read side."

By that bar, `internal/` is technically a channel. `Vault-Structure.md` defines it as
code that passed the *full* rubric — meaning every artifact in it was selected by test
outcomes. Retrieving from it grounds the generator in implementations shaped by past
grading.

**Verdict: accept it, don't fix it.** The channel is weak (aggregate style, not specific
assertions), it's the entire point of a style reference, and closing it would gut the
feature. But it should be an *accepted* leak with a line in the note, not an unnoticed
one — the exclusion list currently reads as exhaustive, and it isn't.

### Finding 8 — `Deploy-Merge-Gate.md`'s open rollback question

Correctly flagged as open. Input: rollback should reuse the sandbox snapshot mechanism
rather than becoming a second mechanism. `Sandbox.md` already gives the hardcoded layer
snapshot/reset authority. Snapshot before merge, restore on deploy-suite failure. Same
layer, same authority, no new design — consistent with the vault's own habit of reusing
one signal rather than running a second one in parallel.

## 2.3 Sequencing changes to `PROJECT_PLAN.md`

| Phase | Change |
|---|---|
| Phase 1 | Add the contract block to the `spec.md` schema and to `/grill-me`'s output. Add the model-adapter interface (not LangGraph) |
| Phase 2 | **Container mounts are now required, not deferred** — Finding 3 |
| Phase 3 | Add the error/failure discriminator and three-way diagnosis. It is cheap and Phase 3 is where you'd otherwise discover it the hard way |
| Phase 7 | First app becomes passive instrumentation only. Active feedback moves to Phase 8+, after a corpus exists — Finding 1 |

Timeline impact: roughly **+3–4 days** (contract authoring, discriminator) against
roughly **−1 week** (LangGraph deferred, first app narrowed to logging). Net slightly
faster, and Phase 3 gets meaningfully more likely to succeed on its first attempt.

## 2.4 Bottom line

The vault is a real improvement on the source doc — the canvas produced genuine
architectural consequences rather than decoration, and the Intake log shows the design
correcting itself under questioning, which is the property that matters most at this
stage.

Three things need attention before Phase 3, in order:

1. **The contract layer** — the escalation machinery has no fixed point without it
   (Part 1).
2. **The per-round scalar** — pass-rate optimizes the grader; use cost-to-Pass instead
   (Finding 2). This one is an open question in the Intake right now, so it's the
   cheapest to change.
3. **Shell enforcement below MCP** — the Sandbox note's new grants make container mounts
   required rather than optional (Finding 3).

And one immediate fix regardless of any of the above: `project-plan.md` for the first
app still carries the superseded autocompletion premise, and it is baseline.
