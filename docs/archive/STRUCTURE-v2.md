---
project: GAN_ecc
document_type: structure
status: draft-for-review
version: 2.0
date: 2026-08-08
supersedes: role-based decomposition in multi_Model.md and vault Roles/Systems split
decisions_from: joint design session 2026-08-08
---

# GAN_ecc — Structure v2

Re-decomposed by **trust boundary and plane** rather than by role. Every concept from
the vault maps forward; nothing is dropped without being named.

---

## 0. Decisions locked this session

| # | Decision | Choice |
|---|---|---|
| D1 | Enforcement | **Layered** — container mount as the boundary, scoped MCP + hooks above it for refusal/logging/caps |
| D2 | State model | **Hybrid** — event-sourced ledger for execution, hand-authored markdown for planning |
| D3 | Interface contract | **Contract-first + conformance check** — Planner authors, supervisor verifies the verifier's tests against it before the builder starts |
| D4 | Adversarial model | **Constrained optimization with a standards ratchet** — adaptive verifier bounded by a fixed ladder, optimizer minimizes cost inside it |

| D5 | Host coupling | **None** — self-contained environment, not layered onto a host OS |
| D6 | Second classifier | **Standards axis promoted to a real discriminator** — independent of the Spec discriminator, own ratchet |
| D7 | Model budget | **Tooling-only** — stays at three model-calling roles; the second classifier adds zero inference |

D1's efficiency question, answered: enforcement adds <1% per round against model latency.
Mounts are per-path *and* per-mode, so read surface is unaffected — the jail is a write
jail. MCP servers reach into the container over sockets, so Analogy is unaffected. Real
costs are setup time and harness debugging ergonomics, not runtime.

## 0.1 Environment (D5) — self-contained, no host coupling

**Everything lives inside one Linux environment: harness, ledger, vault, agents,
per-agent containers, Obsidian if you want it there.** Nothing is mounted in from a host
OS, and no component's correctness or performance depends on what the environment is
running on.

This corrects an earlier recommendation in this document's first draft, which proposed
splitting the ledger (Linux side) from the vault (host side) with sync at feature
boundaries, to route around the ~10–100× penalty on cross-boundary file I/O. That was
optimizing around a constraint that shouldn't exist. Removing host coupling removes the
constraint instead:

- No cross-boundary I/O, so the performance penalty that motivated the split is gone
- No sync step, so no window where vault and ledger disagree
- One filesystem, one truth, one backup target
- The last remaining objection to layered enforcement (D1) disappears with it

**This is also what `Forward-Looking.md` already assumes.** It states that nothing in the
design is VM-specific and that Kubernetes migration is "pod reset instead of VM reset,
same enforcement." That property only holds if the environment is the unit of
portability. Host coupling would have quietly broken the migration path the vault
already plans for.

The environment is therefore the deployment primitive: a VM today, a container host or
pod later, unchanged. You reach it the way you'd reach any dev environment — SSH,
remote editor, or a git remote for the vault — and none of those are architecture.

---

## 1. The decomposition

```
L0   HUMAN — PM / Team Lead persona
     Sole source of authority. Approval gates: features list, test plan,
     escalation, deploy. Nothing below can grant itself an exception.

════ TRUST BOUNDARY ═══════════════════════════════════════════════════

L1   CONTROL PLANE — trusted, outside sandbox. This is the TCB.
     ├─ Reference Monitor   mediates every agent action
     ├─ Policy Store        what is allowed (declarative, versioned)
     ├─ Supervisor          lifecycle · caps · restart intensity · escalation
     ├─ Grader              tooling-only evaluation, incl. the rung ladder
     └─ Ledger              append-only event log — source of execution truth

L2   PLANNING PLANE — model-calling, outside sandbox
     ├─ Intake              /grill-me interview
     ├─ Planner             project-plan · features · boundaries · contracts
     └─ Curator             guidelines · skills · style-reference

════ SANDBOX BOUNDARY ═════════════════════════════════════════════════

L3   DATA PLANE — untrusted, inside sandbox. Only things that touch app code.
     ├─ Generator           builder + attached context
     └─ Verifier            test author

L4   PROJECTIONS — derived, read-only by construction
     vault docs · Mission Control · herdr panes · transition model
```

**Why this axis and not roles.** The vault's own canvas already draws the VM boundary,
then organizes documentation by job title instead of by it. The cost shows up as three
specific defects: Team Lead described as one component while living on both sides of a
trust boundary; Hermes filed under `Roles/` while not being a process; and the
interception mechanism specified five separate times because it had no home of its own.

---

## 2. L1 — Control Plane

Trusted, outside the sandbox, no model inference anywhere in it. This is the Trusted
Computing Base: minimize it, audit it, never let anything below modify it.

### 2.1 Reference Monitor

The single interception point. Held to the three classical properties, which are a
testable checklist rather than a design aspiration:

| Property | Requirement | How D1 satisfies it |
|---|---|---|
| **Complete mediation** | *Every* access is checked, no bypass path | Container mount is the boundary; the shell writes through the OS and hits it too |
| **Tamper-proof** | Cannot be modified by what it mediates | Lives outside the sandbox; `harness/` is in no agent's jail |
| **Verifiable** | Small enough to actually audit | One component, one decision function, one policy input |

The old design failed complete mediation — MCP scoping governs MCP calls, and `pip
install` or `echo > ../tests/x.py` go through the OS. The layered model fixes it by
putting the real boundary below the shell.

**Two layers, complementary:**

| Layer | Mechanism | Enforces | Why both |
|---|---|---|---|
| Upper | Scoped MCP server + PreToolUse hooks | Refusal the agent can react to; tool allowlist; invocation caps; logging | Fast, in-band, observable |
| Lower | Container mounts — feature dir `rw`, all else `ro` | The actual boundary | Survives the shell; fails closed |

Dependency installation (`Sandbox.md` grants it) resolves to a virtualenv or
container-local package root inside the writable mount. `pip` works; the jail holds.

### 2.2 Policy Store

**Policy and mechanism separate.** Policy is versioned data; the monitor is code. They
change independently, and policy changes need no code review.

Holds: per-agent path scopes and modes · file-type split (`impl/` vs `tests/`) · tool
and skill allowlist · Analogy path allowlist · `do-not-global` and per-feature Do Not
lists · cap values · the rung ladder configuration.

Everything here is declarative and Team-Lead-owned. Agents are bound by it and cannot
read their own policy — knowing the cap is what `Anti-Sweating-Design.md` exists to
prevent.

### 2.3 Supervisor

Lifecycle and failure handling, reformulated on OTP's supervision model. **This deletes
three hand-tuned ceiling counters and replaces them with one rule.**

Current design carries: 2 escalations per task, 2 resets per feature, 3 occurrences
before the plan is discarded — three scopes, three counters, three thresholds, all
independently tuned.

OTP's formulation: **max restart intensity** — N restarts within window T at a given
supervision level; exceeding it escalates to the parent. Applied here:

| Level | Child | Restart | Intensity exceeded → |
|---|---|---|---|
| Task | Generator attempt | patch, then rebuild | escalate to Feature |
| Feature | Task set | Planner reworks the plan | escalate to App |
| App | Feature set | discard plan, fresh Intake | escalate to **Human** |

Same semantics you already designed, expressed once instead of three times, and it
composes — adding a level later doesn't require inventing a fourth counter.

**Escalation to the human stays the top of the tree.** That's the OTP property you
already had by instinct: a supervisor that can't handle a failure doesn't guess, it
escalates.

### 2.4 Graders — two independent classifiers

Per D6/D7 the Standards axis is promoted from an end-of-pipeline gate to a **second
discriminator**, tooling-only. Two classifiers, one generator, neither aware of the other:

| | **Spec Classifier** | **Standards Classifier** |
|---|---|---|
| Judges | Does it do what `spec.md` asked | Is it production-grade, independent of what was asked |
| Authored by | Verifier (L3, model-calling) | Nobody — its "tests" are tool configs, which are policy |
| Mechanism | Executes the Verifier's tests | Scanners + architecture fitness functions |
| Ratchet | rung **S** (§4.2) | rung **T** (§4.5) |
| Output to Generator | One failed case, then retired | **Full findings, every round, no retirement** |
| Inference cost | Verifier authoring only | **Zero** |

**Pollution is structurally impossible, not merely mitigated.** `External-Tooling.md`
flags the `/code-review` two-axis pattern as worth adopting because parallel sub-agents
keep a security read from bleeding into a spec read. With the Standards side tooling-only
there is no context to bleed — a stronger guarantee than parallelism, obtained by
removing the model rather than isolating it.

The three-way diagnosis (below) applies to the Spec Classifier. The Standards Classifier
has no contract failure mode, since it never imports anything.

**Three-way diagnosis** replaces the error-surface heuristic:

```
errors > 0 and failures == 0        →  CONTRACT   (exempt from ceilings; not logged as Fail)
failures > 0, signatures shrinking  →  TIME       (more budget)
failures > 0, signatures recurring  →  SPEC       (counts toward restart intensity)
```

The contract row is genuinely deterministic — JUnit XML's `<error>` vs `<failure>`
distinction, which nearly every runner emits. The remaining time/spec split is still a
heuristic and should be labeled as one.

### 2.5 Ledger

**Append-only event log. Source of truth for everything execution-shaped.**

Per D2 this is the execution half of the hybrid: planning docs stay hand-authored
markdown, everything the loop *does* becomes events.

Event shape, one line per event:

```
{ts, run_id, feature, task, round, actor, action, outcome, rung, tokens, wall_ms, diag}
```

Lives sandbox-side on the Linux filesystem — fast, append-only, no commit per write.
Flushed across to the vault at feature boundaries and on size threshold, same
enqueue-mechanically / drain-on-cadence pattern the fold-queue already uses.

**What this one component dissolves:**

| Old problem | Resolution |
|---|---|
| Commit-per-write floods git history | Ledger appends; projections snapshot periodically |
| Per-round Markov tuples die on sandbox reset | Ledger is flushed across the boundary by construction |
| Fold-queue drain semantics | Projections rebuild from the ledger; drain is a rebuild |
| Transition corpus needs its own store | It's a projection of the ledger |
| `task-type-log.md` rolling averages | Projection |
| Mission Control needs a data source | Projection — read-only structurally, not by rule |
| No replay after a bad run | Replay the ledger |

Per D5 the ledger, working tree, and vault all sit on one filesystem inside the
environment. Flushing to the vault is a local write, not a cross-boundary sync — so the
flush cadence is a git-history question (don't commit per round), not a performance one.

### 2.6 Expenditure model — what this section changes

`Budget-Re-Test.md` estimates spend on the **success path**: three model-calling roles,
Team Lead's model layer firing less often per feature after the simplifications. That
accounting is correct as far as it goes, and nothing in Structure v2 adds a model call to
it. The contract block is authored inside Intake's existing turn; the conformance check,
three-way diagnosis, ledger, rung ladder, and mutation testing are all mechanical.

**The gap: the note has no line for failure-path burn.** In a system whose ceilings are
2 escalations per task, 2 reworks per feature, and 3 occurrences before a plan discard,
the dominant cost is not how often Team Lead plans — it's how often the loop fails and
retries. Each escalation is a full Verifier + Generator round trip. Each plan discard is
a complete re-Intake plus re-specification of every feature, plausibly 5–15× a feature's
normal build cost.

So the simplifications Budget-Re-Test measures (Do Not review, audit judgment half,
trust tiers, startup branch) are real but small, while the failure modes it doesn't
measure are large. **One spurious plan discard on the first app costs more than every
simplification in that note saves.**

Structure v2 is therefore net token-negative against the current design, for two
reasons, both on the failure path:

| Change | Failure-path effect |
|---|---|
| Contract layer + conformance check | Removes the escalation-per-interface-element burn entirely — the single largest avoidable cost in the first build |
| Three-way diagnosis | Prevents plan discards triggered by naming mismatches, which the reset loop cannot converge on anyway |

**One honest cost that is not tokens:** mutation testing runs the suite once per mutant,
which can be hundreds of executions. Zero inference, real wall-clock. That's why it sits
at rung 5 and runs at feature boundaries rather than per round — but it should not be
described as free.

Recommended addition to `Budget-Re-Test.md`: a failure-path row alongside the success-path
estimate — expected escalations per feature, cost per escalation, cost per rework, cost
per discard. The burn report already produces the actuals; the note currently has nothing
for them to be checked against.

---

## 3. L2 — Planning Plane

Team Lead's model layer, split by function. Outside the sandbox; never watches the loop
live; reads execution only through the ledger and projections.

| Component | Owns | Fires |
|---|---|---|
| **Intake** | `/grill-me`, features list, Do Not lists, **interface contracts** | Once per app, before anything builds |
| **Planner** | `project-plan.md`, feature boundaries, contract amendments | At authorship; on Feature-level restart |
| **Curator** | `guidelines.md`, skill library, `style-reference/` promotion | On drain cadence |

**Generative only. Never grades, never scores, never diagnoses.** Unchanged from the
vault, and the split makes it enforceable — none of these three has an input that would
let it grade.

### 3.1 Contract-first + conformance (D3)

Per feature, `spec.md` carries a Contract block: module path · exported symbols ·
signatures with types · raised error types · side-effect surface · stability marker.

**The conformance check is what D3 adds over plain contract-first.** Ordering:

```
1. Planner authors contract          (Intake, frozen at features-list approval)
2. Verifier writes tests             (test-first ordering, already required)
3. ► Supervisor checks tests conform to contract  ◄  ── new gate, mechanical
4. Generator builds                  (sees contract + spec, never tests)
5. Grader runs
```

Step 3 catches drift on the *verifier* side, which plain contract-first misses. It's a
static check — parse the tests' imports and call signatures, compare against the
contract — no model, no execution.

The side-effect line matters more than it looks: Codex's non-functional tests currently
have no way to know what the implementation is *allowed* to touch, so it would have to
guess. That's the same contract gap in a second place.

**Optionally**, the supervisor generates a signature-only stub from the contract. That
stub — names and types, no bodies, never touched by the Generator — is the only
implementation-shaped artifact the Verifier may read. It is not a visibility violation:
`Eyes-On-Your-Own-Plate.md` forbids reading the Generator's *logic*, and a stub
generated from a Planner-authored contract carries none.

---

## 4. L3 — Data Plane, and the adversarial model (D4)

Generator (builder + attached context) and Verifier (test author), inside the sandbox,
untrusted, jailed to `impl/` and `tests/` respectively.

### 4.1 The objective

```
minimize    cost-to-outcome  (tokens + turns, counted only on rounds ending in Pass)
subject to  passing the Verifier at the current rung
```

An objective plus a constraint, not two competing objectives. The Verifier defines a
feasible region; the optimizer works inside it; adaptation shrinks it over time.

**Why this is safe where pass-rate maximization was not.** There is no pass-rate being
maximized, so there is nothing to hack. Passing is a constraint. Cost is orthogonal to
the grade — you cannot lower token count by writing test-shaped code. And the degenerate
optimum of cost minimization (give up immediately, spend nothing) is closed by counting
cost only on rounds that reached Pass.

### 4.2 The standards ratchet

Adaptive difficulty, with difficulty **not** a free parameter the Verifier invents. It
advances along a fixed ladder of published, machine-checkable standards.

| Rung | Correctness | Non-functional | Tooling |
|---|---|---|---|
| 1 | Spec happy path | Spec's stated budgets | test runner |
| 2 | Spec-named edge cases | Complexity thresholds | radon · lizard |
| 3 | Property-based invariants | Coupling + dependency direction | Hypothesis · import-linter |
| 4 | Metamorphic relations | Security baseline | Semgrep · Bandit · pip-audit |
| 5 | Mutation score ≥ threshold | OWASP ASVS L1 → L2 | mutmut · Stryker |

Properties this buys: **bounded** (finite ladder) · **non-arbitrary** (each rung is an
external standard) · **auditable** (you can point at the rung) · **monotone** (never
regresses) · **cheap** (a config table, not code).

**Advancement is mechanical:** clear rung *k* on N consecutive rounds with cost at or
below the running best → advance to *k+1*. No model votes on difficulty.

### 4.3 Mutation testing grades the Verifier

The one genuinely missing piece in the current design: **nothing grades the
discriminator.** The Verifier writes tests and nothing checks whether they're any
good. Naming the role rather than the model here is deliberate: the gap is a
property of the position, not of whichever CLI currently occupies it.

Mutation testing injects small faults into the implementation and measures what fraction
the suite catches. It is tooling-based, model-free, and run by the supervisor — so it
leaks nothing to the Verifier. Mutation score becomes the Verifier's own quality metric
and the natural top rung, because it's the only rung that grades the grader.

This closes the last self-grading gap in the system.

### 4.5 The Standards Classifier as second discriminator (D6/D7)

**Two constraints, two independent ratchets:**

```
minimize    cost-to-outcome
subject to  Spec Classifier passes at rung S
       and  Standards Classifier passes at rung T
```

S and T advance independently. This makes first-class the distinction
`Quality-Rubric.md` already identified but could only use diagnostically — *Spec fails /
Standards clean* means behavior is wrong and code is fine; *Standards fails / Spec clean*
means it does the right thing badly. Two separate rungs turn that into part of the
learning signal rather than a note in a report.

**Standards ladder (rung T):**

| T | Gate | Tooling |
|---|---|---|
| 1 | Lint + format clean | ruff · black |
| 2 | Complexity thresholds | radon · lizard |
| 3 | Coupling + dependency direction | import-linter · deptry |
| 4 | Security baseline | Semgrep · Bandit · pip-audit |
| 5 | OWASP ASVS L1 → L2 · API stability | — |

### 4.6 The visibility asymmetry — and why it repairs the feedback loop

The two classifiers get **opposite disclosure rules**, and the reason is a real property
difference rather than a policy preference:

- **Spec output is gameable.** A test asserts *behavior*, and behavior can be
  special-cased to satisfy one assertion. Hence: one failed case at a time, retired on
  disclosure, retry judged against a test never seen.
- **Standards output is not gameable.** A scanner measures *a property of the code
  itself*. The only way to change the measurement is to change the property — you cannot
  fake a cyclomatic complexity of 8. Hence: full findings, every round, no retirement.

**This substantially repairs the problem flagged in `PROJECT_PLAN.md` §4.6.** The
Generator was blind between spec verdicts — no test writes, no suite reads, so the
tightest loop in agentic coding (write → run → observe → fix) was deleted by
construction. It now has a real, immediate, iterative signal every round. It just isn't
the spec signal, which is exactly the signal that had to stay hidden.

Consequences: the scratch-test proposal becomes a convenience rather than load-bearing,
and standards defects get fixed without burning a Verifier round trip — a direct
failure-path saving on top of the zero inference cost.

**Known evasions, which must be blocked rather than assumed away.** "Not gameable" is
true of the measurements, not of the tooling around them:

| Evasion | Block |
|---|---|
| Suppression directives — `# noqa`, `# nosec`, `# type: ignore`, `eslint-disable` | Monitor-level deny on introducing them; `do-not-global.md` entry |
| Fragmenting functions to lower per-function complexity | Caught by the coupling check — see below |
| Inlining everything to lower coupling | Caught by the complexity check |
| Config edits to loosen thresholds | Thresholds live in the Policy Store (L1), outside every agent's jail |

**The dimensions guard each other, which is why the rubric was right to be four and not
one.** Lowering complexity by fragmenting raises coupling; lowering coupling by inlining
raises complexity. Neither can be optimized into the ground without the other catching
it. A single merged "code quality" score would have no such property.

### 4.7 What the second classifier deletes

Two duplications in the current vault resolve on their own:

- **Codex's feature-level modularity tests.** `Feature-Layer.md` has Codex authoring
  coupling/dependency-direction tests; `Quality-Rubric.md` puts Modularity under the
  Standards axis. Same check, two owners. It belongs wholly to the Standards Classifier
  as a fitness function — deleting a model-authored artifact and shrinking the Verifier's
  job.
- **Team Lead's "deeper, holistic" app-level modularity pass.** `Feature-Layer.md` frames
  this as a different depth of the same check. It's the same classifier at app scope, not
  a second mechanism.

### 4.8 What the transition model learns

State carries both rungs: **(tool/action, agent, outcome, rung_S, rung_T) → next action**.

The model learns which action sequences satisfy both constraints most cheaply *at a given
difficulty pair*. Tagging by rung means you can see whether learned policy transfers
across difficulty levels — which is itself the interesting result, and it's free.

Two rungs rather than one also separates the two learnable competencies: which action
sequences produce correct behavior, and which produce well-built code. Those are
different skills and there is no reason to assume a policy good at one is good at the
other.

**Contract-diagnosed rounds are excluded from the corpus.** They emit outcomes causally
unrelated to the action taken, and early in a build they would be most of the Fail
outcomes. This is why the three-way diagnosis is a data-quality prerequisite, not just
an escalation fix.

---

## 5. L4 — Projections

Derived views, rebuilt from the ledger. Read-only *by construction* — there is no write
path to a projection, which is stronger than Mission Control's current "read-only by
rule."

`guidelines.md` · `task-type-log.md` · burn reports · Mission Control · herdr sidebar
state · the transition model.

Planning docs (`project-plan.md`, `spec.md`, `features-list.md`) are **not** projections
under D2 — they stay hand-authored markdown, Planner-owned, Obsidian-editable.

---

## 6. Migration map — every vault concept, forward

| Vault concept | Structure v2 | Note |
|---|---|---|
| Team Lead hardcoded layer | L1 Reference Monitor + Supervisor + Grader | Split; sits inside/alongside sandbox |
| Team Lead model layer | L2 Intake + Planner + Curator | Split by function |
| Codex | L3 Generator | **Swapped 2026-08-25** — was Verifier |
| Claude Code | L3 Verifier | **Swapped 2026-08-25** — was Generator; also ratchets rungs |
| Hermes | Attached context on Generator | **Not a component** |
| herdr | L4 projection | Was filed under Roles |
| Vault deep storage | L1 Policy Store + L4 projections | Split by whether it's policy or derived |
| fold-queue.md | L1 Ledger | Drain becomes projection rebuild |
| run-log.md | L1 Ledger | Events, not prose |
| task-type-log.md | L4 projection | Derived |
| Quality Rubric | L1 Grader | Extended with the ladder |
| Escalation Flow | L1 Supervisor | Restart intensity |
| Eyes-On-Your-Own-Plate | Cross-cutting invariant | Property of the decomposition, not a rule |
| Skill Mastery | L1 Policy Store + Monitor | Allowlist is policy; check is mechanism |
| Deploy-Merge Gate | L1 Supervisor + Grader | Rollback = existing snapshot mechanism |
| Plan Self-Audit | L1 Grader (mechanical half) + L2 Curator (judgment half) | Split matches where each belongs |
| Sandbox | L3 container | Now also the enforcement boundary |
| LangGraph | Deferred — adapter interface only | Adopt when there's real routing |
| Analogy | Tool bound to Generator | Unchanged; socket into container |

## 7. What gets deleted

Directly serving "reduce loop engineering" — these stop being things you write:

- Bespoke error-surface-shrinking heuristic → runner `error`/`failure` + rung state
- Custom hang detection → Supervisor restart intensity
- Hand-rolled coupling checks → import-linter / deptry
- Hand-rolled complexity checks → radon / lizard
- Hand-rolled security checks → Semgrep / Bandit / pip-audit
- Codex-authored modularity tests → architecture fitness functions (config)
- Fold-queue drain logic → projection rebuild
- Three ceiling counters → one restart-intensity rule
- Hermes → attached context
- Mission Control read-only enforcement → structural

---

## 8. Revised phases

| Phase | Was | Now |
|---|---|---|
| 0 | Decisions + spikes | + confirm JUnit XML emission and per-run token counts from both CLIs |
| 1 | Vault + Intake | + Contract block in `spec.md`; model-adapter interface (not LangGraph) |
| 2 | Interception point | **Container mounts required**, not deferred. + Policy Store split |
| 3 | Manual single feature | + Ledger, three-way diagnosis, conformance check, rung 1–2 only |
| 4 | Autonomy | Supervisor as restart tree; rungs 3–5; mutation testing |
| 5 | Learning | Projections; transition model (passive) |
| 6 | Visibility | Mission Control + herdr as projections — mostly free now |
| 7 | First app | **Passive instrumentation only**; active feedback deferred |
| 8 | Hardening | Skills, ASVS L2, LangGraph if routing has arrived |

Net timeline effect: roughly **+4 days** (contract, conformance check, ledger) against
roughly **−1.5 weeks** (LangGraph deferred, first app narrowed, four hand-rolled checks
replaced by existing tools, three counters collapsed to one). Phase 3 still lands around
week 6–7 and is more likely to succeed on first attempt.

---

## 9. Still open

1. **Ladder calibration** — how many consecutive clean rounds trigger advancement, and
   the mutation-score threshold at rung 5. Guessable now, measurable after Phase 3.
2. **Rung reset on new feature** — does each feature start at rung 1, or does the app
   carry a floor? Leaning floor, since dropping to rung 1 on every feature wastes the
   ratchet.
3. **Whether the Verifier sees its own rung.** It must, to write to it. But that means
   one agent knows one cap value, which is a narrow, deliberate exception to
   `Anti-Sweating-Design.md` and should be recorded as such.
4. **Rollback** — proposed as reuse of the sandbox snapshot mechanism; not yet confirmed.
