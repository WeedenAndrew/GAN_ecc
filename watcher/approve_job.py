"""Andrew's own approval for a staged handoff job: appends its hash line to approved-jobs.txt.

Run only from approve-job.cmd (or an approve-<job>.cmd) that Andrew double-clicks after reading the
job and pressing Y. Codex jobs (common.md + part-NN.md) are signed with job_sha, Claude Code jobs
(CLAUDE-PROMPT.md) with claude_sha and route:claude. A scheduled job is released by the watcher
when due; pass --now to mark an unscheduled job READY at once.
"""
import datetime
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import universal as u  # noqa: E402

job = sys.argv[1]
now = "--now" in sys.argv[2:]
d = u.H / job
if (d / "CLAUDE-PROMPT.md").is_file():
    sha, route = u.claude_sha(d), " route:claude"
elif (d / "common.md").is_file():
    sha, route = u.job_sha(d), ""
else:
    sys.exit(f"no staged job named {job}")
if u.approval_line(sha):
    print("Already approved:", u.approval_line(sha))
else:
    line = f"{sha}  {job}  {datetime.datetime.now():%Y-%m-%d %H:%M}{route} (Andrew approved with approve-job.cmd)"
    with open(u.APPROVED, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    print("Approved:", line)
if now:
    (d / "READY").touch()
    print("Marked READY: the watcher picks it up within a minute.")
else:
    print("The watcher releases it at its scheduled time (list_schedules shows it).")
