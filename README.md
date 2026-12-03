# GAN_ecc

**Update, 2 December 2026:** the loop now builds and grades code in
[five languages](#languages); TypeScript, Rust and C#, the three new ones, were
each proven blind in round 1 (Rust after one contract fix).

**Update, 30 November 2026:** the loop now runs from a herdr workspace. An
Overseer chat plans and stages each job; Andrew signs it in that chat; the
universal watcher runs it and wakes the Overseer when it finishes. In this
span the loop built **five specs across two new projects, every one clean in
round 1**. See [The Overseer in herdr](#the-overseer-in-herdr).

**One AI writes the code. A different AI writes the tests. Neither ever sees
the other's work. Plain tooling, with no model involved, decides who was
right.**

GAN_ecc is a build loop for AI coding agents (Claude Code and Codex) that
lets them build features mostly unsupervised, and pulls a human in only for
decisions that need one. It rests on two rules:

1. **Nothing grades its own work.** The agent that writes the code is not the
   agent that checks it.
2. **Nothing can see what it is graded against.** The builder never sees the
   tests, so it cannot write code that merely passes them.

The name: a builder and a tester pulling against each other, like the two
halves of a GAN, built on the [ECC](https://github.com/affaan-m/ecc) agent
harness. See `NOTICE.md`.

## What it has measured

Every number below comes from a kept run in this repository, not from an
estimate.

| result | evidence |
|---|---|
| First real spec, built and tested blind from the spec alone: **65 passed, 0 contract, 0 behaviour** | `harness/evidence/iaa-margin-2026-10-23/` |
| Weak tests plus wrong code once graded clean. The Gated Quest now **blocks** that case with spec anchors and a mutation score | `harness/drill.sh`, `harness/anchors.py`, `harness/mutation.py` |
| Lean prompts ("tickets") vs the full prompts, tester cost as the CLI reports it: **−45%** on the hard spec, about **−75%** on iaa-margin (5 runs each, small samples) | `harness/evidence/wrong-tests-measure-20261028-110113/` |
| Research runner with a shared source cache: **178,224 → 64,649 input tokens** (−64%) for the same question | `research/evidence/cache-proof7-vs-12/` |
| Harness test gate: **149 passed** | `harness/evidence/gate-20261116/` |
| Fantasy_Blackjack and Goblin-Flip specs: **5 of 5 PASS in round 1** (43/43, 53/53, 742/742, 379/379, 395/395 tests), about **38–41k agent input tokens per spec** across all three roles | `research/scanner-comparison/` |
| A pinned tools table in place of in-loop scanners, same spec: builder prompt **2,280 → 1,584 tokens**, builder agent input **11,110 → 10,408**, same verdict | `research/scanner-comparison/blackjack-split-table-run-2/COMPARISON.md` |

The runs also record what they do **not** prove. Each evidence folder has a
README saying so.

## What the loop has built

27 specs across seven projects, and two that are not code at all. Every spec
is in `harness/specs/`; the loop's own plans for each project are in
`harness/plans/`.

| target | specs | what they show |
|---|---|---|
| **custom_Database**, a Redis-style cache | `custom-database-core` → `-structures` → `-postgres` → `-service` | one system grown spec by spec: a key-value store on Nitric, then hashes and lists, then PostgreSQL storage, then an HTTP API. It is the cache the research runner uses (below) |
| **pairs_Tracker**, statistical-arbitrage research | `pairs-lrpairs`, `pairs-halflife-v1`, `pairs-arp-check`, `pairs-eigen-residuals`, `pairs-volume-floor`, `pairs-carry` | numerical code (regression pairs, half-life and AR(p) estimators, eigenportfolio residuals) graded in the target project's own venv |
| **Vehicle pricing** | `iaa-margin`, `vincheck-normalize`, `ifc-vehicles` | the first real runs (65 and clean verdicts), and the rule-29 drills on a declared database |
| **GAN_ecc itself** | `queue-core`, `huffman-prompt`, `prompt-compression-experiment`, `wordcount`, `wordcount-dart` | the loop building parts of its own research runner, and its own experiments |
| **Fantasy_Blackjack**, a Dart card game | `blackjack-double-down`, `blackjack-split` | rule-heavy game logic, the largest blind test suites so far (742 and 379 tests), both clean in round 1, then rerun from a pinned tools table (395/395) |
| **Goblin-Flip**, a Dart game | `goblin-stage-ladder`, `goblin-dwarf-dice` | the baseline the tools-table comparison is measured against: 43/43 and 53/53 in round 1 |
| **auto_Interner**, not code | `demo-gif`, `repo-audit` | the same two rules on a recorded GIF and a repository audit, graded by stdlib checkers |
| **Adapter trials**, GAN_ecc itself | `trial-wordcount-typescript`, `trial-wordcount-rust`, `trial-wordcount-csharp` | one word counter built blind in each new language, to prove its adapter before signing ([Languages](#languages)) |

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

### Edit mode (Dart only, opt-in with `## Edit`)

`## Edit` names an existing Dart project, its files and the symbols to change.
Specs without it, and every Python spec, run exactly as above.
- **The slice.** Tooling (the Dart analyzer, `harness/dart_tools`) finds each
  symbol's declaration plus one ring of connections: its callers, its callees
  and the types in its signature, as line spans.
- **Rule 2, amended for edit specs only.** The builder sees the existing code
  inside its slice and returns replacements for those spans only. It still
  never sees a test. The tester never sees the new code.
- **The slice gate** refuses any edit whose changed lines fall outside the
  slice, and names them. The change goes to a fresh worktree on a new `gan/`
  branch, never into the project's own checkout.
- **The blind-spot map.** After each build, tooling records every seam the
  change touched (the symbol, its callers and callees, their signatures).
  Signatures only: an entry holding a body is refused. It is cached in
  custom_Database by file content hash and given to the tester in chunks.
- **Seam tests.** The tester writes behavior tests from the spec before the
  build and seam tests from the spec plus the map after it. Grading runs the
  project's own suite frozen (every test that passed before must still pass),
  then the behavior tests, then the seam tests.
- **Widening.** A seam or frozen test failing in a file outside the slice
  widens the slice one ring for the next round. Tooling decides, and the
  widening is recorded in `rounds.json`.
- **The cleanup commit.** After a PASS: `dart fix --apply`, removal of the
  dead code the analyzer reports, `dart format` and `dart analyze` on every
  touched file, then the full re-grade. Only if that is green, one commit on
  the run's branch. If the re-grade fails, nothing is committed. Never a push.
  Drills: `harness/check-edit-mode.cmd` (stub agents, real `dart test`).

## Languages

A spec names its language under `## Language` (Python when it names none).
Each language has an adapter in `harness/adapters/`: the commands that set up,
compile and test a project. Five are admitted.

| language | toolchain in `adapter.toml` | grader | signed hash | how it was admitted |
|---|---|---|---|---|
| [Dart](harness/adapters/dart/adapter.toml) | `dart` `>=3.5.0 <4.0.0` | `dart_grade.py` | `b73d4b3e` | grandfathered |
| [Python](harness/adapters/python/adapter.toml) | `python` `>=3.11` | pytest | `c5e3007b` | re-signed 2026-12-02 after the standalone-script rule (unit suites, 149/149 drills) |
| [TypeScript](harness/adapters/typescript/adapter.toml) | none declared (the adapter runs Node and the TypeScript compiler) | `adapter_grade.py` | `ddaae135` | trial PROVEN, then signed |
| [Rust](harness/adapters/rust/adapter.toml) | none declared (the adapter runs Cargo) | `adapter_grade.py` | `a40f83c1` | trial PROVEN, then signed |
| [C#](harness/adapters/csharp/adapter.toml) | `dotnet` `10.0`, inside `gan-lab` | `adapter_grade.py` | `b6bbc543` | trial PROVEN, then signed |

A source file whose path is not a legal module name is indexed as a standalone script keyed by its path (see [harness/adapters/README.md](harness/adapters/README.md)).

The hashes are the first 8 hex digits in
[approved-adapters.txt](harness/adapters/approved-adapters.txt).

**Admission.** An adapter runs in the loop only when the sha256 of its
`adapter.toml` and the files it runs is listed in `approved-adapters.txt` with
the author's words. An unsigned adapter can only be probed, or trial-run with
`GAN_ADAPTER_TRIAL=1` on `harness/specs/trial-*`. The quest refuses trial runs.
Editing an adapter changes its hash and drops it back to unsigned.

**Trials**, run on 2 December 2026 while each adapter was still unsigned. Run
output is not tracked, so the evidence paths are local to the build machine.

| spec | verdict | round | tests passed / total | contract | behaviour | evidence |
|---|---|---|---|---|---|---|
| [TypeScript](harness/specs/trial-wordcount-typescript/spec.md) | PROVEN | 1 | 29 / 29 | 0 | 0 | `harness/specs/trial-wordcount-typescript/run/rounds.json` |
| [C#](harness/specs/trial-wordcount-csharp/spec.md) | PROVEN | 1 | 16 / 16 | 0 | 0 | `harness/specs/trial-wordcount-csharp/run/rounds.json` |
| Rust, first trial | NOT PROVEN | 1 | no tests ran | 1 | 0 | `_to_delete/adapter-trial-rust-fix-1/previous-rust-run/rounds.json` |
| [Rust](harness/specs/trial-wordcount-rust/spec.md), after the fix | PROVEN | 1 | 21 / 21 | 0 | 0 | `harness/specs/trial-wordcount-rust/run/rounds.json` |

Rust's first trial stopped on the contract: the tests imported
`feature::count_words`, and the builder had put the function in a nested
module. It needed one signed fix, to the spec's Contract: the function lives at
the crate root, `src/lib.rs`, and tests use `use feature::count_words;`. The
adapter's hash was the same in both trials.

**Limits.** TypeScript, Rust and C# take standalone features only (no
`## Target`, no `## Edit`, `## Resources` none). The quest cannot publish them
yet, because they have no independent runner for the spec's examples.

## The reviewer

After the verdict is recorded, a higher-tier model reads **both** sides and
breaks the round down: where the two sides read the spec differently,
architectural drift, dead code. Its report goes to a human, never to an agent
still in the loop, and it does not grade: the verdict stays with tooling. It
runs once per round from `harness/rounds.py` (`GAN_REVIEWER=0` turns it off).

It may also **propose** model changes (raise the tester's effort after
repeated failures, lower it for small clean specs). The proposal goes to
`review/<spec>/models.proposed.sh`, and a human applies it with
`bash harness/models-apply.sh <file>`, which shows every change and asks
first. The reviewer cannot edit `models.sh` itself.

## Models

Every role has a pinned model and effort in one file, `harness/models.sh`.
Roles are bound to positions, not vendors, so changing a model is one line.

| role | model | effort |
|---|---|---|
| builder | `gpt-6.2-sol` (Codex) | medium |
| tester | `claude-sonnet-5-5` (Claude Code) | medium |
| reviewer | `claude-opus-5-5` (Claude Code) | auto |

`auto` passes no `--effort` flag, so Claude Code sizes the reviewer's effort
to each round instead of always running it at high. Only the reviewer may be
`auto`; the builder and tester keep a fixed effort.

## The custom cache: token efficiency for research

Before a spec is written, `bash research/run.sh <question-file>` runs a
research pass. A strong model plans the brief, cheap models read the sources,
and a strong model writes a map that ends at **YOUR CALL**: the decision goes
back to a human. Readers are the expensive part, because each one reads whole
papers. So they read through a cache instead of the open web.

**The cache is custom_Database, which this loop built** (the four specs
above), run as a local Nitric service on PostgreSQL. `research/research_cache_mcp.py`
puts it in front of the readers as three MCP tools:

| tool | what it saves |
|---|---|
| `prior_findings` | answers from earlier maps, so a settled point is not researched twice |
| `cached_fetch` | a page or PDF's extracted text, fetched once and shared by every reader (7-day TTL) |
| `cached_chunks` | only the passages that matter: BM25 ranking over the cached text (`research/chunk_search.py`), within a fixed character budget |

Readers never write to it; only the runner publishes after a run. Sources off
the allowlist (`research/cache-allowlist.txt`) are read in memory and never
stored, so a reader can follow a citation without the cache keeping unvetted
pages.

**Measured, same question before and after** (`research/evidence/cache-proof7-vs-12/`):

```
  proof 7   (before)   178,224 input tokens
  proof 12  (after)     64,649 input tokens    −64%
```

Most of the cut comes from a prefetched reader: it gets its ranked passages up
front and makes no tool calls at all. The limit is recorded too. The cut only
applies to sources the cache may hold. Runs that leaned on off-allowlist pages
still cost 500k–670k tokens. Along the way, a 3-second stall on every cache
call was traced to the local Nitric dashboard rewriting a 1.2 MB history file
on each request. It is now cleared before every run.

`research/test/gate.sh` runs the runner's suites before and after every change
and reports only new failures. Details are in `research/README.md`.
## The Overseer in herdr

![The GAN_ecc herdr workspace: the Overseer chat on the left, the Overview and Watcher panes on the right](docs/assets/herdr-overseer.png)

*The Overseer establishes a run through a /grill-me skill and chunks the work, the watcher queues it into the loop, and the Overview shows the cache, the gan-lab VM and both CLIs' usage.*

The loop is now driven from one herdr
session, `gan-ecc`, with three panes:

| pane | what it does |
|---|---|
| **Overseer** | a chat in Claude Code or Codex (Ctrl+Alt+O switches, carrying the chat's tail across). It writes no code: it plans, writes the job for the builder and the discriminator, runs read-only gates, and stages the job |
| **Overview** | usage for both CLIs, the job in each lane, and a once-a-minute check of the research cache and the gan-lab VM |
| **Watcher** | the universal watcher's log (`watcher/universal.py`): the handoff, research, checks and Claude lanes |

**How a job gets from a chat to the loop:**

1. The Overseer stages the job files into a new folder (`stage_job`). It
   cannot write anywhere else, and it cannot mark a job ready.
2. It shows the job's hash. Andrew approves in the chat; `sign_job` checks
   the hash and writes his words into `approved-jobs.txt`. A hash mismatch is
   refused. The watcher itself never approves anything.
3. The watcher runs the job in its lane, on schedule or at once.
4. `job_notifier.py` sees `DONE` or `STOPPED` and types one line into the
   Overseer's prompt, so it reads the report without being asked.
5. On `STOPPED`, the Overseer stages `-fix-1`, then `-fix-2`. After two failed
   fixes it stops and hands the job back to Andrew. It may never weaken a
   gate or a pin to get a pass.

`kv-maps` went through exactly that path: stopped, fix-1 stopped, fix-2 done,
with the scanner (24), harness (159) and watcher (27) suites green before and
after.

**Linux work** runs in `gan-lab`, a WSL Ubuntu with no Windows drives mounted
and Windows interop off. The VM check proves both on every boot by trying to
run a real `cmd.exe` and requiring a refusal.

Double-click `start-gan.cmd` to start the cache, the panes and the notifier
(it will not open a second window if one is already attached).
Double-click `Gan_Herd_restart.cmd` to restart the watchers and Overseer with
a saved chat handoff; it refuses running jobs (`--dry-run` previews, `--force`
requires typed `yes`, `--cache` also restarts the cache).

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

## Infrastructure from code

Every agent that writes code declares the infrastructure it uses (database,
queue, schedule, storage, secret) in the code itself, through
[Nitric](https://nitric.io). Nothing gets created any other way.
`harness/ifc_check.py` blocks a build that hand-rolls infrastructure, ships an
infrastructure file, or declares a resource the spec did not list. A spec that
lists resources is graded with pytest running inside `nitric start`.
`nitric up` is banned for every agent. The full rule is in
`policy/house-rules.md`.

## Running it

From **Git Bash** on Windows (not WSL). You need `claude` and `codex` signed
in, Node, Python with pytest, and Docker Desktop for specs that use
resources.

```bash
cd harness
bash run.sh specs/wordcount --stub       # no agents; must print 4 / 1 / 2
bash run.sh specs/<name>                 # one round: tester, builder, grade
bash rounds.sh specs/<name>              # several rounds with a frozen ratchet
bash drill.sh drills/vincheck-normalize  # break each side on purpose
bash quest.sh specs/<name> --dry-run     # would this run be published?
```

## Honest limits

- **No container isolation yet.** Each side runs in its own process and empty
  folder, with file tools off and a scope-guard hook, not in a sandboxed
  container.
- **The cache lives in a sibling repository.** The research tools import
  `custom_Database` from a folder next to this one.
- **Built for one machine.** Windows and Git Bash, with personal model
  subscriptions. It has not been packaged for anyone else.
- **Built with AI agents.** The design, the rules and the review of every
  change are the author's. Much of the code was written through this loop
  and the agents it runs.

## Repository map

```
harness/run.sh          one round
harness/rounds.sh       several rounds with a frozen ratchet
harness/classify.py     the three-way verdict and contract blame
harness/reviewer.py     the post-verdict reviewer
harness/quest.sh        the Gated Quest
harness/drill.sh        deliberate breaks, one side at a time
harness/models.sh       which model fills each role
harness/specs/          specs (run output is not tracked)
harness/evidence/       kept runs, each with its own README
policy/scopes.json      who may read and write what
scripts/scope-guard.js  the hook that enforces it
research/run.sh         one research pass: brief, readers, map
research/research_cache_mcp.py  the cache's MCP tools for readers
research/chunk_search.py        BM25 passage ranking
research/questions/     the questions the runner has been asked
research/evidence/      kept research runs, including the cache proof
research/test/gate.sh   the research test gate
watcher/universal.py    the universal watcher: lanes, schedules, approvals
watcher/herdr_overseer.py  the Overseer pane (Claude Code or Codex)
watcher/job_notifier.py    wakes the Overseer when a job ends
watcher/staging_mcp.py     stage_job: the Overseer's only write
watcher/approvals_mcp.py   sign_job: approval from the Overseer chat
watcher/linux_vm_mcp.py    the gan-lab VM, status and proof
start-gan.cmd           one click: cache, panes, notifier
research/scanner-comparison/  the tools-table comparison runs
docs/                   design history and build-session rules
```

MIT licensed. See `LICENSE` and `NOTICE.md`.
