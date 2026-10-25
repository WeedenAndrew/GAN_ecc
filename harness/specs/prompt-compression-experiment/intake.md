# Intake — prompt-compression-experiment

Date: 2026-10-25 (America/Denver). No clock times have been inferred.
This transcript covers Stage 3 from the user's go through approval of R3.
Messages are reproduced in order with their original wording. Separate
decision and execution notes follow; those notes are not user quotations.

## Interview transcript

### Turn 01 — User

go

---

### Turn 02 — Assistant

What throwaway idea should we use, in one sentence?

If you leave the choice to me, I’ll assume a standalone pure function that doubles an integer, with no infrastructure.

---

### Turn 03 — User

lets go with something a little practical and something a bit out there, a huffman coded compressor that is utilized to compress information passed to agents to save on tokens

---

### Turn 04 — Assistant

Huffman coding can shrink bytes without reducing model tokens—the text encoding, codebook, and decoding instructions also add overhead.

Should this throwaway first measure whether it actually saves model input tokens, before adding agent integration?

If unanswered, I’ll assume yes: a standalone experiment on sample messages, with agent integration out of scope.

---

### Turn 05 — User

apply this one as is as a direct test but for a more passable version I wish to compress the prompt to save on inital token usage 

---

### Turn 06 — Assistant

I’ll keep the Huffman idea as the direct test, and record the practical goal as reducing the initial prompt’s token count.

For the practical version, may it rewrite and shorten wording, or must the original prompt be recoverable word for word?

If unanswered, I’ll assume rewriting is allowed while preserving instructions, numbers, code, and explicit constraints.

---

### Turn 07 — User

yes it may be able to rewrite and shorten wording 

---

### Turn 08 — Assistant

Recorded: the practical version may rewrite and shorten wording while preserving instructions, numbers, code, and explicit constraints. Huffman remains the direct test.

**R1 — proposed: measure token savings consistently**

- **Goal and context:** Compare an original prompt with a candidate produced by either approach.
- **Behavior:** Count both complete prompts using the same supplied token counter. Include any Huffman codebook and decoding instructions in the candidate. Select the candidate only when its count is strictly lower; otherwise retain the original.
- **Done when:** Counts of 20 versus 12 select the candidate and report 8 saved tokens. Equal or higher candidate counts retain the original and report zero savings.
- **Errors:** Raise `ValueError` for non-string prompts or counter results that are negative, non-integer, or Boolean. Exceptions from the supplied counter propagate unchanged.
- **Constraints / Do Not:** Standard library only; no file access, network access, or agent calls. Token reduction alone does not establish that meaning was preserved.

Proposed Contract:

```markdown
- **Module:** `feature`
- **Public:** `compare_prompt_tokens`
- **Signature:** `compare_prompt_tokens(original: str, candidate: str, count_tokens: Callable[[str], int]) -> dict[str, str | int]`
- **Returns:** exactly `prompt`, `original_tokens`, `candidate_tokens`, and `saved_tokens`; `prompt` is the selected text.
- **Raises:** `ValueError` for the invalid inputs described above; counter exceptions propagate unchanged.
- **Side effects:** calls the supplied counter once per prompt; no other external access.
- **Frozen:** yes, assuming approval.
```

**Approve, edit, or reject R1?** Without a verdict, I’ll keep it proposed and won’t advance to another requirement.

---

### Turn 09 — User

approved

---

### Turn 10 — Assistant

**R1 approved.** Its working-draft record is now:

- **Goal/context:** Compare complete original and candidate prompts using the same supplied token counter.
- **Behavior:** Select the candidate only when strictly shorter in tokens; otherwise retain the original. Count any codebook and decoding instructions as part of the candidate.
- **Done when:** 20 versus 12 saves 8 tokens; equal or higher candidate counts retain the original and save zero.
- **Errors:** `ValueError` for non-string prompts or negative, non-integer, or Boolean counts. Counter exceptions propagate unchanged.
- **Do Not:** No file access, network access, or agent calls. Do not equate token reduction with preservation of meaning.
- **Non-functional:** Standard library only.

```markdown
## Contract

- **Module:** `feature`
- **Public:** `compare_prompt_tokens`
- **Signature:** `compare_prompt_tokens(original: str, candidate: str, count_tokens: Callable[[str], int]) -> dict[str, str | int]`
- **Returns:** exactly `prompt`, `original_tokens`, `candidate_tokens`, and `saved_tokens`; `prompt` is the selected text.
- **Raises:** `ValueError` for the invalid inputs above; counter exceptions propagate unchanged.
- **Side effects:** calls the supplied counter once per prompt; no other external access.
- **Frozen:** yes
```

Will this throwaway use any infrastructure, such as a database, file store, or API?

If unanswered, I’ll assume `none — local functions using a caller-supplied token counter; no infrastructure.`

---

### Turn 11 — User

if it is to utilize any caching it will have to utilize the custom_database infrastructure I have, we have docker but everything else is open ended with a request to keep everything local, if it needs to be created it can be

---

### Turn 12 — Assistant

Recorded: everything stays local; Docker is available; any caching must use your `custom_database` infrastructure. Additional local infrastructure may be created if needed. R1’s comparison function remains free of infrastructure access.

Should this throwaway remain a standalone module inside GAN_ecc, or build into one of your existing codebases?

If unanswered, I’ll assume a standalone module, initially without caching.

---

### Turn 13 — User

remain a standalone until proven and then I can determine what to do with it

---

### Turn 14 — Assistant

Recorded: standalone until proven. No Target or Steward plan is needed, and caching stays out of the initial prototype.

**R2 — proposed: the direct Huffman test**

- **Goal/context:** Produce a lossless Huffman candidate that R1 can measure against the original prompt.
- **Behavior:** Encode the prompt using Huffman codes over its Unicode characters. Return one compact JSON string containing the character codebook, Base64-packed bits, and meaningful bit length. The entire returned string counts toward token usage.
- **Decoding:** Recover the original text exactly. An empty prompt round-trips; a single distinct character uses code `0`. Resolve equal frequencies by the lowest Unicode code point in each subtree so encoding is deterministic.
- **Done when:** Empty text, repeated characters, ordinary prompts, and Unicode text all round-trip exactly. R1 reports the complete packet’s token savings or expansion.
- **Errors:** Raise `ValueError` for non-string inputs or malformed packets, including missing/extra fields, invalid Base64, invalid bit lengths, conflicting prefix codes, or undecodable bits.
- **Constraints / Do Not:** Standard library only; everything local; no caching, files, network, or agent calls. Do not claim that an agent can understand the encoded packet merely because it uses fewer tokens.

Proposed Contract additions:

```markdown
- **Module:** `feature`
- **Public:** `huffman_encode`, `huffman_decode`
- **Signature:** `huffman_encode(prompt: str) -> str`; `huffman_decode(packet: str) -> str`
- **Returns:** a self-contained JSON packet from the encoder; the exact original string from the decoder.
- **Raises:** `ValueError` for the invalid inputs described above.
- **Side effects:** none.
- **Frozen:** yes, assuming approval.
```

These will be consolidated with R1’s Contract when approved.

**Approve, edit, or reject R2?** Without a verdict, I’ll keep it proposed and retain only R1 as approved.

---

### Turn 15 — User

approved now continue forth with the previous answers

---

### Turn 16 — Assistant

**R2 approved.** It now joins R1 in the working draft:

- **Behavior:** Deterministic Huffman encoding of Unicode characters into a self-contained JSON packet containing the codebook, Base64-packed bits, and meaningful bit length.
- **Done when:** Empty text, repeated characters, ordinary prompts, and Unicode text round-trip exactly; R1 measures the complete packet.
- **Errors:** `ValueError` for non-string inputs or malformed packets, including invalid fields, Base64, bit lengths, prefix codes, or encoded bits.
- **Do Not:** No caching, files, network, or agent calls. Token savings do not establish that an agent understands the packet.

The approved Contract now contains:

```markdown
- **Module:** `feature`
- **Public:** `compare_prompt_tokens`, `huffman_encode`, `huffman_decode`
- **Signature:** `compare_prompt_tokens(original: str, candidate: str, count_tokens: Callable[[str], int]) -> dict[str, str | int]`; `huffman_encode(prompt: str) -> str`; `huffman_decode(packet: str) -> str`
- **Returns:** comparison fields defined in R1; a complete JSON packet from the encoder; the exact original text from the decoder.
- **Raises:** `ValueError` for R1’s invalid inputs or R2’s malformed packets; supplied counter exceptions propagate unchanged.
- **Side effects:** comparison calls the supplied counter once per prompt; the codec has none.
- **Frozen:** yes
```

Using your previous answers, here is the practical version’s requirement.

**R3 — proposed: shorten ordinary prompt wording locally**

- **Goal/context:** Reduce the initial prompt’s tokens without another model call.
- **Behavior:** Apply these exact, case-sensitive phrase replacements at word boundaries:
  - `in order to` → `to`
  - `due to the fact that` → `because`
  - `for the purpose of` → `for`
- **Preservation:** Leave Markdown fenced code, inline code, and caller-specified protected text unchanged. Preserve numbers and instruction order; do not delete whole instructions or introduce additional rewrites.
- **Selection:** Pass the resulting candidate through R1. Return the original whenever the candidate does not save tokens.
- **Done when:** `Use Python in order to parse JSON.` produces the candidate `Use Python to parse JSON.`; protected occurrences remain unchanged; equal or higher token counts retain the original.
- **Errors:** R1’s validation applies. Invalid protected-text arguments—anything other than a tuple of nonempty strings—raise `ValueError`.
- **Constraints / Do Not:** Standard library only, entirely local, without caching, infrastructure, files, network, or agent calls.

Proposed Contract addition:

```markdown
- **Public:** `shorten_prompt`
- **Signature:** `shorten_prompt(prompt: str, count_tokens: Callable[[str], int], protected: tuple[str, ...] = ()) -> dict[str, str | int]`
- **Returns:** R1’s four fields plus `candidate`, containing the proposed shortened text.
- **Raises:** `ValueError` for invalid inputs; counter exceptions propagate unchanged.
- **Side effects:** only the counter calls performed through R1.
- **Frozen:** yes, assuming approval.
```

**Approve, edit, or reject R3?** Without a verdict, I’ll keep R3 proposed and retain R1 and R2 as approved.

---

### Turn 17 — User

approve look I'm starting to get a little drunk and its 5am continue forth as most of these are throwaways except for the huffman coding practical

## Decision record

- R1 was approved in Turn 09. Its Errors, Do Not boundaries, and Contract
  were immediately recorded in Turn 10.
- R2 was approved in Turn 15. Its Errors, Do Not boundaries, and combined
  Contract were recorded in Turn 16.
- R3 was approved in Turn 17. Its approved Errors, Do Not boundaries, and
  combined Contract are now written in spec.md with R1 and R2.
- No requirement was approved by silence. There were no rejected
  requirement proposals.
- The initial double-integer fallback was superseded by Andrew's actual
  Huffman/prompt-compression idea before any requirement was proposed.
- The scope expanded from the original lossless Huffman idea to include
  a practical rewriting baseline after Turn 05 and the explicit
  permission in Turn 07. R2 retains the direct Huffman test; R3 is bounded
  to the approved three phrase replacements.
- Local-only operation and use of custom_database for any future caching
  were recorded after Turn 11. Caching and infrastructure are absent
  from the approved initial prototype.
- Standalone operation was explicitly confirmed in Turn 13. Consequently
  Target and Steward are omitted, and no planning command was requested
  or executed.
- Turn 15 asked to proceed using previous answers. Turn 17 approved R3,
  repeated the request to proceed, and prioritized the Huffman practical.
  No further preferences or requirements were requested.
- Huffman remains substantive experimental scope. Neither the baseline
  nor the experiment is claimed to save real model tokens before
  implementation and measurements with a suitable local counter.

## Recorded implementation defaults within the approved scope

These fill representation details rather than add new features:

- R1 validates prompt types before invoking the counter; it counts the
  original first, then the candidate, stopping on an error. Empty strings
  are allowed. A non-callable counter raises TypeError naturally.
- The Huffman JSON fields are codebook, data, and bit_length. Serialization
  is compact, ASCII-escaped, and key-sorted. Bits are packed most-significant
  first with zero padding; malformed structural details are refused.
- R3 treats word boundaries as Python re Unicode word boundaries. Protected
  ranges are determined on the original prompt. Unclosed code spans/fences
  protect through the end rather than exposing code to rewriting.
- Counter/tokenizer implementation is supplied by the caller. No tokenizer
  package, service, local model server, or new infrastructure is added.

## Skill observations from this interview — recorded, not repaired

- Pacing: the skill does not specify how soon to propose a requirement once
  enough context is known, or how to respond to a request to continue using
  previous answers. The interview used explicit verdicts for new requirements
  and reused prior answers rather than adding further clarification turns.
- Representation detail: it does not define the boundary between routine
  defaults needed for a testable Contract and changes that require another
  requirement verdict. The concrete defaults above are recorded visibly.
- No edits to SKILL.md were made during Stage 3.

## Execution evidence

### Completeness checker

```powershell
cd C:\Users\andre\Desktop\projects\GAN_ecc
$env:PYTHONDONTWRITEBYTECODE = '1'
harness\.venv-rounds\Scripts\python.exe harness/spec_check.py --spec harness/specs/prompt-compression-experiment/spec.md
Write-Output "SPEC_CHECK EXIT: $LASTEXITCODE"
```

```text
SPEC_CHECK EXIT: 0
```

The checker itself printed no stdout or stderr. The displayed exit line
was printed by PowerShell from the checker's actual exit code.

### Standalone target check

```powershell
cd C:\Users\andre\Desktop\projects\GAN_ecc
$env:PYTHONDONTWRITEBYTECODE = '1'
harness\.venv-rounds\Scripts\python.exe harness/target.py --spec harness/specs/prompt-compression-experiment/spec.md
Write-Output "TARGET EXIT: $LASTEXITCODE"
```

```text
TARGET EXIT: 0
```

The checker itself printed no stdout or stderr. The displayed exit line
was printed by PowerShell from the checker's actual exit code.

