# Feature: standalone prompt compression experiment

Approved in Andrew's Grill-Me interview on 2026-10-25. Huffman coding is
the substantive experiment; phrase shortening is a bounded practical
baseline. This spec requests implementation through the loop later. The
intake/checker run itself does not implement or benchmark compression.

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
**Context:** This is the original direct experiment, retained alongside
the practical shortening baseline.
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

### R3 — approved: shorten ordinary wording locally

**Goal:** Try a practical reduction of initial prompt tokens without
another model call.
**Context:** Andrew permits rewriting and shortening while preserving
instructions, numbers, code, and explicit constraints.
**Constraints:** Only the approved phrase replacements; protect code and
caller-specified literal text; use R1 to decide whether to keep the result.
**Done when:** `Use Python in order to parse JSON.` produces candidate
`Use Python to parse JSON.`; protected occurrences are unchanged; a tie
or expansion returns the original prompt.

Implement `shorten_prompt(prompt, count_tokens, protected=())`:

- Validate `prompt` is a string and `protected` is a tuple containing
  only nonempty strings. An empty tuple is allowed.
- Protect Markdown fenced code, inline code, and every occurrence of
  each caller-specified protected string, including overlapping matches.
  Protected text is unchanged character for character.
- For this baseline, fenced code starts on a line with at most three
  leading spaces and a run of at least three backticks or tildes. It
  ends at a line using the same character, at least the opening run's
  length, with only trailing spaces/tabs. Protect an unclosed fence
  through the end of the prompt.
- Outside fences, inline code uses matching backtick runs of equal
  length. Protect an unmatched opening run through the end of the prompt.
- Find fences first. A line that opens or closes a fence belongs to the
  fence and never closes inline code, so an inline run opened before a
  fence and not closed before it stays unmatched. A backtick line with
  four or more leading spaces does not open a fence; its run is inline
  code.
- Inline code may span lines, blank lines included: an opening run is
  closed by the next run of the same length outside fences, on the same
  line or any later one. A run of a different length does not close it.
- Find phrase matches against the original prompt. Apply only matches
  whose entire character range avoids protected text. Use case-sensitive
  Unicode word boundaries, equivalent to Python `re`'s `\b`.
- Apply these exact replacements:
  - `in order to` -> `to`
  - `due to the fact that` -> `because`
  - `for the purpose of` -> `for`
- Leave all other text and whitespace unchanged. Do not delete whole
  instructions, change numbers, reorder instructions, or add rewrites.
- Pass the complete original and generated candidate to R1.
- Return R1's four fields plus `candidate`, containing the generated
  text even when R1 retains the original.
- The selected `prompt` is the string intended for later use; diagnostic
  dictionary fields are not part of the string counted by R1.
- Preserve R1's count validation and exception propagation.

## Errors

Raise `ValueError` for:

- Non-string `original`, `candidate`, `prompt`, or `packet` arguments.
- A counter result that is negative, non-integer, or Boolean.
- `protected` that is not a tuple, contains a non-string, or contains an
  empty string.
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
  fields, and an unfinished final code raise `ValueError`.
- `Use Python in order to parse JSON.` produces the shortening candidate
  `Use Python to parse JSON.`.
- `IN ORDER TO` is unchanged because matching is case sensitive.
- `in order today` is unchanged because the phrase lacks a final boundary.
- A matching phrase inside fenced code or inline code is unchanged.
- ``"    ```\nin order to go\n```\nin order to x"`` is unchanged: the
  first line has four leading spaces, so its run is inline code, not a
  fence; the third line opens a fence, so it cannot close that run; the
  unmatched run and the unclosed fence protect everything after them.
- ``"    ``` a\nin order to\nb ```\nin order to"`` becomes
  ``"    ``` a\nin order to\nb ```\nto"``: the third line is not a fence,
  so its run closes the inline code and the last phrase is shortened.
- ``"``\nin order to\n``\nin order to"`` becomes
  ``"``\nin order to\n``\nto"``: two-backtick lines are not fences; the
  first run is closed by the equal run two lines later, so only the last
  phrase is outside inline code.
- With `protected=("in order to",)`, every occurrence of that exact text
  remains unchanged, including occurrences otherwise eligible for rewriting.
- A phrase whose match partly overlaps protected text is not replaced.
- Prompt numbers, line order, and whitespace outside replacements remain
  unchanged.
- If there are no replacements, the candidate equals the original; R1
  still calls the counter once per argument and retains the original
  when counts tie.
- If shortening creates a candidate with equal or higher token count,
  return the original in `prompt` while preserving the candidate field.

## Non-functional

- Python standard library only; no new dependencies or model SDK.
- Standalone inside GAN_ecc until Andrew decides its future after evidence.
- Everything runs locally. No network access, agent calls, files, cache,
  database, Docker service, or other infrastructure is needed here.
- The caller-supplied counter must be local for this experiment.
- Do not mutate caller inputs or store global state between calls.
- Huffman output must be deterministic as specified in R2.
- R3 is a bounded phrase-replacement baseline, not an unrestricted
  paraphrasing engine. Token reduction alone does not prove preservation
  of meaning, practical agent comprehension, or downstream task quality.
- No token savings are guaranteed. Report expansion honestly.
- If caching is proposed in a future revision, Andrew requires his
  custom_database infrastructure. No caching is part of this spec.

## Resources

none — standalone local functions with a caller-supplied local token
counter; no caching, external services, or infrastructure.

## Contract

- **Module:** `feature`
- **Public:** `compare_prompt_tokens`, `huffman_encode`, `huffman_decode`, `shorten_prompt`
- **Signature:** `compare_prompt_tokens(original: str, candidate: str, count_tokens: Callable[[str], int]) -> dict[str, str | int]`; `huffman_encode(prompt: str) -> str`; `huffman_decode(packet: str) -> str`; `shorten_prompt(prompt: str, count_tokens: Callable[[str], int], protected: tuple[str, ...] = ()) -> dict[str, str | int]`
- **Returns:** comparison returns exactly `prompt`, `original_tokens`, `candidate_tokens`, `saved_tokens`; shortening returns those plus `candidate`; encoding returns the complete JSON packet; decoding returns the exact original string.
- **Raises:** `ValueError` for invalid inputs and malformed packets described above; counter exceptions propagate unchanged; a non-callable counter raises `TypeError`.
- **Side effects:** comparison calls the supplied counter once per argument on a valid run, original first; shortening uses those same calls through comparison; the codec has no side effects. Errors stop processing immediately.
- **Frozen:** yes

## Do Not

- Do not integrate with an agent, agent transport, or another codebase.
- Do not create caches or infrastructure, even though Docker is available.
- Do not alter existing specs, harness files, dependency pins, or coverage.
- Do not add phrase substitutions beyond R3's approved table.
- Do not change protected text, numbers, or instruction order.
- Do not confuse fewer bytes with fewer tokens, or fewer tokens with a
  prompt that an agent can understand and use correctly.
- Do not hide codebook or decoding-instruction overhead from comparisons.
- Do not claim measured token savings from fake counters or from the
  spec completeness check.
- Do not commit, push, deploy, or run the loop as part of this intake.
