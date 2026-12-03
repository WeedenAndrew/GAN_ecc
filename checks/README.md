# checks/ — let a chat run GAN_ecc's own checks on this PC

`checks/watch.sh` runs in a Git Bash window on Andrew's PC. Any chat that can
write files in this folder (ChatGPT, Claude) asks for a check by dropping a
request; the watcher runs that check's fixed command here and saves the result.

## For a chat: how to ask

1. Write `checks/runs/_inbox/<name>.part` holding:

       job: <a job name from the table>
       filter: <optional; drill-rounds -k words, or spec-check/tools-scan spec folder>

2. Rename it to `<name>.req` (only whole files are picked up). `<name>`:
   letters, digits, dot, dash, underscore.
3. Wait for `checks/runs/<name>-<stamp>/exit` (written last). Read `exit`
   (the exit code) and `output.log`. `checks/runs/_alive` shows the watcher is
   up (rewritten every few seconds); `checks/runs/_log` has one line per job;
   a refused request is in `checks/runs/_refused/` with a `.why` file.

Jobs run one at a time. The drills take 25–45 minutes and need Docker Desktop.

| job | runs (from GAN_ecc) |
|---|---|
| docker | `docker info --format "{{.ServerVersion}}"` |
| git-status | `git status --short` |
| git-log | `git log --oneline -10` |
| git-diff-stat | `git diff --stat` |
| ifc-unit | venv pytest `harness/test_ifc_check.py harness/test_spec_check.py -q` |
| ifc-loop | `harness/test-ifc-loop.sh` |
| drill-rounds | `harness/drill-rounds.sh` (with `-k <filter>` if given) |
| tools-scan | `harness/scanners.py harness/specs/<filter>/spec.md --write-candidates harness/specs/<filter>/tools.candidates.json` (2026-12-01: candidates only; the Overseer's `affirm_tools` writes `tools.json`) |
| spec-check | `harness/spec_check.py --spec harness/specs/<filter>/spec.md`, then refresh that spec's `gan-pins` entry |
| spec-hashes | `sha256sum spec.md intake.md tools.json` in the spec folder (missing files omitted; exit 0), then refresh that spec's `gan-pins` entry |
| pins-refresh | `harness/pins.py --all`: refresh every spec folder in `gan-pins`; no filter |
| symbols-index | `harness/symbol_map.py <filter>`: read the allowed target repo folder and incrementally refresh only `gan-symbols` |
| fsdag-index | `watcher/fsdag_index.py <filter>`: build the file dependency graph from current symbols and refresh only `gan-fsdag` |
| test-probe | `harness/overhead/test-probe.sh` |
| overseer | venv pytest `overseer -q` |
| watch-stubs | `research/test/watch-stubs.sh` |

## Cache writes and pin format

The checks lane may refresh cache maps through the existing
`custom_Database/tools/cache_helper.py` HTTP API. `spec-check`, `spec-hashes`
and `tools-scan` may write only their selected spec's entry in `gan-pins`,
after their existing work. Their existing output and exit code are preserved;
a refresh failure adds exactly one `WARNING:` line. `pins-refresh` may write
only `gan-pins`; `symbols-index` writes only `gan-symbols`; `fsdag-index` writes
only `gan-fsdag`, through `watcher/chunk_store.py`.
These cache additions write no other namespace,
file or repository. Existing check result logs retain their established
behavior; tools-scan writes `tools.candidates.json` instead of `tools.json`.

`gan-pins` keys are folder names under `harness/specs`. Each value has UTC
`at`, the repository's `head` commit id, and `files` with the following worked
example (three temporary files containing the bytes `abc`):

```json
{
  "at": "2026-11-30T12:00:00+00:00",
  "head": "0123456789012345678901234567890123456789",
  "files": {
    "spec.md": {"sha256": "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad", "status": "untracked"},
    "intake.md": {"sha256": "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad", "status": "untracked"},
    "tools.json": {"sha256": "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad", "status": "untracked"}
  }
}
```

Hashes are SHA-256 of the exact disk bytes, matching `spec-hashes`. Status is
`committed at HEAD unchanged`, `changed since HEAD` (including staged changes),
or `untracked`; git's normal content filters apply to the status comparison.
A missing file is represented as `{"status": "absent"}` with no `sha256` field
(the existing cache API does not accept null values).
An indexed addition is `changed since HEAD` because it is not yet at HEAD.
`pins(spec)` on the existing read-only `gan-memory` server returns this value
with `namespace`, `spec` and `fallback: false`. On a miss or cache failure it
computes from disk with `fallback: true` and a plain `reason`, without writing
anything. Spec names must identify an existing direct folder under
`harness/specs`. Cache pins are advisory: staged jobs still recompute every
pinned hash themselves before running; no job hash gate uses this cache.

Restart `checks/watch.sh` and reconnect/restart the Overseer's `gan-watcher`
MCP process to load the new `pins-refresh` and `spec-hashes` allowance; restart
its `gan-memory` MCP process to load `pins` and `symbols`. Restart those same
checks and `gan-watcher` processes to queue `symbols-index` from the Overseer.

## File dependency graph

`fsdag-index` uses the same target repo folder allowlist as `symbols-index`.
Use `filter: GAN_ecc` to build the graph for the Overseer. The refresh requires
a current symbol map and a healthy cache. It prints file, link-kind, group,
component, folder and cycle counts, plus chunk count and HTTP body sizes.

In `gan-fsdag`, the repository folder name owns the manifest and its
digest-named chunks. Each file stores typed incoming and outgoing links with
the source `path:line`, unresolved outgoing references with their reason,
and its group ID, cycle flag and component ID. A folder entry lists its
direct files and their components. It can be loaded with its referenced
dependency-first groups and component memberships without scanning the
whole map. The owner holds both code hashes, the symbol owner hash, disk
input hash, file and link counts, cycle members and UTC build time.

`gan-memory` reads this graph with `fsdag(folder, file?)`. Paths use
repo-relative forward slashes. An empty folder selects the root. A folder
reply lists file group, cycle, component and link counts. A file reply
contains its full record. Follow `next_offset` and join the JSON content
pages, checking that their `sha` values agree. Use `if_sha` on repeat calls.
The reader reports stale or missing inputs explicitly. The tool becomes
available when gan-memory next restarts.

## Codebase symbol format and lookup

`symbols-index` requires `filter: <target repo folder name>` (for example
`pairs_Tracker`). The folder must exactly identify one existing root in
`steward/coverage.toml`; paths, missing filters, unknown names, and traversal
are refused before any cache access. Requests cannot override the allowed
roots. The check reads the target and writes only its `gan-symbols` entry
through the existing cache HTTP helper. It creates no source, bytecode, index
file, environment, or package installation. Ordinary check result logs retain
their existing behavior. A cache outage makes this new check fail explicitly;
it leaves the source files untouched.

The key is the repo folder name. Format 1 contains `repo`, canonical `root`,
`language` (`python` or `dart`), UTC `at`, `files`, `counts`, `reindexed_files`,
and `deleted_files`. Each file has a SHA-256 of its exact bytes, symbols with
name, kind, inclusive 1-based `first`/`last` span and sanitized signature, and
directed edges of kind `call`, `import`, or `signature_type`. References use
`{"file": "...", "name": "..."}`; unresolved/external targets are the string
`"unknown"`, never a name-based guess. Imports retain module/name text even
when they do not name a local declaration. Calls use the conservative adapter
reference semantics (including constructor/executable references in Dart).

Worked example from the existing Python edit fixture (metadata abbreviated):

```json
{
  "format": 1,
  "repo": "fixture",
  "language": "python",
  "files": {
    "src/pricing/cart.py": {
      "sha256": "<sha256 of exact file bytes>",
      "symbols": [{"name": "cart_total", "kind": "function", "first": 5,
        "last": 6, "signature": "def cart_total(amount: Amount) -> Amount"}],
      "edges": [{"kind": "call", "source": {"file": "src/pricing/cart.py", "name": "cart_total"},
        "target": {"file": "src/pricing/price.py", "name": "price"}, "line": 6}]
    }
  },
  "counts": {"reindexed": 1, "reused": 3, "deleted": 0},
  "reindexed_files": ["src/pricing/price.py"],
  "deleted_files": []
}
```

The writer uses the existing signed Python/Dart adapters' `seams` command
with a planning-map option and their shared slice/declaration/connection
implementation. Existing slice/seams responses are unchanged. Python retains
literal-free JSON syntax facts in `files[*].syntax`: unchanged hashes reuse
these without parsing source again. Only changed files are parsed. Both
languages resolve references across the current declaration set again so
deleted or rebound exports cannot preserve false edges. Dart's analyzer may
resolve dependency units to identify references; only changed file hashes
materialize new symbol records, while unchanged symbol records are reused.
No-op indexes reuse every file, and deleted file records are dropped. Tests,
generated environments and unsigned TypeScript/Rust sources are excluded by
the adapters' source policy; planning also prunes hidden environments and
`run` artifacts without changing runtime adapter defaults. A repo with `pubspec.yaml` uses Dart;
other allowed repos use Python (other source extensions are not indexed).

`symbols(repo, query)` is on the existing read-only `gan-memory` server:

- `symbols("fixture", "price")` returns matching `definitions`, direct
  `callers`, `callees`, and relevant `edges`. A short name can return multiple
  qualified definitions; it never chooses one by guessing.
- `symbols("fixture", {"changes": [{"file": "src/pricing/price.py",
  "first": 9, "last": 9}]})` returns definitions whose cached spans overlap
  the inclusive ranges and `affected_symbols` containing them plus their
  direct callers. Coordinates refer to the indexed source version.

Successful reads include the snapshot's `at` and `fallback: false`. If the
cache is unavailable or the repo is not indexed, the reader returns
`fallback: true`, a plain `reason`, the authoritative source `root` and a
`source_files` inventory read from disk, with empty
lookup results. Unlike the hash/harness readers, S3 expressly forbids this
reader from indexing on a miss: inspect the files or queue `symbols-index`.
It never writes or quietly builds a graph. Cached maps may be stale and are
only for planning. Edit mode's fresh slice gate remains the runtime authority;
no run-loop component reads `gan-symbols`.

## Gated commits and pushes (Andrew, 2026-11-12)

"unblock commits through a gate that instills the watcher as the pusher";
pushes only when a request says so.

    job: commit
    file: harness/tandem.py          (one line per file)
    file: harness/test_tandem.py
    message: <subject>
    body: <one line, optional>
    after: <a check run folder, e.g. t1-drill-rounds-20261112-130000>   (one or more)
    push: yes                        (optional; otherwise no push)

It commits only the listed files, as WeedenAndrew, and only when every
`after` run is a test suite that exited 0 **and started after the newest change
to every listed file** (so the checks ran on exactly what is committed), nothing
else is staged, and no listed text file holds invisible or bidi-control
characters (zero-width spaces, U+202A-202E and the like; a BOM at the start of
a file is allowed). Attribution trailers (Co-Authored-By, Claude-Session,
"Generated with", the robot emoji) and invisible characters are removed from
the message.

    job: push                        main to its upstream; plain push, never forced

    job: rewrite-trailers
    confirm: rewrite unpushed history

removes attribution trailers from the commits not yet pushed. Every unpushed
commit gets a new hash; `hashes.txt` in its run folder lists old -> new. Refused
while tracked files have changes. The old commits stay reachable as
`refs/original/refs/heads/main`.

Not handled: watermarks in images or other media.

## What it will never do

Run anything written in a request (the job name only picks a command from the
table; the filter must be letters, digits, underscores and spaces, passed as
one argument; file paths are checked and passed after `--`). Merge, check out,
force-push, delete or deploy. The only writes to git are the gated jobs above.

## Start it (Andrew, from PowerShell, then leave the window open)

    cd C:\Users\andre\Desktop\projects\GAN_ecc
    & "C:\Program Files\Git\bin\bash.exe" checks/watch.sh

## restart-cache, restart-vm

Andrew 2026-12-02 3:36 PM. The Overseer may queue these (no filter). They run `watcher\restart-services.cmd cache|vm` (`watcher/restart_services.py`): the cache is stopped (its "Andrew research cache" window, `taskkill /T`), started as `start-gan.cmd` does, then re-warmed by `sync_overseer_harness.py --sweep`; the VM is `wsl --terminate gan-lab` then `linux_vm_mcp.py --check`, never `wsl --shutdown`. Both refuse (exit 2) while any job or other lane is running and within 10 minutes of the last restart of the same target. Log: `watcher/state/restart-services.log`.
