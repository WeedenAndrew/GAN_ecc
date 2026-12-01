# Slim the Overseer: a small harness() and a short PICKUP (2026-11-30) — SIGNED 2026-11-30, built by job `overseer-slim` (DONE)

Andrew 10:51 AM: "lets focus on slimming the overseer next but establish it as a plan".

## Why

The Overseer calls `harness()` (gan-memory) to load its own rules, the architecture and the current jobs. Today that one call returns **174,854 characters (about 44k tokens)**, measured from `watcher/harness_map.py` on 2026-11-30 at 10:55 AM. That is more than the Overseer's tool output can hold, so the call overflows and the chat pays for it every time.

| part of harness() | chars | note |
|---|---|---|
| component_map | 145,872 | 83% of the call |
|   gates_and_roles | 47,159 | |
|   check_read_write_rules | 36,038 | |
|   checks | 24,133 | |
|   lanes | 20,057 | |
|   models_per_role | 8,312 | |
|   reports | 5,320 | |
|   job_types_and_hash_rules | 4,628 | |
| current_jobs | 13,285 | all 21 jobs, every field, including long-finished ones |
| files (AGENTS.md + PICKUP.md text) | 15,616 | already in the chat: AGENTS.md is the system prompt, and PICKUP.md is read first |

PICKUP.md is 9,186 chars and keeps growing, because every session appends to it and nothing leaves.

## Target

- `harness()` by default: **≤ 8,000 chars (about 2k tokens)**, a 95% cut.
- Nothing lost: every byte that is there today can still be reached by a narrower call.
- PICKUP.md: **≤ 3,000 chars** of open items only.

## Design

1. **`harness()` returns an index, not the bodies.**
   - **Each component:** its name, a one-line summary, size, sha256 and source paths with line numbers.
   - **Files:** only their sha256 and version, since the text is already in the chat. A mismatch with what the chat holds says "re-read AGENTS.md / PICKUP.md".
   - **Current jobs:** only jobs that are scheduled, released, running or stopped and not yet fixed, plus the last 5 finished ones. Each job gets only its name, lane, state, sha (first 12 characters) and time.
   - **Sync info:** the cache version, the sync time and the fallback flag, as today.
2. **`harness_section(name, offset=0, max_chars=8000)`** returns one component, or `jobs`, in full and in pages. The Overseer asks for a section only when a plan touches it.
3. **References instead of copied code.** Where a component today pastes function bodies, it keeps `path:line` and a sha. The Overseer has Read and Grep for the code itself. The sha of each component is computed on the full content, as now, so skew detection and pins keep working.
4. **`sync_overseer_harness.py`** writes the full value, as today, plus the index. Older cache entries fall back to building the index from disk.
5. **PICKUP rotation.** A new `watcher/pickup_rotate.py`, run by the sync, moves sections marked `Status: done` (or older than 3 days with no open line) into `herdr-overseer/PICKUP-archive.md`. The Overseer reads the archive only when asked. One time, the job tags today's finished sections, which Andrew reviews in the diff. **Amended 2026-12-01:** rotation was built manual (job `overseer-slim`): it is run by hand, the sync does not call it, and only `Status: done` sections move (no 3-day rule).
6. **AGENTS.md** keeps its rules, adding one line: "call harness() for the index; harness_section() only for what the plan touches".

## Job (after signing)

One Codex job, `overseer-slim`: model `gpt-6.2-sol`, workspace-write, in two parts. The Overseer stages it and Andrew signs it; the two fixes are covered by `sign_fix`.

- **Part 1: harness index and sections.**
  - **Code:** `harness_map.py`, `gan_memory_mcp.py` and `sync_overseer_harness.py`.
  - **Tests:**
    - the default call is at most 8,000 chars on today's repo;
    - every component can be reached through `harness_section`, and pages joined back together equal the full value;
    - component sha values are unchanged;
    - the fallback still works with no cache.
- **Part 2: PICKUP rotation.**
  - **Code:** `pickup_rotate.py`, run by hand (amended 2026-12-01: built manual by job `overseer-slim`; the sync does not call it).
  - **Tests:** the rotation moves only finished sections, never loses a line (archive plus PICKUP equal the old PICKUP), and is idempotent.
  - **One time:** today's finished sections get tagged.
- **Gates, before and after each part:**
  - scanner drill (24);
  - `ifc-unit` (159);
  - watcher tests (61);
  - the new gan-memory tests.
- **Before and after in `BUILD-REPORT.md`:**
  - harness() chars and tokens;
  - PICKUP.md chars;
  - one live `harness()` call from the Overseer chat that no longer overflows.
- **Never:**
  - change approval, staging, `sign_fix` or the watcher lanes;
  - touch `policy/`, `hooks/` or `.claude/`;
  - commit.

## Not in this plan

- Changing the Overseer's model (the DeepSeek move has its own gates in `Projects/AI-Lab.md`).
- The tools-table logic, the pins or the symbols tools, beyond their entries in the index.

## For Andrew to decide

1. Is 8,000 chars right for the default `harness()`, or should it be smaller, such as 4,000?
2. Should PICKUP rotate automatically through the sync, or only when the Overseer or Andrew runs it? **Amended 2026-12-01:** built manual (job `overseer-slim`): only when run by hand.
