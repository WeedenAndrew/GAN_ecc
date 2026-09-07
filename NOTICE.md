# Notice

`GAN_ecc` is MIT licensed. So is the project it is named after.

## ecc

<https://github.com/affaan-m/ecc> — MIT License, Copyright (c) 2026 Affaan Mustafa.

ECC is the harness this project builds on: the agent frontmatter format, the
run-directory layout, and the failure classifier all originate there. A clone
lives in `_reference/ecc` for reading. It is listed first in `.gitignore` and
is **never committed here** — it is a working copy of someone else's
repository, not a vendored dependency.

### What this means in practice

Nothing in this repository currently contains ECC code, so this notice is
courtesy rather than obligation.

That changes the moment any ECC source is copied in — the failure classifier is
the planned case, see `BUILD-V2.md` Phase 2. MIT requires the copyright notice
above to travel with any copy or substantial portion. **A file adapted from ECC
carries a header naming the upstream file and its licence, at the moment it is
copied, not later.**

The distinction worth holding: reading a repository to learn its shape costs
nothing legally. Copying forty lines of its classifier does.
