# checks/ — let a chat run GAN_ecc's own checks on this PC

`checks/watch.sh` runs in a Git Bash window on Andrew's PC. Any chat that can
write files in this folder (ChatGPT, Claude) asks for a check by dropping a
request; the watcher runs that check's fixed command here and saves the result.

## For a chat: how to ask

1. Write `checks/runs/_inbox/<name>.part` holding:

       job: <a job name from the table>
       filter: <optional, drill-rounds only: pytest -k words>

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
| test-probe | `harness/overhead/test-probe.sh` |
| overseer | venv pytest `overseer -q` |
| watch-stubs | `research/test/watch-stubs.sh` |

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
