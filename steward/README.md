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

## Reading a verdict

| verdict | means | do |
|---|---|---|
| out of support | the pinned release was pulled, has known vulnerabilities, or the project is deprecated or archived on PyPI | upgrade now |
| will break | something we use is deprecated, and the latest release can remove it under the package's rule (`policy.toml`) | upgrade with care: read the note |
| deprecated (still works) | a deprecation warning or notice, not removed yet | plan the change |
| behind | a newer release exists; nothing deprecated was seen | optional |
| current | nothing to do | — |
| could not check | a source did not answer | run it again; never read as current |

**Where each check comes from:**
- **Libraries:** PyPI (latest version, pulled releases, known
  vulnerabilities, PEP 792 project status).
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
