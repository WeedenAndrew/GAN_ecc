# research/ — one command for a whole `/deep-research` run

```
  PLANNER   strongest tier   reads your question + files, writes the tool brief
  WORKERS   cheapest tier    one per brief section, in parallel; one URL per claim
  SYNTH     strongest tier   map · ≤ 3 routes · 11-vector grid · one pick · concepts
  --pair    the same brief, run again on the other CLI, fully isolated
  READER    fresh, strongest tier, wrote neither map; gets both anonymised; merges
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
- The run folder keeps every stage: `question.md`, `brief.md`,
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

Free markdown. The first line names the run. Lines starting `file:` inline
that file for every stage, and `dir:` inlines a folder listing. Paths are
relative to the question file, or absolute (`/c/...` or `C:/...`). Workers
get web search and page fetch only, so anything they must read from disk has
to be named here. 20 000 characters per file at most, and 120 000 in total.

## Models — `models.sh`, the only pins file

| stage | CLI | model | effort | web |
|---|---|---|---|---|
| planner | claude | claude-opus-5-5 | high | yes |
| workers, pass a | claude | claude-haiku-5-5 | low | yes |
| synthesis, pass a | claude | claude-opus-5-5 | high | no |
| workers, pass b | codex | gpt-6-luna | low | yes (`--search`) |
| synthesis, pass b | codex | gpt-6.1-sol | high | no |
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

## Not built here

Plan B, which chains this into `/grill-me` → the GAN_ecc loop → the Gated
Quest, is the recorded future plan (see the project note). Also not built: a
RAG or vector database, HTML visuals, and installing tools.
