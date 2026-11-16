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
cp research/question-template.md research/my-question.md     # then edit it
bash research/run.sh --pair research/my-question.md \
  --map-to "/c/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Misc/<Name>-Direction.md"
```

- Without `--pair`, only pass a runs: cheaper, no second opinion.
- `--map-to FILE` copies the final map into the vault. It refuses to overwrite.
- `--out DIR` sets the run folder. The default is `research/runs/<question>-<stamp>/`.
- The run folder keeps every stage: `question.md`, `catalog.tsv`, `brief.md`
  (plus `brief-rejected.md` if the first was sent back), `coverage.md`,
  `pass-a/worker-N.md`, `pass-a/map.md`, `pass-b/…`, `reader-input.md`,
  `map.md`, `run.log`. On a failure there is a `FAILED` file naming the stage,
  and **no `map.md`**. Exit codes: 0 map written, 2 usage, 3 a stage failed.
- It prints one progress line per stage (`planner running…`, `done in 94s`),
  so a long run never looks frozen. A pair run takes about 10 minutes.
- **Don't close the window mid-run.** If it does get closed, or you press
  Ctrl+C, whatever finished is saved and `FAILED` says it was interrupted.
  Once both passes are done they are saved to disk before the merge starts,
  so a lost merge is redone on its own, at the cost of one reader call:
  `bash research/run.sh --reader-only research/runs/<folder> --map-to …`
- Codex: if `CODEX_BIN` is unset, the script prefers npm's copy over an older
  one earlier on PATH.

## The question file

Free markdown. The first line names the run. A line starting `file:` adds a
source file, and `dir:` adds a folder listing. Paths are relative to the
question file, or absolute (`/c/...` or `C:/...`). Workers have web search and
page fetch only, so anything they must read from disk has to be named here.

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
  - no worker owns more than 60 000 characters.
  If any check fails, the planner is asked once more, with the exact problems
  listed. If the second brief also fails, the run stops at `planner`. The
  rejected brief is kept as `brief-rejected.md`.
- **Reading.** Each worker gets its own sections in full, and nothing else
  from the files. It ends with a short "From my sections" list, so material
  no question asked about still reaches the map.
- **Synthesis** gets the workers' answers and the catalog of who read what,
  not the files.
- **Coverage.** The script, not a model, puts a COVERAGE table just before
  YOUR CALL: each section, its size, and who read it, or "not needed" with
  the reason. A gap can't hide.
- Limits: 600 000 characters across all sources. Change the per-section and
  per-worker caps with `RESEARCH_SECTION_CAP` / `RESEARCH_WORKER_CAP`.

## Models — `models.sh`, the only pins file

| stage | CLI | model | effort | web |
|---|---|---|---|---|
| planner | claude | claude-opus-5-5 | high | yes |
| workers, pass a | claude | claude-haiku-5-5 | low | yes |
| synthesis, pass a | claude | claude-opus-5-5 | high | no |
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

## Not built here

Plan B, which chains this into `/grill-me` → the GAN_ecc loop → the Gated
Quest, is the recorded future plan (see the project note). Also not built: a
RAG or vector database, HTML visuals, and installing tools.
