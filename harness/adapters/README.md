# Language adapter contract, version 1

Each language directory supplies an adapter.toml with version = 1 and a
[commands] table. Every value is an argv array; {python} is the harness
interpreter and {adapter} is that directory's absolute path. Commands receive
one UTF-8 JSON object on stdin and print one JSON object on stdout. No shell
is involved in dispatch. Logs belong on stderr. Exit 0 means the command
finished (including a failing test or a compiler diagnostic); exit 2 returns
{"error":{"type":"ValueError|RuntimeError|OSError","message":"..."}}.
Missing tools, unfinished tests and unresolved symbols fail closed.

Paths in project are absolute. Source file paths are relative to project;
spans have file, symbol, first and last (inclusive, baseline, 1-based).
The shared gate, cache validation, ratchet and blame classifier retain authority.

Every adapter follows the same source indexing rule. A source file whose path
maps to a legal module or import name keeps exactly its existing name. A path
with a non-identifier folder or file name is indexed as a standalone script
keyed by its root-relative POSIX path. The name alone never causes a refusal.
A script key identifies the file for indexing and is never used as an import
name. Two files that would get the same key are refused as ambiguous. Existing
refusals for links, parse errors and duplicate modules still apply.

| Job | Request fields beyond project | Response |
| --- | --- | --- |
| detect | none | detected: boolean (a missing project returns false) |
| setup | none | argv, output; Dart runs offline pub get in this project |
| slice | file, symbol, rings (default 1); or edits: [{file,symbol}] | spans: deduplicated declaration spans |
| seams | spans: [{file,symbol,...}] | entries: signatures and call sites, never bodies |
| test | report: absolute JUnit destination; optional ids: test paths | junit: XML string, counts, events |
| compile / check | files: relative paths (default lib) | errors: diagnostics with kind CONTRACT and builder/tester blame |
| literals | optional text (project not required) | words: literal translations, errors: core names; translated text when supplied |
| mutants | file, limit (default 40); or source without project | mutants: [{source,what}] using today's rules and order |
| dead | file; apply (default false) | diagnostics for DEAD_CODE / UNUSED_*; with apply, removed range count |

Dart's dead apply removes only analyzer DEAD_CODE ranges, as before.
The cleanup's dart fix handles its other supported fixes. Check uses
dart analyze --format=machine; warnings alone are not compilation failures.
Test ids are runner paths, matching today's generated-suite invocation.

Dart compatibility commands keep language syntax out of orchestration:
runner returns argv (optional flutter override for the existing tooling hook);
events returns untouched Dart event rows; merge accepts old/new test source
and returns text without replacing an existing seam test; cleanup accepts file
and returns before/again/after argv plans. Shared code executes these plans
inside its existing guarded cleanup transaction. setup also accepts plan=true
and an optional runner argv, so its shared command hook remains observable.
Test accepts precomputed events to convert exactly the run already inspected
for frozen regressions and widening. The JUnit converter is unchanged.

## Optional jobs (version 1 stays compatible)

An adapter may also expose `packages`, `assets` and `migrate`; none is required, and an adapter
without them loads exactly as before. `detect` lists the ones it supports in an optional `jobs`
array (Dart and Python: all three). The request fields come from a spec's `## Packages`,
`## Assets` and `## Migration` sections (`harness/change_spec.py`, checked by `spec_check.py`).

| Job | Request fields beyond project | Response |
| --- | --- | --- |
| packages | packages: [{name, version, dev}]; apply (default true) | manifest, changed, applied, text; next: run setup |
| assets | assets: [{path (project-relative), source (absolute), sha256}] | assets: [{path, sha256, placed, verified}] |
| migrate | from, to, runner (project-relative), fixtures: absolute old files | cases: [{fixture, before, after, exit, stderr, before_json?, after_json?}] |

packages only edits the manifest (pubspec.yaml; pyproject.toml, or requirements.txt; for new
languages package.json, Cargo.toml, the csproj); setup installs project-locally. assets refuses a
source whose bytes differ from its sha256 and verifies the placed copy. migrate copies each old
fixture into the project's `.gan-migrate/`, runs the runner on the copy, and fails if an old
fixture changed; grading before/after belongs to the grader. Shared code: `contract_jobs.py`.

## Toolchain

`adapter.toml` may carry a `[toolchain]` table: tool, version pin, check argv, cache_dir
(project-relative), env, and `[toolchain.install]` with a `gan-lab` argv only.
`toolchain.py` checks it; setup provisions project-local dependencies only (venv,
node_modules, cargo target dir, dotnet local tool manifest, dart pub get). On Windows a missing
toolchain is reported with its gan-lab command and nothing is installed; an install runs only
inside the gan-lab WSL VM after its isolation check (`watcher/linux_vm_mcp.py`).
`gan.sh <target>` runs this after the venv step (`gan.toolchain_step`): every admitted adapter
whose detect claims the target reports its toolchain, and its project-local setup runs only on
a yes. Python stays with the steward's venv step, which reads its pins.

## Admission by signature

An adapter's hash is sha256 over adapter.toml and every file its commands can run: every file in
its directory except probe.json, *.md, `probe-runs/`, `attempt-N/` and `__pycache__/`, plus any
absolute file a command names. Shared harness code it imports (`contract_jobs.py`, `edit_slice.py`,
...) is not part of the hash. `adapters.load()` admits an adapter for real runs only when
`approved-adapters.txt` lists that hash for that language; a one-byte change un-admits it.
`probe.py` and the GAN's explicit feature trial path read unsigned candidates. The ledger is written only by
`watcher/approve-adapter.cmd` (Y/N), `sign_adapter` on gan-approvals (Claude Overseer, behind its
manual permission prompt), or Claude in Andrew's main chat on his quoted approval. Dart and
Python were grandfathered at the universal-adapter build (Andrew 2026-12-01 10:49 PM).
`python watcher/approve_adapter.py LANG` shows the hashed files and the hash.

## Standalone GAN feature runs

In a standalone spec with `## Resources` set to `none`, `## Language` names the adapter
directory. Python and Dart keep their existing graders. Other adapters provide a
hash-covered `[gan]` table with `name`, `implementation`, `test`, and `test_instruction`.
The two paths are project-relative. Optional `[gan.files]` maps project-relative paths to the
fixed scaffolding content. The harness gives the agents the language and paths, runs IFC,
and stages a fresh project for `setup`, `compile`, `check`, and `test`. It feeds the adapter's
compiler attribution and JUnit results into the shared classifier. Mutation scoring uses the
adapter's `mutants` job and the same compiler and test jobs. The existing Dart edit path
continues to use `slice` through signed admission.

The version-1 contract has no test source spans. A passing check freezes the entire native
test file, and each subsequent successful compilation must report the frozen test identities.
The builder gets failed check names and exception types. The tester gets the spec, never the
implementation or diagnostic output.

Set `GAN_ADAPTER_TRIAL=1` for an unsigned feature adapter under a canonical
`harness/specs/trial-*` directory. The run header and both `run/preflight.json` and
`run/rounds.json` record the trial and adapter hash. The JSON records also include the
adapter's manifest status. Quest refuses trial runs, including when the environment variable
is gone. Quest requires an independent example-anchor runner before it can accept an adapter
language beyond Python and Dart.

The December 2, 2026 unsigned word-count trials passed in round one for
[TypeScript](../specs/trial-wordcount-typescript/spec.md) and
[C#](../specs/trial-wordcount-csharp/spec.md). The
[Rust](../specs/trial-wordcount-rust/spec.md) trial stopped at sign-off with an
unresolved import. The local handoff report at
`research/handoffs/adapter-trial-runs/results.md` links the run records and
lists the digests verified for the passing trials.

## Formulating a new adapter

Run the harness interpreter on `harness/adapters/formulate.py LANG`. It saves
`LANG/research-question.md` from the research template and exits 8 (pending).
The question is for the existing `research/run.sh` inbox watcher, which returns
`map.md`; Part 2 performs the actual inbox handoff. This preparatory command
does not submit research or call a model. Resume with:

    python harness/adapters/formulate.py LANG --map research/runs/RUN/map.md

The map must be a nonempty evidence ledger with Markdown HTTP(S) source links.
The writer receives only that map, this contract and the probe schema, then the
exact failed probe lines on its one permitted retry. The default writer is
`claude -p --tools ""`; `--agent-argv` or `GAN_FORMULATOR_ARGV` accepts a JSON argv
array for another stdin/stdout writer. Writers must have tools disabled. Tests
use `stub_agent.py` with canned maps and bundles, never models.

The writer returns `{"files":{"adapter.toml":"...","command.py":"...",
"probe.json":"..."}}`, with all needed scripts as relative text files. Tooling
rejects traversal, reserved evidence paths, status and signatures. It only adds
files inside the new language directory and refuses an existing adapter or a
restart after drafting began. Each attempt retains its prompt, stdout, stderr,
usage, candidate and probe fixture. Failed attempts are never deleted.
The root manifest is published last, only after the probe passes, with
`status = "probed, unsigned"`. The real loader refuses it until Andrew signs its
hash (see Admission by signature); this command never signs.

Run a candidate's tooling gate independently:

    python harness/adapters/probe.py harness/adapters/LANG --work NEW_DIRECTORY

The probe deliberately bypasses the real loader for unsigned candidates.
It retains the fixture, JUnit reports and `probe.txt`; default output is a new
`LANG/probe-runs/<unique-id>/` directory. It prints one PASS/FAIL line for each
of the ten contract jobs and exits 1 on any failure. Missing tools, malformed
responses and timeouts fail closed. Mutants must include at least **two**
distinct changed sources that compile; the gate never asks a model to grade.

`probe.json` owns the fixture templates and expected facts:

- `files`: relative file names mapped to complete UTF-8 source/config strings.
- `seed`, `caller`: `{file,symbol,first,last}` inclusive declaration spans;
  the distinct caller must call the seed. Ring zero excludes the caller;
  ring one includes both. Seam maps must include both signatures and the edge.
- `pass_test`, `fail_test`: separate file names from `files`, each containing
  exactly one test; the second deliberately fails an assertion. JUnit must
  classify them as PASS and BEHAVIOUR, with no skipped/contract cases.
- `compile_error`: invalid replacement for the seed file, diagnosed with
  CONTRACT builder blame and its file/line by both compile and check.
- `dead_source`: valid replacement for the seed file with unused/unreachable
  code; inspection must diagnose it without changing the file.
- `literal_words`: the language's literal spellings mapped to True/False/None.

Dart and Python each include a tiny fixture in `probe.json`; existing Dart
sources and commands are unchanged. All dependency installs belong to the
fixture's own environment. Keep retained probe output out of production trees.


## Python symbol-map imports

The planning map walks test files and conftest.py as well as source. Pytest
filename patterns can also select tests. GAN-mode index, seams and slice use
their existing source policy and output.

The resolver reads `python_launch_profiles.toml` at the project root. The
manifest is outside the signed adapter and changes to it invalidate the cached
symbol map. Each `[[launch]]` table gives `scripts`, or `module` and `cwd`,
with optional ordered `pythonpath` roots. Each `[[pytest]]` table gives
`cwd`, optional collection `paths`, ordered `pythonpath` roots and `args`.
An optional `[evidence]` table lists `files` whose contents also affect cache
freshness. Paths are relative to the project root and must exist within it.
The resolver refuses invalid paths and uses repeated path entries once, in
their original order.

Without a manifest, import edges carry `fallback` provenance. The resolver
uses the file's own directory, the inferred package base and project-root
`python -m pytest` with its discovered configuration and default `prepend`
mode. Launch profiles propagate along local imports. Files unreached by a
launch also use the fallback search.

Script roots start with the entry script directory. Module roots start with
the invocation cwd or the inferred package base. Static path additions are
applied in source order. Pytest prepend and append place the collection base
at the corresponding end of the search path, and importlib adds no collection
root. Local roots can shadow filesystem-backed standard-library modules,
subject to built-in and frozen module precedence. Relative imports use their
package context. Dynamic path mutations, environment paths from an unknown
caller, and ambient installation or import state are outside the inventory.

An import edge has kind "import", source {file, name}, line, module, name,
status, profiles, conditional, and target. A confirmed target has {file}
plus an optional name for a declaration directly imported from that file.
Packages point to __init__.py. Whole-module imports, constants without
declaration records, star imports, and re-exports can all point to a file.
Status resolved means the profiles agree. Status ambiguous keeps every
candidate as {target, profiles}, with target set to "unknown" on the edge
itself. Status unknown also uses target "unknown". An unresolved list records
{reason, profiles} for profiles without a local target. The conditional flag
marks imports under if, try or except. Profile strings carry the profile kind
and ordered roots, with <stdlib> marking the standard-library position.

The file map can consume target.file for a confirmed edge. Symbol lookup
includes file-level imports for matching declaration files or changed files
and exposes ambiguity as candidate evidence. The cache owner records the
adapter SHA-256, resolver version and inventory digest. A change to any of
these invalidates the previous Python generation.
