---
name: grill-me
description: Interview Andrew one requirement at a time and produce an approved, checked GAN_ecc spec with its intake transcript.
---

# Grill-Me

Turn an idea into a spec the GAN_ecc loop can take. Interview Andrew; do not
implement the idea or run the loop.

## Scope and references

Work from `C:\Users\andre\Desktop\projects\GAN_ecc`. Read `CLAUDE.md` and
`harness/AGENTS.md`. Follow Piece 3 of `BUILD-NOW.md`, with this output
override: write only `harness/specs/<name>/spec.md` and
`harness/specs/<name>/intake.md`. Do not write `features-list.md`, validator
modules, code, tests, or other files. Read existing specs as references; do
not edit them. Never run the loop, commit, push, or deploy.

Use `harness/specs/iaa-margin/spec.md` for the Contract format,
`harness/ifc_check.py` for Resources, and `harness/target.py` for Target and
Steward. Choose an unused, concrete, lowercase hyphenated spec name; do not
overwrite an existing spec directory. Save both files as UTF-8 with LF
line endings.

## One question and one requirement

- Ask exactly one question per interview turn, never a list of questions.
- Every question states what you will assume if Andrew does not answer.
  Say the assumption before acting on it. For factual clarifications,
  proceed on that stated assumption if unanswered; keep it visible and
  correctable. Never block the interview on a factual clarification.
- Propose exactly one requirement at a time, with a stable ID and a status:
  proposed, approved, or rejected. Give its goal, relevant context,
  constraints, checkable done-when condition, behavior, error behavior,
  proposed Contract, and Do Not boundaries.
- Ask Andrew to approve, edit, or reject that one requirement. State that
  without a verdict you will keep it proposed and retain the approved
  scope. Hold the proposal until his verdict; do not propose the next
  requirement or treat silence as approval. An edit revises this proposal
  and presents it again for a verdict.
- On approval, immediately write the requirement's complete record in the
  visible working spec draft, including its Errors, Do Not list, and
  Contract. Do this while the scope is fresh, not at the end. Only then
  move to the next requirement. Keep rejected proposals in intake only.
- When an answer changes earlier decisions, explain which requirements
  and assumptions it changes, then update the whole working draft:
  behavior, errors, edge cases, limits, Do Not boundaries, Resources, and
  Contract wherever affected, including previously approved requirements.
  Record the answer that caused the revision. Do not patch only the
  current item.
- Clarification defaults never invent approvals, a steward plan, or a
  successful check. The explicit requirement verdict and real plan path
  below remain necessary for handover.

Maintain the draft in the conversation until the target-plan condition is
satisfied. Preserve interview turns for intake as the interview proceeds.
Ask about the idea's purpose, inputs, outputs, failures, limits, and
completion condition only as needed, one question per turn with its
assumption.

## Existing-codebase planning

Establish whether the idea is a standalone module inside GAN_ecc or builds
into an existing codebase. State the assumed choice with that question.
For an existing codebase, read `steward/coverage.toml` and establish its
exact covered name and the file path inside it.

Before writing `spec.md` for a covered existing codebase:

1. Tell Andrew to run the planning command himself. Show an exact
   PowerShell command starting with
   `cd C:\Users\andre\Desktop\projects\GAN_ecc`, then
   `& "C:\Program Files\Git\bin\bash.exe"` with `harness/gan.sh` and the
   actual covered codebase name as its arguments, with no spec argument.
   Substitute the real name; never give him a placeholder command.
   Do not execute this command yourself.
2. Ask for the `plan:` path that the command prints. State that without
   it you assume planning is pending. Continue useful interview work, but
   wait for Andrew to paste the real path before writing the spec.
   Do not invent a path, substitute an old plan, or infer success.
3. Read the supplied plan and confirm its target matches. Record the
   supplied plan path and planning evidence in intake. The final checker
   must also accept the plan, including its freshness.
4. Write these exact sections with the actual nonempty backtick values:

   - `## Target` contains both ``- codebase `<name>` `` and
     ``- path `<file inside it>` ``.
   - `## Steward` contains ``- plan `<path to plan.json>` ``.

   Replace each schema value with the actual covered name, file path,
   and supplied plan path; the angle-bracket values are not commands.

If the requested codebase is not covered, state that limitation; do not
modify coverage or silently turn it into a standalone module. Keep the
draft in the conversation while the target choice is resolved, using the
same one-question and stated-assumption rules.

For a standalone module inside GAN_ecc, omit Target and Steward. No
steward plan is required.

## Resources, Errors, and Contract

Ask explicitly what infrastructure the feature uses, with a stated
assumption if unanswered. For a pure calculation, a suitable assumption
is `none — pure calculation; no infrastructure.` Do not assume none when
the agreed behavior needs an infrastructure resource.

Write `## Resources` as either:

- A first nonempty body line starting with `none`, followed by its reason,
  with no resource list mixed in.
- One line per resource in the form
  ``- <kind> `<name>` — <plain words>``.
  Use kinds from the current policy read by `ifc_check.py`; do not invent
  kinds or duplicate a resource. Record the purpose in plain words.

At each requirement approval, write its exact invalid-input conditions
and resulting exceptions or other agreed error behavior into Errors, and
keep Raises consistent with them. If no error behavior is required, say
so explicitly; do not leave the section blank.

At the same approval, write the Contract using the singular, bold list
labels the classifier reads:

- `- **Module:**` with the exact importable module.
- `- **Public:**` with the exact public names.
- `- **Signature:**` with exact parameters, types, defaults, and return
  types.
- `- **Returns:**` with the return shape and meanings.
- `- **Raises:**` with the agreed errors and conditions.
- `- **Side effects:**` with permitted reads, writes, and resource access,
  or none.
- `- **Frozen:**` with the agreed status; default to yes for the approved
  handover Contract and state that assumption.

Put actual nonempty values after every label. Do not substitute tables,
code signatures alone, plural labels, or placeholders for the first
three lines. Consolidate the approved requirements into one consistent
Contract as the draft grows.

## Examples

At each requirement approval, also write its worked examples under
`## Examples`, one per line, in exactly one of two forms:

- ``- `<call>` → `<value>` ``, for example ``- `double(2)` → `4` ``
- ``- `<call>` raises `<Error>` ``, for example ``- `double(True)` raises `ValueError` ``

`<call>` calls the Contract's **Public** names with literal arguments only,
no other names; `<value>` is a Python literal; `<Error>` is a built-in
exception or a Public one. These lines become fixed tests that grade the
finished code (`harness/anchors.py`), so each must be one Andrew agreed to,
never one you worked out yourself. An example that cannot be written this
way stays in `## Edge cases` in plain words. `spec_check.py` refuses a
missing `## Examples`, an empty one, and any line not in these forms.

## Dart specs, edit specs and spec deltas

Added 2026-11-26 (Andrew 10:52 AM: "the ok for the grill-me").

**Language.** Ask which language the code is in, assuming Python if
unanswered. For Dart, add `## Language` whose body is the single word
`dart`. In a Dart spec, examples use Dart literals (`true`, `false`,
`null`, single- or double-quoted strings, `[1, 2]` lists) and `raises`
may name a Dart core error (`ArgumentError`, `StateError`, `RangeError`,
`FormatException`, `UnsupportedError`) or a **Public** name. Without
`## Language`, the spec is Python, exactly as above.

**Edit specs** change existing code instead of writing a new module.
Establish the project folder and each symbol that may change, then add:

```
## Edit
- project `<folder, relative to spec.md>`
- symbol `<file in the project>` `<symbol name>`     (one line per symbol)
- new `<file>`                                        (only for files the change must add)
```

`## Edit` needs `## Language dart` today; for Python code, state that edit
mode does not support it yet and keep the work as a new module or stop.
Name only the symbols Andrew agrees may change: the loop refuses every
changed line outside them and one ring of their connections.

**Spec deltas.** When the codebase has a living spec under
`harness/living_specs/<codebase>/spec.md`, an edit spec is written as a
change against it. Read the living spec, take its sha (the first 12 hex
digits of its SHA-256), and add:

```
## Baseline
- living `<codebase>` `<sha12>`

## Delta
### Added
#### R-<new id>: <title>
<requirement>
### Modified
#### R-<existing id>: <title>
<the whole new requirement>
### Removed
- R-<existing id>
```

Use the living spec's own requirement ids; propose and approve each
Added, Modified and Removed item one at a time, like any requirement.
`spec_check.py` refuses a stale sha and ids that do not match. Never
publish the delta yourself: `harness/spec_delta.py publish` runs only
after the Gated Quest passes.

## Save, check, and hand over

When the requirements are decided, include only approved scope and its
recorded assumptions in the spec. Keep superseded and rejected decisions
in intake. Write the spec with these `## ` headings:

- `## What it must do`: approved requirements and their goal, context,
  constraints, and checkable done-when conditions.
- `## Errors`: exact failure behavior.
- `## Edge cases`: concrete inputs and expected results.
- `## Non-functional`: observable limits and quality requirements.
- `## Resources`: the explicit resource decision in the accepted form.
- `## Contract`: the seven list labels above with actual values.
- `## Examples`: the agreed worked examples, in the two forms above.
- `## Do Not`: the approved scope exclusions and protected boundaries.

Add Target and Steward exactly as described above when building into a
covered existing codebase.

Save the interview transcript to the same directory as `intake.md`.
Preserve user and assistant interview turns verbatim in order with
speaker labels. In separate notes record stated defaults, actual
approval/edit/reject verdicts, revisions to earlier decisions, and any
supplied planning evidence. Never invent an answer or approval.

Run the repository interpreter
`harness\.venv-rounds\Scripts\python.exe` on
`harness/spec_check.py`, passing `--spec` and the actual saved spec path.
Every command shown to Andrew must start by changing to the repository
directory and must contain the real chosen names and paths.

Show the exact command, full real stdout and stderr, and process exit
code; do not claim success without executing it. If it is refused, fix
the spec within approved scope and rerun. A correction that needs a new
decision returns to the one-question, one-requirement process. A missing
or stale steward plan returns to Andrew's planning step; never fake it
or run planning yourself.

Append the actual checker commands, outputs, and exit codes to intake.
Hand over the two paths and resulting spec only after the checker exits
0. If execution is unavailable or a refusal remains, retain the draft
and transcript and report the exact failure; do not hand it over as
ready. Never start an agent or the GAN_ecc loop yourself.

## Large plans: chunk queue

Added 2026-11-26 (Andrew: "implement a way for the grill me to chunk and
parse the plan if the architecture or plan is too large ... single pointer
queue for implementation, and ensure that it always ends with an overview run
that checks the entire overviewed implementation").

After `spec_check.py` exits 0, measure the saved spec. If it is larger than
12000 characters, or it has more than 8 approved requirements, or Andrew
supplied an architecture or plan file larger than that, do not hand it over
as one piece. Run, from `harness/`:

`.venv-rounds\Scripts\python.exe plan_queue.py split <spec or plan path> --name <spec name>`

This cuts the plan at its headings into chunks of at most 6000 characters,
stores each chunk in the custom_Database cache (with a disk copy under
`harness/plan-queues/<name>/`), and sets one pointer at the first chunk.
Show the real command, output and exit code, and append them to intake.

Hand over the queue name with the two paths. Implementation takes the queue
one chunk at a time: `plan_queue.py next <name>` prints only the chunk under
the pointer, and `plan_queue.py done <name> <chunk id>` advances it; chunks
cannot be skipped or done out of order. After the last chunk, `next` prints
the overview brief: one run over the whole implementation, every chunk's
tests and examples together, the seams between chunks, and nothing left
unbuilt. The queue is complete only after
`plan_queue.py complete <name> --evidence <overview log> --exit 0`; a failing
overview keeps it open. Never mark chunks done or complete the queue
yourself: that belongs to the implementation run, not the interview.
