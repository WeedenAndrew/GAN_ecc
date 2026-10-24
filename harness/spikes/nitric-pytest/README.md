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
- **Docker Desktop must be running.** The local key-value store itself is
  files (bbolt), but `nitric start` always starts a local Postgres container
  (`postgres:17.6`), even with no database declared
  (`pkg/cloud/sql/sql.go`, `NewLocalSqlServer` → `start()`). *Corrected
  2026-10-23: an earlier version of this note said no Docker was needed.
  Andrew's first run failed on exactly that.*
- **The start command is split on plain spaces**, so the interpreter path
  must contain no spaces.
- **Key-value values are dicts.** There is no expiry API, so
  custom_Database handles expiry itself.

**Run, from Git Bash or PowerShell:**

    python harness/spikes/nitric-pytest/spike.py

Then paste `harness/spikes/nitric-pytest/spike-result.md` back. It never runs
`nitric up`.
