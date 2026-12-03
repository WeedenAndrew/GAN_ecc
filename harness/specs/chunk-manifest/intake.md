# Intake: chunk-manifest

Grill-Me interview, Overseer chat (Claude Code), 2026-12-02. Context: the
symbol index's single cache write (40,992,050 bytes; 3,265,380 compressed)
exceeds the cache gateway's 4,194,304-byte body cap
(herd_finalize_1202_5-fix-2/BUILD-REPORT.md); the file-DAG research
(research/runs/how-should-gan-ecc-build-and-cache-a-per-20261202-233701/map.md)
recommends digest-keyed chunks published before a versioned manifest.

## Transcript

**Overseer:** Question 1 (Grill-Me starts here): accept route A as a
report-only pilot, with the chunk store first and shared by the symbol map
and the DAG? Yes (recommended) / route B / change the order.

**Andrew:** yes

**Overseer:** Question 2: how should the pure logic be built? (a) split:
pure core as Grill-Me specs through the GAN loop, I/O wiring as signed
Codex handoff jobs (recommended); (b) all handoff jobs; (c) all GAN loop.
If you don't answer, I'll assume (a).

**Andrew:** a

**Overseer:** Spec 1, `chunk-manifest`. Assumptions unless corrected:
standalone Python module inside GAN_ecc, no Target or Steward; Resources
none, pure calculation; compression stays in the wiring job. Proposed
CM-R1: `split_keys(items, max_bytes) -> list[list[str]]`, canonical JSON,
sorted keys, greedy grouping under the UTF-8 byte cap, `ValueError` for a
non-positive or non-int `max_bytes`, a non-str key, `None`/NaN/infinity at
any depth, or one item over the cap; examples `split_keys({}, 10)` -> `[]`,
`split_keys({"a": 1, "b": 22}, 8)` -> `[["a"], ["b"]]`,
`split_keys({"a": 1, "b": 22}, 14)` -> `[["a", "b"]]`,
`split_keys({"b": 1, "a": 1}, 100)` -> `[["a", "b"]]`,
`split_keys({"é": 1}, 8)` -> `[["é"]]`, and `ValueError` for
`({"é": 1}, 7)`, `({"a": 123456}, 8)`, `({"a": None}, 100)`,
`({"a": 1}, 0)`. Approve, edit or reject?

**Andrew:** Approved

**Overseer:** Proposed CM-R2: `pack(items, max_bytes) -> (manifest,
chunks)` with SHA-256 digests of canonical chunk texts and manifest
`{"format": 1, "chunks": [...]}`; `unpack(manifest, chunks) -> dict`
verifying format, presence and digest of every listed chunk, ignoring
unlisted chunks, refusing duplicate keys; round trip
`unpack(*pack(x, n)) == x`; examples `pack({}, 10)` ->
`({"format": 1, "chunks": []}, {})`, `unpack({"format": 1, "chunks": []}, {})`
-> `{}`, and `ValueError` for format 2, a missing chunk, a digest mismatch,
and `pack({"a": None}, 100)`. Approve, edit or reject?

**Andrew:** approve

## Notes

- Verdicts: CM-R1 approved ("Approved"); CM-R2 approved ("approve").
  No rejected proposals.
- Stated defaults accepted without objection: standalone module, Python,
  Resources none, compression out of scope, Frozen yes.
- Revision after approval: the Contract Module changed from
  `chunk_manifest` to `feature`, because the GAN loop writes the
  implementation to `impl/feature.py` (`harness/rounds.py:188`,
  `harness/anchors.py:319`); the wiring job copies it to
  `watcher/chunk_manifest.py`. No behaviour changed. Told to Andrew in the
  Overseer chat before saving.
- Spec name stays hyphenated: spec names are still checked against a
  hyphen alphabet (`watcher/spec_map.py:23`, `harness/pins.py:17`,
  `checks/watch.sh:217`), the exception in AGENTS.md `## Naming` until
  the rename run.
- Spec text written by the Overseer, saved exactly by job
  `chunk_manifest_spec_save_1202` (the Overseer writes no files).

## Checker

~~~text
harness\.venv-rounds\Scripts\python.exe harness/spec_check.py --spec harness/specs/chunk-manifest/spec.md
~~~

**stdout** (empty)

**stderr** (empty)

Exit code: 0
