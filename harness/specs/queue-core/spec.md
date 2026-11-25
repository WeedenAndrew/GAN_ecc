# Feature: queue core — one run per request, duplicates dropped or served for 7 days

GAN_ecc's research runs can start two ways (by hand with `research/run.sh`,
or through `research/watch.sh`), and on 2026-11-16 one question ran twice at
once. Andrew (01:16): "a queueset that automatically drops all duplicate
requests and since it kicks back into the cache any agent that requests the
same information will be able to freshly gather the information". His choices
(01:17): a duplicate is **the same text and the same sources**; a finished
run answers duplicates for **7 days**. The same core will serve a second
queue later (Claude Code handoffs), so nothing here is specific to research.

This module is pure logic on files: it reads question files and their
sources, and reads and appends one registry file. It never runs anything,
never deletes or renames a file, and never touches the network. The bash
scripts that call it, and the cache, are wired separately.

## What it must do

### R1 — the request key

`normalize_text(text: str) -> str`: line endings `\r\n` and `\r` become
`\n`; trailing spaces and tabs are removed from every line; blank lines at
the start and at the end are removed; there is no trailing newline. Nothing
else changes (inner blank lines, leading spaces and every other character
stay).

`request_key(question_path: str) -> str`: the lowercase hex sha256 of the
UTF-8 bytes of this text, built in order:

1. `normalize_text` of the question file's contents (read as UTF-8), then
   `"\n"`;
2. for every line of the **normalised** text that starts with `file:`, in
   order: `"file "`, the path as resolved (see below, with `/` separators),
   `" "`, then the lowercase hex sha256 of that file's bytes, or the word
   `missing` if it does not exist or is not a file, then `"\n"`;
3. for every line that starts with `dir:`, in order (after all `file:`
   lines): `"dir "`, the resolved path, `"\n"`, then one line per entry
   directly inside that folder, sorted by name in code-point order:
   `name`, `" "`, the size in bytes for a file or the word `dir` for a
   folder, `"\n"`; or the single line `missing\n` if it is not a folder.

**Resolving a source path:** the text after `file:` or `dir:` with
surrounding spaces stripped. An absolute path stays as it is; a path in the
Git Bash form `/c/rest` (one letter, then `/`) means `C:/rest`; any other
relative path is resolved against the folder that holds the question file.
The resolved path is written with `/` separators and no trailing `/`. Two
spellings of the same file give the same key only if they resolve to the same
text (no case folding, no symlink resolution).

### R2 — the registry (append-only)

One file, `registry_path`, of JSON lines (UTF-8, one object per line, `\n`
after each). It is only ever opened for appending; a line is written in a
single `write` call and flushed. Every row has `event`, `key`, `owner` and
`time` (UTC, ISO 8601 with a `Z`, whole seconds), plus the fields named
below. Reading skips a last line that is not valid JSON (a torn write) and
raises `ValueError` for any other line that is not valid JSON or lacks
`event`, `key` or `time`.

- `claim(registry_path, key, owner, run_folder, now) -> bool`: appends a
  `claimed` row (with `run_folder`), then reads the registry. It returns
  `True` only if this row is the **first live claim** for `key` (see R3);
  otherwise it appends a `released` row for its own claim at once (with
  `outcome` `"lost"`) and returns `False`. A claim is identified by `owner`
  plus its `time`; `owner` is any non-empty string the caller chooses (a
  process id and a host, for example).
- `heartbeat(registry_path, key, owner, now) -> None`: appends a
  `heartbeat` row.
- `release(registry_path, key, owner, now, outcome, map_path=None,
  map_sha256=None) -> None`: appends a `released` row. `outcome` is one of
  `"map"`, `"failed"`, `"interrupted"`, `"lost"`; `map_path` and
  `map_sha256` are required for `"map"` and refused (as `ValueError`)
  otherwise.
- `record(registry_path, key, owner, now, event, **fields) -> None`: appends
  a row for the events `"dropped"` and `"served"` (with any extra fields the
  caller gives, all JSON strings or numbers).

### R3 — what is live, and the decision

A **claim** is a `claimed` row. It **ends** at the first later `released`
row with the same `key` and `owner`. Its **last sign of life** is the latest
of its own time and the times of later `heartbeat` rows with the same `key`
and `owner`. A claim is **live** at `now` when it has not ended and its last
sign of life is no more than `stale_after` seconds before `now` (default
**120**). The **first live claim** for a key is the live claim that appears
earliest in the file.

`decide(registry_path, key, now, max_age=604800, stale_after=120,
fresh=False) -> dict` returns exactly one of:

- `{"action": "drop", "run_folder": ..., "owner": ...}`: there is a live
  claim for `key` (the first live one is named). This holds even with
  `fresh=True`: a duplicate in progress is always dropped.
- `{"action": "serve", "run_folder": ..., "map_path": ..., "map_sha256":
  ..., "finished": ...}`: no live claim, `fresh` is `False`, and the latest
  `released` row for `key` with `outcome` `"map"` is no more than `max_age`
  seconds before `now` (604800 is 7 days). Its `claimed` row gives
  `run_folder`; `finished` is the released row's `time`.
- `{"action": "run"}`: otherwise. A failed, interrupted or lost run is never
  served; with `fresh=True` a finished run is not served.

`decide` only reads; it appends nothing.

## Errors

Raise `ValueError` for: an empty `key`, `owner` or `run_folder`; a `key`
that is not 64 lowercase hex characters; `now` that is not a timezone-aware
`datetime`; `max_age` or `stale_after` that is not a positive number (a
`bool` is not a number); an unknown `outcome` or `event`; a registry line, not
the last, that is not valid JSON or lacks a field. `request_key` raises
`FileNotFoundError` if the question file itself does not exist.

## Edge cases

- Two `claim` calls for the same key that both append before either reads:
  exactly one returns `True` (the one whose row is first in the file), the
  other `False`.
- A claim with no heartbeat for more than `stale_after` seconds is not live:
  a new `claim` for the key wins, and `decide` no longer drops.
- A heartbeat after its claim was released does not revive it.
- A question whose attached file changes gets a different key; one whose
  only change is `\r\n` against `\n`, or trailing spaces, keeps its key.
- A registry that does not exist yet reads as empty; the first append makes
  it.
- Times in the registry are compared as UTC instants, not as text.

## Examples

- `normalize_text("a  \r\nb\t\r\n\r\n")` → `"a\nb"`
- `normalize_text("\n\n  x\n\n\ny \n")` → `"  x\n\n\ny"`
- `normalize_text("")` → `""`
- `normalize_text("one\rtwo")` → `"one\ntwo"`

## Non-functional

- **Standard library only** (`hashlib`, `json`, `os`, `pathlib`,
  `datetime`); no other dependency, no change to any requirements file.
- **Never deletes, renames or rewrites a file:** the registry is only
  appended to; question and source files are only read.
- Deterministic: the same files and registry give the same answers.
- `decide` on a registry of 10,000 rows returns in under 1 second.
- Works on Windows and Linux paths as R1 says.

## Resources

none — pure local functions on files; no storage service, network or
infrastructure.

## Contract

- **Module:** `feature`
- **Public:** `normalize_text`, `request_key`, `claim`, `heartbeat`, `release`, `record`, `decide`
- **Signature:** `normalize_text(text: str) -> str`; `request_key(question_path: str) -> str`; `claim(registry_path: str, key: str, owner: str, run_folder: str, now: datetime) -> bool`; `heartbeat(registry_path: str, key: str, owner: str, now: datetime) -> None`; `release(registry_path: str, key: str, owner: str, now: datetime, outcome: str, map_path: str | None = None, map_sha256: str | None = None) -> None`; `record(registry_path: str, key: str, owner: str, now: datetime, event: str, **fields) -> None`; `decide(registry_path: str, key: str, now: datetime, max_age: float = 604800, stale_after: float = 120, fresh: bool = False) -> dict`
- **Returns:** as R1–R3; plain Python types only.
- **Raises:** `ValueError` and `FileNotFoundError` as listed under Errors.
- **Side effects:** appends to the registry file only (`claim`, `heartbeat`, `release`, `record`); reads question and source files.
- **Frozen:** yes

## Do Not

- Do not run, start or stop anything; do not call the cache, the network or
  any CLI.
- Do not delete, rename, truncate or rewrite any file; do not make lock
  folders (Andrew's rule: nothing under his projects folder is ever deleted,
  so a lock that must be removed cannot be used; the registry's rows are the
  lock).
- Do not judge duplicates by meaning or similarity: only by the key in R1.
- These are this spec's own choices, for Andrew to keep or change: the key's
  exact layout; `stale_after` 120 seconds; the first row in the file wins a
  race; a duplicate in progress is dropped even with `fresh`; times in whole
  seconds.

## Target

- codebase `GAN_ecc`
- path `research/queue_core.py`

## Steward

- plan `harness/plans/GAN_ecc/20261116-090140/plan.json`
