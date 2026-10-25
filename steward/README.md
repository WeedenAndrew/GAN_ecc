# The deprecation steward (R1: detector first)

It notices when something the covered codebases depend on is deprecated,
superseded or out of support:
- a pinned library;
- a CLI (Nitric, codex, claude);
- a model name.

It turns a hit into an UPDATE NOTE on a branch of its own. **No model runs
unless there is a hit.** It never touches `main`; Andrew merges. The project
note is `Projects/Deprecation-Steward.md` in the vault.

## Run it (PowerShell, from `GAN_ecc`)

```
harness\.venv-rounds\Scripts\python steward\detect.py              # pins, CLIs, models -> a report
harness\.venv-rounds\Scripts\python steward\detect.py --warnings   # also run the test suites (Docker running)
harness\.venv-rounds\Scripts\python -m pytest steward              # the steward's own tests
```

The report is written to `steward\reports\<date>.md`, with a `.json` beside
it. The command prints every finding that is not `current`.

**On a hit:**

```
harness\.venv-rounds\Scripts\python steward\note.py --report steward\reports\<date>.json --pick <package>
    --branch    also commit the pin change to a new branch, steward/<package>-<version>
    --gate      and run that codebase's gate on the branch, in a temporary worktree
```

The note is written to `steward\notes\`. To accept a change, merge the
branch yourself. The note prints the command.

## GAN_ecc runs it first: `harness/gan.sh`

Point GAN_ecc at a codebase and the steward runs **before any spec is
written**. Its fixes then join the same run as the specs:

```
& "C:\Program Files\Git\bin\bash.exe" harness/gan.sh custom_Database --scan     # 1. the plan
#   ... write the spec(s), with ## Target and the plan in ## Steward ...
& "C:\Program Files\Git\bin\bash.exe" harness/gan.sh custom_Database harness/specs/<name>   # 2. ONE run
```

- **Step 1** writes `harness/plans/<target>/<stamp>/plan.md`:
  - pins to move;
  - constraint pins;
  - deprecated calls in our code;
  - what is blocked;
  - drifted venvs.
- **Step 2** applies all of it, then the specs, on ONE branch,
  `gan/<target>-<stamp>`, and gates it. You merge once.
- A deprecated call in our code gets a **fix round**: the builder gets the
  file and the warning, and the codebase's own tests (plus the warning
  gone) are the judge.
- `harness/gan.sh --drill` runs the whole flow on a planted target, with
  the real agents.

## Reading a verdict

| verdict | means | do |
|---|---|---|
| out of support | the release was pulled, has known vulnerabilities, or the project is deprecated or archived on PyPI. For a pulled-in package: BLOCKED (its parent holds it back, even in the parent's latest release) or "can move" (with which parents) | upgrade now, or read the note's options |
| drifted | the venv holds a different version than its pin says | reinstall: `<venv python> -m pip install -r <requirements>` |
| will break | something we use is deprecated, and the latest release can remove it under the package's rule (`policy.toml`) | upgrade with care: read the note |
| deprecated (still works) | a deprecation warning or notice, not removed yet | plan the change |
| behind | a newer release exists; nothing deprecated was seen | optional |
| current | nothing to do | — |
| could not check | a source did not answer | run it again; never read as current |

**Where each check comes from:**
- **Libraries:** PyPI (latest version, pulled releases, known
  vulnerabilities, PEP 792 project status).
- **Installed packages:** every package in every covered venv, read by the
  venv's own Python (`installed.py`). That covers pinned and pulled-in
  packages alike, with who pulled each one in.
- **CLIs:** npm, or GitHub releases.
- **Models:** each provider's deprecation page, read as tables. A model
  that appears only as a *replacement* is not flagged.
- **`models.sh`:** the model actually in use is checked, environment
  overrides included.
- **Warnings at test time:** every warning class whose name or base says
  Deprecat… or RemovedIn…. That catches cryptography's `UserWarning`
  subclass, which a `DeprecationWarning` filter misses. Each one is split
  into **ours** (our code calls something deprecated) and **a
  dependency's**.

## What it covers

`coverage.toml`:
- the GAN_ecc harness: `requirements-rounds.txt`, the Nitric SDK pin, and
  both `models.sh` files;
- docs_Chatbot;
- custom_Database;
- the codex, claude and Nitric CLIs.

The other codebases come later. network_Basilisk is never covered.

## What it does not do

- It applies nothing on a schedule. A scheduled run would only write the
  report.
- A fix that needs code changes is not built here. Its note says so, and it
  becomes a GAN_ecc spec for the loop.
- It never runs `nitric up`.
