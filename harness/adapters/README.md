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
