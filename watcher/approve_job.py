"""Andrew's own approval for a prepared Claude Code job: appends its claude_sha line and marks it READY.

Run only from an approve-*.cmd that Andrew double-clicks after reading the job and pressing Y.
"""
import datetime
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import universal as u  # noqa: E402

job = sys.argv[1]
d = u.H / job
if not (d / "CLAUDE-PROMPT.md").is_file():
    sys.exit(f"no Claude Code job named {job}")
sha = u.claude_sha(d)
if u.approval_line(sha):
    print("Already approved:", u.approval_line(sha))
else:
    line = f"{sha}  {job}  {datetime.datetime.now():%Y-%m-%d %H:%M} route:claude (Andrew approved with approve-{job}.cmd)"
    with open(u.APPROVED, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    print("Approved:", line)
(d / "READY").touch()
