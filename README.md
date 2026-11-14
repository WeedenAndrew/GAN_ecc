# GAN_ecc

One AI writes the code. A different AI writes the tests. Neither ever sees
the other's work. Plain tooling, with no model involved, decides who was
right.

That is the whole idea, built on two rules:

1. **Nothing grades its own work.** The thing that writes the code is not the
   thing that checks it.
2. **Nothing can see what it is graded against.** The builder never sees the
   tests, so it cannot write code that merely passes them.

The name: a builder and a tester pulling against each other, like the two
halves of a GAN, built on the [ECC](https://github.com/affaan-m/ecc) agent
harness. See `NOTICE.md`.

---

## How a run works

```
              spec.md  (written and approved by a human)
                 │
       ┌─────────┴──────────┐
       ▼                    ▼
   TESTER (Claude)      BUILDER (Codex)
   writes tests         writes the code
   from spec.md only    from spec.md only
       │                    │
       └─────────┬──────────┘
                 ▼
     GRADER: pytest, then classify.py — no model has a vote
                 │
                 ▼
     PASS · CONTRACT (the names did not line up) · BEHAVIOUR (wrong answer)
                 │
                 ▼   only after the verdict is recorded
     REVIEWER (a higher-tier model) breaks the round down and reviews it
     → a report to the human, never to an agent still in the loop
```

- **The spec has a Contract section.** It names the module, the functions
  and their signatures, so both sides use the same names without ever
  talking.
- **Each side runs as its own process, in an empty folder of its own.** The
  tester's output is held in memory until the builder has finished, so the
  tests do not exist on disk while the code is being written. The tester's
  file tools and MCP servers are switched off.
- **Failures are split three ways, because the fixes differ.** A CONTRACT
  failure means the code never ran. `classify.py` says who broke the
  contract: the builder (it did not provide a declared name) or the tester
  (it used a name the spec never declared).
- **When the two sides run as Claude Code subagents,** a `PreToolUse` hook
  (`scripts/scope-guard.js`) enforces a declarative policy
  (`policy/scopes.json`). A denied read or write is refused, and the agent is
  told why.

## The reviewer

After the verdict is recorded, a final, higher-tier model reads **both**
sides, the tests and the code, and breaks the round down: what was built,
where the two sides read the spec differently, architectural drift, dead
code, accumulated cruft. Its report goes to a human.

It may see both sides because it runs **after** grading, so it cannot change
how either side was written. Its limit is about timing, not access. It runs
in a fresh session that ends when the report is written, and it never runs
mid-round. Its report is never handed to an agent still in the loop. It does
not grade either: the verdict stays with tooling. See the `reviewer` role in
`policy/scopes.json`.

**It can resize the models, by proposal.** Based on the project's scope and
on what the round showed, the reviewer may propose changing any role's model
or effort: raise the tester's effort after repeated failures on one rule,
lower effort for small clean specs, step up a tier only for large specs with
evidence. It writes the proposal to `review/<spec>/models.proposed.sh`, one
line per change with a reason. You apply it with
`bash harness/models-apply.sh <file>`, which checks every line, shows the
change and asks first. The reviewer cannot edit `models.sh` itself: that file
is run as code by `run.sh`, so the policy only lets the reviewer write under
`review/`.

**Status: designed, not wired.** The role, its model and its proposal route
are fixed and tested; no script runs the reviewer yet.

## Models

Every role has a pinned model and effort, chosen to be strong but
token-efficient, in one file: `harness/models.sh`. Changing a model is one
line there, or an environment variable at run time. Roles are bound to
positions, not to vendors.

| role | model | effort | why |
|---|---|---|---|
| builder | `gpt-6.1-sol` (Codex) | medium | OpenAI's recommended Codex model; ties GPT-6 Astra on Terminal-Bench 4.0 at one fifth of the price |
| tester | `claude-sonnet-5-5` (Claude Code) | medium | close to Opus on the same board, at lower cost |
| reviewer | `claude-opus-5-5` (Claude Code) | high | the higher tier, used once per round |

The two real runs below used Codex's default at the time, `gpt-6-astra`; the
pins took effect afterwards.

## A real run

The first real spec, `harness/specs/iaa-margin`, is a vehicle-profit
calculation for a separate project. Codex built it, Claude tested it, both
from the spec alone, on 2026-10-23:

```
  passed      65
  contract     0   names/signatures did not line up
  behaviour    0   ran, but the answer was wrong

  VERDICT  clean. Spec-only building worked for this feature.
```

The full evidence is in `harness/evidence/iaa-margin-2026-10-23/`: both
sides' output, both logs, the JUnit report, and a README listing what the run
does **not** prove. A second spec, `vincheck-normalize`, also graded clean;
its evidence is next to it.

## Running it

From **Git Bash**, not PowerShell's `bash`, which is usually WSL and does not
see Windows tools. You need `claude` and `codex` signed in, Node, and Python
with pytest.

```bash
cd harness
bash run.sh specs/<name>                 # one round: tester, builder, grade
bash run.sh specs/wordcount --stub       # no agents; must print 4 / 1 / 2
bash drill.sh drills/vincheck-normalize  # break each side on purpose
bash quest.sh specs/<name> --dry-run     # would this run be published?
bash quest.sh specs/<name>               # publish it, if it earned it
```

## The Gated Quest

`quest.sh` publishes a run only if it passes, and stops at the first failure:

| step | check |
|---|---|
| 0 | the tools exist: python, pytest, node |
| 1 | the guard tests pass, and the wordcount stub gives exactly 4 / 1 / 2 |
| 2 | the run's verdict is clean |
| 3 | spec anchors: the spec's `## Examples` pass as fixed tests on the code (`anchors.py`) |
| 4 | mutation score: bugs planted in the code must be caught by the tests, at or above 0.60 (`mutation.py`) |
| 5 | evidence committed to a `quest/<spec>-<time>` branch, then pushed |

It never touches `main` or the working tree; a human merges the branch. It
refuses to publish while harness files are uncommitted, because evidence from
uncommitted code cannot be reproduced.

**The drill's hole, closed by step 3.** Weak tests plus wrong code graded
clean and passed the quest (`drill.sh`'s weak-tests-broken-builder case). The
spec's exact-half example now blocks it. Step 4 grades the tests themselves:
the same weak tests against correct code are blocked because they catch too few
planted bugs. `gan.py` runs both checks before it places a module on its branch.

## Infrastructure from code — rule 29

Every agent that writes code declares the infrastructure it uses in the code
itself: the database, queue, scheduled job, storage or secret. Nothing gets
created any other way. In this loop:

- **Every spec has a `## Resources` section.** Each resource is listed as
  ``- database `vehicles` — stores each price by VIN``, or the section says
  `none`. `run.sh` refuses a spec without one before any agent runs.
- **The builder and the tester get the same house rules with the spec.**
  The rules are `policy/house-rules.md` plus the declaration syntax of the
  active profile in `policy/ifc.json`.
- **`harness/ifc_check.py` checks the build after it is written, before
  grading.** It blocks the round, blaming the builder, if the code:
  - contains an infrastructure file (Terraform, compose and similar);
  - makes infrastructure by hand (opens a database, calls a cloud SDK, reads
    a connection string);
  - fails to declare a listed resource; or
  - declares an unlisted one.

  The Gated Quest checks it again at step 2a.
- **The active profile is Nitric** (Python SDK 1.2.4), picked from a research
  run after `harness/spikes/nitric-pytest` passed on Windows. A spec that
  lists resources is graded with pytest running inside `nitric start`
  (`harness/nitric_pytest.py`; Docker Desktop must be running). A `none`
  spec stays plain pytest. `nitric up` is banned for every agent. The old
  stand-in profile stays only so the gate's own tests can prove profile
  switching.
- **Prove it without models:**
  - `python -m pytest harness/test_ifc_check.py` runs 48 unit tests, against both profiles;
  - `bash harness/test-ifc-loop.sh` checks the refusal and the house rules
    through `run.sh`;
  - `bash harness/drill.sh harness/drills/ifc-vehicles` runs three builds
    whose tests all pass, and the gate still blocks each;
  - `bash scripts/ifc-rule-check.sh` confirms every agent file in every repo
    carries the rule.

## Research before a spec — `research/`

`bash research/run.sh [--pair] <question-file>` runs one whole
`/deep-research` pass. A strong model writes the tool brief, cheap models
read, and a strong model writes the map. With `--pair`, a second pass runs on
the other CLI, and a fresh reader merges the two blind. It stops at YOUR
CALL, and each map's concepts go into a small index that the next run reads.
How it works, its models and its stub suite are in `research/README.md`.

**Planned next, not built:** one layer over research → `/grill-me` → this
loop → the Gated Quest, from "what do I want" to a pushed branch.

## What is not built

- **The reviewer.** Designed and its model pinned; not yet run by any script
  (GAN_ecc's Finish DoD, box 3).
- **Container isolation.** The ranked options are in the author's notes.

*(Updated 2026-11-12, pruning audit F02: "more than one round" was listed
here, but the round loop is built: `harness/rounds.sh` / `rounds.py`, with
`harness/drill-rounds.sh` as its proof, 104 passed on 2026-11-12.)*

## Repository map

```
harness/run.sh         one round
harness/models.sh      which model fills each role
harness/models-apply.sh  apply a reviewer's model proposal, after you see it
harness/classify.py    the three-way verdict and contract blame
harness/quest.sh       the Gated Quest
harness/drill.sh       deliberate breaks, one side at a time
harness/specs/         specs; run/ output is not tracked
harness/evidence/      kept runs, each with its own README
harness/drills/        the canned breaks
policy/scopes.json     who may read and write what (data)
scripts/scope-guard.js the hook that enforces it (code)
docs/archive/          the earlier plan-README and design history
research/run.sh        one /deep-research run: brief, workers, map, pair, reader
research/models.sh     which model fills each research stage
research/concepts.md   the concept index each finished map adds to
research/test/stubs.sh proves the research DoD boxes 1–4 with stand-in CLIs
```

MIT licensed. See `LICENSE` and `NOTICE.md`.

## Build sessions and the scope guard (Andrew, 2026-11-14)

The scope guard (`scripts/scope-guard.js`, `policy/scopes.json`, loaded by
`.claude/settings.json`) governs the round loop's own agents: the generator,
verifier, grader and reviewer. A build session that Andrew starts himself to
change the harness is not one of them. He starts it in
`C:\Users\andre\Desktop\projects`, outside GAN_ecc, where the guard is not
loaded. Such a session never sets `GAN_ROLE`, and never edits `policy/`,
`scripts/scope-guard*.js`, `.claude/` or `hooks/`. Andrew checks every commit
it makes (`git show --stat`) for those paths before it is pushed.
