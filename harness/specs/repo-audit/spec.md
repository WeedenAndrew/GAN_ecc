# Feature: auto_Interner — shippable repository

> **This file is the entire builder input.** Paste it whole. Nothing from
> `grader/` — the builder never sees what it is graded against.

## What must be true when you are done

`auto_Interner` is presented publicly as complete. Someone who has never seen it
should be able to open the repo, understand what it does in under a minute,
verify the claims it makes, and run it.

## Context

Python package, `src/` layout, `>=3.12`. One runtime dependency. Tests are
offline with fictional fixtures at every external boundary. The project is
scoped at Phase 7 plus recruiter-facing proof; automatic submission was cut
deliberately.

## What to bring to a shippable state

**Structure**
- Package under `src/`, tests mirroring it, docs organised so a reader is not
  confronted with internal process files first.
- No stale artifacts: dev shims, scratch files, superseded scripts.
- `.gitignore` covering local agent state, virtualenvs, and secrets.

**Truthfulness of the README**
- Every factual claim it makes must hold against the repository as it is.
- Numbers must be current, not aspirational and not stale.
- Anything deliberately excluded must say so, with the reason.

**Security**
- No secret tracked. No secret anywhere in history.
- `.env.example` present; real `.env` ignored.

**Documentation coherence**
- README and roadmap must not contradict each other.
- No language implying unfinished work for things that were cut on purpose.

**Proof it runs**
- The offline demo must be runnable from a clean clone, and visible from the
  README.

## Constraints

- No new runtime dependencies.
- Do not weaken or delete tests to make something pass.
- Do not change what the project claims in order to make a claim true — fix the
  repository, or remove the claim as false. Rewording to be vaguer is worse
  than either.

## Deliverable

The repository, plus a one-paragraph statement of what changed and why.

## Resources

none — works on the repository itself; no infrastructure.

> Added 2026-10-23 for rule 29 (infrastructure from code). No behaviour changed.
