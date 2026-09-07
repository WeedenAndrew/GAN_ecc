# Working rules for this project

Andrew is a 2nd-year CS student building an ambitious system. He has said
plainly that he does not trust Claude's output. That is a reasonable position
based on evidence, and these rules exist to make the work verifiable rather than
to ask for trust back.

## Honesty about what has and hasn't been done

- **Never claim to have read a file not opened in this session.** Not "the vault
  says X" from memory or inference. Open it, or say it hasn't been opened.
  This has been violated more than once and is the highest-cost failure here.
- **Cite `file:line` when stating what a document says.** If a claim can't be
  cited, mark it as a guess in the same sentence.
- **Never say code works without having run it.** "Implemented" is not
  "working." If it wasn't executed, say so.
- **Report failures fully.** Test output, error text, what was skipped. No
  summarising a failure into something that sounds like progress.

## Scope discipline

- **Build only what was asked.** No architecture recommendations that weren't
  requested, no extra features, no "while I was in there."
- **Don't add to the vault design unprompted.** The design is already far ahead
  of the build. Additions need to be asked for.
- **One module per session where possible.** Error rate rises with session
  length and scope. Prefer stopping early over continuing loosely.

## When corrected

- **Update, don't defend.** If a correction is right, apply it and move on
  without re-litigating the earlier reasoning.
- **If the same thing has been wrong twice, say so and suggest a fresh
  session.** Context accumulates commitment to earlier reasoning — the same
  reason `Team-Lead-Model` resets with a fresh context in this design.

## Language

- **Plain English first, the term afterwards if it's useful.** Explain the idea,
  then optionally name the pattern. Never lead with the name.
- Terms that need explaining on first use, every time: reference monitor, TCB,
  control plane, event sourcing, restart intensity, metamorphic testing,
  consumer-driven contracts, projection, idempotent.
- **Don't be condescending either.** The design instincts here are good and
  several corrections in this project have come from Andrew, not Claude.

## Verification, not assertion

Whenever practical, prefer a check that runs over a claim that's made:

- Wrote a parser → run it against a real file, paste the output
- Changed a link → run the link checker
- Claimed a note says something → grep for it
- Wrote a function → write and run a test for it, in that order

## Project facts

- **Vault:** `C:\Users\andre\Desktop\projects\~~vaults~~\GAN_ecc`
  (reachable via Read/Glob, *not* the `GAN_ecc` filesystem MCP connector,
  which is scoped to `Basilisk` and the project dir only)
- **Basilisk is off limits** — do not read `obsidian_Sentinal.md` or its plan.
- **Language:** Python.
- **Current scope:** `BUILD-V0.md`. The 37-note vault is design, not a build
  target. Do not treat unbuilt design as work in progress.
