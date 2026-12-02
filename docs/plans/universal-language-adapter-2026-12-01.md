# Universal language adapter: finishing it (2026-12-01) — SIGNED

Andrew 2026-12-01 10:49 PM: "I'm singing the future language adapter work for it to be fully universal as well as launching lightweight claude code test for affirmation of use". Board: Doing since 10:45 PM. Parent plans: `universal-edit-mode-2026-11-26.md` (SIGNED) and the Ideas/_Inbox card `gan-language-adapter`.

## Already built

- Contract v1 (`harness/adapters/README.md`).
- Dart and Python adapters.
- `formulate.py` + `probe.py` (self-formulating adapters).
- `issue_spec.py`.
- TypeScript and Rust adapters generated and probed, status "probed, unsigned".

## To build (one Claude-lane job, `language-adapter-universal`)

1. **Admission by signature.**
   - An adapter's hash is sha256 over `adapter.toml` and every file its commands run.
   - A ledger `harness/adapters/approved-adapters.txt` lists admitted hashes with Andrew's words, written only by `watcher/approve-adapter.cmd` (Y/N, like `approve-job.cmd`), or by `sign_adapter` on gan-approvals (Claude Overseer only, behind its manual permission prompt), or by Claude in Andrew's main chat on his quoted approval.
   - The adapter loader refuses an unsigned or changed adapter for real runs, and allows it only for `probe.py`.
   - Dart and Python are admitted at their current hashes, as grandfathered.
2. **Toolchain setup per language.**
   - An `[toolchain]` table in `adapter.toml`: tool, version pin, install command per platform, environment, cache dir.
   - `setup` provisions project-local dependencies only (venv, local `node_modules`, `cargo` target dir, `dotnet` local tool manifest, `dart pub get`).
   - Missing system toolchains are installed only inside the isolated `gan-lab` VM. On Windows, `setup` reports what is missing and never installs system-wide.
   - This replaces the Python-only steward step.
3. **Changes beyond one function.**
   - **Spec sections:** `## Packages` (declared dependencies), `## Assets` (files with sha256) and `## Migration` (from-version, to-version, old fixtures).
   - **New contract jobs:** `packages` applies declared dependencies to the manifest (pubspec, requirements/pyproject, package.json, Cargo.toml, csproj); `assets` places and verifies files; `migrate` runs the migration on old fixtures and returns before/after for the grader.
   - `spec_check.py` validates the sections.
   - **First case:** Goblin-Flip's save v7 → v8, using a copied fixture (Goblin-Flip itself is read-only here).
4. **Docs through one provider.** `formulate.py` reads language docs through a `docs_provider` interface:
   - Context7 for public library and system docs (Andrew's standard, 2026-11-26), when configured;
   - otherwise the research cache's `cached_fetch` of the language's `llms.txt` or official docs;
   - the codebase-chunker for private repos.
   - The provider used is recorded in each adapter's `probe.json`. (Full gan-docs stays an Ideas card.)
5. **C#.** Formulate and probe a C# adapter (desk_Puff's language) on a small fixture. It lands "probed, unsigned", like TypeScript and Rust.

## Then (job `language-adapter-affirm`, lightweight, Sonnet)

For every adapter, run the contract on its own fixture:
- detect → setup (plan) → compile → test → mutants → slice;
- `packages`/`assets`/`migrate` where the fixture declares them.

Report a pass/fail table and the signature state. No GAN round (GAN runs paused until Dec 3).

## Not in scope

- Running GAN rounds.
- Signing TypeScript, Rust or C# (Andrew signs each adapter's hash himself).
- Installing system-wide toolchains on Windows.
