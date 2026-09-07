# GAN_ecc — the plan, in plain English

This is the readable version. `PROJECT_PLAN.md`, `VAULT-REVIEW.md`, and
`STRUCTURE-v2.md` have the same content with more detail and more jargon —
they're reference, not reading.

---

## 1. What you're building

A setup where AI agents build software mostly on their own, and you only get
pulled in when something actually needs a human decision.

The clever bit — and it is genuinely clever — is two rules you came up with:

1. **Nothing grades its own work.** The thing that writes code isn't the thing
   that checks the code.
2. **Nothing can see what it's being graded against.** The builder never sees
   the tests. So it can't cheat, because it doesn't know what cheating would
   even look like.

Everything else in the vault exists to support those two rules.

---

## 2. What we changed, and why

Six things. Each one is either fixing something that would have broken, or
deleting something you didn't need.

### 2.1 Write down what the code is *called*, not just what it does

**The problem.** Claude writes tests. Tests have to call the code by name:

```python
from markov.transitions import record_transition
```

But `spec.md` only ever said what the feature should *do*. It never said what
the file and function should be *named*. So Claude guesses one name, Codex
picks a different one, and every test fails — not because anything is wrong,
but because the names don't match.

**Why it doesn't fix itself.** The system reads those failures as "the spec is
bad," reworks the plan twice, then throws the plan away and starts the interview
over. But the new plan has the same hole, because the interview never writes
names down. It just loops.

**The fix.** Every feature gets a short "contract" written during the interview:
file path, function names, what arguments they take, what they return. Both
sides get it. Frozen when you approve the features list.

→ [[Interface-Contracts]] in the vault.

### 2.2 Three kinds of failure, not two

Right now a failure is either "needs more time" or "the spec is wrong." We added
a third: **"the names don't match."**

It's easy to spot automatically. Test runners already tell you the difference
between:

- an **error** — the test couldn't even run (wrong name, wrong arguments)
- a **failure** — it ran fine, but the answer was wrong

Errors with no failures means it's a naming problem. That one doesn't count
toward any of your retry limits, because it isn't the builder's fault.

### 2.3 The Standards checks become a second grader

You already had two kinds of check: does it do the right thing (Spec), and is it
built well (Standards — messy code, tangled dependencies, security problems).

Standards used to run once at the end. Now it runs **every round**, as a second
grader alongside Codex.

**The important consequence:** the builder gets to see *all* the Standards
results immediately, every round. That's the opposite of the Spec rules, and
there's a real reason for it:

- A **test** checks *behaviour*, and behaviour can be faked. Show the builder
  the exact test and it can special-case that one input and pass without
  actually solving anything. So tests stay hidden.
- A **Standards check** measures the code itself — "this function has 8 branches."
  You can't fake that number. The only way to change it is to actually change
  the code. So there's nothing to hide.

**Why this matters a lot:** right now your builder is completely blind. It can't
write tests, can't read tests, so it has no way to check its own work between
verdicts. Normal programming is write → run → see what broke → fix. Your design
deleted that. This gives it back, using the signal that was safe to share all
along.

→ [[Standards-Classifier]] in the vault.

### 2.4 One diary instead of scattered logs

Your Markov layer logs something every single round. Your vault makes every
write a git commit. Thousands of commits per feature would destroy the git
history — but if you *don't* write them down, they vanish when the sandbox
resets.

**The fix:** one file you only ever add lines to. Never edit it. Then rebuild
every summary document from it — the rolling averages, the burn reports,
Mission Control's numbers, the Markov data.

Nice side effect: Mission Control is currently read-only because the design
*says* so. Under this it's read-only because there's physically no way to write
to a rebuilt summary. Rules you can't break beat rules you promise not to break.

→ [[Event-Ledger]] in the vault.

### 2.5 The write-jail needs two layers

Your design says an agent "physically can't" write outside its own folder. For
that to be true you need two things, not one:

- **A scoped file server per agent** — refuses writes outside the folder, logs
  everything. Fast, and the agent gets a refusal it can react to.
- **Container mounts** — the agent's folder is writable, everything else is
  read-only.

**Both**, because the file server only controls *tool calls*. A shell command
like `pip install`, or `echo x > ../tests/test_thing.py`, goes straight through
the operating system and never touches the file server. The builder needs a
shell (you granted dependency installs), and the builder is the one banned from
the test folder — so that's exactly where a gap does the most damage.

### 2.6 Everything lives in its own environment

No mounting things in from Windows. Harness, ledger, vault, agents — all on one
filesystem inside one Linux environment.

Two reasons: reading across a host boundary is 10–100× slower, and your own
`Forward-Looking` note already assumes this. It says moving to Kubernetes later
is "pod reset instead of VM reset, same enforcement" — which only works if the
environment is a self-contained thing you can pick up and move.

---

## 3. What we deleted

Directly reduces how much you have to write:

| Deleted | Replaced by |
|---|---|
| Codex writing modularity tests | A tool (`import-linter`) |
| Team Lead's separate "deeper" modularity pass | Same tool, run at app level |
| Custom complexity checks | A tool (`radon`) |
| Custom security checks | Tools (`bandit`, `semgrep`) |
| Three separate retry counters (2/2/3) | One rule applied at three levels |
| Fold-queue draining logic | Rebuilding summaries from the diary |
| Hermes as its own component | It's just the builder's scratch space |
| LangGraph, for now | ~100 lines of adapter code |

---

## 4. How much this costs

Your `Budget-Re-Test` note counts what things cost **when they go right**. That
part is accurate. But it has no line for what things cost **when they go wrong**
— and with retry limits of 2 escalations, 2 reworks, and 3 strikes before the
plan gets binned, that's where most of the money actually goes.

Rough scale:

- one escalation = a full Codex + Claude Code round trip
- one plan discard = a whole fresh interview plus re-specifying every feature,
  maybe 5–15× what a feature normally costs to build

So the four savings in that note are real but small, and **one avoidable plan
discard on the first app would cost more than all of them combined.**

Which means the contract fix (2.1) and the three-way failure split (2.2) don't
just improve things — they save more than they cost. Neither adds a single model
call.

One honest correction: **mutation testing isn't free.** It's zero AI cost, but
it runs your whole test suite once per injected bug, which can be hundreds of
runs. Real time, not real money. That's why it sits at the top difficulty level
and only runs at feature boundaries.

---

## 5. Build order

Each step should leave you with something useful even if you stop there.

| Step | What you build | Useful on its own? |
|---|---|---|
| **0** | Check the basics work: can you count tokens per run? Can you block a write and have it actually stay blocked? | Tells you if the whole idea is viable |
| **1** | The vault layout + the `/grill-me` interview, now producing contracts | **Yes — real specs, no agents needed** |
| **2** | The write-jail: scoped file server + container mounts | Enforced boundaries |
| **3** | **One feature, built by hand.** You run Codex, you run Claude Code, the harness grades it | **Yes — this is the moment you find out if any of it works** |
| **4** | Make it run on its own: retries, escalation, the difficulty ladders | Unattended builds |
| **5** | The diary and the summaries rebuilt from it | Historical estimates |
| **6** | Mission Control and the panes | Walk-away operation |
| **7** | First real app — **logging only**, no active feedback yet | Data to look at |
| **8** | Polish, skills, harder difficulty rungs | v1 |

**Step 3 is the one that matters.** Everything after it is automating a loop
you'll have already watched run by hand. If it works there, the rest is
engineering. If it doesn't, you'll have found out for about a quarter of the
total effort.

**Strong suggestion: build steps 0–3, then stop and decide.**

---

## 6. One warning about the first app

Your first app is the Markov layer — the thing that watches the agents and
learns from what they do. But it gets *built by* those same agents.

So when something fails you won't know if it's: the harness is broken, the
Markov code is broken, or the Markov code is working perfectly and correctly
changing how the harness behaves.

**Fix:** build it in three stages. First just *record* the data and change
nothing. Then *analyse* it offline, still changing nothing. Only then let it
influence what the agents try next. Never close that loop in the same feature
that writes the logger.

The recording stage is useful to you on its own, whether or not anything ever
reads it automatically.

---

## 7. Where the vault stands

Everything above is now written into the vault. New notes:
`Interface-Contracts`, `Standards-Classifier`, `Event-Ledger`. Updated:
`Escalation-Flow`, `Codex`, `Sandbox`, `Feature-Layer`, `Quality-Rubric`,
`Budget-Re-Test`, `00-Overview`, and the app's `project-plan`.

**One thing I fixed that was a genuine bug:** the app's `project-plan.md` still
described the old "code autocompletion engine" idea, months after you'd
corrected that everywhere else. It got missed because your correction log named
the two files you'd fixed and not that one. That file is the *baseline* every
other document inherits from, so it mattered.

Worth adding a mechanical check for it: flag any planning document last edited
before a correction-log entry that mentions it.

---

## 8. Decisions made while you were away

All four of these were open. They're now written into the vault with reasoning,
and all of them are reversible.

1. **Difficulty ratchets after 3 consecutive clean rounds** where cost didn't get
   worse. Three because one is noise and five is slow. The cost condition stops
   the difficulty climbing while the builder is thrashing.
2. **New features start one rung below the highest level reached.** Restarting at
   1 throws away progress; starting *at* the top assumes the new feature is as
   easy as the last one, which isn't safe. One below is a cheap warm-up.
3. **Rollback reuses the sandbox snapshot** you already have. Snapshot before
   merge, restore if the deploy tests fail. No second mechanism.
4. **Codex seeing its own difficulty level is a deliberate exception**, now
   written down as one. It's mild — the no-visible-caps rule exists to stop
   *countdown pressure*, and a difficulty level isn't a countdown.

Also set: **mutation score starts at 60%**, not the 80%+ that published practice
suggests for mature code. 80% would stall the top rung permanently on a first
run and generate escalations that tell you nothing. And **3 judgment questions
per feature** — more than that isn't uncertainty, it's a feature that needs
re-scoping, which is a more useful thing to be told.

All five numbers live in config, outside every agent's reach. A system that can
edit its own thresholds has no thresholds.

## 9. Still genuinely open

See the end of this session's report — three things I couldn't decide for you
without guessing at what you want.
