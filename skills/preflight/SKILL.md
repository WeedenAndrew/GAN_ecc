---
name: preflight-moved
description: Not a skill. Superseded — the preflight is harness tooling and lives in harness/preflight.md. This directory is unreferenced by the manifest and can be deleted.
metadata:
  status: tombstone
---

# Moved

The preflight is run by the harness, not by an agent. It lives at
`harness/preflight.md`.

It was briefly a skill. `skills/` means *loaded into an agent's context*, and a
preflight has to describe both roles to be useful to the person reading it —
so as a skill it told one side about the other. That is the leak it now exists
to prevent.

This directory is not referenced by `.claude-plugin/plugin.json` and nothing
loads it. Safe to delete.
