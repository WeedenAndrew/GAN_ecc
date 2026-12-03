# Feature: fs-dag-views: one dependency-first order of a repo's files, and per-folder views of its connected clusters

The pure core of GAN_ecc's file-dependency map (route A of
`research/runs/how-should-gan-ecc-build-and-cache-a-per-20261202-233701/map.md`).
It takes the repo's in-scope files and the resolved file-to-file links
between them and computes one repo-wide dependency-first order, then each
folder's view of it, so a folder's files keep their cross-folder
neighbours. Link extraction, edge kinds, unresolved references, caching
(through `watcher/chunk_store.py`), the drift report and the explorer pane
are separate later jobs and are not in this spec.

A path is root-relative POSIX: segments joined by `/`, as in `x/y/c.py`.
An edge `[source, target]` means source depends on target.

## What it must do

- FV-R1 (approved 2026-12-03): `dependency_order(files, edges)` returns
  the repo's files as groups in dependency-first order.
  - Files that reach each other through edges (a cycle) form one group;
    every other file is a group of one. Each group's paths are sorted
    (Python string order).
  - Groups are ordered so that each group comes after every group it
    depends on.
  - When several groups could come next, the group whose first (smallest)
    path sorts lowest comes first.
  - Duplicate edges count once. A self-edge (`[f, f]`) is allowed and
    leaves `f` a group of one.
  - Returns `list[list[str]]`; `[]` when `files` is empty.
  - Done when the examples below pass, every file is in exactly one
    group, no group comes before a group it depends on, files on a common
    cycle share a group, and the same input always gives the same output.
- FV-R2 (approved 2026-12-03): `folder_views(files, edges)` returns
  `{"groups": ..., "components": ..., "folders": ...}`.
  - `groups` is exactly `dependency_order(files, edges)`.
  - `components` lists the connected clusters: two files are in the same
    cluster when a chain of edges joins them, ignoring edge direction.
    Each cluster is the ascending list of the indexes (into `groups`) of
    the groups it holds. Clusters are ordered by their smallest index.
  - `folders` maps each folder that directly holds files to
    `{file: cluster index}` for those files. A file's folder is its path
    before the last `/`, or `""` for a file at the root. A folder holding
    only subfolders has no entry.
  - Done when the examples below pass, every file appears exactly once
    under its own folder, every group index appears in exactly one
    cluster, both ends of every edge are in the same cluster, and the same
    input always gives the same output.

## Errors — raise `ValueError`

For both `dependency_order` and `folder_views`:

- `files` is not a `list`, or an item of it is not a `str`.
- A path appears twice in `files`.
- Two paths in `files` are equal ignoring letter case (`str.casefold`).
- A path is empty, starts with `/`, contains `\` or `:`, or has an empty,
  `.` or `..` segment.
- `edges` is not a `list`, or an edge is not a `list` or `tuple` of
  exactly two `str`.
- An edge names a path that is not in `files`.

## Edge cases that must be handled

- A file with no edges is a group of one and a cluster of its own.
- A self-edge alone does not merge a file with any other file.
- A cycle that spans two folders is one group; each folder lists its own
  file under the same cluster index.
- Nested folders: `x/y/c.py` belongs to folder `x/y`, not `x`.
- Edges given as tuples behave exactly like edges given as lists.

## Non-functional

- Pure functions: no I/O, no clock, no randomness, no global state.
  Standard library only.
- The caller's lists are never modified.
- Deterministic: the same input always gives the same output.
- Runs on 10,000 files and 50,000 edges without recursion-depth errors.

## Resources

none — pure calculation on lists of strings; no infrastructure.

## Contract

- **Module:** `feature`
- **Public:** `dependency_order`, `folder_views`
- **Signature:** `dependency_order(files: list[str], edges: list[list[str]]) -> list[list[str]]`
- **Signature:** `folder_views(files: list[str], edges: list[list[str]]) -> dict`
- **Returns:** `dependency_order`: the groups in dependency-first order, each sorted, `[]` when empty. `folder_views`: `{"groups": list[list[str]], "components": list[list[int]], "folders": dict[str, dict[str, int]]}` as above.
- **Raises:** `ValueError` in every case listed under Errors
- **Side effects:** none.
- **Frozen:** yes

## Examples

- `dependency_order([], [])` → `[]`
- `dependency_order(["a.py"], [])` → `[["a.py"]]`
- `dependency_order(["c.py", "a.py", "b.py"], [])` → `[["a.py"], ["b.py"], ["c.py"]]`
- `dependency_order(["a.py", "b.py"], [["a.py", "b.py"]])` → `[["b.py"], ["a.py"]]`
- `dependency_order(["a.py", "b.py"], [["a.py", "b.py"], ["b.py", "a.py"]])` → `[["a.py", "b.py"]]`
- `dependency_order(["a.py", "b.py", "c.py"], [["a.py", "c.py"]])` → `[["b.py"], ["c.py"], ["a.py"]]`
- `dependency_order(["x/a.py", "b.py"], [["x/a.py", "b.py"]])` → `[["b.py"], ["x/a.py"]]`
- `dependency_order(["a.py"], [["a.py", "z.py"]])` raises `ValueError`
- `dependency_order(["a.py", "a.py"], [])` raises `ValueError`
- `dependency_order(["A.py", "a.py"], [])` raises `ValueError`
- `dependency_order(["/a.py"], [])` raises `ValueError`
- `dependency_order(["x\\a.py"], [])` raises `ValueError`
- `folder_views([], [])` → `{"groups": [], "components": [], "folders": {}}`
- `folder_views(["a.py"], [])` → `{"groups": [["a.py"]], "components": [[0]], "folders": {"": {"a.py": 0}}}`
- `folder_views(["a.py", "b.py", "x/c.py"], [["x/c.py", "a.py"]])` → `{"groups": [["a.py"], ["b.py"], ["x/c.py"]], "components": [[0, 2], [1]], "folders": {"": {"a.py": 0, "b.py": 1}, "x": {"x/c.py": 0}}}`
- `folder_views(["a.py", "x/b.py"], [["a.py", "x/b.py"], ["x/b.py", "a.py"]])` → `{"groups": [["a.py", "x/b.py"]], "components": [[0]], "folders": {"": {"a.py": 0}, "x": {"x/b.py": 0}}}`
- `folder_views(["x/y/c.py"], [])` → `{"groups": [["x/y/c.py"]], "components": [[0]], "folders": {"x/y": {"x/y/c.py": 0}}}`
- `folder_views(["a.py"], [["a.py", "z.py"]])` raises `ValueError`

## Do Not

- No file system, cache, git, network or environment access.
- No third-party graph library (no NetworkX); standard library only.
- No link extraction and no edge kinds; edges arrive already resolved.
- No cycle, orphan or broken-reference reporting.
- No per-file copies of a cluster's order; no entries for folders that
  hold only subfolders.
- Do not modify the caller's lists.
- No imports from `watcher/` or `harness/`.
