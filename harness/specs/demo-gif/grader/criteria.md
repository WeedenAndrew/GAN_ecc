# Grader — demo-gif

> **The builder must never see this file.** Per `../../../AGENTS.md`, looking at
> the other side invalidates the result and it will not be obvious afterwards
> that it happened.
>
> Written before the builder ran, from `../spec.md` alone. Not adjusted to fit
> whatever came back — that would make it a description of the output rather
> than a test of it.

## Split, per `classify.py`

The same three buckets the harness already uses for code.

**CONTRACT** — the artifact could not be assessed at all. Nothing was judged.
Not the builder's fault in any meaningful sense; the deliverable simply is not
there in a checkable form.

**BEHAVIOUR** — it exists and is wrong. A real miss, or the spec was ambiguous
and builder and grader read it differently.

**PASS** — exists and is right.

## Mechanical checks — `verify.py` decides, not a model

Run `python verify.py <path-to-gif>`. Tooling has the vote.

| # | Check | Fails as |
|---|---|---|
| M1 | file exists at `auto_Interner/docs/media/demo.gif` | CONTRACT |
| M2 | valid GIF header (`GIF87a` / `GIF89a`) | CONTRACT |
| M3 | animated — more than one frame | BEHAVIOUR |
| M4 | width ≥ 600px (legible in a README) | BEHAVIOUR |
| M5 | file size ≤ 10 MB (GitHub renders inline) | BEHAVIOUR |
| M6 | duration between 5s and 60s | BEHAVIOUR |
| M7 | width ≤ 1600px (not a raw 4K capture) | BEHAVIOUR |

## Human checks — only what tooling genuinely cannot do

Judged by watching it once, at README size. Each is yes/no, no partial credit.

| # | Check | Fails as |
|---|---|---|
| H1 | terminal only — no editor, desktop, notification, or file explorer | BEHAVIOUR |
| H2 | the command being invoked is visible | BEHAVIOUR |
| H3 | at least one screening decision is readable | BEHAVIOUR |
| ~~H4~~ | ~~tailored DOCX visible~~ — **RETRACTED, see below** | — |
| H5 | text legible without zooming | BEHAVIOUR |
| H6 | loops without a long dead frame | BEHAVIOUR |
| H7 | it is a real run, not a mockup or retyped output | CONTRACT |

## H4 was a bad criterion — retracted 2026-08-18

H4 required the DOCX generation to be visible. The spec told the builder to
record `auto-interner demo`.

That command runs the Phase 1 offline slice: screening decisions, dedupe, state.
It does not generate a DOCX. That is `run-once --fixture --write`.

So the grader asked for something the command it specified cannot do. The
builder did exactly what it was told and was marked down for the grader's
mistake.

Per this harness's own taxonomy that is a **spec problem, not a behaviour
failure** — it costs the builder nothing. Retracted rather than quietly deleted,
because a rubric edited to match its output is not a rubric.

**The lesson generalises:** every acceptance criterion must be reachable by the
exact command the spec names. Check that before the builder runs, not after.

## Verdict

**PASS** requires every M and every H.

There is no partial pass. A GIF that is 90% right still gets embedded in a
README and looked at by someone deciding whether to interview him, and "mostly
legible" is not a state that helps.

## What is deliberately NOT graded

Stated so it cannot be quietly added later:

- Aesthetics. Colour scheme, font, prompt styling — all irrelevant.
- Frame rate smoothness. The spec explicitly prefers fewer, clearer frames.
- Whether the demo output itself is impressive. That is the project's problem,
  not the recording's.
- Tool choice. Any tool meeting the constraints is fine.

## If it fails

Report which checks failed and their bucket. **Do not fix it.** A grader that
repairs the artifact has become the builder, and rule 1 is that nothing grades
its own work.

Hand the failed check IDs back. The builder gets another attempt from the same
spec — still without seeing this file.
