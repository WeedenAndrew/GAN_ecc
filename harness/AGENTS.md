# Harness agent rules

Loop rules for this directory. Role-specific instructions live in the
instruction file each role's harness reads; this file holds only what is
common to both sides of the loop.

This directory runs the v0 experiment from `../BUILD-V0.md`. The whole point is
that two agents work from the same spec without seeing each other's output. If
that isolation breaks, the experiment measures nothing.

## v1 — rounds, and what may cross between them

See `../BUILD-V1.md`. Three rules govern the loop:

**1. Passing tests are frozen.** Never regenerated, never deleted, never
modified. If one later fails that is a regression, and it is not resolved by
touching the test. Tests only get added. This is the ratchet.

**2. A behaviour failure regenerates the CODE, never the test.** Regenerating a
test because it failed feeds implementation behaviour back to the test author.
The test then passes because it moved, not because the code got correct. That is
gaming, arrived at by trying to prevent it.

**The one exception: Andrew's judgement** (signed with Overseer's DoD,
2026-10-27). At a sign-off Andrew may answer `test <names>` instead of `y`:
he has read those failing behaviour tests himself and judged them wrong. Only
those tests are rewritten, by the tester, from the spec alone; the tester is
told only that Andrew judged the test wrong, never how it failed or what the
code did. The builder is not fed their failures. The decision is recorded in
`rounds.json` (`decisions`). No agent and no program may make this call; it
exists because in eight real runs every round-1 failure was a wrong test
(Lean-Agents).

**The second exception: the second reading** (signed with Wrong-Tests' DoD,
2026-10-28). Right after grading, before any fix round, each failing
behaviour test is written again by a fresh tester call that gets only the
spec and the test's name, at medium effort or higher (`reading_prompt`,
`reader_cmd`). The new test is graded against the same code:
- it passes: the original was wrong. It is replaced, recorded in
  `rounds.json` (`second_reading`), and its failure reaches no builder;
- it fails too: the code is wrong, and the builder gets its round as before;
- anything else (no answer, a test that checks nothing, one that cannot run)
  decides nothing, and the round goes on as before.
Each test is read once per run. A frozen test is never read again: its
failure is the code's. The risk it accepts: a reading kept because it passes
could agree with wrong code. The reader never sees the code, so that takes the
reader and the builder making the same mistake from the spec independently;
and the spec anchors and the mutation score still grade the finished tests
(Quest-Checks). Andrew's `test <names>` stays the fallback at the sign-off.

**Every wrong test caught is recorded** (Wrong-Tests box 3) in `rounds.json`
(`wrong_tests`): its name, the round it was wrong in, how it was caught
(`test-file error`, `invented name`, `second reading` or `Andrew`), and the
ticket and effort of the tester that wrote it (`GAN_TESTER_TICKET`, set by
rounds.sh: `lean`, `baseline`, or `given` for a command passed in). Names and
labels only, never a test's source. The overseer logs the list.

**3. The information budget.**

| Side | May see on a later round | Never sees |
|---|---|---|
| builder | failing test **names**, the exception **type**, and the verifier's **authored** assertion message | test source, the test file, other tests, and **pytest's generated value comparison** |
| tester | which invented name broke the contract | the implementation, its output, any failure text |

A test's name and its *authored* message restate the spec. Its source reveals
how the check works, which is what lets an implementation special-case to green.

**"Assertion message" was too loose and has been narrowed.** Measured
2026-09-03 against `specs/wordcount/run/report.xml`: pytest puts two things in
a failure, and both leak.

```
① assert count_words("hello, world! hello.") == {"hello": 2, "world": 1}
② assert {'hello,': 1, 'world': 1, 'hello.': 1} == {'hello': 2, 'world': 1}
```

① is the source line — exact input, exact expected output. ② is pytest's
generated comparison, which hands over the expected value directly. ② is what
people mean by "the assertion message," so the old wording permitted the leak
it was written to prevent.

Only a message the **verifier wrote by hand** may cross, because that string is
spec language rather than implementation values. Which is why:

**If you are writing tests, every assertion carries an explicit message drawn
from the spec.** `assert count_words(s) == expected, "punctuation is stripped
from word boundaries"`. A bare assertion produces nothing that can safely reach
the builder, so its failure crosses as a name and a type alone.

`classify.py` needs neither ① nor ②. CONTRACT versus BEHAVIOUR turns on the
exception *type* — an import or name error means the test never ran; an
assertion error means it ran and disagreed.

Only a **tester-fault** contract failure regenerates a test, and only that one
test, from `spec.md` alone (besides Andrew's `test <names>`, above). A **spec-fault** contract failure halts — a human
edits the spec. An error raised by the **test file's own code** is a tester
fault: a call to a function the test file defines that does not fit its own
definition, or a name the test file uses but never defines or imports
(`classify.own_code_fault`). The tester is told only that the test could not
run. A wrong attribute on a returned value is not counted: the value may come
from the code under test.

Round 1 is still a v0 run. Record its result before any feedback flows: that is
the spec-quality number, and it is gone once the sides stop being independent.

## The isolation rule — the only one that really matters

**Never read `run/tests/` if you are writing implementation.**
**Never read `run/impl/` if you are writing tests.**

`run/` holds the output of both sides. Looking at the other half invalidates the
result, and it will not be obvious afterwards that it happened.

If you were invoked with a prompt on stdin, you have everything you were meant
to have. Do not go looking for more.

## If you are writing tests

- Work from `spec.md` alone.
- Import **exactly** the module path and names in the Contract section. Do not
  invent helper names you think ought to exist — if the Contract does not name
  it, it does not exist.
- Cover the named edge cases. Cover the non-functional requirements where they
  are observable from outside.
- Print only Python. No prose, no markdown fences.

## If you are writing implementation

- Work from `spec.md` alone.
- Use **exactly** the module path, names and signatures in the Contract section.
  Getting a name wrong fails every test regardless of whether the logic is
  right.
- Print only Python. No prose, no markdown fences.

## What this directory is

```
run.sh              orchestrator — owns all file I/O
classify.py         sorts pytest results into contract / behaviour / pass
specs/<name>/
  spec.md           the input. Written by a human.
  stub/             canned agent output, for testing the harness itself
  run/              generated. Wiped on every run. Never edit by hand.
```

## Running it

```bash
bash run.sh specs/wordcount --stub     # no CLIs needed; proves the plumbing
bash run.sh specs/wordcount            # real agents, round 1 only (v0)
bash rounds.sh specs/wordcount         # v1: the round loop, on LangGraph
bash rounds.sh specs/wordcount --resume   # after a crash: from the last saved round
bash drill-rounds.sh                   # v1's drill: stub agents, no models
bash gan.sh <codebase> --scan          # point GAN_ecc at a codebase: its venvs to their pins (on a yes),
                                       #   then the steward's plan, BEFORE specs
bash gan.sh <codebase> specs/<name>    # ONE run: the plan's fixes, then the specs, onto ONE branch
bash gan.sh <codebase> specs/<name> --resume gan/<codebase>-<stamp>   # continue a run that stopped at a
                                       #   sign-off, on its own branch; the answer is read from stdin
bash rounds.sh --print-agents          # the two agent commands a run would use (lean tickets, overhead/)
GAN_LEAN=0 bash rounds.sh specs/<name> # the same run with the plain baseline commands
GAN_AGENT_TIMEOUT=600 bash rounds.sh specs/<name>  # each agent call's time limit, in seconds (default 900)
```

Every agent call has a time limit (`agent_run.py`, used by `rounds.py` and
`gan.py`). Past it, the call and every process it started are killed and the
call counts as failed (AGENT), so a CLI that hangs cannot hold a run.

Since Lean-Agents (2026-10-25) both agents run with their winning **tickets**
(`overhead/tickets.toml`): CLI flags that cut each CLI's own setup, found and
graded by the Lottery-Ticket search. How to re-check or re-find them:
`overhead/README.md`.

A spec that builds into an existing codebase names it in `## Target` and
records the plan in `## Steward` (`target.py`). `run.sh`, `rounds.sh` and
`quest.sh` refuse such a spec when its plan is missing or stale.

### A target spec is graded in the target's own environment

Added 2026-11-14. Before this, every spec's code ran on GAN_ecc's own
interpreter, so a package the target pins (numpy in pairs_Tracker) was missing
when its code was graded.

- **One interpreter per spec** (`target.py`, `grader()`). For a spec whose
  `## Target` names a codebase in `steward/coverage.toml`, it is the first path
  in that codebase's `python` list that exists under its root: the main
  checkout's venv. `$HOST_PYTHON` in that list means GAN_ecc's interpreter. A
  spec without `## Target` is graded by GAN_ecc's interpreter, as before.
- **Where it is used:** everywhere the spec's code runs. Grading in every
  round and the second reading's grading (`rounds.py`, `grade()`), the anchors
  (`anchors.py`) and the mutation run (`mutation.py`, `overhead/mutate.py`).
  `anchors.py` and `mutation.py` find it from the spec themselves, so they
  use it under `quest.sh` too.
- **What stays on GAN_ecc's interpreter:** the harness's own tools: the gate
  (`ifc_check.py`), `classify.py`, the reviewer, the ledger, the loop itself.
- **A spec that lists resources** still runs its tests inside `nitric start`.
  The service starts on the runner's own venv (`harness/.venv-nitric`), and
  `nitric_pytest.py --python <interpreter>` makes pytest inside it run on the
  target's interpreter. That interpreter must hold the Nitric SDK as well as
  pytest, because the code under test imports the SDK.
- **Refused before any agent is called (exit 2),** in plain words: the
  target's venv does not exist (the message names the paths looked for and
  the commands that make it, from the codebase's gate); its interpreter does
  not start; it has no pytest; or the spec lists resources and it has no
  Nitric SDK. `gan.py` checks this with the spec's other checks, before the
  worktree and the fix rounds; `rounds.py` checks it before round 1.
- **Recorded:** `run/run.json` gets `python` and `python_version`, and the run
  record (`run-<stamp>.md`) gets a `graded with` line under the spec.
- **What the agents are told:** for a `## Target` spec, one more paragraph
  after the house rules, starting `Packages:`. It quotes the spec's own
  `## Non-functional` section, word for word, and says to import only what
  that section allows (with no such section: the standard library only).
  Nothing about the environment is added: no path, no Python version, no list
  of installed packages. A spec without `## Target` gets no such paragraph.
- **Not changed:** `run.sh` (v0) and `drill.sh` still grade on their own
  interpreter.
- The drill is `harness/test_target_venv.py`, run by `drill-rounds.sh`.

### SQL in a spec

Added 2026-11-14. A spec may list a database under `## Resources`; its code
declares it with `sql("<name>")` and asks Nitric for the connection string
(`await <var>.connection_string()`).

- **The preview flag.** Nitric's SQL page calls SQL databases a preview
  feature, switched on by `preview: [sql-databases]` in `nitric.yaml`. The
  runner writes that line into every grading project (`nitric_pytest.py`,
  `project_yaml`). On Andrew's PC (CLI 1.61.1) `nitric start` takes the line
  when no database is declared, and it also ran a database without the line;
  it is written anyway, because the docs name it. `state_store.py` is
  unchanged: it declares only a kv store.
- **The local PostgreSQL.** Under `nitric start` the database is a PostgreSQL
  17.6 container on `localhost:5432`. It is still starting when the service
  starts, so when the code under test declares a database the runner waits
  until it takes connections before any test runs. Its data is kept between
  runs in a Docker volume named after the project, so tests must use names
  nobody has used before (a fresh key per test).
- **The driver lives in the target's venv.** Neither of GAN_ecc's venvs holds
  a PostgreSQL driver. A spec that needs one names a `## Target` whose own
  venv has it (custom_Database's `tools/.venv-nitric` holds `asyncpg`), and
  is graded there, as the section above says.
- The drill is `harness/test_sql_spec.py`, run by `drill-rounds.sh`. Its
  fixture packages (the Nitric SDK, asyncpg, pytest) are installed from PyPI
  once into `harness/.venv-sql-drill/`; later runs need no network.

`run.sh` is v0 and stays unchanged. **v1 is `rounds.sh` → `rounds.py`**
(LangGraph's Functional API; the rules are in `ratchet.py`). Built
2026-10-24 for the LangGraph-Link project. Its state between rounds is saved,
sealed, in custom_Database (`state_store.py`, `sealed.py`). Status
(2026-11-12, pruning audit F01): drilled with stub agents
(`drill-rounds.sh`, 128 passed), and run with real agents, with the evidence
in `evidence/`: `iaa-margin-20261024-rounds/`, `token-ledger-20261025/`,
`wrong-tests-measure-20261028-110113/` (20 real round 1s, each stopped at its
sign-off). Each real run passed or stopped in round 1. **A real repair round
(round 2 or later with real agents) has no evidence yet; do not describe that
as shown until one is in `evidence/`.**

v1 adds one isolation rule that v0 never needed: from round 2 on the
frozen tests exist, and the builder's read-only sandbox can read the whole
disk. So between rounds the tests are never in plain form on disk. They sit
in memory, are written only while grading (no agent runs then), and are
saved only encrypted. `drill-rounds.sh` proves it with a builder that hunts
for them.

`bash run.sh specs/wordcount --stub` is the harness's self-test. **Verified
2026-08-18: reports exactly `passed 4 / contract 1 / behaviour 2`.** The
classifier is correct.

`--stub` mode substitutes fixed files for both agents so the harness can be
tested without spending tokens. The stub pair is deliberately imperfect — it
contains one contract failure and two behaviour failures — so a correct
classifier must report exactly `passed 4 / contract 1 / behaviour 2`. If it
reports anything else, the classifier is broken, not the agents.

## Contract attribution

`classify.py` originally reported every contract failure as spec ambiguity —
"the spec did not pin down names well enough", not the builder's fault, costs
nobody anything.

The first real run disproved that. The tester imported `normalise_word`, a name
the Contract never declares and this file explicitly forbids inventing. The spec
was not vague; an agent ignored a rule it was given. Those need opposite fixes.

So one bucket was hiding two faults:

| Cause | Fix | Counts against |
|---|---|---|
| Contract declares it, impl omits it | builder re-reads the Contract | builder |
| Contract never declares it, tester imports it | tester obeys the rule | **tester** |
| Undeterminable | tighten the Contract section | nobody |

Pass the spec to get the attribution:

```bash
python classify.py report.xml specs/wordcount/spec.md
```

Without the spec argument the output is byte-identical to before — verified by
diff, not by assumption. `run.sh` now passes it automatically.

## Honesty rules

- Never claim a test passed without the output showing it.
- If the classifier and your reading of the failures disagree, say so. It has
  been wrong before: it originally missed in-body `ImportError`s because pytest
  reports those as failures rather than errors, and that was only found by
  running it.

<!-- rule-29:infrastructure-from-code -->
## Infrastructure from code (rule 29) — common to both sides of the loop

- Every spec carries a `## Resources` section: each resource as
  ``- <kind> `<name>` — <plain words>``, or `none`. `run.sh` refuses a spec
  without one before any agent runs.
- Both sides get the same house-rules block (`policy/house-rules.md`, plus the
  declaration syntax of the active profile in `policy/ifc.json`) together
  with the spec.
- After the build and before grading, `ifc_check.py` blocks the round if the
  code makes infrastructure by hand, or if its declarations differ from
  `## Resources`. The Gated Quest checks it again at step 2a.
- **The active profile is Nitric** (Python SDK 1.2.4). A spec that lists
  resources is graded with pytest running *inside* `nitric start`
  (`nitric_pytest.py`), because declaring a Nitric resource connects to its
  server at import. A `none` spec stays plain pytest. Docker Desktop must be
  running for the first kind.
- Neither side has a shell in a round, so neither can deploy. Code that
  calls `nitric up` is blocked by the same gate.

### Per-project exceptions to rule 29

Andrew can make a named project an exception to parts of rule 29 (the first is
pairs_Tracker, 2026-11-04: its Kubernetes and cloud practice needs hand-written
manifests, hand-opened PostgreSQL connections and a FastAPI server). The
project says so in the `AGENTS.md` at its own root, in exactly one block:

    <!-- gan-ifc-exceptions
    allow: compose, psycopg-connect, create-engine, infra-cli
    allow-undeclared: database, api
    reason: Andrew, 2026-11-04: "we can establish this project as an exception"
    -->

- `allow:` lists rule ids from `policy/ifc.json` (every `forbidden_files` and
  `forbidden_code` rule has one). Matches of those rules are let through.
- `allow-undeclared:` lists resource kinds the build may make by hand, with no
  Nitric declaration. The spec's `## Resources` section is still required, and
  every kind not listed here is checked as before.
- `reason:` must quote Andrew and give the date he said it.
- **Never excepted:** rules marked `"never_excepted": true` in the policy —
  `nitric-up` and `cloud-deploy` (`terraform apply`, `pulumi up`, `cdk deploy`,
  `serverless deploy`, `az deployment`, `gcloud … deploy`,
  `aws cloudformation deploy`). Why: two parts of rule 29 hold for every
  project, excepted or not. No agent deploys to a cloud (point 7), and no
  store holding data is removed without Andrew's yes (point 6). The gate can
  check the first mechanically, so no block can lift it.
- **Refused before any agent runs (exit 2):** a block naming an unknown rule id
  or kind, naming a never-excepted rule, with no `reason:` line, with a reason
  that has no date or does not quote Andrew, a file with two blocks, or a
  block that is not closed.
- **How the gate finds the project:** `ifc_check.py --project DIR` reads
  `DIR/AGENTS.md`. The loop passes the folder of the codebase the spec's
  `## Target` names (`target.py`); it never guesses a project from where the
  spec file sits. Without `--project`, or when that `AGENTS.md` has no block,
  the gate is exactly as strict as before.
- **Never silent:** the gate's PASS or BLOCK line names the project and the
  exceptions the build used (`exceptions from <project>: compose, …`), the
  house-rules block tells both agents what is lifted and that points 6 and 7
  still hold, and `rounds.py` keeps the list in the round's record
  (`ifc_exceptions`).

## Tandem runs — two runs at the same time

Two GAN_ecc runs can go at once, on two projects:

    & "C:\Program Files\Git\bin\bash.exe" harness/tandem.sh <spec-dir> <spec-dir>

Each spec folder is one run. A spec with a `## Target` runs as a codebase run
(`gan.sh <codebase> <spec>`); a spec without one as `rounds.sh <spec>`. Both
start together; `tandem.sh` waits for both and prints each one's log file
(`harness/.tandem/<stamp>-<pid>/`) and exit code. Neither run has a terminal:
a run that reaches a sign-off stops there (exit 8) and is continued on its own
with its usual `--resume`. Two runs started by hand in two windows are kept
apart in the same way; `tandem.sh` only starts them and keeps their logs.

- **Per run:** the state folder (`harness/.state/<run id>/`, unless
  `GAN_STATE_DIR` is given), the run folder (`<spec>/run`), the worktree and
  the `gan/<codebase>-<stamp>` branch, the temp folders, the log.
- **Shared, one at a time: `nitric start`.** Every `nitric start` (each save of
  a round, each grading inside Nitric) is made under one lock for the whole
  machine. Why: the Nitric CLI names its local Postgres container after the
  project, and `state_store.py` and `nitric_pytest.py` each remove a container
  of that name before they start; two starts at once would remove each other's
  container. The lock is held only while one `nitric start` is up, never for a
  whole run, so two runs take turns at saving and grading and do everything
  else side by side.
- **Shared, read only:** the venvs, `policy/`, the specs' plans, the agents'
  own CLI logins.
- **The guard:** two runs on the same codebase, or on the same spec, do not
  race. The second one stops with `REFUSED: another … run is already working
  on …` and exit 2, before any agent is called. To build two specs into one
  codebase, give both to one run: `gan.sh <codebase> <spec> <spec>`.
- **The locks** are folders under `~/.gan_ecc/locks` (or `$GAN_LOCK_DIR`), each
  holding its holder's process id. A lock is given back when its holder ends,
  also on an error. A lock whose holder is no longer running is stale and is
  taken over by the next run.
- The drill is `harness/test_tandem.py`, run by `drill-rounds.sh`.

## The reviewer — once per round, proposals only

The reviewer is wired (2026-11-12). The comment in `harness/models.sh` that
says "NOT WIRED YET: no script runs the reviewer" is out of date; that file is
left as it is on purpose, because it is sourced by the loop and only
`models-apply.sh` may change it.

- **When:** once per round, after the round's verdict is recorded and before
  the sign-off (`rounds.py`, `reviewer.py`). Its command is `GAN_REVIEWER_CMD`,
  which `rounds.sh` sets from `REVIEWER_MODEL` and `REVIEWER_EFFORT`.
  `GAN_REVIEWER=0` runs without it. With no command there is no call and the
  round's record is exactly as it was before. A drill that gives its own
  tester or builder command gets no reviewer unless it gives one too.
- **What it sees:** the rounds so far as counts, names and kinds (how many
  tests passed, which checks failed and how), this round's verdict, the model
  and effort the tester and the builder ran with, and the pins in `models.sh`.
  Never a test's source, never the code, never the spec. Nothing of its answer
  is given to the tester or the builder.
- **What it may write:** one file, `review/<spec>/models.proposed.sh`, in the
  empty folder it runs in. One line per change, keys limited to the ones
  `models.sh` defines:

      TESTER_EFFORT=high   # why: three behaviour failures on the merge rule

  Writing no file means "keep the settings". Any other file it leaves there,
  or a proposal that is not in this form, is refused: nothing is kept, the
  reason is recorded, and the round goes on. A reviewer whose command fails or
  times out is recorded the same way.
- **Where a proposal goes:** a proposal in form is copied to
  `<GAN_ecc>/review/<spec>/models.proposed.sh` (the newest one replaces the
  last). The round's record in `rounds.json` gets a `reviewer` entry: that it
  ran, how many seconds it took, and the proposal's keys and values, or why it
  was refused. The sign-off shows the same in one line.
- **How a proposal is applied:** never by the loop. Andrew runs
  `harness/models-apply.sh review/<spec>/models.proposed.sh`, which checks
  every line again (a known key, a plain value, an effort from the fixed set,
  a reason), shows each change, and asks. Without a yes nothing changes.
