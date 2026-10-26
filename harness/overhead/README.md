# harness/overhead — leaner agents, found by measurement

Each agent CLI adds its own setup to every call: about 22k tokens for Claude
and 18k for Codex, against the few thousand GAN_ecc's prompt adds
(`evidence/token-ledger-20261025/summary.md`). This folder finds which of the
CLIs' own flags cut that setup *without making the work worse*, and the loop
then runs with the result.

| file | what it does |
|---|---|
| `variants.toml` | every flag that may be cut, each with the `--help` line it came from |
| `probe.py` / `probe.sh` | one pass: every variant on one prompt, tokens and a pass count (CLI-Overhead) |
| `mutate.py` | the bug-planter: single-bug copies of known-good code, and a mutation score |
| `search.py` / `search.sh` | the pruning search for the smallest setup that still matches the baseline's work (Lottery-Ticket) |
| `tickets.toml` | the winning **tickets** the loop runs with |
| `tickets.py` | builds the loop's agent commands from the tickets; checks they are not stale |
| `test-probe.sh` | the drills for all of it, with a fake CLI (no model, no tokens) |

## How the loop uses the tickets

`rounds.sh` (and so `gan.sh`) builds each agent's command from the loop's own
baseline plus that role's ticket. It prints `agents: lean (overhead/tickets.toml)`.

- `GAN_LEAN=0` runs the plain baseline instead.
- A command you set yourself (`GAN_TESTER_CMD`, `GAN_BUILDER_CMD`) is left alone.
  The drills do this.
- `harness/rounds.sh --print-agents` prints the two commands a run would use, and
  stops there.
- **Stale tickets:** each ticket records the CLI version it was found on. When the
  installed version differs, `rounds.sh` prints a warning before any call, with the
  search command to check it again. The ticket is still used. If a flag no longer
  exists, the CLI fails at once; then use `GAN_LEAN=0`.

## How to find or re-check a ticket

**1. Pick a spec and its known pair.** The spec needs `## Resources` none: the
probe grades with plain pytest. The known pair is a test file and a module
that pass each other, from an earlier run's `run/` folder or its evidence
(this one: 65 passed, checked 2026-10-25):

```
& "C:\Program Files\Git\bin\bash.exe" -c "cd harness/evidence/iaa-margin-2026-10-23 && PYTHONPATH=impl ../../.venv-rounds/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_feature.py"
```

Every test must pass. The search refuses a pair that does not.

**2. Run the search,** one role at a time. Start from the current ticket to re-check
it (cheap), or leave out `--start` to search from the baseline:

```
& "C:\Program Files\Git\bin\bash.exe" -c "PYTHONUNBUFFERED=1 harness/overhead/search.sh harness/specs/<spec> --known-tests <tests file> --known-impl <module> --only tester --start <the ticket's cuts, comma-separated> --warmup 1 --write-ticket --out harness/evidence/<spec>-ticket-<label> 2>&1 | tee harness/evidence/search-<label>.txt"
```

The options:
- `--warmup 1`: each new setup's first call is not judged. It pays to write the
  CLI's cache, which later calls read cheaply.
- `--order-from <probe results.json>`: try the biggest cuts first.
- `--suites-from <earlier search folder>`: reuse earlier answers as test suites.
  With `--reuse-baseline`, no new baseline calls are made.
- `--only none --suites-from ... --regrade-builder <folder>`: grade saved builder
  code against every suite, with no calls.

**3. Adopt it.** `--write-ticket` updates `tickets.toml` only when the search
finishes. It records every set of cuts the search judged as a whole and kept
(`passed`). The ticket is the biggest set **every** spec passed as a whole: cuts
interact (on iaa-margin, four cuts together missed two bugs that the same four
plus `boundary-tests` caught), so cuts that each spec kept separately prove
nothing together. When no set has passed every spec, the ticket is the plain
baseline, and `pending` names the search that would settle it.

**Dropping a cut.** Andrew can drop a cut the searches kept, with his reason:

```
& harness\.venv-rounds\Scripts\python.exe harness\overhead\tickets.py drop tester effort-low "the reason"
```

A dropped cut is recorded under `dropped` in `tickets.toml`. No search tries it
again, `--start` refuses it, and no set holding it can become the ticket. To take a drop back: `tickets.py restore tester effort-low "the reason"`. Both the drop and the restore stay on record (`restored`).

## What a cut must pass

These rules decide every cut (`search.py`):

- **Tester:** its tests' mutation score must stay within the baseline's own
  run-to-run spread. It may write no more wrong tests than the baseline's record
  shows. It must not cost more.
- **Builder:** its code must pass the known tests, and every tester answer's
  tests.
- **Retries:** rejected cuts are retried whenever the kept set changes.

## Isolation

A search keeps every answer (tests and code) in `evidence/<spec>-ticket-*`.
The loop's prior-tests check matches that folder name, so **the loop refuses
that spec until those folders are moved off the machine**. They are in git, so
moving them loses nothing. The search itself runs no agent with a shell: the
tester's tools are off, and the builder's ticket disables its shell.

## Cost

The cost is real calls: a re-check from the current ticket is about 3–12 tester
calls, at roughly $0.04–0.10 each with the ticket. The builder reports no
cost. Mutation scoring costs no tokens, only minutes.

## History

The projects that built this are in the vault: CLI-Overhead, Lottery-Ticket and
Lean-Agents.
