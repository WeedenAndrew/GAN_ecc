# Spike — pytest against `nitric start` (GAN-ecc-IfC box 5)

One question: **can GAN_ecc's pytest loop test code that declares Nitric
resources, locally, with no cloud?**

What reading Nitric's source showed (CLI and Python SDK 1.2.4, 2026-10-23):
- **Declaring is connecting.** `kv("x").allow(...)` talks to the Nitric
  server **when the module is imported**, at `SERVICE_ADDRESS`. The default
  is `127.0.0.1:50051`.
- **`nitric start` gives each service its own random port** in
  `SERVICE_ADDRESS`, so a plain `pytest` from outside cannot find it. This
  spike therefore runs pytest **as a Nitric service** (`services/run_tests.py`).
- **The local key-value store is files (bbolt). No Docker is needed for it.**
  SQL databases do use Docker (Postgres).
- **The start command is split on plain spaces**, so the interpreter path
  must contain no spaces.
- **Key-value values are dicts.** There is no expiry API, so
  custom_Database handles expiry itself.

- **Integers come back as floats.** The SDK stores values as a protobuf
  `Struct`, which keeps every number as a double: `7` returns as `7.0`, and
  integers above 2^53 lose precision. custom_Database must encode values to
  keep their types.
- **A missing key, or a deleted one, raises
  `nitric.exception.NotFoundException`.**

**Tested before handing over, against a test double, not the real CLI.** A
fake `nitric start` served the SDK's own generated key-value and resources
gRPC bases, in the agent's workspace. That run got 8/8 passed, the findings
above, and `PASS`. A dead server address gave `FAIL at 6`, with "Unable to
connect to nitric server" in the report. What only the real run can show:
- `nitric start` on Windows;
- the real per-service port;
- whether any cloud account or login is asked for.

**Run, from Git Bash or PowerShell:**

    python harness/spikes/nitric-pytest/spike.py

Then paste `harness/spikes/nitric-pytest/spike-result.md` back. It never runs
`nitric up`.
