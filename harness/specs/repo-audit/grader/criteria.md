# Grader — repo-audit

> **The builder must never see this file.** Written from `../spec.md` alone,
> before the builder ran.

## Split, per `classify.py`

**CONTRACT** — could not be assessed. Repo missing, package not importable,
tests not runnable. Nothing was judged.

**BEHAVIOUR** — assessed and wrong.

**PASS** — assessed and right.

## Mechanical — `audit.py` decides

Run `python audit.py <path-to-auto_Interner>`.

### Structure

| # | Check |
|---|---|
| S1 | `src/auto_interner/` package with `__init__.py` |
| S2 | `tests/` exists and contains test modules |
| S3 | no stale artifacts (`tests/conftest.py` shim, `.__writetest`, superseded scripts) |
| S4 | `.gitignore` covers `.claude/`, `.venv`, `.env` |
| S5 | `docs/` not dominated by internal process files at its root |

### Security

| # | Check |
|---|---|
| X1 | no secret currently tracked |
| X2 | **no secret anywhere in history** — the one that cannot be undone later |
| X3 | `.env.example` tracked, real `.env` not |

### Claims — the important section

Every one of these is a claim the README makes to a stranger. A false claim here
is worse than no README, because it will be checked by exactly the person whose
opinion matters.

| # | Claim | Verified by |
|---|---|---|
| K1 | "260+ tests" | counting actual test functions |
| K2 | one runtime dependency | parsing `pyproject.toml` |
| K3 | "cannot lie about you" | the rewrite-validator tests exist **and pass** |
| K4 | "contact data never reaches the model" | the PII-boundary tests exist **and pass** |
| K5 | Python version claim matches `requires-python` |
| K6 | demo command in README actually exists as an entry point |

**K3 and K4 do not pass on the presence of a test file.** The tests must run
green. A truthfulness guarantee backed by a skipped test is not a guarantee.

### Documentation

| # | Check |
|---|---|
| D1 | README and roadmap agree on Phase 8 |
| D2 | no "pending" / "not implemented" / "planned" language in the README |
| D3 | demo GIF referenced in README **and** the file exists |

## Verdict

**PASS** requires every S, X, K and D.

X2 is non-negotiable and non-recoverable. Everything else can be fixed after a
push; a secret in history cannot.

## Not graded

- Code style, formatting, naming taste
- Test coverage percentage — the number is unverifiable without running
  coverage, and a coverage claim was deliberately left out of K
- Whether the architecture is good
- Commit message quality

## If it fails

Report check IDs and buckets. Do not fix. Hand the IDs back; the builder gets
another attempt from the same spec.
