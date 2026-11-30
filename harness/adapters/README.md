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
`status = "probed, unsigned"`. The real loader refuses generated adapters.
Signing support is deferred; this command never signs. The bundled Dart and
Python adapters retain their existing loading behavior.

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

