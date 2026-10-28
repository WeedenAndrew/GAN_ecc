#!/usr/bin/env python3
"""wrong_tests.py — Wrong-Tests box 4: why are wrong tests written? Measured, not argued.

    & "C:\\Program Files\\Git\\bin\\bash.exe" harness/overhead/wrong_tests.sh            (the real runs)
    & "C:\\Program Files\\Git\\bin\\bash.exe" harness/overhead/wrong_tests.sh --dry-run  (the plan, no calls)

The same two specs, five runs each, with the lean tester ticket and with the
plain baseline, at the same effort (TESTER_EFFORT, medium unless set). Each run
is one rounds.sh run that stops at round 1's sign-off (it is answered `n`): round
1 is the tester's own work, written before any feedback, so it is the fair thing
to compare. Its second readings run first, so every wrong test that round 1 can
catch is caught and recorded (rounds.json `wrong_tests`, box 3).

Lean and baseline alternate run by run, so a slow hour or a CLI change falls on
both. After each run its rounds.json is copied and the table rewritten, so a run
that dies loses only itself. The table only counts; no conclusion is written,
and whatever it shows is saved (Wrong-Tests DoD box 4).

WT_ROUNDS overrides the command that runs one spec (the drill uses a stub loop).
"""
from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
HARNESS = HERE.parent
SPECS = ["prompt-compression-experiment", "iaa-margin"]   # the two specs the lean ticket was found on
TICKETS = {"lean": "1", "baseline": "0"}                   # GAN_LEAN for each
HOWS = ("test-file error", "second reading", "invented name", "Andrew")


def rounds_cmd(spec_dir: Path) -> list[str]:
    given = os.environ.get("WT_ROUNDS")
    if given:
        return shlex.split(given) + [str(spec_dir)]
    # Forward slashes: rounds.sh finds its own folder with `dirname`, which does not split on `\`
    # (a Windows path would leave it in the wrong folder, without models.sh).
    return [os.environ.get("GAN_BASH", "bash"), (HARNESS / "rounds.sh").as_posix(), Path(spec_dir).as_posix(),
            "--allow-prior-tests"]


def run_env(ticket: str) -> dict:
    env = dict(os.environ, GAN_LEAN=TICKETS[ticket], TESTER_EFFORT=os.environ.get("TESTER_EFFORT", "medium"))
    if not os.environ.get("WT_ROUNDS"):
        # A given command would bypass the ticket (rounds.sh): both sides must get their own.
        env.pop("GAN_TESTER_CMD", None)
        env.pop("GAN_BUILDER_CMD", None)
    return env


def numbers(rows: list[dict], role: str) -> dict:
    """What the agents' own CLIs reported, summed per key, for one role. Numbers only."""
    total: dict = {}
    for r in rows:
        if r.get("role") != role or not isinstance(r.get("reported"), dict):
            continue
        for k, v in r["reported"].items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                total[k] = round(total.get(k, 0) + v, 6)
    return total


def row_of(spec: str, ticket: str, n: int, rc: int, seconds: float, rj: dict | None) -> dict:
    row = {"spec": spec, "ticket": ticket, "run": n, "exit": rc, "seconds": round(seconds)}
    if rj is None:
        row["verdict"] = "NO RECORD"
        return row
    first = (rj.get("rounds") or [{}])[0]
    graded = first.get("first_grading", first)
    wrong = rj.get("wrong_tests") or []
    row.update(verdict=rj.get("verdict", ""), round1_passed=graded.get("passed"), round1_total=graded.get("total"),
               wrong=len(wrong), by_how={h: sum(w.get("how") == h for w in wrong) for h in HOWS},
               wrong_names=[w.get("name") for w in wrong], tester_effort=sorted({w.get("effort") for w in wrong}),
               second_reading=first.get("second_reading"),
               tester_reported=numbers(rj.get("ledger") or [], "tester"),
               builder_reported=numbers(rj.get("ledger") or [], "builder"))
    return row


def table(rows: list[dict]) -> str:
    lines = ["spec                             ticket    runs  round1-pass  wrong  test-file  reading  invented  per-run",
             "-" * 108]
    for spec in sorted({r["spec"] for r in rows}):
        for ticket in TICKETS:
            rs = [r for r in rows if r["spec"] == spec and r["ticket"] == ticket and r.get("verdict") != "NO RECORD"]
            lost = sum(1 for r in rows if r["spec"] == spec and r["ticket"] == ticket and r.get("verdict") == "NO RECORD")
            if not rs and not lost:
                continue
            wrong = sum(r["wrong"] for r in rs)
            passed = sum(1 for r in rs if r.get("round1_passed") == r.get("round1_total"))
            how = {h: sum(r["by_how"][h] for r in rs) for h in HOWS}
            per = f"{wrong / len(rs):.2f}" if rs else "-"
            lines.append(f"{spec:<32} {ticket:<9} {len(rs):>4}  {passed:>11}  {wrong:>5}  {how['test-file error']:>9}  "
                         f"{how['second reading']:>7}  {how['invented name']:>8}  {per:>7}"
                         + (f"   ({lost} run(s) left no record)" if lost else ""))
    lines += ["", "round1-pass: runs whose round 1 passed before any second reading. wrong: wrong tests caught in",
              "round 1, by how (rounds.json wrong_tests). Counts only; read the rows in results.json."]
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--specs", nargs="+", default=SPECS)
    ap.add_argument("--specs-dir", default=str(HARNESS / "specs"))
    ap.add_argument("--out", default="")
    ap.add_argument("--dry-run", action="store_true", help="print the plan; call nothing")
    a = ap.parse_args(argv)
    specs_dir = Path(a.specs_dir)
    plan = [(spec, ticket, n) for spec in a.specs for n in range(1, a.runs + 1) for ticket in TICKETS]
    for spec in a.specs:
        if not (specs_dir / spec / "spec.md").is_file():
            print(f"no spec at {specs_dir / spec / 'spec.md'}", file=sys.stderr)
            return 2
    print(f"   {len(plan)} runs: {', '.join(a.specs)} x {a.runs} x lean/baseline, tester effort "
          f"{os.environ.get('TESTER_EFFORT', 'medium')}, each stopped at round 1's sign-off")
    if a.dry_run:
        for spec, ticket, n in plan:
            print(f"   {spec} run {n} {ticket}: GAN_LEAN={TICKETS[ticket]} {' '.join(rounds_cmd(specs_dir / spec))}")
        return 0
    out = Path(a.out) if a.out else HARNESS / "evidence" / f"wrong-tests-measure-{time.strftime('%Y%m%d-%H%M%S')}"
    out.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    for spec, ticket, n in plan:
        spec_dir = specs_dir / spec
        print(f"\n== {spec} run {n} of {a.runs}, {ticket} ==", flush=True)
        rj_path = spec_dir / "run" / "rounds.json"
        rj_path.unlink(missing_ok=True)                  # a record left from before is never this run's
        t0 = time.time()
        try:
            p = subprocess.run(rounds_cmd(spec_dir), input="n\n", text=True, env=run_env(ticket), timeout=3600)
            rc = p.returncode
        except subprocess.TimeoutExpired:
            rc = -1
        rj = None
        if rj_path.is_file():
            rj = json.loads(rj_path.read_text(encoding="utf-8"))
            shutil.copy(rj_path, out / f"{spec}-{ticket}-{n}.rounds.json")
        rows.append(row_of(spec, ticket, n, rc, time.time() - t0, rj))
        (out / "results.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
        (out / "table.txt").write_text(table(rows) + "\n", encoding="utf-8")
    print("\n" + table(rows))
    print(f"\n   saved: {out / 'results.json'} and {out / 'table.txt'}")
    return 0 if all(r.get("verdict") != "NO RECORD" for r in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
