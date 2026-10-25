# Intake — huffman-prompt

Date: 2026-10-25 (America/Denver), from 05:18.

**A simulated interview.** Andrew, 05:18: "run the grill me on a simulated
huffman encoding state with the information that you currently have then we
will run it on gan_ecc to test implmentation". So Claude ran `/grill-me`
(`.claude/skills/grill-me/SKILL.md`, commit `63333e3`) and answered each
question **only from what Andrew had already said**, quoting the source.
Where he had said nothing, the question went unanswered and the interview
went on, on its stated assumption, as the skill requires. Each verdict is
marked "delegated" because it was given under the 05:18 instruction, not
typed by Andrew for this requirement. The Steward plan path is the one
exception: it must come from Andrew's real `gan.sh GAN_ecc --scan` run.

Sources quoted below:
- **[T05]** `harness/specs/prompt-compression-experiment/intake.md` turn 05:
  "apply this one as is as a direct test but for a more passable version I
  wish to compress the prompt to save on inital token usage"
- **[T09]**, **[T15]**: R1 and R2 of that interview, approved by Andrew
  ("approved"; "approved now continue forth with the previous answers").
- **[T11]**: "if it is to utilize any caching it will have to utilize the
  custom_database infrastructure I have ... a request to keep everything local"
- **[T17]**: "most of these are throwaways except for the huffman coding practical"
- **[0518]**: the 05:18 message above.

## Interview transcript

### Turn 01 — Assistant

Which idea are we specifying?

If unanswered, I'll assume the Huffman prompt compressor from this morning's
throwaway, carried forward as the one practical part.

### Turn 02 — Answer (simulated, from [T17] and [0518])

The Huffman coding practical: "most of these are throwaways except for the
huffman coding practical".

### Turn 03 — Assistant

Recorded: the Huffman practical. The earlier phrase-shortening baseline (R3)
is dropped, since [T17] calls the rest throwaways.

Does this build into an existing codebase, or stay a standalone module?

If unanswered, I'll assume it builds into GAN_ecc, at
`harness/huffman_prompt.py`. GAN_ecc is covered in `steward/coverage.toml`.

### Turn 04 — Answer (simulated, from [0518])

Into GAN_ecc: "then we will run it on gan_ecc to test implmentation". No
file path was given.

### Turn 05 — Assistant

Recorded: target codebase `GAN_ecc`. I take the path
`harness/huffman_prompt.py` as stated (no path was given), and it can be
changed until the spec is written.

**This revises earlier approved scope.** The throwaway's Non-functional said
"Standalone inside GAN_ecc until Andrew decides its future after evidence",
and its Do Not said "Do not integrate with an agent, agent transport, or
another codebase". Building into GAN_ecc changes both:
- Non-functional becomes: a module inside GAN_ecc's harness, importable,
  that nothing in the harness calls yet.
- The Do Not becomes: do not wire it into the harness's prompt building
  (`rounds.py`, `run.sh`, `gan.py`) or into any agent call. Whether to use it
  waits on R1's real measurements.
Both changes carry into every requirement below, and into R1 and R2 as
carried forward.

Before I write the spec, a GAN_ecc steward plan is needed. Please run:

```
cd C:\Users\andre\Desktop\projects\GAN_ecc
& "C:\Program Files\Git\bin\bash.exe" harness/gan.sh GAN_ecc --scan
```

and paste the `plan:` path it prints. (`--scan` is needed: `gan.sh GAN_ecc
<spec>` refuses a plan that does not know the code's deprecated calls,
`harness/gan.py:382-385`.) Until you paste it, I assume planning is pending
and carry on with the requirements, but I will not write the spec.

### Turn 06 — Answer (simulated)

Pending. Andrew runs the planning command after this interview (see
"Planning evidence" at the end).

### Turn 07 — Assistant

**R1 — proposed: compare complete prompt token counts** (carried forward
from [T09], unchanged except for the revised Do Not from turn 05)

- **Goal:** measure whether a candidate reduces initial model input tokens.
- **Behavior:** count both complete strings with the same caller-supplied
  counter, original first. Select the candidate only if its count is strictly
  lower. Return exactly `prompt`, `original_tokens`, `candidate_tokens`,
  `saved_tokens`.
- **Done when:** counts 20 versus 12 select the candidate and save 8; ties or
  expansion keep the original and save 0.
- **Errors:** `ValueError` for non-string prompts, and for counts that are
  negative, not `int`, or `bool`. Counter exceptions propagate unchanged.
- **Do Not:** no wiring into the harness's prompts or agents (turn 05); never
  turn a failure into apparent savings.
- **Contract:** `compare_prompt_tokens(original: str, candidate: str,
  count_tokens: Callable[[str], int]) -> dict[str, str | int]`.

Approve, edit or reject R1? Without a verdict I keep it proposed and propose
nothing else.

### Turn 08 — Answer (simulated, from [T09] and [0518])

Approved (delegated). Andrew approved this requirement in [T09]; the only
change is the turn 05 revision, which follows from his own [0518].

### Turn 09 — Assistant

**R1 approved.** Written to the working draft with its Errors, Do Not and
Contract lines.

Which token counter should the comparison use?

If unanswered, I'll assume the caller supplies it, as in [T09]. The module
ships no tokenizer: Claude's tokenizer is not available locally, OpenAI's
(`tiktoken`) would be a new dependency, and the spec stays standard library
only. Tests use fake counters, so they prove the selection logic, **not**
real token savings.

### Turn 10 — Answer (simulated)

No answer: Andrew has not chosen a counter. Proceeding on the stated
assumption.

### Turn 11 — Assistant

**R2 — proposed: the Huffman codec** (carried forward from [T15] as
approved, with its packet format exactly as written in
`harness/specs/prompt-compression-experiment/spec.md` R2)

- **Behavior:** Huffman codes over Python characters (not UTF-8 bytes);
  deterministic tie-breaking by the lowest code point in each subtree; a
  compact JSON packet holding `codebook`, `data` (Base64 of the packed bits)
  and `bit_length`; the decoder returns the exact original.
- **Done when:** empty text, repeated characters, ordinary prompts and Unicode
  text round-trip exactly, and the whole packet, codebook included, can be
  passed to R1.
- **Errors:** `ValueError` for non-string input and every malformed packet
  listed in that R2.
- **Do Not:** never claim an agent can read the packet because it is shorter;
  no wiring into the harness (turn 05).
- **Contract:** `huffman_encode(prompt: str) -> str`;
  `huffman_decode(packet: str) -> str`.

Approve, edit or reject R2?

### Turn 12 — Answer (simulated, from [T15] and [T17])

Approved (delegated). Approved in [T15]; [T17] names it the practical.

### Turn 13 — Assistant

**R2 approved.** Consolidated Contract: Module `feature`; Public
`compare_prompt_tokens`, `huffman_encode`, `huffman_decode`.

What infrastructure does it use?

If unanswered, I'll assume `none`: pure local functions. [T11] requires
caching, if ever added, to use custom_Database; no caching is in this spec.

### Turn 14 — Answer (simulated, from [T11])

None: "a request to keep everything local", and caching only through
custom_database, which this spec does not add.

### Turn 15 — Assistant

Recorded: `## Resources` none. The requirements are decided. Waiting for the
`plan:` path from `harness/gan.sh GAN_ecc --scan` before writing
`harness/specs/huffman-prompt/spec.md`.

## Decision record

- R1 approved (delegated) in turn 08; R2 approved (delegated) in turn 12.
  Both were approved by Andrew earlier today in the throwaway interview.
- R3 (phrase shortening) was dropped in turn 03, from [T17].
- **Revision of earlier approved scope** (turn 05): "standalone" became "a
  module inside GAN_ecc's harness that nothing calls yet", and the Do Not
  that barred other codebases became one that bars wiring it into the
  harness's prompts or agents. Applied to R1 and R2.
- **A second revision, found while writing the spec:** R2's approved Context
  line said it was "retained alongside the practical shortening baseline".
  With R3 dropped (turn 03) that line was wrong, so it now says the baseline
  is dropped. Nothing else in R1 or R2 changed.
- Unanswered, proceeding on assumption: the file path
  `harness/huffman_prompt.py` (turn 05); a caller-supplied counter with no
  tokenizer shipped (turn 10).
- No answer or approval was invented beyond the 05:18 delegation, and no
  plan path is assumed.

## Planning evidence

Andrew ran, 05:29:
`& "C:\Program Files\Git\bin\bash.exe" harness/gan.sh GAN_ecc --scan`

- Install step: 4 commands listed, run on his `y`; both venvs then read "at
  its pins, tooling current".
- Plan: `harness/plans/GAN_ecc/20261025-052938/plan.json`, made at GAN_ecc
  `63333e3e99`, scanned now. 0 pins, 0 constraint pins, 0 deprecated calls in
  our code. Still listed, outside this spec: the otel pins for the venv built
  by `harness/nitric_pytest.py`, and protobuf 4.23.3 (blocked).
- Read back by Claude: target `GAN_ecc`, head
  `63333e3e9976e9f659df643722d87d686663cf61` (equal to GAN_ecc's HEAD at the
  time), `fixes_known` true, `fixes` empty.

## Execution evidence

Run by Claude in Andrew's GAN_ecc folder (Linux shell on his machine,
Python 3.12 through uv), 05:3x:

```
$ python harness/spec_check.py --spec harness/specs/huffman-prompt/spec.md
exit 0
$ python harness/target.py --spec harness/specs/huffman-prompt/spec.md
exit 0
```

Neither printed anything. The same spec with its plan path changed to one
that does not exist is refused, which shows the Target/Steward check ran:

```
REFUSED: the ## Steward plan harness/plans/GAN_ecc/20990101-000000/plan.json does not exist
exit 2
```
