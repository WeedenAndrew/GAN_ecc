# Intake: fs-dag-views

Grill-Me interview, Overseer chat (Claude Code), 2026-12-03. Context: the
symbol index now stores through digest-named chunks
(`symbol_map_chunks_1203`, commit 33b6356). The file-DAG research
(research/runs/how-should-gan-ecc-build-and-cache-a-per-20261202-233701/map.md)
recommends route A: re-resolve the repository, one repo graph with
per-folder views, SCC condensation with dependency-first order and
path-order tie breaks.

## Transcript

**Overseer:** (after symbol_map_chunks_1203) Next options: 1 cleanup job;
2 the file DAG on the same chunk store; 3 commit the chunk-manifest spec.
Which do you want planned?

**Andrew:** 2 and now that we should have that map lets operate a future
plan to replace the watcher window with an ascii redner of the current
filesystem with opportunity to click into it to display the dictionary
within in a legible way

**Overseer:** Two-phase plan. Phase A, file DAG: A1 pure core
`fs-dag-views` (Grill-Me, GAN loop); A2 link extractors (Python imports
from gan-symbols, Markdown links, literal .cmd/.ps1/.sh script paths,
`[gan.files]`), Codex job; A3 wiring (`gan-fsdag` through chunk_store,
`fsdag-index` check, gan-memory `fsdag(folder)` reader); A4 report-only
drift check. Phase B, explorer pane: B0 research (herdr mouse
pass-through, TUI library, headless watcher); B1 pure core `tree-render`
(Grill-Me, GAN loop); B2 explorer app; B3 pane swap. Question 1: which
pane does the explorer replace? Watcher pane (recommended; the universal
watcher runs in the background, log in `watcher/state/`) / Overview pane /
new fourth pane. If you don't answer I assume the Watcher pane.

**Andrew:** the watcher

**Overseer:** Defaults unless corrected: standalone Python module inside
GAN_ecc, no Target or Steward, Resources none (pure calculation),
Contract module `feature`, Frozen yes. Proposed FV-R1:
`dependency_order(files, edges) -> list[list[str]]`; root-relative POSIX
paths; edges `[source, target]` meaning source depends on target,
resolved only; cycle members form one group sorted by path; groups in
dependency-first order; ties broken by the group's smallest path;
duplicate edges count once; a self-edge is allowed; `[]` when empty.
`ValueError` for a non-list or non-str files, a duplicate path, paths
equal ignoring case, a path that is empty, starts with `/`, contains `\`
or `:`, or has an empty, `.` or `..` segment, an edge not a 2-item list
or tuple of str, or an edge naming a file not in files. Examples:
`dependency_order([], [])` -> `[]`; `(["a.py"], [])` -> `[["a.py"]]`;
`(["c.py", "a.py", "b.py"], [])` -> `[["a.py"], ["b.py"], ["c.py"]]`;
`(["a.py", "b.py"], [["a.py", "b.py"]])` -> `[["b.py"], ["a.py"]]`;
`(["a.py", "b.py"], [["a.py", "b.py"], ["b.py", "a.py"]])` ->
`[["a.py", "b.py"]]`; `(["a.py", "b.py", "c.py"], [["a.py", "c.py"]])`
-> `[["b.py"], ["c.py"], ["a.py"]]`; `(["x/a.py", "b.py"],
[["x/a.py", "b.py"]])` -> `[["b.py"], ["x/a.py"]]`; `ValueError` for
`(["a.py"], [["a.py", "z.py"]])`, `(["a.py", "a.py"], [])`,
`(["A.py", "a.py"], [])`, `(["/a.py"], [])`, `(["x\\a.py"], [])`. Do Not:
no I/O, no third-party graph library, no extraction or edge kinds, no
cycle or orphan reporting. Approve, edit or reject?

**Andrew:** approve

**Overseer:** Proposed FV-R2: `folder_views(files, edges) -> dict`
returning `{"groups", "components", "folders"}`; groups is
`dependency_order(files, edges)`; components are the weakly connected
clusters, each the ascending list of its group indexes, ordered by
smallest index; folders maps each folder that directly holds files
(path before the last `/`, `""` for the root) to `{file: cluster index}`.
Same `ValueError` cases as FV-R1. Examples: `folder_views([], [])` ->
`{"groups": [], "components": [], "folders": {}}`; `(["a.py"], [])` ->
`{"groups": [["a.py"]], "components": [[0]], "folders": {"": {"a.py": 0}}}`;
`(["a.py", "b.py", "x/c.py"], [["x/c.py", "a.py"]])` ->
`{"groups": [["a.py"], ["b.py"], ["x/c.py"]], "components": [[0, 2], [1]],
"folders": {"": {"a.py": 0, "b.py": 1}, "x": {"x/c.py": 0}}}`;
`(["a.py", "x/b.py"], [["a.py", "x/b.py"], ["x/b.py", "a.py"]])` ->
`{"groups": [["a.py", "x/b.py"]], "components": [[0]], "folders":
{"": {"a.py": 0}, "x": {"x/b.py": 0}}}`; `(["x/y/c.py"], [])` ->
`{"groups": [["x/y/c.py"]], "components": [[0]], "folders":
{"x/y": {"x/y/c.py": 0}}}`; `ValueError` for `(["a.py"], [["a.py", "z.py"]])`.
Do Not: no per-file copies of a cluster's order, no entries for folders
holding only subfolders, no I/O, no edge kinds. Approve, edit or reject?

**Andrew:** approve

## Notes

- Verdicts: explorer pane decision "the watcher"; FV-R1 approved
  ("approve"); FV-R2 approved ("approve"). No rejected proposals.
- Stated defaults accepted without objection: standalone module, Python,
  Resources none, Contract module `feature`, Frozen yes.
- Added by the Overseer when writing the spec, within approved scope and
  stated here for Andrew's review: the Edge cases section (restating the
  approved behaviour), `str.casefold` as the case rule, and the
  non-functional limit of 10,000 files and 50,000 edges without
  recursion-depth errors (GAN_ecc's repo size with margin).
- Spec name stays hyphenated: spec names are still checked against a
  hyphen alphabet (`watcher/spec_map.py:23`, `harness/pins.py:17`,
  `checks/watch.sh:217`), the exception in AGENTS.md `## Naming` until
  the rename run.
- Spec text written by the Overseer, saved exactly by job
  `fs_dag_views_spec_save_1203` (the Overseer writes no files).

## Checker

Command

    harness\.venv-rounds\Scripts\python.exe harness/spec_check.py --spec harness/specs/fs-dag-views/spec.md

Stdout (empty)

Stderr (empty)

Exit code `0`
