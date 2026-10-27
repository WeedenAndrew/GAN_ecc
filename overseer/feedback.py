#!/usr/bin/env python3
"""feedback.py — what the overseer may see of a stopped spec, and nothing more (Overseer, DoD box 2).

    python overseer/feedback.py <spec folder>

Prints, as JSON, one entry per failing check: its name, its exception type and the
message its author wrote, if any. That is exactly what the builder is given
(harness/ratchet.py builder_feedback, harness/AGENTS.md's information budget).
This script reads the round's test file and report to work that out; the
overseer runs it and reads only what it prints, so the overseer itself never
opens a test.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

GAN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(GAN / "harness"))
import ratchet  # noqa: E402


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: feedback.py <spec folder>", file=sys.stderr)
        return 2
    spec = Path(argv[0])
    run = spec / "run"
    report, tests = run / "report.xml", run / "tests" / "test_feature.py"
    if not report.is_file() or not tests.is_file():
        print(f"no finished round in {run}", file=sys.stderr)
        return 2
    results = ratchet.outcomes(str(report), str(spec / "spec.md"))
    fb = ratchet.builder_feedback(results, tests.read_text(encoding="utf-8"))
    print(json.dumps([{"name": f["name"], "type": f["type"], "message": f["message"]} for f in fb]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
