# Feature: tree-render: ASCII rows of a repo file tree with open folders, and a legible line layout of a node's dictionary

The pure core (plan step B1) of the explorer that will replace GAN_ecc's
herdr Watcher pane (route A of
`research/runs/how-should-gan-ecc-replace-its-herdr-wat-20261203-024714/map.md`:
prompt_toolkit, keyboard-first, mouse only after a live check). It turns
the repo's file paths and the set of open folders into tree rows, each
paired with the node it points to, and lays a node's dictionary out as
lines for the inspector panel. Drawing, input, clipping to the pane,
colours and data loading belong to the explorer app (a later job) and are
not in this spec.

A path is root-relative POSIX: segments joined by `/`, as in `x/y/c.py`,
under the same rules as `harness/specs/fs-dag-views/spec.md`.

## What it must do

- TR-R1 (approved 2026-12-03): `tree_rows(paths, open_folders)` returns
  the visible rows of the file tree.
  - `paths` are the repo's files; `open_folders` are folder paths without
    a trailing `/`.
  - The root's entries come first; under an open folder, its entries
    follow directly beneath it; a closed folder shows nothing beneath it.
  - In each folder, subfolders come before files, each sorted in Python
    string order.
  - Each row's text is one prefix per ancestor level (`|   ` when that
    ancestor is not the last entry at its level, four spaces when it is),
    then `+-- `, then the name. A folder's name reads `[-] name/` when
    open and `[+] name/` when closed; a file's name is its last segment.
  - Each row is `[line, node]`: node is the file's path or the folder's
    path.
  - A folder whose parent is closed stays hidden even if it is listed in
    `open_folders`. Entries of `open_folders` that are not folders of
    `paths` are ignored.
  - Returns `list[list[str]]`; `[]` when `paths` is empty.
  - Done when the examples below pass and every row's node is a path in
    `paths` or a folder that holds one.
- TR-R2 (approved 2026-12-03): `format_dict(value, width)` lays a
  dictionary out as lines for the inspector.
  - Scalars: `str` shown without quotes; `True` / `False` as `true` /
    `false`; `None` as `null`; `int` and `float` as `str()` gives them.
  - Keys keep their given order. In one dict, each key is padded to that
    dict's longest key, then two spaces, then the value.
  - A non-empty dict or list value: the key alone on its line, then its
    contents indented two more spaces. An empty dict or list shows `{}` or
    `[]` as the value.
  - List items are `- item`; an item that is a non-empty dict or list is
    `-` alone on its line, then its contents indented two more spaces.
  - No line is longer than `width`. Text wraps at spaces; a word longer
    than the space left is split. Continuation lines start at the value
    column.
  - If a dict's value column is greater than `width - 10`, its scalar
    values start on the next line, indented two past the key. Indent is
    capped at `width - 10`.
  - No line has trailing spaces.
  - Returns `list[str]`; `[]` for an empty dict.
  - Done when the examples below pass, no line exceeds `width`, and the
    wrapped pieces of each scalar, joined back, give its text.

## Errors — raise `ValueError`

- `tree_rows`: `paths` is not a `list` of `str`; a path appears twice;
  two paths are equal ignoring letter case (`str.casefold`); a path is
  empty, starts with `/`, contains `\` or `:`, or has an empty, `.` or
  `..` segment.
- `tree_rows`: `open_folders` is not a `list` of `str`.
- `format_dict`: `value` is not a `dict`.
- `format_dict`: a key at any depth is not a `str`.
- `format_dict`: a value at any depth is not a `str`, `int`, `float`,
  `bool`, `None`, `list` or `dict`.
- `format_dict`: `width` is not an `int` (a `bool` is not an `int` here)
  or is less than 20.

## Edge cases that must be handled

- A folder that is the last entry at its level gives its children a
  four-space prefix, not `|   `.
- Deep nesting in `tree_rows` repeats one prefix per level, with no cap.
- A key longer than `width - 10` in `format_dict` puts that dict's scalar
  values on the next line.
- Nesting deeper than the indent cap keeps every line within `width`.
- A list of dicts in `format_dict` shows each dict under its own `-`.

## Non-functional

- Pure functions: no I/O, no clock, no randomness, no global state.
  Standard library only.
- The caller's lists and dicts are never modified.
- Deterministic: the same input always gives the same output.
- ASCII only in what the functions add (input text is passed through).
- `tree_rows` handles 100,000 paths with one open folder holding 10,000
  entries without recursion-depth errors.

## Resources

none — pure calculation on strings, lists and dicts; no infrastructure.

## Contract

- **Module:** `feature`
- **Public:** `tree_rows`, `format_dict`
- **Signature:** `tree_rows(paths: list[str], open_folders: list[str]) -> list[list[str]]`
- **Signature:** `format_dict(value: dict, width: int) -> list[str]`
- **Returns:** `tree_rows`: the visible rows as `[line, node]`, `[]` when empty. `format_dict`: the lines, `[]` for an empty dict.
- **Raises:** `ValueError` in every case listed under Errors
- **Side effects:** none.
- **Frozen:** yes

## Examples

- `tree_rows([], [])` → `[]`
- `tree_rows(["b.py", "a.py"], [])` → `[["+-- a.py", "a.py"], ["+-- b.py", "b.py"]]`
- `tree_rows(["README.md", "harness/a.py"], [])` → `[["+-- [+] harness/", "harness"], ["+-- README.md", "README.md"]]`
- `tree_rows(["README.md", "harness/a.py", "harness/b.py"], ["harness"])` → `[["+-- [-] harness/", "harness"], ["|   +-- a.py", "harness/a.py"], ["|   +-- b.py", "harness/b.py"], ["+-- README.md", "README.md"]]`
- `tree_rows(["x/b.py"], ["x"])` → `[["+-- [-] x/", "x"], ["    +-- b.py", "x/b.py"]]`
- `tree_rows(["x/y/c.py"], ["x"])` → `[["+-- [-] x/", "x"], ["    +-- [+] y/", "x/y"]]`
- `tree_rows(["x/y/c.py"], ["x/y"])` → `[["+-- [+] x/", "x"]]`
- `tree_rows(["a.py"], ["gone"])` → `[["+-- a.py", "a.py"]]`
- `tree_rows(["a.py", "a.py"], [])` raises `ValueError`
- `tree_rows(["/a.py"], [])` raises `ValueError`
- `tree_rows(["a.py"], "x")` raises `ValueError`
- `format_dict({}, 40)` → `[]`
- `format_dict({"a": 1, "bbb": "x"}, 40)` → `["a    1", "bbb  x"]`
- `format_dict({"k": True, "n": None}, 40)` → `["k  true", "n  null"]`
- `format_dict({"links": {"in": 2, "out": 3}}, 40)` → `["links", "  in   2", "  out  3"]`
- `format_dict({"order": ["a.py", "b.py"]}, 40)` → `["order", "  - a.py", "  - b.py"]`
- `format_dict({"e": [], "d": {}}, 40)` → `["e  []", "d  {}"]`
- `format_dict({"edges": [{"kind": "import", "to": "b.py"}]}, 40)` → `["edges", "  -", "    kind  import", "    to    b.py"]`
- `format_dict({"k": "aaaa bbbb cccc dddd eeee"}, 20)` → `["k  aaaa bbbb cccc", "   dddd eeee"]`
- `format_dict({"k": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"}, 20)` → `["k  xxxxxxxxxxxxxxxxx", "   xxxxxxxxxxxxx"]`
- `format_dict([], 40)` raises `ValueError`
- `format_dict({}, 19)` raises `ValueError`
- `format_dict({1: "a"}, 40)` raises `ValueError`
- `format_dict({"a": 1}, True)` raises `ValueError`

## Do Not

- No file system, cache, network or environment access.
- No colours, escape codes or Unicode box-drawing characters.
- No clipping or wrapping of tree rows to a width; the app clips.
- No mouse or keyboard handling, and no UI library imports.
- No sorting of dict keys; no collapsing of sections.
- Do not modify the caller's lists or dicts.
- No imports from `watcher/` or `harness/`.
