---
project: multi_Model
document_type: project-plan
status: draft-for-review
version: 0.1
date: 2026-08-08
source: multi_Model.md
---

# multi_Model — Architecture Reality, Build Plan, Timeline

> This is an assessment and staged build plan derived from `multi_Model.md`. Where I
> disagree with the source spec, I say so and say why. Where a claim in the spec is
> not currently implementable as written, it's listed in §4 with a concrete
> resolution rather than dropped.

---

## 1. What this actually is

Strip the role names away and multi_Model is **a job supervisor with a policy engine
and three model-backed workers.**

- One deterministic control process (the "hardcoded layer") that owns the filesystem,
  the git history, the process lifecycle, the caps, and the scoring.
- Three processes that call a model: a planner (Team Lead's model layer), a
  test-author (Codex), a builder (Claude Code).
- A markdown+git store as the only shared memory between them.
- Human approval gates at three fixed points: features list, test plan, escalation.

The intellectual content of the spec is not the roles. It's **two constraints applied
consistently**:

1. **No agent grades its own output.** Generation and scoring are in different
   processes, and scoring is tooling, not a model.
2. **No agent can see the thing it's judged against.** The builder never sees the
   test; the tester never sees the implementation; neither sees the budget.

Everything else in the document — Hermes, herdr, Mission Control, skill tiers, the
fold-in queue — is supporting machinery for those two constraints. That ranking
should drive the build order, and currently doesn't.

---

## 2. Structural breakdown — what each subsystem actually costs

The spec repeatedly describes the hardcoded layer as "deterministic, costs no
inference," which is true and also obscures that **it is roughly 80% of the
engineering**. "Hardcoded" reads like a config file. It isn't.

| Subsystem (spec name) | What it actually is | Real build cost | Load-bearing? |
|---|---|---|---|
| Project-scope confinement + write-jail split | Per-agent filesystem ACL + tool-call interception | **High** — this is the hard one | **Yes — critical** |
| Sole vault writer / one-way inheritance | Commit gateway; every write routed through one process | Medium | Yes |
| Quality Rubric (4 dimensions, 2 axes) | Test runner + static analysis + coupling check + security scanner, all wired to a fixed scale | Medium (mostly integration, not invention) | Yes |
| Escalation flow + soft caps + invisible buffer | State machine + token/wallclock accounting per task | Medium | Yes |
| Hang vs. spec-problem diagnosis | Heuristic over failure signatures — **not deterministic**, see §4.4 | Medium | Yes, but overclaimed |
| `/grill-me` Intake | A prompt + a structured output schema + an approval CLI | **Low** | Yes — highest value/effort ratio |
| Vault (Obsidian, git-backed) | A directory, a schema, and atomic writes | Low | Yes |
| Estimation / `task-type-log.md` | Append-only log + rolling average + outlier flag | Low | No (nice-to-have) |
| Fold-in queue | Append-only file + a drain step | Low | No |
| Plan Self-Audit | Mechanical half: ~8 assertions over `features-list.md`. Judgment half: one model call | Low | No |
| Mission Control | A read of files that already exist | Low | No |
| herdr panes | tmux + a status file per pane | Low | No |
| Hermes | As specified: a directory with a flush policy. See §4.5 | Low | **Recommend cutting as a role** |
| Skill Mastery / MCP trust tiers | An allowlist file + a check at the same interception point as the jail | Low (correctly deferred) | No |

**Read of that table:** two things are hard (the jail, the rubric wiring), two are
medium-and-fiddly (escalation state machine, diagnosis heuristic), and the rest is a
week or two of plumbing that the spec spends most of its length on.

---

## 3. The architecture as it must actually be built

The spec describes the enforcement mechanisms as separate features — write-jail,
skill allowlist, invocation caps, invocation log, tool grants. **They are all the same
mechanism.** Every one of them is a decision made at the moment an agent tries to do
something. Build one interception point and all five fall out of it:

```
                    ┌──────────────────────────────────────────┐
   agent process    │        SUPERVISOR (hardcoded layer)      │
   (model call)     │                                          │
        │           │  ┌────────────────────────────────────┐  │
        │  tool     │  │       INTERCEPTION POINT           │  │
        ├──────────►│  │  · is this path inside your jail?  │  │
        │  call     │  │  · impl file or test file?         │  │
        │           │  │  · is this tool/skill in library?  │  │
        │           │  │  · under per-skill invocation cap? │  │
        │           │  │  · log it (tokens, time, skill)    │  │
        │◄──────────┤  └────────────────────────────────────┘  │
        │  allow/   │            │                             │
        │  deny     │            ▼                             │
                    │     git commit gateway ──► vault         │
                    │            │                             │
                    │            ▼                             │
                    │   caps accounting ──► escalation SM      │
                    └──────────────────────────────────────────┘
```

**Concretely, this is buildable today with things that already exist:**

- **Layer 1 — tool interception.** Claude Code `PreToolUse` hooks can deny a tool call
  before it executes; `settings.json` permission rules can deny by path glob. The
  Claude Agent SDK gives a programmatic permission callback for the same purpose.
  Codex CLI has its own sandbox/approval configuration. This layer is fast, gives the
  agent an immediate refusal it can react to, and is where the log/caps live.
- **Layer 2 — the actual boundary.** A per-agent filesystem MCP server rooted at that
  agent's own feature directory, with everything else mounted read-only. *You already
  have a working prototype of this in front of you*: the connector I'm reading through
  is a filesystem server with an allowed-directories list, and it refuses everything
  outside it. Per-agent instances of that same pattern **are** project-scope
  confinement.
- **Layer 3 — only if you want the spec's literal "physically cannot" claim.**
  Container per agent, bind-mount its feature dir read-write, the rest read-only. This
  is the only version that survives an agent with shell access (see §4.1).

**Recommendation:** build Layer 1 + Layer 2 for v1. Layer 3 when you move off the
single VM. Layer 1 alone is not sufficient and should not be shipped alone.

---

## 4. Load-bearing problems, ranked

These are ordered by how much damage they do if unaddressed. The first three will
each independently stop the first build.

### 4.1 — The write-jail leaks through the shell

**Problem.** The spec's jail is described in terms of files an agent "can write." But
both builder agents have shell access. A jail that filters `Write`/`Edit` tool calls is
bypassed by `sh -c 'cat > foo'` — not maliciously, just because a model reaches for
the shell when a file edit gets awkward. The spec's strongest claim ("physically can't,
not chooses not to") is false for any prompt- or tool-name-based implementation.

**Resolution.** One of:
- (a) Remove `Bash` from the builder agents' toolsets entirely, and give the supervisor
  a narrow set of approved commands (run build, run linter) it executes on their
  behalf. Strong, and constrains the builder more than the spec intends.
- (b) Proxy the shell: every command is parsed and path-checked before execution.
  Fragile — shell quoting/expansion makes this a losing arms race.
- (c) OS-level mounts (Layer 3 above). The command runs, and the write fails at the
  kernel. This is the only version that actually matches the spec's language.

**Recommend (a) for v1, (c) at the container migration.** (b) is a trap.

### 4.2 — Nothing in the spec says how Codex's tests bind to Claude Code's code

**Problem.** Codex writes tests black-box against `spec.md` and "does not open Claude
Code's source." But a test must `import` something. It needs module paths, function
names, signatures, and types. If those aren't fixed in advance, Codex guesses them and
every test fails on `ImportError` regardless of whether the implementation is correct.
The spec never resolves this and it is a hard blocker on the first feature.

**Resolution.** `spec.md` must carry an **interface contract** per feature — exact
module paths, exported names, signatures, and types — authored by Team Lead at
planning time and frozen before either agent starts. Optionally, the supervisor
mechanically generates a signature-only stub from that contract, and *that stub* is the
only thing Codex may read. This preserves black-box testing (no bodies, no logic) while
making the tests bind.

**Consequence for the plan:** Team Lead's planning job is bigger than the spec implies.
It's not "draw feature boundaries," it's "author an API contract." Budget for it.

### 4.3 — Interface mismatch will be the dominant failure mode, and it will be misdiagnosed

**Problem.** Two agents build against one document without seeing each other. Any
ambiguity in that document produces a failure that *looks* like a spec problem to the
diagnosis check — because it is one. But the reset machinery reads repeated
spec-problems as "the plan is wrong," and will discard `project-plan.md` and restart
Intake over what is actually **contract imprecision in a single feature**. You'll burn
a full re-plan on a missing type annotation.

**Resolution.** Split the diagnosis into three outcomes instead of two:
- *time problem* → more budget (unchanged)
- **contract problem** → the interface contract was ambiguous. Team Lead amends the
  contract only. Does **not** count toward the reset ceiling.
- *spec problem* → behavioral requirements are wrong. Counts toward the ceiling.

Contract problems are mechanically distinguishable: import errors, signature
mismatches, type errors at the boundary, and tests failing before reaching any
assertion. That's a real check, not a judgment call.

### 4.4 — "Mechanical error-surface-shrinking check" is a heuristic wearing a lab coat

**Problem.** The spec places hang-vs-spec-problem diagnosis in the hardcoded layer and
explicitly calls it "never a model judgment call." But *shrinking error surface* has no
deterministic definition. Failing-test count stays flat while one blocking bug is fixed;
it shrinks while an agent special-cases assertions. Whatever you implement here is a
heuristic, and the whole escalation and reset system hangs off its output.

**Resolution.** Build it as an explicit composite score, and label it a heuristic in
the docs so it isn't trusted like the rubric is:
- distinct failure signatures (stack trace + assertion identity), deduped — falling is
  progress
- whether the *same* signature recurs across attempts — recurring is not progress
- diff size between attempts — near-zero diff with same failure is a hang
- whether any previously-failing signature newly passes — strongest positive signal

Tune the weights against the first real app rather than guessing them now.

### 4.5 — Hermes is not a component

**Problem.** Hermes "holds working state so Claude Code doesn't carry it" and "flushes
to the vault on every successful iteration." If Hermes holds context without calling a
model, it is a file. If it decides what to hold or summarizes, it calls a model — which
contradicts the spec's own "only three roles ever call a model" and its cost model.

**Resolution.** Cut Hermes as a named role in v1. Implement it as `scratch/` inside
each feature directory plus a flush step in the supervisor. If a summarization step
later proves necessary, reintroduce it as a fourth model-calling role with its own line
in the burn report — honestly accounted for, not free.

This removes an entire component from the diagram at zero capability cost.

### 4.6 — The builder has no fast feedback loop, and that is expensive

**Problem.** Claude Code cannot write test files (write-jail), cannot see the test suite
(visibility rule), and therefore **cannot run any test against its own work**. It writes
to spec, hands off, and waits for a verdict. This deletes the tightest and most
productive loop in agentic coding — write, run, observe, fix — and replaces it with a
loop that costs a full Codex round-trip per iteration. Expect slower convergence and
higher total token spend than a conventional agent loop, on purpose.

**Resolution that preserves the principle.** Let Claude Code write and run *its own
throwaway tests* in `features/<name>/scratch/`, which:
- is inside its jail (it can write there),
- is never read by Codex and never part of grading,
- is deleted by the supervisor at handoff.

The anti-gaming property comes from *the grading surface being unseen*, not from the
builder being unable to test at all. This change keeps the property and recovers the
loop. **I'd treat this as a required change, not an option.**

### 4.7 — No app-level budget ceiling

**Problem.** The ceilings compose badly. 2 escalations per task × N tasks per feature ×
2 resets per feature × 3 occurrences before the plan is discarded. A bad plan can spend
an enormous amount and then throw all of it away. The burn report makes this *visible*
but nothing *stops* it. Mission Control is explicitly read-only and cannot pause.

**Resolution.** One app-level hard ceiling — total tokens or wall-clock — that halts the
run and hands back to you, independent of every per-task cap. It's ten lines of code
and it's the difference between "expensive" and "unbounded."

### 4.8 — Two vendors is an integration cost paid for a property you get elsewhere

**Observation, not a blocker.** Codex-as-tester and Claude-Code-as-builder means two
CLIs, two auth paths, two output formats, two sandbox models, two failure modes. The
independence the spec wants comes from **information asymmetry and write-jails**, not
from the models having different corporate parents. Two isolated instances of the same
model with different system prompts and no shared context get you the same anti-gaming
guarantee at half the integration cost.

**Recommendation.** Keep the *structural* separation as designed; make the *vendor*
assignment a config value. Build against one vendor first, prove the loop, then swap the
tester and see if results change. That swap is itself the experiment that tells you
whether cross-vendor independence is worth its cost.

### 4.9 — Cold start: most of the vault is empty on day one

The design assumes vault content that does not exist:

| Depends on | State today | Effect |
|---|---|---|
| `/repos/` scan for tech-stack proposals | Directory doesn't exist | Intake proposes stack from your input only |
| `style-reference/internal/` | Empty (nothing has passed the gate) | Style guidance is `baseline.md` + external only, for several apps |
| `task-type-log.md` | Empty | Estimation is heuristic-only; caps are guesses; the invisible buffer is a guess about a guess |
| `do-not-global.md` | Doesn't exist | The Do Not narrowing diff has nothing to narrow against |
| `skills/manifest.md` | Doesn't exist | Correctly deferred by the spec |

**Not a flaw** — but it means the first two or three apps run with the learning
machinery inert, and the first app's caps will be badly calibrated. Plan for the first
app to escalate more than it should and treat those escalations as data collection
rather than as evidence the design is wrong.

---

## 5. Design changes recommended before any code

Consolidated from §4, in priority order:

1. **Interface contract in `spec.md`**, frozen before Codex or Claude Code start. (§4.2)
2. **Builder scratch tests**, jailed and deleted at handoff. (§4.6)
3. **Three-way diagnosis** — time / contract / spec — with only spec-problems counting
   toward reset ceilings. (§4.3)
4. **App-level hard budget ceiling** that halts. (§4.7)
5. **Cut Hermes** as a role; it's a directory and a flush step. (§4.5)
6. **`Bash` removed from builder toolsets** in v1; supervisor executes approved commands
   on their behalf. (§4.1)
7. **Vendor assignment becomes config**, not architecture. (§4.8)
8. **Relabel the diagnosis check as a heuristic** in the docs so it isn't trusted at the
   same level as the tooling rubric. (§4.4)

---

## 6. Build sequence

Nine phases. The ordering principle: **each phase must produce something usable even if
you stop there.** The spec's own ordering (build the whole system, then run an app)
gives you nothing until the end.

### Phase 0 — Decisions and spikes
**~3–5 days.** Resolve what could invalidate the architecture.

- [ ] Answer the open decisions in §9.
- [ ] Spike the write-jail: per-agent scoped filesystem MCP server + `PreToolUse` deny.
      Verify a denied write is actually denied, including via shell.
- [ ] Spike Codex CLI and Claude Code running headless/non-interactive under a parent
      process, with parseable output and captured token counts.
- [ ] Confirm token accounting is retrievable per run for both agents. **If it isn't,
      every cap in this design is unenforceable** — find this out now.
- [ ] Decide vendor split (§4.8) and whether v1 is one vendor or two.

**Exit:** a denied write is provably denied through both the tool path and the shell
path; both agents run headless with retrievable token counts.

### Phase 1 — Vault + Intake (`/grill-me`)
**~1–1.5 weeks.** The highest value-per-hour work in the project.

- [ ] Vault directory scaffold and frontmatter schemas for `spec.md`,
      `features-list.md`, `project-plan.md`, `guidelines.md`, `test-plan.md`.
- [ ] Atomic markdown writes, deterministic filenames, one git commit per logical event.
- [ ] `/grill-me` as a skill: one question per turn, assumptions stated, features built
      incrementally with `proposed`/`approved`/`rejected` status.
- [ ] Per-feature output: functional reqs, non-functional reqs, Do Not list, four-element
      task frame (Goal/Context/Constraints/Done-when), **and the interface contract (§4.2)**.
- [ ] Mechanical half of the Plan Self-Audit — assertions over `features-list.md`.

**Exit:** you can run `/grill-me` on the Markov engine idea and get an approved,
schema-valid `features-list.md` + `spec.md` with interface contracts. **This is useful
on its own, with zero orchestration built.**

### Phase 2 — The interception point
**~1.5–2 weeks.** The one genuinely hard piece.

- [ ] Per-agent scoped filesystem access; jail per feature directory.
- [ ] Impl/test file-type split inside the jail.
- [ ] Read-only enforcement on deep storage and planning docs; commit gateway for
      Team-Lead-only writes.
- [ ] Tool/skill allowlist check at the same point.
- [ ] Invocation log + token/time accounting at the same point.
- [ ] `.aiignore` equivalent excluding secrets from all agent access.
- [ ] Negative tests: every one of the above, attempted and refused, including via shell.

**Exit:** an agent cannot write outside its jail, cannot write the wrong file type,
cannot call an unlisted tool, and every attempt is logged. Proven by tests, not by
inspection.

### Phase 3 — Human-in-the-loop single feature
**~2 weeks.** You are the orchestrator. No autonomy yet.

- [ ] Manually invoke Codex against a spec → tests committed to vault.
- [ ] Manually invoke Claude Code against the same spec → implementation.
- [ ] Supervisor runs the Quality Rubric: test suite (spec axis) and static analysis /
      coupling / security scanners (standards axis), in parallel, fixed scale.
- [ ] Failure path: specific failed case + diagnosis handed back, that test retired, new
      test written.
- [ ] Builder scratch-test directory with flush-at-handoff (§4.6).

**Exit:** one real feature of the Markov engine goes spec → tests → build → graded →
pass, with you pressing the buttons. **This is the moment you learn whether the core
idea works.** Everything after this is automation of a loop you've now seen run.

### Phase 4 — Autonomy
**~2–3 weeks.**

- [ ] Escalation state machine: soft caps, invisible buffer, mechanical trigger off
      test result.
- [ ] Three-way diagnosis (§4.3), built as the composite heuristic in §4.4.
- [ ] Escalation presented to you with ask + diagnosis; approve/refuse; 2-escalation
      hard ceiling.
- [ ] Team Lead reset: fresh context, handed the failure record. 2-reset ceiling.
      Cross-feature counter as well as per-feature.
- [ ] 3rd occurrence → discard `project-plan.md`, restart Intake.
- [ ] **App-level hard budget ceiling that halts (§4.7).**
- [ ] First-failure patch / second-failure full rebuild.

**Exit:** a full feature completes unattended, and a deliberately broken spec correctly
triggers escalation → reset → discard without you intervening.

### Phase 5 — Learning and bookkeeping
**~1 week.**

- [ ] `task-type-log.md`: rolling average, outlier flagging at ~2x.
- [ ] Heuristic → historical estimation switchover.
- [ ] `fold-queue.md`: mechanical append, Team Lead drains on its own cadence,
      escalations/resets jump the queue.
- [ ] Project-level burn report.
- [ ] `internal/` style-reference gate — only full-rubric-clean code enters.

**Exit:** the second app's estimates come from the first app's data.

### Phase 6 — Visibility
**~1–1.5 weeks.** Deliberately late. None of this changes what the system can do.

- [ ] herdr panes per agent with blocked/working/done/idle state.
- [ ] Mission Control read-only dashboard over existing files.
- [ ] One-click launcher with hook-based propulsion (no resume-vs-fresh branch).
- [ ] Detached session under a multiplexer; notify hook on existing gate events only.

**Exit:** you can close the terminal, walk away, and get pinged only at real gates.

### Phase 7 — First real app end-to-end
**~2 weeks, overlapping Phases 4–6.** The Markov-chain autocompletion engine.

- [ ] Full build through the system, start to finish.
- [ ] Burn report checked against the spec's Budget Re-Test hypothesis.
- [ ] Cap calibration from measured data.
- [ ] Post-mortem: which escalations were real vs. artifacts of the harness.

**Exit:** a working autocompletion engine *and* a measured answer to "does this system
cost less than doing it directly." That second question is the real deliverable.

### Phase 8 — Hardening and skills
**~1–2 weeks.**

- [ ] Sandbox reset/snapshot between app builds.
- [ ] Skill library, `manifest.md`, trust tiers (activated only if an external skill is
      actually adopted), per-skill invocation caps and log.
- [ ] Adopt `/tdd`, `/diagnosing-bugs`, Context7 if they earn their place after Phase 7.
- [ ] Judgment half of the Plan Self-Audit, labeled as opinion.

---

## 7. Timeline

**Assumption: one person, focused, competent, working on this as the primary project.**
Halve the throughput for evenings-and-weekends and these become months. These are
planning ranges, not commitments — Phase 0 exists to replace them with measurements.

| Phase | Duration | Cumulative | Usable output at this point |
|---|---|---|---|
| 0 — Decisions & spikes | 3–5 d | ~1 wk | Go/no-go on the jail and on token accounting |
| 1 — Vault + Intake | 1–1.5 wk | ~2.5 wk | **`/grill-me` producing real specs** |
| 2 — Interception point | 1.5–2 wk | ~4.5 wk | Enforced agent boundaries |
| 3 — Manual single feature | 2 wk | ~6.5 wk | **One feature built and graded by the system** |
| 4 — Autonomy | 2–3 wk | ~9.5 wk | Unattended feature builds |
| 5 — Learning/bookkeeping | 1 wk | ~10.5 wk | Historical estimation, burn reports |
| 6 — Visibility | 1–1.5 wk | ~12 wk | Detached, low-touch operation |
| 7 — First real app | 2 wk (overlaps 4–6) | ~13 wk | Markov engine + cost verdict |
| 8 — Hardening & skills | 1–2 wk | **~14 wk** | v1 |

**~14 weeks to the full system as specified.**

**The number that actually matters is ~6.5 weeks — the end of Phase 3.** That's where
you find out whether the central bet (spec-only builder, black-box tester, tooling-only
grading) produces working software. Everything from Phase 4 onward is automation of a
loop that either works or doesn't by then.

**If you want the cheapest honest test of the idea: build Phases 0–3 and stop.** ~6.5
weeks, roughly 25% of the total effort, and it answers the only question that can
invalidate the design. Phases 4–8 are worth building *because* Phase 3 was slow and
manual — but only if Phase 3 worked.

---

## 8. Repository and vault structure

Two trees, deliberately separate. The spec conflates them, and it shouldn't — the vault
is data the agents read and write under policy; the harness is code that enforces the
policy. Mixing them means the system can edit its own supervisor.

```
GAN_ecc/
  multi_Model.md              ← the operating spec (source of truth for design)
  PROJECT_PLAN.md             ← this document
  harness/                    ← the system itself. NO agent has write access here.
    supervisor/
      jail.*                  ← path + file-type enforcement
      intercept.*             ← the single interception point (§3)
      caps.*                  ← token/time accounting, invisible buffer
      escalation.*            ← state machine, 3-way diagnosis
      rubric.*                ← spec axis + standards axis runners
      commit.*                ← git gateway, sole-writer enforcement
      reset.*                 ← snapshot/restore between builds
    agents/
      team-lead/              ← prompts, schemas, /grill-me
      codex/                  ← tester invocation + output parsing
      builder/                ← builder invocation + output parsing
    config/
      vendors.yaml            ← §4.8 — which model plays which role
      caps.yaml               ← defaults until task-type-log.md has data
      allowlist.yaml          ← tools/skills
    tests/                    ← negative tests for the jail. The most important
                                tests in the project.

  project-vault/              ← Obsidian opens this. Agents read/write under policy.
    runtimes/
      task-type-log.md
    style-reference/
      temp-external/
      internal/
      baseline.md
      do-not-global.md
    skills/
      library/
      manifest.md
      skill-invocation-log.md
    apps/
      markov-autocomplete/
        project-plan.md       [Team Lead write; one-way inherit]
        spec.md               [Team Lead write] ← includes interface contracts (§4.2)
        features-list.md      [Team Lead write]
        guidelines.md         [Team Lead write]
        test-plan.md          [Team Lead write]
        run-log.md            [owning agent writes]
        fold-queue.md         [supervisor appends; Team Lead drains]
        features/
          <feature-name>/
            impl/             [builder write-only]
            tests/            [tester write-only]
            scratch/          [builder write; deleted at handoff — §4.6]
    repos/
      data_Pipeline.md
    future-parallel.md
```

**Two structural notes on this:**

- `harness/` being outside every agent's jail is not optional. A system that can edit
  its own caps has no caps.
- `impl/` and `tests/` as sibling directories is what makes the file-type write-jail
  cheap — it becomes a path check, not a file-content classifier. The spec describes
  the split by file *type*; implement it by *directory* and it's trivial.

---

## 9. Open decisions

These need your answer before Phase 1 starts. Recommended defaults given.

| ID | Decision | Recommended default |
|---|---|---|
| D1 | One vendor or two for tester/builder in v1? | One vendor, two isolated instances. Swap in Phase 7 as an experiment (§4.8) |
| D2 | Does the builder get shell access? | No in v1; supervisor runs approved commands (§4.1) |
| D3 | Can the builder run its own throwaway tests? | Yes, in `scratch/`, deleted at handoff (§4.6) |
| D4 | Where does the interface contract live? | `spec.md`, authored by Team Lead, frozen before either agent starts (§4.2) |
| D5 | Is Hermes a component in v1? | No — a directory and a flush step (§4.5) |
| D6 | What is the app-level hard ceiling? | Pick a token number you'd be annoyed to lose. It halts, no exceptions (§4.7) |
| D7 | Is the first app the Markov engine, or something smaller? | **Something smaller first.** See below |
| D8 | Which static-analysis/security tooling backs the rubric? | Whatever's standard for the chosen stack. Pick tier-by-stakes, not most-comprehensive |
| D9 | Full stop at Phase 3, or commit to all 14 weeks? | Decide at Phase 3, with data. Don't pre-commit |

**On D7:** the spec names the Markov-chain autocompletion engine as the first project.
It has an ML component, per-repo training, and a shared fallback model — meaning its
failures will be genuinely ambiguous between "the harness is broken" and "the ML is
hard." For debugging a brand-new orchestration system, you want a first app whose
correctness is boring and obvious. Build something with 3–4 features and unambiguous
pass/fail through the harness first, *then* the Markov engine as app #2. Otherwise
every escalation costs you a debugging session to work out which layer failed.

---

## 10. Honest summary

**What's genuinely good in this design.** The two core constraints — no self-grading,
no visibility into your own grading surface — are correct, unusual, and worth building.
Putting all scoring in tooling rather than model judgment is the right call and most
systems get it wrong. The escalation ceilings and the reset-with-failure-state (rather
than blind restart) are well thought through. The intake interview is the single
best-value piece and would be worth building even if you built nothing else.

**What's overbuilt.** The spec has a strong instinct toward completeness that costs it
sequencing. Mission Control, herdr, skill trust tiers, the fold-in queue, and the plan
self-audit's judgment half are all specified at the same level of detail as the write-jail,
and none of them are load-bearing. The document's own `[Simplified]` annotations show
this instinct already being fought — several of them are correct trims. Keep trimming.

**What's overclaimed.** Three things are described as deterministic that aren't: the
write-jail (leaks through the shell), the hang/spec-problem diagnosis (a heuristic), and
"Codex never reads the implementation" (unimplementable without an interface contract).
Each is fixable and none is fatal, but the doc currently reads as if they're solved.

**What's missing.** The interface contract, the builder's fast feedback loop, and an
app-level budget ceiling. The first two will block the first build; the third will only
hurt once.

**The real question.** This system's cost is deliberately higher than a conventional
agent loop — it trades feedback-loop speed for anti-gaming guarantees. That trade is
either worth it or it isn't, and no amount of design work answers it. Phase 3 answers
it. Get there in six weeks and spend as little as possible on the way.
