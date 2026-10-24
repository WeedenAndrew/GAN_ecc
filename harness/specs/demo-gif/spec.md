# Feature: auto_Interner demo recording

> **This file is the entire builder input.** Paste it whole into the builder
> agent (ChatGPT) and nothing else. It is self-contained on purpose — per
> `../../AGENTS.md`, the builder must have everything it needs and no reason to
> go looking for more.
>
> **Do not paste anything from `grader/`.** The builder never sees what it is
> graded against. That is the isolation rule, and if it breaks the run measures
> nothing.

## What must be produced

An animated GIF showing the `auto-interner` demo running in a terminal, saved to:

```
auto_Interner/docs/media/demo.gif
```

## Context the builder needs

`auto-interner demo` runs a complete internship-screening and résumé-tailoring
pipeline against bundled fictional fixtures. No network. No API key. One
dependency.

Setup, from the `auto_Interner` repo root:

```bash
pip install -e .
auto-interner demo
```

The run prints, in order: listings being scanned, screening decisions per
listing, dedupe results, and a tailored DOCX being generated. It finishes in
seconds.

## Resources

none — produces a local file only; no infrastructure.

> Added 2026-10-23 for rule 29 (infrastructure from code). No behaviour changed.

## Contract

| | |
|---|---|
| Output path | `auto_Interner/docs/media/demo.gif` |
| Format | animated GIF |
| Content | a terminal session running `auto-interner demo` |
| Audience | a recruiter or engineer who has never seen this project |

## Requirements

- Record a real terminal running the real command. Not a mockup, not a
  reconstruction, not typed-out fake output.
- The terminal must be the only thing visible. No editor, no browser, no
  desktop, no notifications, no file explorer.
- Text must be legible at the size a GitHub README renders it.
- The recording must include the command being invoked, so a viewer sees what
  produced the output.
- The pipeline's actual output must be visible — not scrolled past faster than
  it can be read.
- Loop cleanly. No long dead frame at the end.

## Constraints

- Windows. The user has PowerShell and Git for Windows.
- No paid tools.
- Do not install anything without saying what and why first.
- Do not modify any file in `auto_Interner/` other than adding the GIF.

## Non-functional

- The file must be small enough that GitHub renders it inline on a cold page
  load rather than linking it as a download.
- Prefer fewer, clearer frames over smooth high-framerate motion.

## What the builder should deliver

1. The exact commands or tool steps used, so the recording can be reproduced.
2. The GIF at the path above.
3. A one-line statement of the tool used and the resulting file size.
