# Intake: tree-render

Grill-Me interview, Overseer chat (Claude Code), 2026-12-03. Context: the
explorer research (job explorer_pane_research_1203, map
research/runs/how-should-gan-ecc-replace-its-herdr-wat-20261203-024714/map.md)
recommends route A, prompt_toolkit, keyboard-first with mouse gated on a
live herdr check; tree beside an inspector; lazy expansion;
viewport-limited rendering.

## Transcript

**Overseer:** Research DONE, recommended A (prompt_toolkit). Routes: A
prompt_toolkit (recommended), B Textual, C plain ANSI. Your call: A, B or
C? If no answer I assume A, keyboard-first, mouse after a live test; then
B1 `tree-render` Grill-Me spec, B2 the app, B3 readiness switch, hidden
watcher and pane swap.

**Andrew:** A

**Overseer:** Defaults unless corrected: standalone Python module,
Resources none, Contract module `feature`, Frozen yes; ASCII output only,
so it is library-independent. Proposed TR-R1:
`tree_rows(paths, open_folders) -> list[list[str]]`; root entries first;
open folders show their entries beneath; subfolders before files, each
sorted in Python string order; per-level prefix `|   ` or four spaces,
then `+-- `; folders `[-] name/` open and `[+] name/` closed; each row
`[line, node]`; a folder under a closed parent stays hidden; unknown open
folders ignored; `[]` when empty. `ValueError` for fs-dag-views path-rule
breaks and for `open_folders` not a list of str. Examples:
`tree_rows([], [])` -> `[]`; `(["b.py", "a.py"], [])` ->
`[["+-- a.py", "a.py"], ["+-- b.py", "b.py"]]`;
`(["README.md", "harness/a.py"], [])` ->
`[["+-- [+] harness/", "harness"], ["+-- README.md", "README.md"]]`;
`(["README.md", "harness/a.py", "harness/b.py"], ["harness"])` ->
`[["+-- [-] harness/", "harness"], ["|   +-- a.py", "harness/a.py"],
["|   +-- b.py", "harness/b.py"], ["+-- README.md", "README.md"]]`;
`(["x/b.py"], ["x"])` -> `[["+-- [-] x/", "x"], ["    +-- b.py", "x/b.py"]]`;
`(["x/y/c.py"], ["x"])` -> `[["+-- [-] x/", "x"], ["    +-- [+] y/", "x/y"]]`;
`(["x/y/c.py"], ["x/y"])` -> `[["+-- [+] x/", "x"]]`;
`(["a.py"], ["gone"])` -> `[["+-- a.py", "a.py"]]`; `ValueError` for
`(["a.py", "a.py"], [])`, `(["/a.py"], [])`, `(["a.py"], "x")`. Do Not:
no I/O, no colours or escapes or Unicode box drawing, no width clipping,
no input handling. Approve, edit or reject?

**Andrew:** approve

**Overseer:** Proposed TR-R2: `format_dict(value, width) -> list[str]`;
scalars str unquoted, bool true/false, None null, numbers as str(); keys
in given order padded to the longest key in their dict, two spaces, value;
nested dict or list: key alone then contents indented two; empty shows
`{}` / `[]`; list items `- item`, dict or list items `-` then indented
contents; no line longer than width; wrap at spaces, split overlong
words, continuation at the value column; value column over `width - 10`
moves values to the next line indented two past the key; indent capped at
`width - 10`; no trailing spaces. `ValueError` for value not a dict, a
non-str key, an unsupported value type, width not an int (bool excluded)
or under 20. Examples: `format_dict({}, 40)` -> `[]`;
`({"a": 1, "bbb": "x"}, 40)` -> `["a    1", "bbb  x"]`;
`({"k": True, "n": None}, 40)` -> `["k  true", "n  null"]`;
`({"links": {"in": 2, "out": 3}}, 40)` -> `["links", "  in   2", "  out  3"]`;
`({"order": ["a.py", "b.py"]}, 40)` -> `["order", "  - a.py", "  - b.py"]`;
`({"e": [], "d": {}}, 40)` -> `["e  []", "d  {}"]`;
`({"edges": [{"kind": "import", "to": "b.py"}]}, 40)` ->
`["edges", "  -", "    kind  import", "    to    b.py"]`;
`({"k": "aaaa bbbb cccc dddd eeee"}, 20)` ->
`["k  aaaa bbbb cccc", "   dddd eeee"]`;
`({"k": "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"}, 20)` ->
`["k  xxxxxxxxxxxxxxxxx", "   xxxxxxxxxxxxx"]`; `ValueError` for
`([], 40)`, `({}, 19)`, `({1: "a"}, 40)`, `({"a": 1}, True)`. Do Not: no
colours or escapes, no key sorting, no collapsing, no I/O. Approve, edit
or reject?

**Andrew:** approve

## Notes

- Verdicts: route "A"; TR-R1 approved ("approve"); TR-R2 approved
  ("approve"). No rejected proposals.
- Stated defaults accepted without objection: standalone module, Python,
  Resources none, Contract module `feature`, Frozen yes, ASCII only.
- Added by the Overseer when writing the spec, within approved scope and
  stated here for Andrew's review: the Edge cases section (restating the
  approved behaviour), the reassembly wording of TR-R2's done-when, ASCII
  only for added characters, and the non-functional limit of 100,000
  paths with a 10,000-entry open folder without recursion-depth errors.
- Spec name stays hyphenated: spec names are still checked against a
  hyphen alphabet (`watcher/spec_map.py:23`, `harness/pins.py:17`,
  `checks/watch.sh:217`), the exception in AGENTS.md `## Naming` until
  the rename run.
- Spec text written by the Overseer, saved exactly by job
  `tree_render_spec_save_1203` (the Overseer writes no files).

## Checker

Command

```
harness\.venv-rounds\Scripts\python.exe harness/spec_check.py --spec harness/specs/tree-render/spec.md
```

Stdout

(empty)

Stderr

(empty)

Exit code 0
