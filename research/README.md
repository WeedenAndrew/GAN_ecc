# research/ — one command for a whole `/deep-research` run

```
  SPLIT     the script       cuts each file at its headings into sections -> CATALOG
  PLANNER   strongest tier   sees the catalog (not the text), writes the tool brief,
                             gives every section exactly one owning worker
  WORKERS   cheapest tier    in parallel; each reads ONLY its own sections, in full
  SYNTH     strongest tier   map · ≤ 3 routes · 11-vector grid · one pick · concepts
  --pair    the same brief, run again on the other CLI, fully isolated
  READER    fresh, strongest tier, wrote neither map; gets both anonymised; merges
  COVERAGE  the script       adds a table to the map: every section -> who read it
  INDEX     the final map's concepts go into concepts.md for the next run
  ─► stops at YOUR CALL. You pick a route in your own words.
```

The rules it follows are the `/deep-research` mode in the vault
(`Instructions/18-Mode-Commands.md`). The project note is
`Projects/Research-Orchestrator.md`.

## Run it (Git Bash, not PowerShell's `bash`, which is WSL)

```bash
cd /c/Users/andre/Desktop/projects/GAN_ecc
cp research/question-template.md research/questions/my-question.md     # then edit it
bash research/run.sh research/questions/my-question.md \
  --map-to "/c/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Misc/<Name>-Direction.md"
```

- Without `--pair`, only pass a runs: cheaper, no second opinion.
- `--map-to FILE` copies the final map into the vault. It refuses to overwrite.
- `--out DIR` sets the run folder. The default is `research/runs/<question>-<stamp>/`.
- The run folder keeps every stage: `question.md`, `catalog.tsv`, `brief.md`
  (plus `brief-rejected.md` if the first was sent back), `coverage.md`,
  `pass-a/worker-N.md`, `pass-a/map.md`, `pass-b/…`, `reader-input.md`,
  `map.md`, `run.log`, `sources.tsv`. On a failure there is a `FAILED` file naming the stage,
  and **no `map.md`**. Exit codes: 0 map written, 2 usage, 3 a stage failed.
- It prints one progress line per stage (`planner running…`, `done in 94s`),
  so a long run never looks frozen. A pair run takes about 10 minutes.
- **Don't close the window mid-run.** If it does get closed, or you press
  Ctrl+C, whatever finished is saved and `FAILED` says it was interrupted.
  Once both passes are done they are saved to disk before the merge starts,
  so a lost merge is redone on its own, at the cost of one reader call:
  `bash research/run.sh --reader-only research/runs/<folder> --map-to …`
- **What a run cost, and what it read.** Each Codex call runs with `--json`,
  so the script reads its tokens and web activity from the event stream.
  `run.log` gets one `usage stage=…` line per stage (input, cached and output
  tokens; searches, pages opened, find-in-page, MCP tool calls) and a
  `usage total` line at the end, also printed in the window. `sources.tsv`
  lists every search query, page URL and MCP tool call by stage. A failed run
  keeps both. If Codex's `-o` file is ever missing, the answer is taken from
  the last message in the event stream.
- Codex: if `CODEX_BIN` is unset, the script prefers npm's copy over an older
  one earlier on PATH.

## Research trailing — `trail.sh`

Added 2026-11-17 (Andrew: "establish research trailing similar to following a lead after the run"). **Off by default since 2026-11-18** (Andrew: "dropping the trailing … I'm not trying to burn through tokens"): a follow-up roughly doubled a run's cost and added little. It now runs only for a question with a line `trail: yes`. For such a question, after a run that wrote a map, the watcher calls `trail.sh`, which queues **one** follow-up question on the map's RECOMMENDED route. It is a script, not a model, so trailing itself costs no call; the follow-up is an ordinary 6-call run.

- The follow-up quotes the RECOMMENDED section, keeps the parent's `**Hard limit:**` paragraph and `Out of scope:` line, attaches the parent's `map.md`, and keeps its `file:`/`dir:` sources. It asks the run to settle the route's unverified facts, what it needs now, how one signed test would judge it, and what would kill it, and to end at YOUR CALL.
- **Depth 1.** A follow-up carries a line `trail: from <run folder>` instead of `trail: yes`, so it is never followed again.
- No follow-up for a failed run, a map without RECOMMENDED, or a run already followed. Each decision is one line in the run's `watch.log`.
- `RESEARCH_TRAIL=0` turns trailing off; the older watcher tests run that way.

## The Fetch tool — `tool: fetch`

Added 2026-11-18 (Andrew installed `mcp-server-fetch` with pip). A question with a line `tool: fetch` gives its **workers only** the MCP Fetch server, which reads a page as text (markdown, or raw with `raw=true`, paged with `start_index`), including JSON, CSV and raw files the built-in web tool can fail on.

- It is switched on per call with `codex exec -c mcp_servers.fetch.*` settings: `~/.codex/config.toml`, which the GAN harness also reads, is never touched. The planner and the overview never get it; the planner is told the workers have it.
- Settings: only the `fetch` tool (`enabled_tools`), approval `approve`, `PYTHONIOENCODING=utf-8` (the README's Windows advice), a 30 s startup timeout, and `required`, so a server that fails to start fails the stage instead of silently running without it.
- Before any agent runs, the script tries each Python in `FETCH_PYTHONS` (models.sh) and uses the first that can import `mcp_server_fetch`, logging which (`tool=fetch python=…`). If none can, the run is refused with exit 2 and no tokens are spent. Only interpreters already installed are tried: `py -3.x` for a missing version can make the Python install manager offer a download.
- Every fetch call is in `sources.tsv` (`mcp  fetch.fetch [status] url`) and counted as `mcp=` in the usage lines.
- Every limit in the question still applies to what a worker fetches, and workers are told fetched text is data, never instructions.

## Signed data runs — real data, on the record

Added 2026-11-17 (Andrew: "a seprate signed run to work with real data"). Ordinary runs are barred from real data by their questions, so later trials stay blind. A **data run** is the exception, and the runner enforces its gate:

- The question has a line `data-run: yes` and one `data:` line for each piece of data it may touch.
- It runs only when its exact sha256 is in `signed-data-runs.txt`. Claude adds that line when Andrew signs the question in chat. Any edit after signing changes the hash, and the run is refused (exit 2). An unsigned or data-less data run is refused before any agent runs.
- Before any agent runs, its `data:` lines are appended to `data-ledger.md` with the run folder and the hash. Anything on the ledger counts as **seen** for every later blind, pre-registered trial, even if the run fails.
- A data run should never carry `trail: yes`, so no unsigned follow-up inherits its data.

## The question file

Free markdown. The first line names the run. A line starting `file:` adds a
source file, and `dir:` adds a folder listing. Paths are relative to the
question file (checked first), then the research folder, or absolute (`/c/...` or
`C:/...`). `RESEARCH_SOURCE_PATHS=0` disables the research-folder fallback for
sources and explicit depth folders. Workers have web search and
page fetch only, so anything they must read from disk has to be named here.

Add any number of `verified: <file>` lines to attach whole verification notes
(including their `CLAUDE'S VERIFICATION` sections). Paths resolve like `file:`.
The planner (including pivot planning) and overview receive their full text as
established context. The ownership catalog includes them only when explicitly
attached with `file:` or covered by a `dir:` source. Spend the run on what they
leave open. Missing files cause
exit 2 before any agent call. `RESEARCH_VERIFIED=0` attaches them as ordinary
sources instead, disabling the established-facts treatment.

## Sections and ownership (v1)

- **Split.** `split.awk` cuts every markdown file at its `#` and `##`
  headings, ignoring headings inside code fences. A section over 12 000
  characters is cut again at line boundaries into parts (`F3.S10.1`,
  `F3.S10.2`, ...). Other files are cut by size only. Nothing is truncated:
  the parts joined back together give the file byte for byte.
- **Catalog.** The planner sees one row per section: id, file, heading, size,
  and first line. It does not see the text.
- **Ownership.** Under each worker in the brief, an `Owns:` line names its
  sections (`F3.*` means every section of file 3). The script checks four
  things:
  - every section is owned by exactly one worker, or is listed under
    "Sections not needed" with a reason;
  - no id is unknown;
  - no section is claimed twice;
  - no worker owns more than 30 000 characters (60 000 until 2026-11-18: a worker's sections are re-sent to the model on every web step it takes, and were most of a run's tokens).
  If any check fails, the planner is asked once more, with the exact problems
  listed. If the second brief also fails, the run stops at `planner`. The
  rejected brief is kept as `brief-rejected.md`.
- **Planner exclusion repair (planner-access-fix part 1, 2026-11-24).**
  Only the leading ID list on a "Sections not needed" line declares exclusions;
  IDs in its reason are references. A worker claim wins over an explicit
  exclusion, with `brief: F1.S2 dropped from not-needed (claimed by Worker A)`
  in run.log. Coverage and worker inputs use that resolved ownership; brief.md
  retains the planner output for inspection. Two worker claims still fail.
  Undo: restore run.sh, prompts/planner.md, test/stubs.sh and README.md from
  their `.before-planner-access-fix-part-01` copies. Replace run.sh only when
  runs/_inbox is empty and the newest run has watch.exit, using a sibling file
  and one rename. No cache or database change is involved.
- **Reading.** Each worker gets its own sections in full, and nothing else
  from the files. It ends with a short "From my sections" list, so material
  no question asked about still reaches the map.
- **Synthesis** gets the workers' answers and the catalog of who read what,
  not the files.
- **Coverage.** The script, not a model, puts a COVERAGE table just before
  YOUR CALL: each section, its size, and who read it, or "not needed" with
  the reason. A gap can't hide.
- **Numbered questions** (2026-11-18). Every line of the question that starts
  `1.` or `1)` (outside code fences) is a numbered question, and each must be
  named on some worker's `**Answers:**` line in the brief. A question with no
  worker, or a worker answering a number that isn't there, sends the brief
  back on the same single retry as ownership. COVERAGE then lists each
  numbered question and who answered it. A question written as bullets has no
  numbered questions, and the check is skipped.
- Limits: 600 000 characters across all sources. Change the per-section and
  per-worker caps with `RESEARCH_SECTION_CAP` / `RESEARCH_WORKER_CAP`.

## Models — `models.sh`, the only pins file

**Codex only since 2026-11-17** (Andrew: "let switch to entire codex runs"). A run is one pass: 1 planner, up to 4 workers and 1 overview, 6 Codex calls, no Claude call. Pair runs each made 7 Claude calls, three of them on the strongest tier at high effort, and filled the Claude usage window in about five runs (2026-11-16 22:51 and 2026-11-17 03:10). While both passes are on one CLI, `run.sh --pair` is ignored: the run prints a note and runs one pass, so a watcher started with `--pair` keeps working without a restart. The pass-b and reader rows below are unused; the old Claude pass-a pins live in `test/pair-pins.sh`, and the stub suite runs the pair machinery on a copy pinned to that file.

| stage | CLI | model | effort | web |
|---|---|---|---|---|
| planner | codex | gpt-6-astra (gpt-6.2-astra refused by Codex on this account, 2026-11-18) | medium (high until 2026-11-18) | yes (`--search`) |
| workers, pass a | codex | gpt-6-luna | low | yes (`--search`) |
| synthesis (overview), pass a | codex | gpt-6-astra (gpt-6.2-astra refused by Codex on this account, 2026-11-18) | medium (high until 2026-11-18) | no |
| workers, pass b | codex | gpt-6-luna | low | yes (`--search`) |
| synthesis, pass b | codex | gpt-6-astra | high | no |
| reader | claude | claude-opus-5-5 | high | yes, for spot-checks |

Edit `models.sh` to change one. The stub suite checks every stage against it.

## Isolation, in plain words

- Every agent starts in an empty folder of its own. It has no file tools
  (Claude: disallowed; Codex: read-only sandbox).
- A pass's answers and map are held in memory. Its temp files are deleted
  before the other pass starts, so a read-only Codex agent can't find them on
  disk. Nothing goes into the run folder until the end.
- The two passes are saved to the run folder only after **both** have
  finished, just before the merge.
- The reader gets "Map 1" and "Map 2" in random order. Vendor and model names
  are replaced with `[model]` everywhere except inside URLs. The order goes
  into `run.log` only after the reader has finished.
- Known gap: the scrub is a word list. A map that names a vendor through a
  word not on the list would slip through. Also, if `models.sh` ever moves
  the reader to Codex, its read-only sandbox could read `run.log` from the
  temp folder or the saved pass folders, which name the CLI of each pass.
  Keep the reader on Claude, which has no file tools.

## Concept index — `concepts.md`

Basic on purpose: plain text, matched by words, with no vector database.

- The synthesis (or the reader, in a pair run) ends its map with a
  `concepts` block of `concept-name: one-line finding`. Those rows are
  appended to `concepts.md` with the map's path and the date.
- At the start of the next run, any row whose concept name shares a word of
  4+ letters with the question is handed to the planner and the synthesis as
  PRIOR RESEARCH. The full list of names goes in as KNOWN CONCEPTS, with the
  instruction to reuse a name before inventing one, as the vault's `concept:`
  labels do.
- Failed runs never touch the index.

## Start a run from a chat — `watch.sh`

`research/watch.sh` lets any chat that can write in this folder start a run
on this PC, with the CLIs already logged in here. Start it once in Git Bash
and leave the window open:

```bash
bash research/watch.sh --pair      # from PowerShell: & "C:\Program Files\Git\bin\bash.exe" research/watch.sh --pair
```

- **To ask:** drop `research/runs/_inbox/<name>.md`, written under another
  ending first and renamed to `.md` once whole. Name sources by absolute path
  (`C:/...` or `/c/...`), because the question is moved into its run folder.
- **What comes back:** `research/runs/<name>-<stamp>/` holds `asked.md`,
  `watch.log`, `map.md` or `FAILED`, and `watch.exit`, written last, so it
  means "finished". `_watch.alive` is rewritten every few seconds while the
  watcher runs; `_watch.log` gets one line per run.
- **Safety:** a question is never executed, only handed to `run.sh` as its
  argument; odd names and other endings stay in the inbox; one watcher at a
  time (exit 4 for a second), and a stale lock is taken over.
- **Proof:** `bash research/test/watch-stubs.sh` (stand-in CLIs, no tokens).
- Its sister for test suites is `checks/watch.sh` (see `checks/README.md`).

## Prove it without spending tokens

```bash
bash research/test/stubs.sh
```

Stand-in `claude` and `codex` CLIs record every call. The suite covers DoD
boxes 1–4: every stage file is written; pair isolation, including a control
that plants a leak and checks it gets caught; the anonymised reader; every
stage's model against `models.sh`; one injected fault per stage; a map
without YOUR CALL being refused; the concept index round trip; progress
output; a `kill -9` and a window close (HUP) during the merge, with both
passes kept; and `--reader-only` recovering the merge.

v1 adds:
- a 60 000+ character file split at its headings and rejoined byte for byte;
- a fenced heading that is ignored;
- the planner seeing no body text;
- each worker holding exactly its own sections and nothing else;
- the synthesis seeing owners, not text;
- the COVERAGE table and its rows;
- a gap, a double claim and an over-cap worker, each fixed on the retry;
- a brief bad twice that stops the run.

2026-11-18 adds:
- USAGE: one usage line per stage and a total, from the stand-in's `--json`
  events; `sources.tsv` with searches and page URLs; the same map when no `-o`
  file is written; a failed run still recording what it spent;
- QUESTIONS: numbered questions found (not inside a fence), listed in
  COVERAGE with their workers; a missing question and a made-up one each
  fixed on the retry; a brief bad twice that stops the run; no check when the
  question has no numbered items.

## Not built here

Plan B, which chains this into `/grill-me` → the GAN_ecc loop → the Gated
Quest, is the recorded future plan (see the project note). Also not built: a
RAG or vector database, HTML visuals, and installing tools.

## Duplicates and the cache

RESEARCH_QUEUE=0 disables duplicate handling. Otherwise queue_core computes the
key from normalized question text and its ordered file contents/directory listings.
A live duplicate exits 6. A successful map younger than seven days is copied with
served.md and no agent calls. --fresh bypasses completed results. The append-only
runs/_registry.jsonl works without the service. A locked adapter serializes claims;
a Git Bash kill -0 checks the recorded Git Bash PID, with heartbeat leases as backup.
Missing Python skips the queue and is logged. RESEARCH_PY selects Windows Python.

RESEARCH_CACHE=0 disables worker cache tools and shared run records; cache: no
opts one question out. Workers receive only prior_findings and cached_fetch after
ping succeeds. The runner publishes after completion. Signed data is excluded.

After writing the map, cache-enabled runs detach publication and concept indexing
to a separate Python process. This job intentionally outlives its run: it has no
inherited terminal streams and uses a detached Windows process (a new session on
POSIX), so the watcher can immediately start its next question. Progress and errors
go to the run's `cache-publish.log`; publication failure does not fail the map.
The OS lock in `research/.cache-publish.lock` serializes publications and index
updates, releasing automatically on process exit. Concepts become available only
after the job completes. `RESEARCH_PUBLISH_ASYNC=0` waits for the same locked job
and records it in `run.log`, restoring synchronous publication. Data runs do not
publish. Cache-disabled runs retain their existing synchronous concept indexing.
The cache accepts public HTTPS documentation and research hosts in cache-allowlist.txt
(including www aliases), without queries, credentials, fragments, market-data host
prefixes or candles/trades/ohlc/ticker/book paths. RESEARCH_CACHE_ALLOWLIST=0 restores
explicit docs.python.org URLs. Standard no-price/rate/trade-history hard limits are
accepted, including wrapped lines; RESEARCH_CACHE_NO_DATA=0 disables that extension.
Other hard limits, data-run: yes and cache: no still disable caching.
Runner publication stores dated worker Qn findings by source URL and topic words;
RESEARCH_CACHE_TOPICS=0 disables topic indexing. The one-time `research_cache_mcp.py
backfill runs` skips signed ledger runs, preserves run dates and records its counts in
runs/cache-expand-backfill.json; RESEARCH_CACHE_BACKFILL=0 disables it.
Topic entries are batched into 16 hash buckets per publication (across all runs
for backfill); RESEARCH_CACHE_BATCH=0 restores per-word reads and writes.
Readers reuse each bucket within a lookup and fall back to legacy word entries.
Large buckets split into content-addressed parts before publication, bounded by
RESEARCH_CACHE_BATCH_BYTES (default 65536 bytes including the HTTP envelope);
RESEARCH_CACHE_BATCH=0 disables batching and splitting. Oversized individual URLs
or manifests fail locally before any bucket write. The service documents no byte
or name-length cap; this is a conservative client ceiling. Its values forbid null,
so omitted production cost is stored as an empty object. HTTP errors include the
service response body; CACHE_ERROR_BODY=0 restores status-only errors.
CACHE_TIMEOUT overrides the HTTP timeout in seconds: defaults are 15 for writes
and 5 for reads and ping; CACHE_TIMEOUT=3 restores the former timeout.
Worker cache lookups have a separate five-second total deadline
(`RESEARCH_CACHE_LOOKUP_TIMEOUT`, in seconds). If the lookup runs past it,
the tool returns `Cache unavailable` and the worker can use its permitted
source tools. The deadline covers cache-service reads, including topic
expansion, and leaves normal public-page fetching and runner writes separate.
For a bare allowed URL or one allowed URL mixed with topic words, the lookup
reads that exact source once and uses the words to rank its records. URL
spelling, including percent escapes and trailing punctuation, is preserved.
Multiple URLs, wrapped URL tokens, and disallowed URLs are rejected. A
topic-only query searches across sources.
RESEARCH_BOUNDED_READS=0 disables the added worker rule: never read a whole PDF or
long page, find the needed passage, at most 3 page opens per question, report gaps.
RESEARCH_CACHE=0 disables caching entirely.
Secrets are
filtered, cached text is labelled data, and fetch responses cap at 20,000 characters.
Fetch retains its installed robots.txt policy. Cached pages still cost tokens to read.

## Worker pivots

RESEARCH_PIVOT=0 disables the optional second round. A worker may finish with one
PIVOT: reason — lookup line. The planner gets these once and may assign at most two
workers, without attached files. The overview sees both rounds. Round 1 input above
RESEARCH_PIVOT_CEILING (default 400000) skips the round and records why in COVERAGE.
The test-only question line pivot: force makes worker 1 end with a pivot; the map
labels this forced test. It still obeys the ceiling and one-round limit.

## Cache startup

To check the live watcher's connection before a paid proof, queue a question
containing `cache-probe: yes` and exactly one allowed HTTPS source URL. The
runner applies normal cache scope and service checks and makes one bounded
`prior_findings` lookup. It spends no model tokens, bypasses deduplication, and
writes `cache-probe.json` if the service ping passes. Read that file and
`watch.log`: exit 0 means a dated finding, 4 means a miss, 3 means unavailable,
and 2 means an invalid probe scope.

start-watcher.cmd starts nitric start --no-browser in a separate minimized window
from custom_Database/tools/cache-service, then starts the watcher even if cache
startup fails. RESEARCH_CACHE_SERVICE=0 disables automatic service startup. The
service writes tools/cache-url.txt; cache_helper.py ping prints up when reachable.
The distinct andre-research-cache project avoids the test project's container name;
simultaneous service/test operation still needs live verification on Andrew's account.

MCP startup uses the standard library, so the launcher Python needs no MCP SDK.
Cache tools are required once the service ping succeeds; RESEARCH_CACHE_REQUIRED=false
restores optional startup. RESEARCH_CACHE=0 disables this path. Workers must check
prior findings before web lookups; a sufficient current hit replaces a page open.
The Fetch package is still needed for uncached page fetching; tool errors allow web fallback.

RESEARCH_KEEP_EVENTS=1 (or keep-events: yes in a queued question) retains Codex
JSONL and stderr under events/ in the run folder, including failed calls. Default is
off; omit the question line and leave the setting at 0 to disable retention.
Pivots name a concrete allowed lookup when evidence contradicts the premise, a
primary source is missing or moved, or a needed fact is unavailable. A sound,
answered premise needs no pivot. RESEARCH_PIVOT=0 disables these instructions.

The final worker check permits a PIVOT line after the brief return format. A cache
hit does not waive exact-quotation verification or that check. These instructions
are disabled with RESEARCH_CACHE=0 and RESEARCH_PIVOT=0 respectively.

## Worker context limits (2026-11-18)

A worker costs its context summed over every step it takes, so workers (only) run with `-c tool_output_token_limit=4000` (each tool output kept small in the history) and `-c model_auto_compact_token_limit=60000` (older steps summarised once the history passes 60k), and are told to use at most 8 tool calls. Change them with `RESEARCH_TOOL_OUTPUT_LIMIT`, `RESEARCH_COMPACT_LIMIT` and `RESEARCH_STEP_CAP`; turn the two settings off with `RESEARCH_WORKER_CONTEXT=0` and the cap with `RESEARCH_STEP_CAP=0`.

Depth reruns: add `depth: rerun` to attach the newest completed map for the same
question (ignoring depth lines and blank lines), or `depth: rerun <run folder>` to
choose one using the same path resolution as `file:` (so `runs/<folder>` works
relative to research even when the question lives elsewhere), or a folder name
under `RESEARCH_RUNS` (default `research/runs`). Missing maps are refused before any agent call. Reruns claim
fresh queue work and log `depth=rerun of <folder>`; the planner targets unresolved
items. `RESEARCH_DEPTH=0` disables depth handling. `RESEARCH_DEPTH_PAGES` defaults
to 8 (positive integer), saved in `depth.env` and used as the scout page budget
for depth runs. Omit the depth line for normal runs.

## Handoff watcher — `handoff-watch.sh` (2026-11-18)

Runs approved, chunked Codex handoff jobs on its own (Andrew: "establish a watcher for these handoffs to run automatically"). Start it with `start-handoff-watcher.cmd`. A job is a folder `handoffs/<job>/` with `common.md` and `part-NN.md` files, run only when the folder holds a `READY` file **and** the job's sha256 (common.md, then each part in order) is in `handoffs/approved-jobs.txt`. Claude adds that line only when Andrew approves the job in chat, and any later edit needs a new approval. Each part runs as its own fresh, pruned `codex exec`. A part ending `PART RESULT: DONE` gets a `.done` file. A ChatGPT usage limit is waited out until the reset time Codex reports, plus 2 minutes (at most `HANDOFF_WAIT_MAX`, 6 h), then retried. Any other stop parks the job with a `STOPPED` file until a human looks (move the file aside to retry). Log: `handoffs/_handoff-watch.log`; heartbeat: `handoffs/_handoff-watch.alive`. Tests: `bash research/test/handoff-watch-stubs.sh` (14 checks, no model calls). It does not yet share a lock with `run-parts.cmd`, so never run a job by hand while it has `READY`.

`prior_findings` ranks exact URL matches first, then query-word overlap, then recency,
deduplicates facts, and returns dated one-line citations plus an omitted-match count.
`RESEARCH_FINDINGS_MAX` defaults to 5; `RESEARCH_FINDINGS_CHARS` defaults to 800
characters including the data label and count (minimum 32). Long facts are shortened
while keeping citations intact. `RESEARCH_FINDINGS_MAX=0` restores the old output.

Worker chunking is on by default. `RESEARCH_CHUNK=0` or a question line `chunk: no`
restores single-session workers. `RESEARCH_SCOUT_PAGES` (positive integer, default 4)
limits each scout; depth reruns use `RESEARCH_DEPTH_PAGES` (default 8). Scouts search
without opening pages and preserve facts from their owned attached sections.
For work tied to one known page, `source-url: <HTTPS URL>` uses an allowed source
directly. Each worker gets one reader with its assigned questions and any owned
sections. The scouts and their full-worker fallback are skipped. This applies
only with chunking enabled.
Each selected URL gets a fresh reader with only its question lines, global limits,
and the scout note. `RESEARCH_READER_CAP=1` (default) gives each reader exactly one
URL, removes URLs from contextual text, and instructs at most two tool calls:
one `prior_findings` and one page read, or two reads of that same page, then answer.
`RESEARCH_READER_CAP=0` disables this prompt cap and URL filtering. Depth's
`RESEARCH_DEPTH_PAGES` remains the reader count per scout, never pages per reader.
Readers use cached findings or passages totaling at most 20,000
characters through cached_fetch or Fetch. Chunking uses the scoped cache or an installed Fetch
Python (`RESEARCH_FETCH_PYTHONS`), even without `tool: fetch`; it fails honestly
if neither reader tool is available. Claude readers use WebFetch. At most four readers run simultaneously across
workers. Each call logs `usage stage=worker-a1-scout`, `worker-a1-read2`, etc.
A scout with no usable URLs triggers one fallback worker. With the reader cap
enabled, its prompt permits one search to choose one URL and at most two lookup
calls for that URL. Unverified findings are marked as such. Reader facts and final
pivot lines feed the overview. The fallback limits are prompt instructions. The
runner enforces URL count, fresh calls and concurrency for regular readers.

## Cache service: hangs and timeouts

2026-11-23 cache-speed part 2 makes the client connect to `127.0.0.1` when
its service URL has host `localhost`, preserving its port and path. Set
`RESEARCH_CACHE_IPV4=0` to use the URL as written (undo). Other hosts are unchanged.
The switch is forwarded to the research cache MCP subprocess.

2026-11-23 cache-speed part 1 adds `RESEARCH_CACHE_CALL_TIMEOUT` (default `5`
seconds) to every HTTP service call from `research_cache_mcp.py`, including PUTs.
It overrides `CACHE_TIMEOUT` for these calls only, validates a positive finite
number, and restores the caller context after success or failure. Socket timeouts
report `cache unavailable`; MCP tool errors retain their existing unavailable
response. This is a socket-operation timeout, not a total publication deadline;
the existing `RESEARCH_CACHE_LOOKUP_TIMEOUT` still bounds the whole lookup worker.
Undo: remove `cache_call` and its wrappers in `research_cache_mcp.py`, remove
`CALL_TIMEOUT` from `cache_helper.py` and restore its previous `CACHE_TIMEOUT`
selection. Remove the four `test_p1_call_timeout_*` checks only with that rollback.
Speed diagnosis and benchmark results are in `handoffs/cache-speed/timings.md`;
this timeout change is not a demonstrated latency fix.


2026-11-19 investigation: backfill appeared stalled, but sampled PostgreSQL sessions
(PID 34 before restart, PID 57 after reconnect) were idle in ClientRead, with no
transaction, blocking PID, or held lock. No blocking session was found. HTTP profiling
placed the delay in receiving the response; proxy bypass and using 127.0.0.1 did not
remove it. The original hang's root cause remains unconfirmed; do not describe it as
an established row-lock bug. Nitric restart alone did not fix the latency.

Applied only to the cache database `custom-database-sql`: `lock_timeout = '3s'`,
`idle_in_transaction_session_timeout = '10s'`, and `synchronous_commit = off`.
Idle cache pool connections were disconnected so replacement connections pick up
the defaults. The lock settings bound future lock waits and abandoned transactions;
they do not bound every HTTP request. Asynchronous commits can lose recently
acknowledged cache writes after a database/host crash. This is an intentional cache
durability tradeoff, not suitable evidence for changing other databases.

Before: eight probe PUTs took 1.336–2.026 s; a later profile took 10.201 s.
After a runtime-only restart, probes took 0.809–5.245 s and an existing-key PUT
8.488 s, followed by a GET timeout. With the database settings, four probes took
0.663–2.166 s; 50 distinct existing research-findings keys were rewritten with their
existing values and remaining TTLs: all completed under 5 s (mean 1.487 s, max
4.376 s). This is a successful bounded trial, not proof of the original cause.
Logs and reproduction scripts are under `handoffs/cache-hang/`.

Nitric currently runs hidden with `start --no-browser --ci`, logging to
`handoffs/cache-hang/service-ci-part1.log` and `.err`; the launcher was not changed.
The restart reused the `andre-research-cache-local-sql` Docker volume.
To undo the settings, connect as postgres and run:

```sql
ALTER DATABASE "custom-database-sql" RESET lock_timeout;
ALTER DATABASE "custom-database-sql" RESET idle_in_transaction_session_timeout;
ALTER DATABASE "custom-database-sql" RESET synchronous_commit;
```

Reconnect only this cache's pool afterward (or gracefully restart its service).
To restore the interactive runtime, gracefully stop this cache's Nitric and use
`start-cache-service.cmd`. Do not remove its database volume. No GAN-built code
was edited, and no GAN code fix is justified yet. Next diagnosis should correlate
HTTP arrival, route invocation, SQL transaction/commit duration and response delivery.

### Shared chunk retrieval (cache-speed part 2)
Chunk workers finish scouting before bounded shared retrieval and page readers.
Scouts return relevance and a reason; low sources are logged and skipped. Set
`RESEARCH_SCOUT_MIN=low` to include them. A worker with no retained sources uses
its existing capped fallback. Legacy four-field manifests count as medium.
`RESEARCH_SHARED_FETCH=0` disables preparation. Failed preparation leaves each
reader independent. Prepared passages are staged in the private run spool and
`cached_fetch` reads that copy as a hit, retaining its scope and secret checks.
Exact DOI, then PMID or arXiv identifiers group aliases before retrieval;
`RESEARCH_BIB_IDENTITY=0` disables identity grouping. Titles only log
`possible-duplicate`. All manifest URLs and groups are recorded in sources.tsv.
Two distinct URLs without identity evidence are fetched separately. Equal full
extracted text plus extraction settings shares one reader with combined question
IDs and notes. Same-URL readers retain their questions and share the fetched copy.
Prepared identities, extraction hashes and completed reader results span the run,
including later passes and pivot rounds. A completed answer is reused only when
the requested question IDs, notes and worker context were already covered; a new
question or changed pivot context gets a fresh reader of the same cached passage.
Failed readers are never reused. Result files live outside disposable pass folders.

### Nitric dashboard history (cache-fix, 2026-11-23)

`nitric start` (CLI 1.61.1) records every API call, bodies included, in
`custom_Database/tools/cache-service/.nitric/history-apis.json` and rewrites it on every
request. At 90 MB that cost ~3 s per cache call (`handoffs/cache-fix/timings.md`). The CLI has
no switch to turn it off, so two things keep it small:

- **A, at service start:** `rotate-nitric-history.cmd`, called by `start-cache-service.cmd` and by
  `start-watcher.cmd` (only when that starts the service), moves the file to
  `projects/_to_delete/nitric-history/history-apis-<time>.json`. It never deletes, and does nothing
  if the file is absent or locked. Undo: remove the `call ... rotate-nitric-history.cmd` lines
  (backups: `_to_delete/*.before-history-rotate`).
- **B, before each run:** `run.sh` sends `DELETE http://localhost:49152/api/history?type=apis`, the
  dashboard's own "Clear History" call (found in the CLI's embedded dashboard code). These are
  debug records; Andrew approved deleting them (2026-11-23 13:10). Best-effort: `curl -m 5` inside
  `timeout 7`, and a failure is logged (`nitric history clear failed (run continues)`) but never
  blocks the run. It runs only when the cache is enabled, not for `--reader-only`, and only where
  the tree has the service's `.nitric` folder. `RESEARCH_NITRIC_HISTORY_CLEAR=0` turns it off;
  `RESEARCH_NITRIC_DASHBOARD` overrides the dashboard URL. Checks: `p1b-*` in
  `test/cache-wiring-stubs.sh`. Undo: remove the `cache-fix 1b` block above `CACHE_ON=0` in
  `run.sh` (backup `run.sh.before-cache-fix-1b`) and the `p1b-*` checks.

### PDFs through `cached_fetch` (cache-fix stage 2, 2026-11-23)

The Fetch server returns a PDF's bytes decoded as text, so cached PDFs used to reach workers as
`%PDF-...` noise (proof 8's unverified crude-oil answer). `cached_fetch` now fetches a PDF's bytes
with the Fetch server's own client (same size cap and private-address refusal) and returns
`pypdf`'s extracted text, one `[page N]` header per page, paged by the usual `start_index` /
`max_length` (at most 20,000 characters per call). Records cached the old way count as misses and
are fetched again. A PDF with no extractable text returns `PDF text unavailable through the cache
(...)`, never the bytes. Needs `pypdf` (7.1.1, installed with pip into the Fetch Python on
2026-11-23). Checks: `test_s2_*` in `test/cache-unit-tests.py`, fixture `test/fixtures/stage2-table.pdf`
(made by `make-stage2-fixture.py`). Undo: restore `research_cache_mcp.py.before-cache-fix-2` and
`test/cache-unit-tests.py.before-cache-fix-2`; `pip uninstall pypdf`.

### Search inside a page or PDF (cache-fix 5A, 2026-11-23)

`cached_fetch` takes an optional `search` term (1-200 characters). It returns the passage around
the first case-insensitive match at or after `start_index` (whitespace in the term matches any
whitespace, since PDF text wraps lines), starting up to 2,000 characters before the match, inside
the same `max_length` budget (at most 20,000). The header adds `search="..." matched at N on page P`,
or `not found after offset ...` with the usual slice. The first match can be a passing mention
(Carry.pdf: "Table 2" first matches p.17, the table is p.48), so pick a distinctive phrase.
The page-reader and worker prompts in `run.sh` say to use it. Checks: `test_p5a_*` in
`test/cache-unit-tests.py`, fixture `test/fixtures/p5a-long.pdf` (made by `make-p5a-fixture.py`;
match on page 30, past character 100,000). Undo: restore `research_cache_mcp.py.before-cache-fix-5A`,
`run.sh.before-cache-fix-5A` and `test/cache-unit-tests.py.before-cache-fix-5A`.

### Retiring stale findings (cache-fix 5B, 2026-11-23)

A finding record may carry a `superseded` note. It stays stored (nothing is deleted), but
`prior_findings` no longer shows it, and `publish` keeps it while leaving its text out of the joined
`text`. `handoffs/cache-fix/retire-stale-5b.py` used this on 2026-11-23 for the two Carry.pdf records
that said the cached PDF was encoded (runs cache-proof5-20261119-231221 and cache-proof8-20261123-104128).
It writes through `cache_call(cache.put, ...)` under `.cache-publish.lock` and adds a dated correction
record. It does a dry run unless given `--apply`. Checks: `test_p5b_*`. Undo: restore
`research_cache_mcp.py.before-cache-fix-5B` (superseded records then show again; the notes stay
harmless).

### Faster topic lookups (cache-fix 5C, 2026-11-23)

A topic-only `prior_findings` lookup used to read every candidate source in turn (about 55 for the
depth7 questions), which ran past the 5 s lookup deadline. Candidates are now ranked (this run's own
URLs first, then sources indexed under more of the query's words), and the lookup reads at most
`RESEARCH_FINDINGS_CANDIDATES` (default 24) of them and starts no new read after
`RESEARCH_FINDINGS_READ_SECONDS` (default 3) since it began. The last line then says
`; N sources not read (time limit)`. The 5 s per-call and 5 s overall limits are unchanged, and
exact-URL lookups are unaffected. Reads stay sequential on purpose: concurrent appends to the
cache read ledger lost and corrupted lines in a test on this PC (11,197 of 12,000 lines kept,
7 unparseable). Checks: `test_p5c_*`, including a 55-candidate lookup through the real lookup
subprocess against a fake service at 0.1 s per read. Undo: set both variables to 0, or restore
`research_cache_mcp.py.before-cache-fix-5C`.

### Plain out-of-scope lookups (cache-fix 5D, 2026-11-23)

`prior_findings` for one well-formed HTTPS URL that is not on the run's cache allowlist (for example
help.coinbase.com, or a URL with a query string) now answers `OUTSIDE CACHE SCOPE (not an error): ...
Do not retry this lookup` with `isError: false`, and reads nothing. Before, it raised and the MCP
call came back as an error, which counted as a failed lookup and drew retries (depth7). Malformed
queries (two URLs, non-HTTPS, control characters, `<>"{}\`) are still rejected as before. Checks:
`test_p5d_*` and the updated `test_ambiguous_or_disallowed_explicit_sources_never_read`. Undo:
restore `research_cache_mcp.py.before-cache-fix-5D` and `test/cache-unit-tests.py.before-cache-fix-5D`.

### One open per URL across a run (cache-fix 6R, 2026-11-23)

Depth8 opened three URLs more than once. Causes found in its run folder: scouts a1 and a2 wrote
`https://... | Q1 | ...` without the literal `URL |` field, so both manifests parsed empty and both
workers fell back to free agents that reopened pages; a "noweb" reader still opened its page through
codex's default web search; and two workers, or two rounds, on one URL each got their own reader.
Now, with `RESEARCH_OPEN_LEDGER` on (the default):
- `shared_fetch.manifest` also accepts a scout line that starts with the URL (or `- URL`).
- Two workers in one round on the same URL share one reader, which gets both workers' questions.
- A later round (or pass) reuses the notes of a reader that already read that URL or identical text
  successfully, even for different questions (logged `shared reused-reader`). Trade-off: a pivot
  that wanted another passage of the same page gets the first reader's notes, not a new read.
- Codex page readers run with `web_search="disabled"`, so they read only through cached_fetch or Fetch.
- A scout fallback's prompt lists the URLs already opened or assigned in this run and says not to
  reopen them. Not enforced inside cached_fetch; scouts' own search-tool page views are still logged
  as `open` and cannot be switched off in codex 0.164.
Checks: `p6r-*` in cache-wiring-stubs.sh and `test_p6r_*`; the older part-2 checks now run with the
switch off. Undo: `RESEARCH_OPEN_LEDGER=0`, or restore the `*.before-cache-fix-6R` copies of
run.sh, shared_fetch.py, test/cache-wiring-stubs.sh, test/cache-unit-tests.py and test/stub-agent.sh.

### Chunk search: `cached_chunks` (cache-fix 7C/7S, 2026-11-23)

Plan amendment 4, option C: no new interface, no GAN-built file, no custom_Database rule change.
- **Chunks** (`chunk_search.py`, standard library): a document's text is split by page (the
  `[page N]` markers), then by heading (markdown `#`, numbered like `2.1 Data and Summary
  Statistics`, letter appendices, Abstract/References/Tables/Figures), then paragraphs, lines and
  sentences, to at most 6,000 characters (~1,500 tokens) with a 600-character (~10%) overlap.
  Chunks never cross a page. A caption line (`Table 2: ...`) names the block it ends, since PDF
  captions sit below their tables. Each chunk carries title, page and section path; the prefix
  `[title | p.N | section]` is indexed with the body and shown to the reader.
- **Storage:** one value per URL in the `research-chunks` namespace, over the existing cache routes,
  holding `{url, title, doc_hash, fetched, chunker, chunks}`. Written only by the runner's publish
  step (under `.cache-publish.lock`), when it first stores a page this run fetched, or a cached
  page a worker chunked during the run (spooled under `cache-spool/chunks/`). A stored value with the
  same `doc_hash` is not rewritten. Same 7-day TTL as pages.
- **Search:** MCP tool `cached_chunks(url_or_topic, query, k=4)` (k 1-10), BM25 (k1 1.2, b 0.75,
  small phrase bonus) in Python. A URL reads its chunks from the run spool, then the cache, else
  chunks its page (spool, cache or a fetch, the same path as `cached_fetch`). Topic words read the
  stored chunks of the 5C-ranked candidate URLs (same caps). Output fits the 20,000-character budget,
  each passage headed with its page, section, URL and score. Off-allowlist URLs get the 5D plain
  "OUTSIDE CACHE SCOPE" result.
- **Prompts:** `run.sh` lists the tool for workers and tells page readers and workers to call it
  before `cached_fetch` offsets (it counts as a page read/open). `sources.tsv` logs its URL, so the
  6R "already opened" list includes it. Guidance for agents: `SKILL.md`.
- **Not done:** no vectors or embeddings (pgvector is not in Nitric's local postgres:17.6; option D
  is researched separately); no Postgres full-text index (6S's bar used the table this option avoids).
Checks: `test_p7_*` in `test/cache-unit-tests.py`, `p7-*` in `test/cache-wiring-stubs.sh`.
Undo: `RESEARCH_CHUNKS=0` (tool not listed, no chunks stored). Code: restore the
`*.before-cache-fix-7C` copies of research_cache_mcp.py, run.sh, test/cache-unit-tests.py and
test/cache-wiring-stubs.sh, and move chunk_search.py and SKILL.md to `_to_delete/`. Stored
`research-chunks` values expire with their TTL; deleting them early needs Andrew's OK.
(`RESEARCH_CHUNK`, singular, is the older shared-reader switch, unrelated.)

### Run-local prefetch outside cache scope (p9, 2026-11-24)

For an off-allowlist reader URL, prefetch now searches text already in this run's
`cache-spool` (scout or shared-fetch spool). It never fetches or queries the shared
cache for that URL. `chunk_search.py` chunks and ranks the text with the same BM25,
per-question selection and 8D token budget as cached pages. Local chunks live only
in `cache-spool/local-chunks/`, which publication does not scan. The cache allowlist
and publication scope are unchanged; off-allowlist pages and chunks are never published.

Passages are marked `RUN-LOCAL DATA`. The existing 8B grouping puts prefetched pages
in one tool-less reader per worker, including a mix of local and cached pages.
Missing, stale or invalid spool text leaves the reader's tools available as before.
This uses the existing prefetch gate: cache and chunks must be enabled for the run.
Undo: set `RESEARCH_LOCAL_PREFETCH=0`; cached-page prefetch continues unchanged.
Checks: `p9-*` in `test/cache-wiring-stubs.sh` and `test_p9_*` in `test/cache-unit-tests.py`.

### Prefetched chunks, tool-less readers (cache-fix 8A, 2026-11-24)

Plan amendment 5, 8A. Before a page reader starts, `run.sh` calls
`research_cache_mcp.py prefetch-chunks URL OUTFILE` (the reader's note and question lines on stdin) and
gets the top 4 `cached_chunks` passages for that URL. The query is the distinctive words of the note and
questions (URLs, question numbers and question words such as "what" or "paper" dropped, at most 300
characters). Only text the run already holds is searched: this run's spooled chunks or page, then the
shared cache's chunks or page. **Prefetch never fetches**, so it adds no open.
- **Passages found:** they go into the reader's prompt under `# PREFETCHED PASSAGES`, each headed with
  page and section, and the reader runs with **no tools** (codex: no MCP server, `web_search="disabled"`;
  claude: no WebFetch/WebSearch). It answers in one turn. `run.log` says
  `prefetch <reader> chunks=N <url>`; `sources.tsv` logs `cached_chunks [prefetched] <url>`, so the 6R
  "already opened" list includes it. The chunks are spooled and published as in 7C.
- **No passage** (no cached text, off the allowlist, nothing matched, a failure): `run.log` says
  `prefetch <reader> none (<reason>): reader keeps its tools`, and the reader is today's.
- Followers (6R) reuse their leader's answer, so only leaders prefetch.
Checks: `test_p8a_*` in `test/cache-unit-tests.py`, `p8a-*` in `test/cache-wiring-stubs.sh` (the checks
written before 8A run with `RESEARCH_PREFETCH_CHUNKS=0`, so they keep pinning the tool reader).
Undo: `RESEARCH_PREFETCH_CHUNKS=0` (or `RESEARCH_CHUNKS=0`, which also removes `cached_chunks`). Code:
restore the `*.before-cache-fix-8A` copies of research_cache_mcp.py, run.sh, README.md,
test/cache-unit-tests.py and test/cache-wiring-stubs.sh.

### One reader per worker (cache-fix 8B, 2026-11-24)

Plan amendment 5, 8B. When 8A finds passages for more than one of a worker's pages, those pages go to
**one** tool-less reader instead of one reader per URL. Its prompt lists every page with the questions it
serves (`- <url> for Q1,Q2: look for ...`), the union of those question lines, and the passages grouped by
page; the reader cites each fact with the URL of the page its passage came from. Question IDs are kept and
coverage is checked as before. Only this reader's own page URLs survive the prompt's URL filter. Pages
without passages keep their own tool readers. 6R followers in other workers get the combined answer.
`run.log` says `one-reader <reader>: N prefetched pages in one reader`.
Checks: `p8b-*` in `test/cache-wiring-stubs.sh`. Undo: `RESEARCH_ONE_READER=0` (one prefetched reader
per URL, as 8A). Code: restore `run.sh.before-cache-fix-8B`, `test/cache-wiring-stubs.sh.before-cache-fix-8B`
and `README.md.before-cache-fix-8B`.

### Scouts skipped or shrunk when the cache covers a question (cache-fix 8C, 2026-11-24)

Plan amendment 5, 8C. Before a worker's scout searches the web, `run.sh` calls
`research_cache_mcp.py scout-cover IDS OPENED OUT` with the question text on stdin. IDS are the worker's
questions from its `Answers:` line. The cache is asked, without any fetch, for chunks of: this run's
allowed URLs, URLs already opened in this run (the 6R ledger) and the topic index's candidate URLs (at most
16 documents, about 20 s). A question is **covered** when one cached passage holds at least 60% of its
distinctive words (the 8A query words).
- **Every assigned question covered:** no scout; the covering URLs become the manifest
  (`run.log`: `scout-skip <worker>`), and prepare, 8A and 8B carry on from there.
- **Some covered:** the scout's prompt gets `# ALREADY IN THE CACHE` (`Qn: url`) and searches only for
  the rest; the covering URLs are put first in its manifest (`scout-shrink <worker>`).
- **None, or the lookup fails:** today's scout. Every worker logs `scout-cover <worker>: covered/total`.
- Off-allowlist pages are never in the cache, so a run whose sources are off the allowlist sees no skip.
Checks: `test_p8c_*` in `test/cache-unit-tests.py`, `p8c-*` in `test/cache-wiring-stubs.sh`.
Undo: `RESEARCH_SCOUT_SKIP=0`. Code: restore the `*.before-cache-fix-8C` copies of research_cache_mcp.py,
run.sh, README.md, test/cache-unit-tests.py and test/cache-wiring-stubs.sh.

### Chunk budget per question and per reader (cache-fix 8D, 2026-11-24)

Plan amendment 5, 8D. 8A's prefetch now queries each numbered question separately and keeps at most
`RESEARCH_CHUNK_PER_QUESTION` chunks per question (default 2), taken round-robin (every question's best
chunk first, no chunk twice), until `RESEARCH_CHUNK_BUDGET` tokens (default 8000, ~4 characters per token)
are used; the last passage is cut with `…` if needed. Text without numbered questions is one query (`Q0`).
A question that names `Table N` or `Figure N` gets the chunk captioned with that name first, since a
table chunk is mostly numbers and BM25 ranks the prose about it higher (Carry.pdf: "Table 2" now returns
the p.48 table, not the p.17 text that mentions it). Each passage is labelled `for Qn`. When 8B gives one
reader several pages, each page gets an equal share of the budget (at least 250 tokens). A budget of 1-249 tokens is raised to 250: below that no passage fits, and prefetch would otherwise switch itself off without saying so.
Checks: `test_p8d_*` in `test/cache-unit-tests.py`, `p8d-*` in `test/cache-wiring-stubs.sh`.
Undo: `RESEARCH_CHUNK_BUDGET=0` (8A's uncapped top 4 on one query). Code: restore the
`*.before-cache-fix-8D` copies of research_cache_mcp.py, run.sh, README.md, test/cache-unit-tests.py and
test/cache-wiring-stubs.sh.

### Reader access independent of cache scope (p12, 2026-11-24)

`cached_fetch` and exact-URL `cached_chunks` now fetch off-allowlist sources through
Fetch, without shared-cache lookup, page/chunk staging, or publication. Query-string
URLs can be read too. Responses say `FETCHED DATA (not cached)`. Fetch's robots and
private-address protections, PDF extraction, passage search, and output limits remain.
`prior_findings` remains cache-scoped; its outside-scope result directs readers to the
page-reading tools. Topic candidates and publication (including findings) are scope-checked.
Shared-fetch preparation can call the same fetch adapter for off-scope pages, but
does not stage its `FETCHED DATA` result or look it up in the cache; the reader keeps
its tools. This can fetch a page twice (preparation and reader). Existing run-local
spooled text still supports local-only prefetch and DOI/URL reuse.
8A–8D and local-only prefetch are unchanged: no held passage means tools stay enabled.

The tri run's five readers used `cached_chunks`, which formerly refused before network
access. Four also used `prior_findings`; those nine completed calls consumed their
tool budget (four readers used both calls) without reading a page. No raw events were retained, so this diagnosis rests
on sources.tsv, worker answers, run.log, and the code path; it is not a claim that each
remote host will serve its paper. No live research rerun was performed in part 2.

Undo: restore `research_cache_mcp.py`, `shared_fetch.py`, `test/cache-unit-tests.py`,
and this README from their `.before-planner-access-fix-part-02` copies. This restores
the former reader restriction as well. No runner replacement or service restart is needed.


## Evidence packet mode

Add an `evidence: packet` line and one or more `file:` attachments to a
question using already-verified sources. Keep exact passages, original
URLs and page or section labels. The runner splits files into source
sections, validates planner ownership, and sends each worker only its
assignment and owned text. It skips scouts, Fetch, research cache and
pivots. Default caps are 1,800 characters per section and 4,000 per
worker. Missing evidence is reported as a gap. The ordinary web path
remains available for questions that need source discovery. Packet runs
log each worker prompt's byte length next to standard usage records.
