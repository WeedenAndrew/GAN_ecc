# Feature: Huffman prompt compression, in GAN_ecc's harness

From `/grill-me` on 2026-10-25, a simulated interview Andrew asked for at
05:18 ("run the grill me on a simulated huffman encoding state with the
information that you currently have then we will run it on gan_ecc to test
implmentation"). R1 and R2 are carried forward unchanged from
`harness/specs/prompt-compression-experiment`, where Andrew approved them; its
phrase-shortening baseline (R3) is dropped. The transcript is `intake.md`.

This spec asks for the module only. Whether Huffman coding saves real model
tokens is what R1 measures later, with a real counter; nothing here assumes it.

## What it must do

### R1 — approved: compare complete prompt token counts

**Goal:** Measure whether a candidate reduces initial model input tokens.
**Context:** A smaller byte stream need not have a smaller token count.
**Constraints:** Use the same caller-supplied counter for both complete
strings. Include any codebook or decoding instructions in the candidate
passed to this function.
**Done when:** Counts 20 versus 12 select the candidate and save 8;
ties or expansion retain the original and save 0.

Implement `compare_prompt_tokens(original, candidate, count_tokens)`:

- Validate both prompts are strings before calling the counter. Empty
  strings are allowed.
- Call `count_tokens(original)`, validate its result, then call
  `count_tokens(candidate)` and validate its result. Each call occurs
  once on a valid run; an error stops processing immediately.
- Counts must be nonnegative Python integers; Boolean values are invalid.
- Select the candidate only if its count is strictly lower.
- Return exactly these keys:
  - `prompt`: selected string.
  - `original_tokens`: original count.
  - `candidate_tokens`: candidate count.
  - `saved_tokens`: original minus candidate count when selected, else 0.
- Propagate counter exceptions unchanged. Never turn a failure into
  apparent savings.

The caller supplies a counter suitable for the intended model. This
module does not provide a tokenizer. Fake counters may test the selection
logic but do not establish real model-token savings.

### R2 — approved: the direct Huffman test

**Goal:** Produce a lossless, self-contained Huffman candidate for R1.
**Context:** This is the original direct experiment. The shortening
baseline it was once paired with is dropped (intake turn 03).
**Constraints:** Unicode character coding; deterministic results; local
standard-library implementation; include the entire packet in token
comparisons.
**Done when:** Empty text, repeated characters, ordinary prompts, and
Unicode text round-trip exactly, and the entire packet can be measured
by R1 without assuming savings or agent comprehension.

Implement `huffman_encode(prompt)` and `huffman_decode(packet)`:

- Count Python string characters, not UTF-8 bytes.
- Build a Huffman tree by repeatedly merging the two lowest-frequency
  nodes. Break equal-frequency ties by the lowest Unicode code point
  present in each node's subtree. The first removed node is the left
  child (bit `0`), the second is the right child (bit `1`).
- A single distinct character has code `0`. Empty input has no codes.
- The encoder returns compact JSON with exactly these fields:
  - `codebook`: object mapping each character to its nonempty binary code.
  - `data`: standard Base64 text containing the packed bits.
  - `bit_length`: nonnegative integer counting meaningful bits, not
    trailing padding.
- Pack bits most-significant first in each byte, padding the final byte
  with zeros. For empty input, use an empty codebook, empty data string,
  and bit length 0.
- Serialize with ASCII escaping, sorted object keys, and comma/colon
  separators without added whitespace, equivalent to
  `json.dumps(..., ensure_ascii=True, sort_keys=True, separators=(",", ":"))`.
- The decoder parses and validates the packet and returns the exact
  original string. It accepts valid prefix-free codebooks; encoding is
  deterministic, but decoding need not require canonical JSON formatting.
- Every codebook key is one Python character. Every value is a nonempty
  string containing only `0` and `1`. Codes are unique and no code is a
  prefix of another.
- The decoded byte length must equal `ceil(bit_length / 8)`. Any trailing
  padding bits must be zero. Decoding must consume all meaningful bits
  and finish at a character boundary.
- With bit length 0, require the empty codebook and empty data. With a
  positive bit length, require a nonempty codebook.
- Reject malformed JSON, repeated JSON object keys, non-object packets,
  missing/extra fields, wrong field types, invalid Base64, Boolean or
  negative bit lengths, inconsistent lengths/padding, conflicting codes,
  unknown bit paths, and incomplete final codes.

## Errors

Raise `ValueError` for:

- Non-string `original`, `candidate`, `prompt`, or `packet` arguments.
- A counter result that is negative, non-integer, or Boolean.
- Any malformed Huffman packet described in R2.

Counter exceptions propagate unchanged. Calling a non-callable counter
naturally raises `TypeError`; do not convert it into a successful result.
Do not continue to later counter calls after an earlier error.

## Edge cases

- A counter returning 20 for `original` and 12 for `candidate` yields
  `{"prompt": candidate, "original_tokens": 20, "candidate_tokens": 12,
  "saved_tokens": 8}`.
- Equal counts retain the original, including when the strings differ.
- A higher candidate count retains the original and reports 0 savings.
- Counts of 0 are valid. `True`, `False`, `-1`, and `1.5` are invalid.
- Empty original/candidate strings are valid when the counter accepts them.
- `huffman_decode(huffman_encode("")) == ""`.
- `huffman_decode(huffman_encode("aaaa")) == "aaaa"`, using code `0`.
- `huffman_decode(huffman_encode("ab")) == "ab"`; equal frequencies give
  `a` code `0` and `b` code `1`.
- `huffman_decode(huffman_encode("snowman ☃ and café\n"))` returns that
  exact string.
- Encoding the same input repeatedly produces the same packet.
- Invalid Base64, a code prefix collision, bad padding, extra packet

## Non-functional

- Python standard library only; no new dependencies, no tokenizer, no
  model SDK.
- A module inside GAN_ecc's harness, at `harness/huffman_prompt.py`, that
  nothing in the harness calls yet.
- Everything runs locally: no network access, agent calls, files, cache,
  database or other infrastructure.
- Do not mutate caller inputs or keep state between calls.
- Huffman output is deterministic, as specified in R2.
- No token savings are guaranteed. Report expansion honestly. Tests with
  fake counters prove the selection logic, not real model-token savings.

## Resources

none — pure local functions with a caller-supplied token counter; no
caching, external services, or infrastructure.

## Contract

- **Module:** `feature`
- **Public:** `compare_prompt_tokens`, `huffman_encode`, `huffman_decode`
- **Signature:** `compare_prompt_tokens(original: str, candidate: str, count_tokens: Callable[[str], int]) -> dict[str, str | int]`; `huffman_encode(prompt: str) -> str`; `huffman_decode(packet: str) -> str`
- **Returns:** comparison returns exactly `prompt`, `original_tokens`, `candidate_tokens`, `saved_tokens`; encoding returns the complete JSON packet; decoding returns the exact original string.
- **Raises:** `ValueError` for invalid inputs and malformed packets described above; counter exceptions propagate unchanged; a non-callable counter raises `TypeError`.
- **Side effects:** comparison calls the supplied counter once per argument on a valid run, original first; the codec has no side effects. Errors stop processing immediately.
- **Frozen:** yes

## Do Not

- Do not wire it into the harness's prompt building (`rounds.py`, `run.sh`,
  `gan.py`) or into any agent call. That waits on R1's real measurements.
- Do not create caches or infrastructure. Caching, if ever added, must use
  custom_Database (Andrew, earlier today).
- Do not alter existing specs, harness files, dependency pins, or coverage.
- Do not confuse fewer bytes with fewer tokens, or fewer tokens with a
  prompt an agent can understand and use correctly.
- Do not hide codebook overhead from comparisons.
- Do not claim measured token savings from fake counters.

## Target

- codebase `GAN_ecc`
- path `harness/huffman_prompt.py`

## Steward

- plan `harness/plans/GAN_ecc/20261025-052938/plan.json`
