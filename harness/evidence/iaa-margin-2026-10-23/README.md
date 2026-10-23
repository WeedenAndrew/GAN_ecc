# iaa-margin — first real end-to-end run, 2026-10-23

The first non-stub GAN_ecc run that reached grading. Run by Andrew on Windows
via Git Bash:

    & "C:\Program Files\Git\bin\bash.exe" run.sh specs/iaa-margin

| side | process | where it ran |
|---|---|---|
| builder | Codex 0.153.4, `gpt-6-astra`, `sandbox: read-only` | empty temp dir (`impl/.err`, `workdir:` line) |
| tester | `claude -p` with file and shell tools disallowed | empty temp dir |
| grader | pytest, then `classify.py` | run directory, no model |

The tester's output was held in memory until the builder finished, so the
tests did not exist on disk while the builder ran.

**Result:** `passed 65 / contract 0 / behaviour 0`, verdict *clean*. Full
classifier output in `classify.txt`; raw JUnit in `report.xml`.

## What this does and does not show

- **Shows:** the loop closes end to end on a spec written for a real
  project. Two independent processes read only `spec.md`, the names lined up
  on the first try, and tooling alone produced the verdict.
- **Does not show that the code is correct.** Every test was written by the
  verifier from the same spec. The verifier did copy the spec's six worked
  examples into tests (`test_spec_example_*`), which is a partial, informal
  version of stack idea 2. Nothing has measured how strong the suite is:
  mutation testing (stack idea 3) would.
- **One sample.** A clean first run on a small arithmetic spec is a result,
  not a rate.

`__pycache__` and `.pytest_cache` were deliberately not copied; see
`harness/evidence/.gitignore`.
