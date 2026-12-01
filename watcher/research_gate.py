"""Which research questions the planning-only Overseer may queue: fail-<job>-<n>, after a failure.

Andrew 2026-12-01 12:51 AM: "implement the ability to apply research questions upon failure".
Research itself stays ungated (Andrew 2026-11-26); this only limits the Overseer's planner bridge
(mcp_server.py --planner) to questions about a job that failed:

  - the name is fail-<job>-<n>, n = 1 or 2, so at most two per job, each asked once;
  - <job> has a STOPPED marker, or a spec its job files name has a run/rounds.json verdict that
    is not PASS;
  - the text holds what rounds.py already lets the builder see (the spec, the failure category,
    failing test names, exception types and messages), never a test body or hidden expected
    values: `def test_`, `assert ` and any run's test file content are refused.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import sys

WATCHER = Path(__file__).resolve().parent
REPO = WATCHER.parent
sys.path.insert(0, str(REPO / "harness"))
import tools_affirm  # noqa: E402

NAME = re.compile(r"^fail-(?P<job>[A-Za-z0-9][A-Za-z0-9._-]{0,70})-(?P<n>[12])$")
JOB_TEXT = ("common.md", "CLAUDE-PROMPT.md", "current-prompt.md")
MAX_TEXT = 20_000


def handoffs() -> Path:
    return Path(os.environ.get("HANDOFF_DIR") or REPO / "research" / "handoffs")


def runs() -> Path:
    return Path(os.environ.get("RESEARCH_RUNS") or REPO / "research" / "runs")


def failure(job: str) -> str | None:
    """Why the job counts as failed, or None."""
    folder = handoffs() / job
    if not folder.is_dir():
        return None
    if (folder / "STOPPED").is_file():
        return "STOPPED marker"
    texts = [folder / n for n in JOB_TEXT] + sorted(folder.glob("part-[0-9][0-9].md"))
    specs = set()
    for path in texts:
        if path.is_file():
            specs |= set(re.findall(r"harness/specs/([a-z0-9][a-z0-9-]{0,80})",
                                    path.read_text(encoding="utf-8", errors="replace").replace("\\", "/")))
    for spec in sorted(specs):
        rounds = REPO / "harness" / "specs" / spec / "run" / "rounds.json"
        try:
            verdict = json.loads(rounds.read_text(encoding="utf-8")).get("verdict")
        except (OSError, ValueError):
            continue
        if verdict != "PASS":
            return f"harness/specs/{spec}/run/rounds.json verdict {verdict}"
    return None


def check(name: str, text: str) -> str:
    """Return the failure the question is about; raise ValueError to refuse."""
    m = NAME.match(name or "")
    if not m:
        raise ValueError("the Overseer may queue research only as fail-<job>-<n> (n = 1 or 2) after that job failed")
    job = m.group("job")
    why = failure(job)
    if why is None:
        raise ValueError(f"{job} has no failure: no STOPPED marker and no run whose rounds.json verdict is not PASS")
    if (runs() / "_inbox" / f"{name}.md").exists() or any(runs().glob(f"{name}-[0-9]*")):
        raise ValueError(f"{name} was already asked; at most fail-{job}-1 and fail-{job}-2")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("the question text is empty")
    if len(text) > MAX_TEXT:
        raise ValueError(f"the question is {len(text)} chars; at most {MAX_TEXT}")
    leak = tools_affirm.leaks_tests(text)
    if leak:
        raise ValueError(f"question refused: {leak}. Give the spec, the failure category, failing test "
                         "names and exception messages only")
    return why
