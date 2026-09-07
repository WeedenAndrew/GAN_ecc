# multi_Model: An Agentic Build System — Operating Spec

## Purpose

A self-directed build loop where you act as Product Manager / Team Lead (same
person, two modes), and a set of AI agents plan, build, test, and finalize
applications with minimal per-step supervision — but with mechanisms in place
so you are only ever pulled in at meaningful decision points, and never handed
a polished abstraction over a real failure.

First real project running through this system: a Markov-chain-based code
autocompletion engine, trained per-repo with a shared fallback model.

---

## Roles

### You — PM / Team Lead (persona-switch, one person)
- **As PM:** provide the spec for what to build — surfaced through the
  **Intake phase** below rather than handed over as a finished document.
  You get grilled for features one at a time, approve/reject/edit each one,
  and can weigh in on suggested tech stack before anything is finalized.
- **As Team Lead (approval moments):** approve the features list and test
  plan once per app, before any implementation work starts. Approve or
  refuse cap-out escalation requests (max 2 per task before you take over
  manually).
- Never relays messages directly to Codex. All interaction routes through the
  Team Lead layer described below.

### Team Lead's Intake pass — `/grill-me` (model layer, pre-build)

Not a separate agent — this is Team Lead's model layer (Opus/Sonnet)
running in its planning capacity, before Codex or Claude Code touch
anything. Folding this into Team Lead rather than a standalone role is
deliberate: it's the same generative planning capability project-plan.md
draws on, just aimed at you instead of the codebase.

- Runs **before** spec.md or test-plan.md are finalized — its whole job is
  turning a rough idea from you into an approved, buildable features list,
  the same way you'd expect from an assistant that pushes back and asks
  rather than silently guessing.
- **Interview, not intake form:** asks one clarifying question at a time
  (never a wall of questions), states any assumption it's making out loud,
  and proceeds only once it has enough to propose a concrete feature —
  standard prompt-engineering practice (be specific, confirm assumptions,
  one ask per turn) applied to requirements-gathering instead of code.
- **Features list** (`features-list.md`, Junie/Junie-plan-style checkboxes)
  is built up incrementally: each feature proposed → you approve, edit, or
  reject it → status is tracked (`proposed` / `approved` / `rejected`) before
  moving to the next one. Nothing reaches Codex's test-plan stage
  unapproved.
- **Splits every approved feature into functional and non-functional
  requirements** explicitly (see Functional vs. Non-Functional Testing,
  below) — this split is written into `spec.md` itself, not inferred later
  by Codex.
- **Do Not section, per feature:** every approved feature entry carries an
  explicit "Do Not" list — scope it deliberately excludes, patterns/libraries
  it must not introduce, files/directories it must not touch. This is
  authored at approval time, when scope is freshest, rather than
  reconstructed after the fact. (This sits alongside, not instead of, the
  hardcoded project-scope confinement — the Do Not list narrows *intent*,
  the structural jail enforces the physical write boundary regardless.)
- **Tech stack and baseline-plan discovery:** before finalizing spec.md,
  Team Lead scans `/repos/` and `style-reference/internal/` in the vault,
  proposes tech stack options grounded in what's already in use, and checks
  whether a usable project plan already exists in the base repo — against
  concrete signals rather than a vibe: is there a plan-shaped doc at all
  (roadmap, architecture doc, milestone/issue structure)? Is it recent
  relative to the repo's own activity, not just present? Does it contain
  actual decisions (chosen approach, named tradeoffs) rather than
  aspirational placeholders? Any doc that fails more than one of these is
  treated as **insufficient by default** — Team Lead proposes building
  fresh rather than stretching an ambiguous doc to look decision-ready.
  Either way — adopting an existing plan or writing `project-plan.md` fresh
  — the result goes through your approval before it becomes baseline, and
  when adopting, Team Lead shows you specifically what it found and why it
  judged it usable, not just the adoption decision.
- Once the features list is fully approved, hands off to Codex for
  task/test breakdown. This pass never writes tests or code itself.

### Team Lead — split into two sub-layers

**On the "Team Lead is doing a lot" concern:** most of what got added to Team
Lead across this doc — caps, grading, confinement, the Do Not diff, the
skill/tool allowlist — lives in the **hardcoded layer**, which is
deterministic and costs no model inference at all. It isn't queued behind
anything and can't bottleneck the way a model call can. The part that
actually competes for one model instance's attention is narrower than the
full list looks: the interview, plan authorship, boundary-drawing, and
curation/audit judgment calls. Worth keeping an eye on that narrower slice
in practice, not the whole combined list.

**Hardcoded layer (deterministic, no AI judgment):**
- Resets/snapshots the sandbox between app builds. No model ever decides
  whether or when this happens.
- Enforces soft caps mechanically. The 10–20% buffer padding is invisible to
  the builder agents — they are never shown a countdown, to avoid
  performance degradation under perceived time/token pressure.
- **Project-scope confinement:** each agent's write access is a structural
  jail to its own feature's required file structure within the current
  app's working tree — not a list an agent checks itself against, a
  boundary it cannot physically write outside of. This lives here rather
  than as a Do Not entry precisely because it must hold regardless of what
  any model decides.
- **[Simplified] Write-jail split, inside that same boundary.** Within a
  feature's directory, the jail is further split by file type: Claude Code
  can write implementation files, never test files; Codex can write test
  files, never implementation files. Same enforcement mechanism as
  project-scope confinement — physically can't, not chooses not to. This
  is what makes "Codex tests, Claude Code builds" a structural fact rather
  than a role description either agent could drift from under pressure.
- **Sole vault writer for deep storage.** `style-reference/` (temp-external,
  internal/, baseline.md, do-not-global.md) and `task-type-log.md` are
  strictly read-only to every agent — including Codex and Claude Code —
  except Team Lead, which is the only thing permitted to commit there. This
  is also mechanical, not a model decision to respect the boundary.
  App-working-tree files (run-log.md, in-progress test/task files inside a
  feature's own directory) stay directly writable by the agent that owns
  them, since project-scope confinement above already fences those.
  Because deep storage has exactly one writer, conflict resolution there is
  structurally unnecessary — the remaining git-conflict case is narrower
  than before (see Vault, below).
- **Do Not narrowing check:** whenever a feature's Do Not list is written or
  edited, a mechanical diff runs first — comparing it against
  `do-not-global.md` and flagging any line where the feature-level list is
  *broader* (permits something global forbids) rather than narrower. This
  mechanical check runs on every edit, no exceptions. **[Simplified]**
  Team Lead's model layer only spends a turn on it when the diff itself
  can't resolve cleanly — a flat pass/fail, not a maybe. A clean diff
  closes the check with zero model calls; only an ambiguous one (wording
  that's narrower but effect that's broader) escalates to Team Lead's
  judgment. This was previously "reviews the diff's output afterward" on
  every edit — now it's conditional on the diff surfacing something,
  which is the actual majority of edits on a small first project.
- **Diagnoses stuck tasks:** hang vs. same-failure-recurring vs. genuine
  incremental progress, via a mechanical error-surface-shrinking check —
  never a self-report from the agent doing the work, and never a model
  judgment call.
- **Applies the full rubric** (see Quality Rubric, below — runtime,
  structural output, modularity, security) via tooling: test-suite results,
  static analysis, complexity/coupling metrics, and security scanners. Fixed
  scale, fixed tooling, no model in the scoring loop at all.
- **Verifies integration** — runs the assembled feature/app end-to-end and
  checks pass/fail, mechanically, not just that individual tasks passed in
  isolation.
- Generates a project-level burn report (total time/tokens across the whole
  app, not just per-task), so runaway cumulative cost is visible even when
  every individual escalation looked reasonable in isolation.

**Model layer (Opus or Sonnet — a separate model from Codex, and now
strictly generative, never a grader):**
- **Runs Intake** — the `/grill-me` interview described above: one question
  at a time, features list built and approved incrementally, tech stack
  suggestions from scanned repos, Do Not lists authored per feature.
- **Authors the project plan.** If the base repo already has a usable plan,
  Team Lead proposes adopting it as baseline rather than silently assuming
  it's decision-ready — this goes through the same approval gate as
  spec.md/test-plan.md ("here's what I found, here's what I'd treat as
  baseline, confirm or I build fresh"). If none exists, it creates one,
  and that becomes the baseline it continues to plan and break work down
  against for both Codex's task breakdown and Claude Code's build order.
- **Rates the plan against Anthropic's and OpenAI's published agentic
  best practices** (see Plan Self-Audit, below). **[Simplified]** The full
  audit — mechanical checks plus Team Lead's labeled-opinion judgment
  half — runs at authorship/adoption and again only if the plan is
  discarded outright (the 3rd-occurrence reset). An ordinary same-feature
  or cross-feature reset gets the mechanical checks only (cheap, no model
  call); the judgment half doesn't need to re-run just because one
  feature got reworked, only when the plan itself is being thrown out.
  This was previously "and again after any reset" — on a small first
  project with a handful of features, that meant the judgment pass could
  fire multiple times per app for no new information each time.
- **Draws feature boundaries** (see Feature Layer, below) — a design
  decision, not a score, so it stays here rather than moving to the
  hardcoded layer with everything else.
- **Consequence tied to its own planning, mirroring Codex's:** if the same
  feature gets diagnosed as a *spec problem* (not a time problem) more than
  once, that's the hardcoded layer telling Team Lead its baseline plan —
  not just the build attempt — was wrong. Team Lead then resets: a fresh
  context, with no carried conversational memory from the session that made
  the mistake, so it isn't defending its own prior reasoning. It is handed
  the failed project state — vault contents, guidelines.md, run-log, the
  specific diagnosis of what failed and why — and reworks the plan from
  that record rather than from a blind restart. This is surfaced to you
  directly (Mission Control shows it), not silently absorbed into
  "continuing to plan."
- **Ceiling on the reset itself: 2 resets on the same feature.** A rework
  that produces the same spec-problem diagnosis a third time means the
  problem isn't in this plan's details, it's in `project-plan.md` itself.
  At that point Team Lead doesn't rework a third time — it discards the
  project plan entirely and starts over from a fresh Intake pass, the same
  way Claude Code discards a patch-on-a-patch for a full rebuild rather
  than iterating on something structurally wrong. This is still surfaced to
  you via Mission Control, but it's an automatic structural response, not a
  hand-back — the human-enforced ceiling stays reserved for Codex/Claude
  Code's task-level escalations.
- **The same trigger also fires across features, not just within one.** A
  plan can be wrong in a way that never repeats on a single feature — three
  different features each hitting one spec-problem diagnosis implicate
  `project-plan.md` exactly as much as one feature hitting it twice, and
  the hardcoded layer tracks both counts, not just the per-feature one.
  Otherwise a genuinely broken baseline plan could spread a spec-problem
  thinly across the whole app and never trip the reset at all.
- Because grading now lives entirely in the hardcoded layer, Team Lead's
  model layer never scores, diagnoses pass/fail, or verifies its own or
  anyone else's output — it plans, interviews, and draws boundaries, full
  stop. This is the actual fix for the self-grading conflict, not a
  mitigation of it: there's nothing left for it to be defensive about.
- **Sole master of skills** (see Skill Mastery, below) — the only layer
  that can add a skill to the library, classify it, or grant an agent
  access to it. Neither Codex nor Claude Code can reach for a skill on
  their own authority.

**On repeated self-review — one habit, not three mechanisms.** Do Not
narrowing, the Plan Self-Audit's judgment half, and skill/tool vetting all
lean on the same single thing: Team Lead's model layer reviewing its own
curatorial output, with a mechanical check running first wherever one's
possible. That's one recurring habit applied at three checkpoints, not
three separate systems to reason about — worth naming once here rather
than re-justifying each time it comes up below.

### Skill Mastery (Team Lead — split across both sub-layers)

Covers **both skills and MCP tools** — anything an agent could reach for
beyond its own base capability goes through the same gate. A newly wired-in
MCP server (Context7, Playwright, whatever gets adopted later) is vetted,
classified, and granted exactly like a skill; there's no separate,
looser path for "it's a tool, not a skill."

Adopts the user-invoked / model-invoked split used by real-world skill
libraries (e.g. mattpocock/skills): **user-invoked** skills orchestrate and
are reachable only when explicitly triggered; **model-invoked** skills hold
reusable discipline and can be reached for automatically by whichever agent
they're granted to, when the task fits. A user-invoked skill may call a
model-invoked one; never the reverse, and never sideways between agents
without Team Lead's grant.

**Model layer — curatorial, not mechanical:**
- **Sole authority to add a skill or MCP tool to the library.** Vetted
  against a fixed checklist first (predictable scope, no duplication, use
  obvious from name/description) — the same review-pass habit noted above.
- **[Simplified — deferred, not cut]** The trust-tier bookkeeping in
  `manifest.md` (built-in / adopted-open-source / marketplace-verified /
  marketplace-community) is real and stays in the design, but it's only
  populated once a skill actually comes from an open repo or marketplace.
  For the first project, built-in skills only means this machinery sits
  idle rather than being exercised — no need to pre-populate tiers for
  skills that were never adopted. It activates the moment an external
  skill is actually pulled in, same rules, just not paid for up front.
- **Classifies each entry** user-invoked or model-invoked — user-invoked
  skills stay reachable only when explicitly triggered; model-invoked ones
  can be reached for automatically by whichever agent finds them a fit.
  **[Simplified — interim, revisit later]** Once something clears vetting
  into the library, it's available to **all agents at all times**, not
  granted per-agent-per-feature. The two agents that matter here (Codex,
  Claude Code) sit at different points in the SDLC — planning/testing vs.
  building — so the same tool firing for both isn't a collision risk the
  way it might be for two agents doing the same kind of work concurrently.
  This trades away the fine-grained "scoped to current work" property
  project-scope confinement still enforces for file writes; skill/tool
  *access* just isn't being held to that same standard for now. Worth
  reopening if a skill's blast radius ever looks more like a file write
  than a tool call.
- Team Lead's own `/grill-me` pass (see Intake, above) is itself run as a
  model-invoked skill under this same taxonomy, not a special exception.

**Hardcoded layer — mechanical enforcement:**
- **Library membership check** — **[Simplified]** replaces the old
  per-feature grant check. Before any skill or tool call executes, the
  hardcoded layer checks only that it's actually in the vetted library
  (Team Lead put it there), not that this specific agent was granted it
  for this specific feature. Still mechanical, still not something an
  agent decides for itself — the bar just moved from "was I granted this
  for the current feature" to "is this a real, vetted entry at all."
- **Per-skill invocation caps**, soft with an invisible buffer, same
  mechanism as time/token caps — an agent cannot fire the same skill an
  unbounded number of times against one task.
- **Skill-invocation log**, same shape as `task-type-log.md`: rolling
  average per skill per task type, with outlier flagging. A skill firing
  far more than its historical average on a task is itself a diagnostic
  signal fed into the existing hang/spec-problem check — excessive reliance
  on one skill without measurable progress reads the same as a stuck task,
  because it often is one.
- Enforced regardless of which agent is calling — including Team Lead's
  own model layer, which cannot grant itself an exception to its own cap.

### Codex — planner / tester (never grades its own output)
- Breaks a feature into tasks.
- Writes tests against **Claude Code's output only** — never tests its own
  work, removing the self-grading conflict.
- **Tests functionality, not implementation.** Every test is derived from
  what `spec.md` says the feature must *do* (behavior, inputs/outputs,
  observable effects) — never from reading Claude Code's code to see what
  it's "supposed to" assert. Codex is black-box against the spec's
  functional/non-functional requirements, full stop; it does not open
  Claude Code's source to write or sanity-check a test. This is the actual
  fix for tests being gamed, alongside the existing "spec only, never the
  literal test" rule below.
- **Functional vs. non-functional split**, mirroring the split Intake wrote
  into spec.md:
  - *Functional tests* — does the feature behave as specified (inputs →
    expected outputs, edge cases named in the spec, user-facing behavior)?
  - *Non-functional tests* — the qualities spec.md called out (performance
    budget, security constraints, reliability under retry/failure,
    resource limits) — treated as first-class, separately scored, not
    folded into "does it pass" as an afterthought.
  Both categories are logged and scored independently, so a feature can't
  read as "done" on functional pass alone if its non-functional requirements
  were never exercised. **[Simplified]** Efficiency budgets specifically
  are set generously, not aggressively — calibrated to what's realistic for
  Codex/Claude Code to actually deliver, not an optimal-code ceiling. The
  point of the efficiency non-functional test is catching genuinely
  wasteful output (an O(n²) where O(n) was clearly asked for, unbounded
  retries, obvious redundant calls), not nitpicking a few percent off an
  otherwise reasonable implementation into an unnecessary escalation.
- **Do Not check:** before writing a task or test, Codex checks the
  feature's `Do Not` list (from `features-list.md`) and its own scope stays
  inside it — this is a hard filter, not a suggestion Codex weighs.
- **[Simplified] On failure, hands back the specific failed case — then
  retires it.** Claude Code isn't kept fully blind on a failure: it's shown
  the exact test case it failed (input/expected output) plus Codex's
  diagnosis of what needs fixing, so the first-failure patch attempt (see
  Claude Code, below) has something concrete to work from instead of
  flailing against a generic "it failed." What still doesn't carry over:
  that specific test is retired the moment it's shown, and Codex writes a
  fresh one for the retry. Claude Code can fix the exact thing it's told is
  wrong, but it can't just special-case the one assertion it saw and pass
  on a technicality — the retry is judged against a test it's never seen.
  This is the actual gaming fix now: not total blindness, but nothing
  Claude Code sees ever gets reused as the thing it's graded against.
- Writes and owns feature-level modularity tests (coupling/dependency checks
  across a feature's own pieces and its boundary with siblings), run once
  all tasks in a feature are complete — catching tangled design **before**
  full-app integration, saving tokens on a build that was already going
  sideways.
- Draws feature boundaries by choice, but is not the sole authority on
  them — see below.
- **Consequence tied to judgment:** if a feature Codex bounded still fails
  after Claude Code's rebuild, Codex resets alongside Claude Code. A bad
  modularity boundary doesn't get to persist unquestioned.
- Estimates and monitors its own task time/token caps (heuristic at first,
  historical once the vault has data — see Estimation below).

### Claude Code — primary builder ("brunt worker")
- Full implementation effort on tasks handed down from Codex. Its whole job
  is: build this to spec, make it work, keep it reasonably efficient — not
  worry about whether it'll pass a test, since it never has enough
  visibility into testing to reason about that at all.
- **Sees the spec only, going in** — never the test plan or a live test
  suite while building (this is the actual fix for tests being gamed
  rather than the underlying problem being solved). On a failure, it does
  get the specific failed case plus a fix diagnosis — see Codex's
  hand-back-then-retire behavior, above — but only after the fact, and
  never the test it'll actually be judged against on retry.
- Write-jail confined to implementation files only within its feature
  directory — cannot touch test files, structurally (see Team Lead,
  hardcoded layer, above).
- Offloads context to Hermes so its own working window stays clean and
  focused on the task in front of it.
- On first task failure: patches/fixes in place, using the specific failed
  case and fix diagnosis it was handed.
- On second failure (i.e., it already had to escalate once): full rebuild
  from the ground up rather than layering a patch on a patch.
- References `style-reference/` (see Vault) with `baseline.md` always
  winning on any conflict.

### Hermes — temporary context cache
- Not a co-developer — its job is context offload, not building.
- Holds working state/long context so Claude Code doesn't have to carry it,
  letting Claude Code work at full capacity on the immediate task.
- **Now also serves Team Lead's model layer.** Team Lead's job grew
  substantially once it absorbed Intake's interview, plan authorship, and
  boundary-drawing — it's the one role with no natural stopping point
  across an entire app's build, which makes it the most likely place for
  context to quietly balloon despite the whole system being designed to
  avoid that. Hermes offloads Team Lead's in-progress interview state and
  planning scratch-work the same way it does for Claude Code, so a long
  `/grill-me` session or a multi-round plan revision doesn't force Team
  Lead to carry all of it directly.
- Explicitly transient: after every successful iteration, its held context
  gets flushed into the Obsidian vault (the one persistent source of truth)
  — for Team Lead's content, that flush lands in `project-plan.md` /
  `guidelines.md` via Team Lead's own sole-writer path, same as any other
  planning-doc update. Nothing lives *only* in Hermes for long — this
  prevents drift between what Hermes "remembers" and the real repo state.

### herdr — visibility layer only
- Terminal multiplexer giving each agent (Codex, Claude Code, Hermes) its
  own real pane, with sidebar state (blocked / working / done / idle).
- No relay logic of its own — it does not decide what moves between agents,
  it just makes their state visible and manageable.

---

## "Eyes on your own plate" — visibility rule (applies at every layer)

Every layer can see what's below it, never what's above it:
- Claude Code sees the spec going in, not the test plan or the live test
  suite — on a failure it sees that specific failed case and a fix
  diagnosis, never the broader suite or the test it's retried against.
- Codex sees the spec's functional/non-functional requirements and the
  feature's `Do Not` list, not Claude Code's source — tests, including
  efficiency/modularity ones, come from the spec and black-box behavior,
  never from reading the implementation.
- Codex sees tasks/tests it's responsible for, not Team Lead's rubric
  scoring internals.
- No agent sees the full cap/budget countdown — caps are enforced by the
  hardcoded layer, invisible to the agent under them. (Mission Control,
  below, is a human-facing exception — it surfaces that same bookkeeping to
  you, never back to the agents.)

This is the primary anti-hallucination and anti-gaming mechanism in the
system: agents can't optimize against a target they can't see.

---

## Escalation Flow

1. A task fails to complete within its time window **or** token limit
   (soft caps, with invisible buffer).
2. This triggers **mechanically** — off the pre-approved test-plan result
   (pass/fail), never off an agent's self-report of how it's going. No
   agent is ever asked "how's it going," so there is nothing to be
   optimistic about under pressure.
3. Team Lead (hardcoded layer, mechanical error-surface check) diagnoses:
   is this a **time problem** (incremental progress, shrinking error
   surface — ask for more budget) or a **spec problem** (same failure
   recurring, no measurable change — needs redefinition, not more time)?
4. Escalation is presented to you with the specific ask and the diagnosis.
   - **Approve** → loop resumes with a new cap, back to autonomous.
   - **Refuse** → you get the actual current codebase as-is, plus a direct
     pointer to what's broken and why. No further attempt, no abstraction.
5. **Hard ceiling: 2 escalations per task.** On the 2nd failure, you take
   over / refactor manually. This is a human-enforced rule, not a modeled
   one.
6. **Repeat spec-problem on the same feature → Team Lead's own reset**, not
   just yours. If this feature has already been diagnosed a spec problem
   once before, the baseline plan itself is implicated, not just the build
   attempt — see Team Lead's Model layer, above, for the reset behavior
   this triggers, including the ceiling where a third occurrence discards
   `project-plan.md` entirely rather than reworking it again.

---

## Feature Layer

- Spec → broken into **features** → each feature broken into **tasks**.
- **Team Lead (not Codex) draws feature boundaries**, so Codex is never
  grading modularity against a line it drew itself.
- Once all tasks in a feature complete, Codex runs a feature-level
  modularity test (coupling/dependency direction) before the app-wide
  integration pass ever runs — catching tangled design early and cheaply.
- Team Lead separately re-verifies integration and modularity at the
  whole-app level as a deeper, holistic pass (the cheap Codex pass and the
  deep Team Lead pass are different depths of the same check, not
  duplicates).
- **Partial-feature failure:** if some tasks pass and the modularity test
  fails, Claude Code patches the coupling issue in place *unless* the
  feature already escalated once — in that case, full rebuild.

---

## Vault — Obsidian, git-backed persistent memory

Plain markdown files, natively readable by every agent. **Write access is
tiered, not universal:**
- **Deep storage** (`/style-reference/`, `/runtimes/task-type-log.md`) is
  read-only to every agent except Team Lead, which is the sole writer there.
- **App-level planning docs** (`project-plan.md`, `spec.md`,
  `features-list.md`, `guidelines.md`, `test-plan.md`) are Team-Lead-authored
  and offered to other agents as **one-way inheritance only**: Codex, Claude
  Code, and Hermes can read/inherit them into their own working context, but
  never write back to them directly.
- **[Simplified] Fold-in queue, layered instead of immediate.** Rather than
  Team Lead's model layer rebalancing these files after every iteration, a
  fold-in event (run-log entry, test outcome, escalation diagnosis, feature
  completion) is **enqueued mechanically** the moment it happens — a plain
  append to a `fold-queue.md`, no model call, same hardcoded habit as
  everything else logged in this system. Team Lead's model layer **drains
  the queue on its own cadence**, not the build's: Codex and Claude Code
  never wait on a planning-doc rebalance to keep working, since nothing
  they read (spec.md, features-list.md) needs to reflect an in-flight
  iteration. This is the "slow but process" build — the queue guarantees
  every event eventually gets folded in and nothing is lost, without making
  synthesis speed a bottleneck on execution speed.
  - **Priority exception:** escalation and reset entries jump the queue,
    because Team Lead already has to load that exact diagnosis to do its
    own reset work (see Team Lead, model layer, above) — folding it into
    `guidelines.md` at that moment costs nothing extra, it's reusing a read
    Team Lead was already paying for.
  - **Routine entries** (ordinary task/feature completions) drain whenever
    Team Lead's model layer is next free — naturally batching multiple
    events into one rebalancing pass instead of one pass per event, which
    is where the actual token savings come from versus the old per-
    iteration cadence.
  - Still a single place responsible for keeping these files internally
    consistent — the queue changes *when* Team Lead processes fold-ins, not
    *who's* allowed to.
- **Execution files** (`run-log.md`, in-progress files inside a feature's
  own directory) stay directly writable by whichever agent owns them, since
  project-scope confinement (hardcoded layer) already fences each agent to
  its own feature directory — these are records of what an agent did, not
  planning documents, so they don't need Team Lead as an intermediary.

```
/project-vault/
  /runtimes/
    task-type-log.md        ← rolling average + outlier flagging per task type
                               [Team Lead write-only; read-only elsewhere]
  /style-reference/          [Team Lead write-only; read-only elsewhere]
    temp-external/          ← OSS pattern reference, snapshot (not live),
                               soft-disabled (not deleted) once internal/
                               has enough of its own examples — removed
                               manually by you when you judge it's ready
    internal/                ← code from apps that passed Team Lead's FULL
                               gate: integration-verified AND scored clean
                               on runtime, structural output, modularity,
                               and security (all tooling-based — see
                               Quality Rubric). Task-level test passing
                               alone is NOT sufficient to enter here.
    baseline.md               ← your own conventions — wins on any conflict
                               with either reference set
    do-not-global.md          ← standing restrictions that apply across every
                               app (e.g. never touch `.aiignore`'d paths,
                               never add a dependency outside an approved
                               list) — per-feature Do Not lists in
                               features-list.md narrow further, never loosen;
                               enforced by a hardcoded diff check plus Team
                               Lead as final validator (see Team Lead,
                               hardcoded layer, above)
  /skills/                    [Team Lead write-only; invoke-only elsewhere]
    library/                  ← vetted skills, each tagged user-invoked or
                               model-invoked (see Skill Mastery, above);
                               built-in or adopted from an external set
    manifest.md                ← per skill: classification, trust tier
                               (built-in / adopted-open-source /
                               marketplace-verified / marketplace-community),
                               which agents are currently granted access, source
    skill-invocation-log.md   ← rolling average + outlier flagging per
                               skill per task type, same shape as
                               task-type-log.md
  /apps/
    app-name/
      project-plan.md         [Team Lead write; one-way inherit elsewhere]
                               ← the baseline plan: adopted from the base
                               repo (with your confirmation) or created fresh
                               by Team Lead if none existed. Top of the
                               hierarchy — changes flow downward into
                               features-list.md; changes to the plan itself
                               route through you, same gate as spec.md.
                               This is what Team Lead reworks from, with
                               reasons, on its own reset (see Team Lead,
                               above).
      spec.md                 [Team Lead write; one-way inherit elsewhere]
                               ← functional + non-functional requirements
                               per feature, written against project-plan.md
      features-list.md        [Team Lead write; one-way inherit elsewhere]
                               ← Junie-style checkbox feature list; each
                               entry: status, functional reqs, non-functional
                               reqs, Do Not list, approved/rejected timestamp,
                               and the four-element task frame (Goal /
                               Context / Constraints / Done-when) — checked
                               by the Plan Self-Audit before Codex sees it
      guidelines.md            [Team Lead write; one-way inherit elsewhere]
                               ← living, short project-specific reference
                               (conventions, decisions made mid-build, tech
                               stack chosen and why). Agents read this
                               instead of replaying full history, which is
                               the actual mechanism for keeping every
                               agent's working context small.
      test-plan.md            [Team Lead write; one-way inherit elsewhere]
                               ← approved once by you, up front
      run-log.md               [directly writable by owning agent]
      fold-queue.md             [hardcoded-layer append-only; drained by
                               Team Lead's model layer on its own cadence]
                               ← queued fold-in events (task/feature done,
                               escalation, reset); see Vault, above
      features/                [directly writable within own feature dir]
        feature-name/...
  /repos/
    data_Pipeline.md          ← notes on the shared fallback model, vocab
    repo-x.md                 ← also scanned by Team Lead for tech-stack
                               suggestions and existing plans before
                               project-plan.md is finalized
  future-parallel.md          ← forward-looking notes, not yet built (see below)
```

- **Git-backed**, not just plain files: every write is a commit. Deep
  storage has exactly one writer (Team Lead), so conflicts there are
  structurally impossible rather than resolved after the fact. The
  remaining conflict surface is narrow — concurrent writes to a *shared*
  app-working-tree file, which doesn't happen yet under a single
  in-progress feature at a time, and becomes relevant again once parallel
  building (see Forward-Looking) is built out. Team Lead still owns
  resolving that case if/when it arises.
- **`.aiignore`** (or equivalent) excludes secrets (`.env`, credentials,
  etc.) from all agent access entirely, rather than trying to curate what
  agents are allowed to see. Real credential values are only ever filled in
  by you — never generated or guessed by an agent.

---

## Quality Rubric (Team Lead, hardcoded layer — tooling-based, no model judgment)

Applied at the `internal/` style-reference gate, and reused as the
consistent grading scale for regenerated tests. Deliberately held to four
dimensions, each scored by tooling rather than model opinion — adding more
would trade signal for noise. **[Simplified] Run as two genuinely parallel
axes, not four sequential checks:**

- **Spec axis** — does it do what `spec.md` asked:
  - **Runtime** — the test suite's actual pass/fail result, functional and
    non-functional, executed and measured, not asserted
- **Standards axis** — is it well-built, independent of what it was asked
  to do:
  - **Structural output** — complexity/maintainability metrics from static
    analysis (e.g. cyclomatic complexity, architecture-conformance checks)
  - **Modularity** — coupling/dependency-direction checks, the same class
    of check Codex's feature-level modularity tests already run
  - **Security** — static/dependency security scanners: injection risk,
    unsafe deserialization, credential-handling mistakes

Both axes are pure tooling, so running them concurrently costs no extra
tokens — only wall-clock. The reason to keep them split rather than one
merged pass: the axis that fails tells you the remedy. Spec axis fails,
Standards clean → behavior's wrong, code's fine, patch the logic. Standards
axis fails, Spec clean → does the right thing, built badly, patch the
implementation without touching behavior. A merged pass would still catch
both, it just wouldn't hand you that distinction for free.

Only code clearing the integration check **and** both axes becomes
eligible for `internal/`. No model — including Team Lead's own model
layer — has a vote in this score; it's tooling output against a fixed scale.

---

## Plan Self-Audit — Team Lead vs. Published Agentic Best Practices

Team Lead rates `project-plan.md` (and its own conduct) against Anthropic's
and OpenAI's own published guidance for building agentic systems — not as a
one-off comparison, but as a recurring check run **whenever project-plan.md
is authored or adopted, and again after any Team Lead reset.** The
mechanical/judgment split follows the same review-pass habit noted above
(see Team Lead, above): checklist items answerable mechanically are
hardcoded and scored without a model in the loop; genuine judgment calls
are answered by Team Lead's model layer but **labeled as its opinion, not a
certified score.**

**Hardcoded / mechanical checks (pass-fail, no model judgment):**
- **Four-element task framing** (OpenAI's Goal / Context / Constraints /
  Done-when structure) — every task and feature entry in `features-list.md`
  must carry all four fields explicitly. A task missing "Done when" is
  rejected before it reaches Codex, the same way a missing Do Not list
  would be.
- **Durable-guidance conciseness** — `guidelines.md` (this system's
  equivalent of `AGENTS.md`/`CLAUDE.md`) is length-checked the same way
  `task-type-log.md` flags outliers: a run that pushes it sharply past its
  running size is flagged rather than silently accepted, since OpenAI's own
  guidance is that an overloaded durable-guidance file gets skimmed, not
  followed.
- **Test-first ordering** — Codex's tests must be committed to the vault
  *before* Claude Code's task begins, checkpointed the same way OpenAI
  recommends committing failing tests before implementation starts.
- **Tests are structurally unmodifiable by the builder** — already true
  by construction (Claude Code never sees the literal test, only the
  spec), which is a stronger guarantee than OpenAI's "instruct the agent
  not to modify the tests," since there's nothing to instruct around.
- **Stopping conditions exist for every autonomous role** — checks that a
  ceiling is actually defined (Codex/Claude Code's 2-escalation cap, Team
  Lead's 2-reset cap) rather than assuming one from the doc's prose.
- **Guidance enforced structurally, not just written down** — checks that
  every Do Not / scope rule has a corresponding hardcoded check (project-
  scope confinement, the Do Not narrowing diff), not just a markdown
  instruction an agent is trusted to read. This exists precisely because
  published field data on doc-only guidance (e.g. `AGENTS.md`-style files)
  shows real but partial compliance well short of enforcement backed by
  actual runtime checks — the gap this system's hardcoded layer is built
  to close.

**Team Lead's own judgment (opinion, explicitly labeled, surfaced to you):**
- **Simplicity-for-task-size** — is the amount of orchestration in
  `project-plan.md` actually justified by what this app needs, or is it
  complexity carried over out of habit? Team Lead states this plainly
  rather than defaulting to "yes, my plan is appropriately scoped."
- **Transparency of the plan itself** — are the plan's own decisions
  traceable back to a reason, or does it contain steps whose justification
  only lives in Team Lead's head?

This audit's result is written to `guidelines.md` and surfaced in Mission
Control, not buried in run-log — a plan that fails the mechanical half
should be exactly as visible to you as an escalation is.

---

## Estimation — Heuristic → Historical

- **First run of any task type:** heuristic estimate from the task
  description itself (Codex).
- **Every run logs actual time/tokens to `task-type-log.md`** — a rolling
  average per task type, not a single overwritten number.
- **Outlier flagging:** a run that deviates sharply (e.g. ~2x the running
  average) is flagged rather than folded into the average at full weight —
  a single fluke doesn't permanently skew future estimates.
- Estimates naturally shift from heuristic to historical as the vault fills,
  with no separate system required — the log **is** the historical dataset.

---

## Sandbox

- Everything runs inside a **single persistent VM** (current state — one
  app at a time, matches current trust level).
- **No VM/infrastructure-provisioning ability granted to the system** — this
  was deliberately removed as a design decision rather than gated, to avoid
  giving the loop the ability to provision its own infrastructure.
- **Reset/snapshot between app builds is owned entirely by the hardcoded
  Team Lead layer** — never by AI judgment — preventing state (leftover
  processes, stale dependency versions) from bleeding between builds.

---

## Startup & Session Model — one click, detached, low-touch

The loop should be as easy to start as it is to walk away from. This is
purely a bootstrapping and session-persistence concern — it doesn't add a
new interaction surface, it just makes the existing ones (approval gates,
escalations, Mission Control) reachable without you having to keep a
terminal open or babysit the process.

- **[Simplified] Hook-based propulsion instead of a resume-vs-fresh
  decision.** The original design had the launcher check the sandbox, read
  vault state, and *decide* whether to resume or start fresh — a branch
  that has to run correctly every time, including right after a crash mid-
  build. Cleaner version: work is attached directly to whatever it belongs
  to (a feature's own directory carries a hook pointing at its next step),
  so a session start doesn't decide anything — it just fires whatever hook
  is sitting there. No in-progress work → the hook points at Team Lead's
  `/grill-me` Intake pass, same as before. In-progress work → the hook
  points at wherever `run-log.md` left off. Either way, one click always
  does the same mechanical thing: fire the hook. This also means a crash
  mid-build doesn't need special-cased recovery logic — the hook is still
  sitting there untouched, so the next launch just continues, no different
  from a clean resume.
- **Detached by construction, not by extra tooling.** herdr's panes are
  already a **visibility layer only** (see herdr, above) — the agents don't
  depend on you watching them, they depend on Team Lead/Codex's own
  mechanical checks. That means the whole loop can run under herdr inside a
  detachable multiplexer session: closing the client, losing the
  connection, or just not looking at it doesn't pause or degrade anything.
  Reattaching later shows you the same sidebar state (blocked / working /
  done / idle) you'd have seen the whole time — herdr isn't a live feed you
  have to keep open, it's a window you can reopen.
- **Low-touch on purpose — no new interruption points.** The one-click/
  detached model deliberately does **not** introduce its own notification
  or check-in cadence. The only moments that require you are the ones that
  already exist: feature-list approval, the 2-escalation cap, a Team Lead
  reset/audit notice, and Mission Control's read-only view if you choose to
  check it. Nothing about running detached lowers or raises how often those
  fire — the cadence is set entirely by the escalation flow and reset
  ceilings already defined above, not by session state.
- **A single lightweight notify hook, tied to gates that already exist.**
  Rather than build a second signal path, the one-click launcher wires a
  bare notification (e.g. a desktop/webhook ping) to the exact same events
  that already write to Mission Control — an approval needed, an escalation
  raised, a reset triggered. This is a delivery mechanism for existing
  events, not a new class of event, so it can't become a second thing to
  tune or silence independently of the escalation caps.
- **Reattach is read-only until you act.** Opening herdr back up after time
  away shows current state immediately (no replay needed, since nothing
  lives only in Hermes — see Hermes, above, on its flush-on-iteration
  behavior) — you're never forced to reconstruct what happened while you
  were away before you can approve or refuse the next gate.

---

## Mission Control — at-a-glance view (human-facing only)

A single dashboard, fed by data that already exists in the hardcoded layer
and herdr — no new source of truth, just a consolidated read of the ones
that already exist:

- **Token budget** — spent / remaining against the current soft cap,
  including the buffer, per active task and rolled up per feature/app (the
  buffer is shown to you here even though it stays invisible to the
  builder agents themselves — this view is the one deliberate exception).
- **Agent progress** — pulled straight from herdr's sidebar state
  (blocked / working / done / idle) per agent, so you're not tabbing
  between panes to find out who's stuck.
- **Time remaining** — countdown to the current soft cap per in-flight
  task, and Codex's own estimate (heuristic or historical, per
  `task-type-log.md`) alongside it, so you can see estimate vs. actual as
  it happens rather than only after an escalation fires.
- Read-only. Mission Control has no relay logic and cannot itself approve,
  refuse, or pause anything — it's a view, not a control surface; actual
  approvals still go through the escalation flow above.

---

## Anti-"sweating" design

Agents under visible time/token pressure can degrade output quality (rushing,
cutting corners) even without misreporting anything. This system avoids that
by construction:
- Caps are **soft and temporary**, not hard walls agents are racing against.
- The invisible buffer (10–20% padding) is never shown to the builder agent
  — pressure-awareness lives only in the hardcoded layer's bookkeeping,
  never in Claude Code's or Hermes's working context.
- Escalation is mechanical (test result at cap), never a self-report — so
  there's no incentive to describe progress optimistically under pressure.

---

## Budget Re-Test — Simplification Pass

A walk-through of where token/inference budget actually gets spent, after
the simplifications above. This is a **relative** re-estimate, not a
measured one — the real numbers come from the first app's own burn report
(see Estimation, above) — but it's worth writing down what changed and why,
so the burn report has something to be checked against.

**Only three roles ever call a model.** Team Lead's model layer, Codex, and
Claude Code. Everything else in this system — Hermes, herdr, the vault, the
sandbox, every hardcoded check — costs zero inference. That's a smaller
number of model-calling entities than the role list makes it look like at a
glance, and it matters because published multi-agent cost figures (roughly
4x a single chat turn per agent, ~15x for a full multi-agent system) scale
with *model-calling* agents, not named roles. Three is lean by that
standard, not five.

**Where the simplifications actually cut spend — Team Lead's model layer,
specifically**, since it was already flagged (see "Team Lead is doing a
lot," above) as the one role with no natural stopping point across a build:
- Do Not review: was a model pass on *every* edit → now only on edits the
  mechanical diff can't resolve cleanly. On a small first project, most
  edits are clean.
- Plan Self-Audit's judgment half: was re-run after *every* reset → now
  only at authorship/adoption and the 3rd-occurrence full discard.
  Ordinary resets get the mechanical checks only.
- Skill/tool trust-tier bookkeeping: was written as always-on scaffolding →
  now only activates once an external skill is actually adopted, which for
  a first project using mostly built-ins may be never.
- Startup: was a decision (resume vs. fresh) the launcher had to get right
  every time → now a hook fire with no branch, so there's nothing here to
  re-run at all, model or otherwise.

**What didn't get cut, on purpose.** Codex's and Claude Code's model calls
scale with actual feature/task count and aren't padded — there's no
redundant inference to trim there without giving up the self-grading fix or
the spec-only-visibility fix, which are the two things this design exists
to protect. Same for the hardcoded layer's tooling-based rubric and
integration checks: zero-inference already, nothing to optimize.

**Where this lands:** for a project the size of the Markov-chain
autocompletion engine — a handful of features, a small `/repos/` scan, few
or no external skills — the simplified version should show Team Lead's
model layer firing noticeably less often per feature than the original
design implied, while Codex/Claude Code's spend is unchanged (it was
already scoped to real work, not padding). The burn report from the actual
first run is the real test of this; treat the above as the hypothesis it's
checking.

---

## External Tooling — Candidate MCP Servers & Skills (reviewed, not all adopted)

Reviewed against mcpmarket.com's server directory and mattpocock/skills.
Kept deliberately short — Anthropic's own guidance on simplicity applies
just as much to what you bolt on as to what you build, and several of these
would duplicate machinery this system already has for good reason.

**Skills worth adopting (mapped to an existing gap, not just "looks cool"):**
- **`/tdd`** (red-green-refactor) — a concrete discipline to hand Codex/
  Claude Code for the test-first ordering the Plan Self-Audit already
  checks for; better than inventing an equivalent from scratch.
- **The `/code-review` two-axis pattern** (Standards vs. Spec, run as
  parallel sub-agents so neither pollutes the other) — worth adopting
  inside the Quality Rubric: run structural-output/modularity checks and
  runtime/functional checks as genuinely parallel passes rather than one
  pass covering all four dimensions in sequence, so a security or
  structural read can't bleed into how "did it do what the spec said" gets
  judged.
- **`/diagnosing-bugs`** (reproduce → minimise → hypothesise → instrument →
  fix → regression-test) — good structured loop for Claude Code's
  first-failure patch attempt, instead of an open-ended "try to fix it."
- **`writing-great-skills`** — the checklist Team Lead should apply as its
  own vetting rubric before adding anything to `/skills/library/`.
- **`/grill-me`** — already converged on independently as Team Lead's
  Intake pass; worth treating as confirmation the design is on the right
  track rather than something new to bolt on.

**MCP servers worth adopting:**
- **Context7** — fetches current docs/code examples directly from source.
  Directly strengthens Team Lead's tech-stack-suggestion step and reduces
  Claude Code hallucinating APIs against stale training knowledge.
- **Playwright or Chrome DevTools MCP** — real execution surface for
  functional/non-functional tests on anything with a browser-facing
  component, feeding actual runtime signal into the hardcoded rubric
  instead of an assertion about what *should* happen.
- **Trigger.dev** — durable, observable execution — a legitimate backend
  candidate behind Mission Control's burn reports and task timers, if
  markdown logs stop being enough as usage scales.

**Deliberately not adopted, and why:**
- **Superpowers, Archon, Task Master** — each is a full agentic-development
  orchestration framework in its own right. Layering one under this system
  wouldn't add a capability so much as duplicate Codex/Team Lead's job with
  a second, differently-opinionated version of the same job — exactly the
  complexity-without-need Anthropic's guidance warns against.
- **OpenSpec** — its spec-alignment role is already filled by Intake →
  `spec.md` → `features-list.md` with your approval gate. Adding it
  wouldn't close a gap, it would give you two spec-of-record documents to
  keep in sync.
- **Beads / Graphiti / Cognee** (graph-based memory/issue-tracker layers)
  — genuinely interesting as a future replacement for flat-markdown
  `run-log.md`/`features-list.md` if this ever needs richer querying than
  git-diffable files provide, but that's a deliberate tradeoff against the
  "plain markdown, real token savings, human-readable" reasoning the Vault
  section is built on — not something to swap in by default.

**From mcpmarket's Data Science & ML and Developer Tools skill
categories, reviewed against the actual first project (the Markov-chain
engine has a real ML component — the shared fallback model in
`/repos/data_Pipeline.md` — so this category isn't just noise here):**

- **Tool-definition / action-space optimization skill** ("optimizes AI
  agent action spaces, tool definitions, and observation formats to
  maximize task completion rates") — this is worth adopting specifically
  because it closes a gap named earlier and not yet addressed: this system
  has no mechanism for testing or refining the actual agent-to-agent
  interfaces (Anthropic's "agent-computer interface" concern), only the
  interfaces between agents and code. This is a direct fit.
- **ML-pipeline discipline skills** (baseline comparison, cross-validation,
  model interpretation, data-leakage prevention; notebook-to-production
  data contracts and deployment gates) — a genuine match for the shared
  fallback model's own quality control, not a generic add-on. Granted only
  to whichever agent works `/repos/data_Pipeline.md`, not system-wide.
- **`Rules Distill` / `Rules Distiller`** — extracts cross-cutting
  principles from installed skills into project-wide rules. A natural fit
  for keeping `guidelines.md` synthesized rather than hand-curated, since
  Team Lead is already its sole writer.
- **Stack-conditional coding-standards skills** (the marketplace has
  separate ones per language/framework — Python, Rust, TypeScript/React,
  Next.js, Nuxt, etc.) — the fix here isn't picking one, it's a rule:
  whichever one matches the tech stack Team Lead's Intake pass actually
  selects gets granted for that app; the rest stay out of the library
  entirely. This is the same "grant only what the current work needs"
  logic Skill Mastery already applies, just extended to stack-matching.
- **A code-quality scanning skill** (e.g. a Code-Review-style scanner or
  similar linting/auto-fix skill) as the literal tooling behind the
  Quality Rubric's structural-output and security dimensions, rather than
  building bespoke static analysis — pick one tier that matches this app's
  actual stakes, not the most comprehensive option available by default,
  per the same simplicity-for-task-size concern the Plan Self-Audit
  already tracks.
- **Not adopted:** full competing agent-orchestration skills surfaced in
  this category (e.g. a "generator-evaluator multi-agent harness," broad
  "ecosystem framework" skills) — same reasoning as Superpowers/Archon/
  Task Master: these duplicate Team Lead/Codex's actual job rather than
  filling a gap in it.
- **One new manifest requirement this category makes necessary:**
  several of these are paid, third-party marketplace products of unknown
  provenance, not open repos you can read before installing. `manifest.md`
  now records a **trust tier per skill** (built-in / adopted-open-source /
  marketplace-verified / marketplace-community) alongside classification
  and grants, and Team Lead's vetting checklist treats an unverified
  marketplace skill the same way the rest of this system treats anything
  else of unknown provenance — no different from why `.aiignore` and the
  sandbox boundary exist in the first place.

---

## Forward-Looking (not built yet — logged for later)

These are intentionally **not** implemented now, to avoid over-building
ahead of need, but the current design keeps them open rather than blocked:

- **Parallel feature building across multiple models.** Current interim
  step: a **queue** that only runs a feature once Team Lead confirms it does
  not intersect (shared files/dependencies) with whatever feature is
  currently in progress — full safety of non-collision without needing true
  concurrency or strict independence-grade boundaries yet.
- **Overture wrapper (later, multi-container):** once this moves past a
  single persistent VM, an outer wrapper's job is to spin up the additional
  containers/models needed for real concurrency. A separate model — not
  Intake, not Team Lead — takes your intended features and breaks them into
  independently-buildable problems *before* they ever reach a queue or a
  container. This is explicitly not built now; it's the natural next layer
  once true concurrency (below) is in place, not a redesign of anything
  above it.
- **True concurrency, later:** feature boundaries should eventually be drawn
  not just for modularity but for genuine independence — buildable by a
  separate model with zero visibility into sibling features. Git worktrees
  (already natively supported by herdr) are the planned isolation mechanism
  inside the sandbox, each feature on its own branch, merged by Team Lead.
- **Kubernetes migration.** The VM and an isolated container are the same
  underlying concept (sandboxed execution) at different scale. Nothing in
  the current design is VM-specific — the hardcoded reset layer, `.aiignore`,
  and sandbox boundary all translate directly (pod reset instead of VM
  reset, same enforcement). Planned as the eventual substrate once/if
  parallel building is built out, not a redesign of anything above.
- Running non-intersecting queue behavior for a while before ever handing
  two features to two genuinely concurrent models gives real evidence of
  how well Team Lead's boundary-drawing holds up under real use.

---

## Summary Diagram

```
You (PM / Team Lead persona-switch)
   ↕ /grill-me interview → features-list + project-plan + test-plan
     approval → escalation (2x, time-or-token) → Mission Control view →
     burn reports → finished app out
──────────────────────────────────────────
Mission Control (read-only, human-facing)
  Token budget, agent progress, time left, reset/audit notices.
  No relay or approval logic of its own.
──────────────────────────────────────────
Team Lead
  ├─ Hardcoded layer — every grading and enforcement decision lives here,
  │    so no model (including Team Lead's own) ever grades itself:
  │    sandbox reset · soft caps + invisible buffer · project-scope
  │    write-jail · sole writer to deep storage · Do Not narrowing diff ·
  │    hang/spec-problem diagnosis · full rubric via tooling (runtime,
  │    structural output, modularity, security) · integration checks ·
  │    burn reports · skill/tool grant allowlist + invocation caps
  └─ Model layer (Opus/Sonnet, separate from Codex — generative only):
       runs /grill-me · authors or adopts project-plan.md, gated by your
       approval · draws feature boundaries · maintains guidelines.md ·
       sole writer of app-level planning docs (one-way inherit for
       everyone else) · curates the skill/MCP-tool library and grants
       access per feature · runs the Plan Self-Audit (mechanical half
       hardcoded, judgment half labeled opinion) · resets itself — with
       the prior failure state, not blind — after a repeat spec-problem,
       either on the same feature twice or across enough features to
       implicate the plan itself; a 3rd occurrence discards
       project-plan.md and restarts from a fresh /grill-me pass
──────────────────────────────────────────
Vault (Obsidian, git-backed) + .aiignore (secrets excluded)
   deep storage [Team Lead write-only]: style-reference/, task-type-log.md,
     skills/ (library/, manifest.md, skill-invocation-log.md)
   /apps/app-name/ planning docs [Team Lead write-only, one-way inherit]:
     project-plan.md · spec.md · features-list.md · guidelines.md ·
     test-plan.md
   /apps/app-name/ execution files [directly writable, own scope]:
     run-log.md · features/feature-name/...
   future-parallel.md
──────────────────────────────────────────
Codex — plans tasks, writes/retires functional + non-functional tests
         black-box against spec.md only, never Claude Code's source;
         resets alongside Claude Code if its own feature boundary fails
         after rebuild
Claude Code — builder, sees spec only, patches on first failure / full
              rebuild on second, offloads context to Hermes
Hermes — temp cache for Claude Code and Team Lead's planning state,
         flushes to vault on every successful iteration
──────────────────────────────────────────
Sandbox — single persistent VM, reset only by the hardcoded layer
herdr — gives Codex, Claude Code, and Hermes each their own visible pane
         (blocked / working / done / idle); shows status only, never
         relays or decides anything between them
Startup/Session — one-click launcher resumes-or-inits off vault state;
         runs detached under herdr (view-only, so absence doesn't pause
         anything); notify hook piggybacks on existing approval/
         escalation/reset events, no new interruption cadence
```
