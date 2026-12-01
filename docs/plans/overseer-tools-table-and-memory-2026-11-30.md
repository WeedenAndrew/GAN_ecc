# Overseer tools table + harness memory (2026-11-30) — DRAFT, build after the scanner comparison run

Andrew 1:24 AM: "only the overseer is to run the mcp search and skill search for the descriminator and builder then it essenitally hands it to them on a table further restricting the other models, establish the overseer to stick to the postgres memory that houses its harness this way it is able to constantly grab it". He chose to build this after the fantasy-scanners-arm-2 run (1:25 AM), so the comparison still measures in-loop scanners.

## 1. The Overseer runs the tool search; the roles get a fixed table
- **Today:** with `GAN_SCANNERS=1`, `rounds.py` runs `scanners.scan()` at preflight and puts a tools note into each role's prompt.
- **Change:**
  - The Overseer requests the scan as a fixed checks-lane job, `tools-scan` with a filter naming the spec folder. It runs `scanners.py` and writes `harness/specs/<spec>/tools.json`, which holds per role: skills, MCP servers, why each fits, and the note text.
  - The Overseer reviews it and stages it with the job. That table is the only tool list the builder and discriminator see.
- **rounds.py:** a spec with `tools.json` gets that table; `GAN_SCANNERS` no longer searches inside the loop. Neither role may search for or install tools itself. The builder's and tester's MCP configs are limited to the table's servers (`--strict-mcp-config` with only those), and the skills listing to the table's skills.
- **Pinning:** the table's sha is pinned in the staged job like the spec and intake, so the signed hash covers the tools too.
- **Proof:** a drill where `tools.json` names one MCP server, and the builder's and tester's actual configs contain exactly that server and no other. Without `tools.json`, behaviour is unchanged.

## 2. Harness memory in custom_Database
- **Today:** the Overseer reads `watcher/herdr-overseer/AGENTS.md` and `PICKUP.md` once, at chat start (Claude through `--append-system-prompt`, Codex from its cwd).
- **Change:**
  - The harness (role, rules, pickup, current job hashes) lives in custom_Database under one namespace, `overseer-harness`, on the existing cache service (`custom_Database/tools/cache_helper.py`; Postgres where that backend is configured).
  - A new `gan-memory` MCP tool, `harness()`, returns it, with a version and sha. The Overseer calls it at the start of every turn that plans or stages work, so a rule change reaches a running chat without a restart.
- **Writer:** a small sync step, run by `start-gan.cmd` and by any session that edits AGENTS.md or PICKUP.md, puts the files into the namespace. The files stay the source of truth in git; the database is what the Overseer reads live. If the cache is down, the tool falls back to the files and says so.
- **Proof:** change a line in PICKUP.md and run the sync. A running Overseer's next `harness()` call returns the new text and sha; with the cache stopped, it returns the file text marked as the fallback.

## Order
Build 1 and 2 as one signed job after fantasy-scanners-arm-2 reports. Andrew signs the plan first.

## Affirmation (2026-12-01, job overseer-cold-save-restart)
Andrew 12:51 AM: "ensure that gated tool usage is affirmed by passthrough from the overseer to the builder and descriminator, based on what might help them based on their task".
- `tools-scan` now writes `harness/specs/<spec>/tools.candidates.json` (same shape, plus each item's score and reason) and no longer writes `tools.json`.
- The Overseer reads the candidates and calls gan-staging's `affirm_tools(spec, builder, tester)`, each item `{name, why}` with a why of at most 200 chars naming the part of the spec or task it helps. It writes `tools.json` with that subset only, plus `affirmed_by: "overseer"`, `affirmed_at` and the candidates file's sha256. It refuses non-candidates, an empty why, tool-finding skills, and any filesystem, shell or git server or config naming a run, impl or tests path.
- `rounds.py` refuses a non-empty `tools.json` that is not affirmed, or whose candidates sha no longer matches; an empty table needs no affirmation. `preflight.json` records `affirmed_by` and `affirmed_at`. Each role still gets only its own table, and `spec-hashes` still pins `tools.json`, so the signed job covers the affirmed table.
- Optional per-role research notes (`builder_note` / `tester_note`, at most 1,500 chars with sources, from a `fail-<job>-<n>` research run) ride in the same table and are recorded with their run folder.
