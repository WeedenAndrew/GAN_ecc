# vincheck-normalize — second real spec, 2026-10-23

Run by Andrew on Windows via Git Bash, `run.sh specs/vincheck-normalize`, the
same harness as the iaa-margin run (commit `2d242eb`), with no harness changes
before the run.

| side | process | where it ran |
|---|---|---|
| builder | Codex 0.153.4, `gpt-6-astra`, `sandbox: read-only` | empty temp dir (`impl/.err`) |
| tester | `claude -p`, file and shell tools disallowed | empty temp dir |
| grader | pytest, then `classify.py` | run directory, no model |

**Result:** verdict *clean*. Counts are in `classify.txt`; raw JUnit in
`report.xml`.

## Notes

- **The spec still carried its draft status lines** ("DRAFT… pending
  approval", "Frozen: no") when this ran. Both sides read that wording.
  Andrew approved it by running it, and the status lines were updated
  afterwards. No requirement text changed.
- **The tester loaded user-level MCP servers.** `tests/.err` shows an MCP
  credential read, and `--disallowedTools` does not cover MCP tools.
  - There was no leak path for this run: the tester ran first, while the
    implementation existed only in memory.
  - It would matter on a rerun of a spec whose earlier evidence is on disk.
  - `run.sh` now passes `--strict-mcp-config` to the tester. That was
    changed after this run.
- **Two clean runs in a row on generated tests is a reason to measure test
  strength, not to relax.** Both sides read the same spec. Nothing here shows
  how many wrong implementations this suite would catch; that is mutation
  testing, stack idea 3.
