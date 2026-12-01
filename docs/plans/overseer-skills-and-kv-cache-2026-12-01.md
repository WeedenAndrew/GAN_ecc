# Overseer skills map + cascading KV cache with a one-week sliding window (2026-12-01) — build job staged for Andrew's signature

- Andrew 12:17 AM: "open only the overseer access to the skills map and list ... utilize a kv cache for token reduction".
- Andrew 12:20 AM: "Don't store main chats only utilize a cascading kv cache for reduce input lookup, allow it to introduce a sliding window of around idk maybe a wekk".
- No chat transcripts or chat digests are stored anywhere. (The 12:17 AM chat-memory draft was moved to `_to_delete/no-chat-memory-20261201/`.)

## 1. Skills map and list (Overseer only)

- **New read-only tools** on `gan-memory`, the Overseer's server. The builder and tester never get it: their tools table gives them `mcp: []`.
  - `skills()`: a list of name, description, source folder, sha256 and lines. At most 6,000 chars. It covers:
    - `watcher/herdr-overseer/.claude/skills/*`;
    - `watcher/herdr-overseer/.agents/skills/*`;
    - the repo's `skills/*`;
    - `.claude/skills/grill-me`.
  - `skill(name, offset=0, max_chars=8000)`: the full text, paged.
- **Text only:** nothing executes and there are no hooks. `--plugin-dir` stays off.
- **AGENTS.md:** fit-check is loaded with `skill("fit-check")`.

## 2. Cascading KV cache for lookups

Every gan-memory read goes through three tiers. A value is keyed by `(tool, arguments)` and carries the sha256 of its source.

| tier | where | lifetime |
|---|---|---|
| L1 hot | in the gan-memory process (one Overseer chat) | until the process exits |
| L2 warm | custom_Database (Postgres backend), namespace `gan-lookup` | **sliding 7-day window**: each hit refreshes `last_used`; entries unused for 7 days are evicted |
| L3 source | the files on disk (AGENTS.md, PICKUP.md, the component map, SKILL.md files, pins, the symbol index) | always; rebuilds L2/L1 on a miss or when the source sha changed |

- **Lookup:** L1, then L2, then L3. A hit is served only if the stored source sha still matches the file's current sha (cheap stat + hash). Otherwise it cascades down and refills upward.
- **Fewer input tokens:**
  - every read accepts `if_sha`, and a match returns `{"unchanged": true}` instead of the text, so a chat never re-reads a page it already holds;
  - indexes come first (`harness()`, `skills()`), and full text is fetched by name and offset only when needed;
  - stable parts stay byte-identical and first in the prompt (AGENTS.md as the system prompt, then the indexes), so the provider's prompt cache hits.
- **Window:** `GAN_LOOKUP_WINDOW_DAYS=7` by default. Eviction runs in `sync_overseer_harness.py` (start-up and after edits) and lazily on read. If custom_Database has no native TTL, `last_used` is stored in the value and evicted by the sweep.
- **Stats:** `lookup_stats()` returns hits per tier, evictions and bytes served versus bytes avoided by `if_sha` over the window. It is small, for the Overview and the report.
- **Fallback:** cache down → L3 from disk, `fallback: true`.

## Gates

- Watcher tests before and after (71 today), plus new tests:
  - `skills()` is at most 6,000 chars and lists fit-check;
  - `skill()` pages reassemble exactly;
  - L1/L2/L3 order;
  - a source edit invalidates L1 and L2;
  - an `if_sha` hit returns unchanged;
  - with a fake clock, an entry unused for 8 days is evicted, and one used on day 6 survives (the window slides);
  - cache down falls back to disk.
- **Proof:** quoted `skills()`, an `if_sha` hit, and `lookup_stats()`. Input and cached-input tokens on one real Overseer turn, before and after.

## Not in scope

- Storing chats.
- Tools for the builder or tester.
- `--plugin-dir`.
- Any GAN round.
