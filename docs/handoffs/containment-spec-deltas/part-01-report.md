# Part 01 — context containment
Added: harness/output_store.py; harness/test_output_store.py; this report; part-01-measurement.md.
Production prompt files unchanged; existing unrelated edits were left alone. No commits or model calls.
Measurement first: UTF-8 decoded chars, typical = median; saved real harness/evidence runs.
| Place / output | n | Typical | Largest | Prompt exposure |
|---|---:|---:|---:|---|
| rounds/edit grading, JUnit | 8 | 5,662 | 19,592 | none, parsed to outcomes |
| agent stderr | 12 | 2,249 | 24,395 | none, logged after run |
| newest Goblin baseline wrapper logs | 2 | 1,987 | 1,987 | terminal only |
| tester, raw pytest/Dart/XML/IFC/diffs/stall logs | audit | 0 | 0 | prohibited channels absent |
| reviewer, raw logs | audit | 0 | 0 | metadata projection only |
| reviewer, projected round metadata | 21 | 106 | 2,385 | names/counts/kinds |
| overseer retry, checker output | no saved runs | unavailable | 240 bound | tail() |
| overseer split/GAN, raw tests/diffs/stall logs | audit | 0 | 0 | summary filters only |
No eligible over-budget prompt output measured: no wiring, including with GAN_CONTAIN=1.
harness/runs/ and overseer/logs/ absent; measurement companion records paths and limitations.
Choices: stdlib SQLite FTS5/BM25; exact UTF-8 bytes; SHA-addressed dedup; per-call role/name/exit metadata.
Line/heading chunks <=4,000 chars; summary <3,000 by default; optional budget minimum 128 chars.
Parsers: pytest text/JSON, JUnit, Dart JSON; unknown text uses error lines plus head/tail.
show returns text; CLI show emits original bytes. search returns SHA, starting line, chunk text.
Readback validates SHA; missing/ambiguous identifiers refused; query words quoted as FTS literals.
Proof: buried >200 kB pytest failure; Dart; JUnit; exact bytes; search; budgets; canned prompt checks.
Default proof: git diff empty for rounds.py, edit_rounds.py, reviewer.py, overseer/run.py.
Gate: .venv-rounds Python through C:/Program Files/Git/bin/bash.exe; no cacheprovider.
Included ifc_check, spec_check, ratchet, edit_slice, output_store tests; test_edit_spec.py absent, skipped.
Baseline: "178 passed in 209.50s (0:03:29)"
Final gate: "194 passed in 99.07s (0:01:39)"
Supplementary final overseer/canned prompt check: "1 passed in 1.97s"
Logs/scratch retained under _to_delete/containment-spec-deltas/; no manual file deletions.
Report destination blocked: hard research/ write ban conflicts with requested path; clarification pending.
