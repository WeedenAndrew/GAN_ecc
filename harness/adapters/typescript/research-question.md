# Toolchain evidence for a typescript edit adapter

trail: no
file: C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/README.md

Use GAN_ecc's research/run.sh through its inbox watcher with its configured cheap
Codex pins. Use Context7 for public toolchain documentation when available.
Return an evidence ledger in map.md, with authoritative source links, versions,
documented commands/JSON shapes and limitations for every contract job below.
Record unknowns explicitly; do not invent APIs, flags, diagnostics or reporters.
Do not draft an adapter or modify shared code. Research only public docs.

Contract jobs to support:
- detect: project markers; empty/missing projects return false.
- setup: dependency installation isolated inside the fixture/project.
- slice: declaration line spans, callers/callees/signature types and rings.
- seams: signatures and known caller sites only; never declaration bodies.
- test: one passing and one assertion-failing test, machine reporter to JUnit XML,
  stable test IDs, completion detection, and skipped/collection failures.
- compile: valid code succeeds; invalid code yields file/line diagnostics mapped
  to CONTRACT and builder/tester blame.
- check: analyzer/import checks and the same diagnostic mapping.
- literals: true/false/null dialect and core exception names.
- mutants: deterministic rule-based changed sources; at least two compile.
- dead: unused/unreachable diagnostics; inspect without changing the source.

Cover the test runner and machine reporter, package manager and isolated setup,
parser/analyzer declarations and references, compiler diagnostics and tool
availability. Include documented minimal project/test templates suitable for a
tiny positive and negative probe. Unsupported or dynamic references stay unknown.
The attached contract defines the harness protocol, not language facts.
