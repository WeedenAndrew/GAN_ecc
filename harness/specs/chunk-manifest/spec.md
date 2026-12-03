# Feature: chunk-manifest: split a large JSON mapping into digest-named chunks under a byte cap, with a manifest

The research cache's HTTP gateway (Nitric CLI 1.61.1, fasthttp v1.55.0)
refuses request bodies over 4,194,304 bytes; the symbol map's single value
is 40,992,050 bytes (3,265,380 compressed). This module is the pure core of
a chunk store: it plans chunks under a byte cap, names each by the SHA-256
of its text, writes a manifest, and verifies everything on read. A later,
separate wiring job copies it into `watcher/chunk_manifest.py`, writes the
chunks first and the manifest last into the cache, adds compression, and
moves `harness/symbol_map.py` and the planned file DAG onto it. None of
that wiring is in this spec.

Canonical JSON, used everywhere below, is
`json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)`,
and a size is that text's length in UTF-8 bytes.

## What it must do

- CM-R1 (approved 2026-12-02): `split_keys(items, max_bytes)` groups the
  keys of `items` into chunks under a byte cap.
  - Keys are taken in sorted order (Python string order).
  - Greedy: the next key joins the current group if the canonical JSON of
    the group's items, including it, is at most `max_bytes` bytes;
    otherwise it starts a new group.
  - Returns the list of groups, each a list of keys, in order; `[]` for an
    empty mapping.
  - Done when the examples below pass, every group's canonical JSON is at
    most `max_bytes` bytes, and the groups hold every key exactly once in
    sorted order.
- CM-R2 (approved 2026-12-02): `pack(items, max_bytes)` and
  `unpack(manifest, chunks)`.
  - `pack` groups the items with `split_keys`; each group's text is the
    canonical JSON of its items; its digest is the lowercase SHA-256 hex
    of that text's UTF-8 bytes.
  - `pack` returns `(manifest, chunks)`: the manifest is
    `{"format": 1, "chunks": [digest, ...]}` in group order; `chunks` maps
    each digest to its text (identical texts share one entry).
  - `unpack` requires `format` equal to `1` and `chunks` a list of
    strings; for each digest in order the chunk must be present and its
    text must hash to that digest; it parses each text and merges the
    items into one dict.
  - Entries in `chunks` that the manifest does not list are ignored (a
    shared store may hold other generations).
  - Round trip: `unpack(*pack(x, n)) == x` for every valid `x` and `n`.
  - Done when the examples below pass, the round trip holds, and changing
    any character of any listed chunk text makes `unpack` raise.

## Errors — raise `ValueError`

- `split_keys` and `pack`: `items` is not a `dict`.
- `split_keys` and `pack`: `max_bytes` is not an `int` (a `bool` is not an
  `int` here), or is 0 or less.
- `split_keys` and `pack`: a key is not a `str`.
- `split_keys` and `pack`: any value, at any depth, is or contains `None`,
  NaN or an infinity, or is not representable as canonical JSON.
- `split_keys` and `pack`: one item alone (`{key: value}`) is more than
  `max_bytes` bytes as canonical JSON.
- `unpack`: `manifest` is not a `dict`, its `format` is not `1`, or its
  `chunks` is not a list of `str`.
- `unpack`: `chunks` is not a `dict`.
- `unpack`: a listed digest is missing from `chunks`.
- `unpack`: a chunk's text does not hash to its digest.
- `unpack`: a chunk's text is not a JSON object.
- `unpack`: the same key appears in two listed chunks.

## Edge cases that must be handled

- A non-ASCII key is sized in UTF-8 bytes, not characters: `{"é":1}` is
  7 characters and 8 bytes.
- Nested lists and dicts round-trip through `pack` and `unpack` unchanged.
- Two items with identical values but different keys land in groups whose
  texts differ, so their digests differ.
- A chunk present in `chunks` but not listed in the manifest is ignored.
- A mapping whose items all fit in one group gives a manifest with exactly
  one digest.

## Non-functional

- Pure functions: no I/O, no clock, no randomness, no global state.
  Standard library only (`json`, `hashlib`).
- The caller's mapping is never modified.
- Deterministic: the same input always gives byte-identical output.

## Resources

none — pure calculation on JSON values, strings and ints; no infrastructure.

## Contract

- **Module:** `feature`
- **Public:** `split_keys`, `pack`, `unpack`
- **Signature:** `split_keys(items: dict[str, object], max_bytes: int) -> list[list[str]]`
- **Signature:** `pack(items: dict[str, object], max_bytes: int) -> tuple[dict, dict[str, str]]`
- **Signature:** `unpack(manifest: dict, chunks: dict[str, str]) -> dict[str, object]`
- **Returns:** `split_keys`: the key groups in sorted key order, `[]` when empty. `pack`: `(manifest, chunks)` as above. `unpack`: the merged items as a `dict`.
- **Raises:** `ValueError` in every case listed under Errors
- **Side effects:** none.
- **Frozen:** yes

## Examples

- `split_keys({}, 10)` → `[]`
- `split_keys({"a": 1, "b": 22}, 8)` → `[["a"], ["b"]]`
- `split_keys({"a": 1, "b": 22}, 14)` → `[["a", "b"]]`
- `split_keys({"b": 1, "a": 1}, 100)` → `[["a", "b"]]`
- `split_keys({"é": 1}, 8)` → `[["é"]]`
- `split_keys({"é": 1}, 7)` raises `ValueError`
- `split_keys({"a": 123456}, 8)` raises `ValueError`
- `split_keys({"a": None}, 100)` raises `ValueError`
- `split_keys({"a": 1}, 0)` raises `ValueError`
- `pack({}, 10)` → `({"format": 1, "chunks": []}, {})`
- `pack({"a": None}, 100)` raises `ValueError`
- `unpack({"format": 1, "chunks": []}, {})` → `{}`
- `unpack({"format": 2, "chunks": []}, {})` raises `ValueError`
- `unpack({"format": 1, "chunks": ["00"]}, {})` raises `ValueError`
- `unpack({"format": 1, "chunks": ["00"]}, {"00": "{}"})` raises `ValueError`

## Do Not

- No compression, base64 or other encoding beyond canonical JSON.
- No I/O: no cache, network, file or environment access.
- No ordering other than sorted keys; no reordering of groups.
- No state kept between calls.
- Do not modify the caller's mapping.
- No imports from `watcher/` or `harness/`.
