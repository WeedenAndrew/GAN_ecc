# Recorded answers for the steward's tests

- `net-2026-10-24.json`: real answers from PyPI and npm, recorded 2026-10-24
  from the agent's workspace and trimmed to the fields `detect.py` reads.
  The GitHub entry for nitrictech/cli is a made-up `v9.9.9`, marked as such:
  GitHub's API was not reachable from that workspace. The real value is
  read live on Andrew's machine.
- `anthropic-deprecations.md`, `openai-deprecations.md`: the model-status
  and deprecation tables of both providers' deprecation pages, copied on
  2026-10-24 through a fetch tool, not a raw download. Only the tables the
  detector reads are kept.
