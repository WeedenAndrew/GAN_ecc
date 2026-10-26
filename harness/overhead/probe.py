#!/usr/bin/env python3
"""probe.py — CLI-Overhead: how much of each agent's input is its CLI's own setup,
and which real flags cut it without making the work worse.

    & "C:\\Program Files\\Git\\bin\\bash.exe" harness/overhead/probe.sh harness/specs/<name> \\
        --known-tests <test file that passes> --known-impl <module that passes> [--repeat 2]

Isolated from the loop: it changes no agent command, saves no state, and
writes no test or code text to disk outside a temporary grading folder.
probe.sh sets things up exactly as rounds.sh does, so the BASELINE is the
loop's own command (GAN_TESTER_CMD / GAN_BUILDER_CMD, unchanged).

Each variant in variants.toml adds real flags to that baseline, right after
the CLI's subcommand (`claude -p`, `codex exec`). For every variant and
repeat, the same real round-1 prompt (rounds.py's own tests_prompt or
build_prompt) goes to the CLI in an empty folder, with the loop's cleaned
environment, as call_agent does. Then:

  - tokens: the CLI's own report (ledger.unwrap), input (all), cached, output;
  - work:   a tester variant's tests run against --known-impl, a builder
            variant's code against --known-tests; passed / total;
  - trust:  any command the agent ran is listed. A builder that ran commands
            may have read the known tests from disk, so its pass count is
            marked "not trusted".

Rows are numbers only. Output: <out>/results.json and <out>/table.txt.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
HARNESS = HERE.parent
sys.path.insert(0, str(HARNESS))
import ledger  # noqa: E402
import ratchet  # noqa: E402
import rounds  # noqa: E402
import sealed  # noqa: E402

MARKERS = {"tester": " -p ", "builder": " exec "}      # where a variant's flags go, after the subcommand


def with_flags(base: str, role: str, extra: str) -> str:
    """The baseline command with `extra` added after its subcommand."""
    if not extra:
        return base
    extra = extra.replace("{OVERHEAD}", HERE.as_posix())
    m = MARKERS[role]
    if m not in base:
        raise SystemExit(f"cannot place a {role} variant: the baseline has no '{m.strip()}' ({base[:80]}...)")
    return base.replace(m, f"{m}{extra} ", 1)


def apply(base: str, role: str, cuts: list[dict]) -> str:
    """The baseline command with several cuts applied: each cut's `replace`
    ([old, new], which must be in the command: `--effort medium` -> `--effort low`,
    rather than a second --effort, so which one the CLI uses is not in doubt),
    then all their `extra` flags after the subcommand."""
    for c in cuts:
        if c.get("replace"):
            old, new = c["replace"]
            if old not in base:
                raise SystemExit(f"cut {c['name']}: the {role} command has no '{old}' to replace")
            base = base.replace(old, new, 1)
    return with_flags(base, role, " ".join(c["extra"] for c in cuts if c.get("extra")))


def load_variants(path: Path) -> list[dict]:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    out = [{"name": "baseline", "role": r, "extra": "", "source": "the loop's own command (rounds.sh)"}
           for r in ("tester", "builder")]
    for v in data.get("variant", []):
        if v.get("role") not in MARKERS or not v.get("name") or not (v.get("extra") or v.get("replace")):
            raise SystemExit(f"a variant needs role (tester|builder), name, and extra or replace: {v}")
        v.setdefault("extra", "")
        if not v.get("source"):
            raise SystemExit(f"variant {v['name']}: record the --help line it came from (source = ...)")
        out.append(v)
    return out


def run_cli(cmd: str, prompt: str) -> subprocess.CompletedProcess:
    box = tempfile.mkdtemp(prefix="gan-probe-")
    try:
        return subprocess.run([os.environ.get("GAN_BASH", "bash"), "-c", cmd], input=prompt, cwd=box,
                              env=sealed.agent_env(), capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=1800)
    finally:
        shutil.rmtree(box, ignore_errors=True)


def grade(tests: str, impl: str) -> dict:
    """pytest on one tests file and one module, in a temporary folder that is
    removed afterwards. -> passed, total (collected), errors."""
    d = Path(tempfile.mkdtemp(prefix="gan-probe-grade-"))
    try:
        (d / "feature.py").write_text(impl, encoding="utf-8")
        (d / "test_feature.py").write_text(tests, encoding="utf-8")
        p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--junitxml",
                            str(d / "report.xml"), "test_feature.py"], cwd=d, capture_output=True, text=True,
                           timeout=600, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        if not (d / "report.xml").is_file():
            return {"passed": 0, "total": 0, "note": f"pytest wrote no report (exit {p.returncode})"}
        suite = ET.parse(d / "report.xml").getroot()
        suite = suite if suite.tag == "testsuite" else suite.find("testsuite")
        total = int(suite.get("tests", 0))
        bad = sum(int(suite.get(k, 0)) for k in ("failures", "errors", "skipped"))
        return {"passed": total - bad, "total": total, "note": "" if total else "no tests collected"}
    finally:
        shutil.rmtree(d, ignore_errors=True)


def probe_one(v: dict, prompt: str, known_tests: str, known_impl: str) -> dict:
    base = os.environ["GAN_TESTER_CMD" if v["role"] == "tester" else "GAN_BUILDER_CMD"]
    p = run_cli(apply(base, v["role"], [v]), prompt)
    text, usage = ledger.unwrap(p.stdout)
    code = rounds.strip_fences(text) if text.strip() else ""
    rin, cached = ledger.agent_input(usage or {})
    actions = []
    if v["role"] == "builder":
        for a in ratchet.codex_actions(p.stderr) + ledger.codex_json_actions(p.stdout):
            if a not in actions:
                actions.append(a)
    row = {"variant": v["name"], "role": v["role"], "exit": p.returncode,
           "input_all": rin, "cached": cached, "output": (usage or {}).get("output_tokens"),
           "cost_usd": (usage or {}).get("total_cost_usd"), "reported": usage or "not reported",
           "answer_chars": len(code), "answer_sha256": hashlib.sha256(code.encode()).hexdigest()[:16],
           "actions": actions}
    if p.returncode != 0 or not code:
        row.update(passed=0, total=0, grade_note=f"no usable answer (exit {p.returncode})",
                   err_tail=(p.stderr or "")[-300:])
        return row
    g = grade(code, known_impl) if v["role"] == "tester" else grade(known_tests, code)
    row.update(passed=g["passed"], total=g["total"], grade_note=g["note"])
    if v["role"] == "builder" and actions:
        row["grade_note"] = "not trusted: the builder ran commands and may have read the known tests"
    return row


def table(rows: list[dict]) -> str:
    head = (f"{'role':<8} {'variant':<26} {'rep':>3} {'input (all)':>11} {'cached':>8} {'output':>7} "
            f"{'cost $':>7} {'passed':>11}  note")
    lines = [head, "-" * len(head)]
    for r in rows:
        cost = f"{r['cost_usd']:.3f}" if isinstance(r.get("cost_usd"), (int, float)) else "-"
        lines.append(f"{r['role']:<8} {r['variant']:<26} {r['rep']:>3} {r['input_all'] if r['input_all'] is not None else '-':>11} "
                     f"{r['cached'] if r['cached'] is not None else '-':>8} {r['output'] if r['output'] is not None else '-':>7} "
                     f"{cost:>7} {str(r['passed']) + '/' + str(r['total']):>11}  {r.get('grade_note', '')}"
                     + (f" ({len(r['actions'])} command(s))" if r["actions"] else ""))
    # per variant: the mean against its role's baseline
    lines += ["", "mean per variant, against its role's baseline:"]
    by: dict[tuple[str, str], list[dict]] = {}
    for r in rows:
        by.setdefault((r["role"], r["variant"]), []).append(r)
    for (role, name), rs in by.items():
        base = by.get((role, "baseline"), [])
        def mean(xs, k):
            vals = [x[k] for x in xs if isinstance(x.get(k), (int, float))]
            return sum(vals) / len(vals) if vals else None
        mi, bi = mean(rs, "input_all"), mean(base, "input_all")
        diff = f"{mi - bi:+,.0f} input ({(mi - bi) / bi:+.0%})" if mi is not None and bi else "-"
        lines.append(f"  {role:<8} {name:<26} input {mi if mi is None else round(mi):>8}  {diff:<26} "
                     f"passed {', '.join(f'{x['passed']}/{x['total']}' for x in rs)}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec_dir", type=Path)
    ap.add_argument("--known-tests", type=Path, required=True)
    ap.add_argument("--known-impl", type=Path, required=True)
    ap.add_argument("--variants", type=Path, default=HERE / "variants.toml")
    ap.add_argument("--repeat", type=int, default=2)
    ap.add_argument("--only", choices=["tester", "builder"], help="probe one side only")
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args(argv)
    for var in ("GAN_TESTER_CMD", "GAN_BUILDER_CMD"):
        if not os.environ.get(var):
            print(f"{var} is not set; run harness/overhead/probe.sh, which sets it", file=sys.stderr)
            return 2
    spec = (a.spec_dir / "spec.md").resolve()
    spec_text = spec.read_text(encoding="utf-8")
    house = subprocess.run([sys.executable, str(HARNESS / "ifc_check.py"), "--spec", str(spec), "--house-rules"],
                           capture_output=True, text=True, encoding="utf-8").stdout.strip()
    known_tests = a.known_tests.read_text(encoding="utf-8")
    known_impl = a.known_impl.read_text(encoding="utf-8")
    sanity = grade(known_tests, known_impl)
    if not sanity["total"] or sanity["passed"] != sanity["total"]:
        print(f"the known pair does not pass on its own ({sanity['passed']}/{sanity['total']}): "
              f"it cannot grade anything", file=sys.stderr)
        return 2
    variants = [v for v in load_variants(a.variants) if not a.only or v["role"] == a.only]
    prompts = {"tester": rounds.tests_prompt(house, spec_text), "builder": rounds.build_prompt(house, spec_text)}
    out = a.out or (HARNESS / "evidence" / f"cli-overhead-{dt.datetime.now():%Y%m%d-%H%M%S}")
    out.mkdir(parents=True, exist_ok=True)
    print(f"   known pair: {sanity['passed']}/{sanity['total']} passing; {len(variants)} variant(s) x {a.repeat}",
          flush=True)
    rows = []
    for rep in range(1, a.repeat + 1):          # repeats outermost: no variant always runs on a warm cache
        for v in variants:
            r = probe_one(v, prompts[v["role"]], known_tests, known_impl)
            r["rep"] = rep
            rows.append(r)
            print(f"   {v['role']:<8} {v['name']:<26} rep {rep}: input {r['input_all']}, cached {r['cached']}, "
                  f"output {r['output']}, passed {r['passed']}/{r['total']} {r.get('grade_note', '')}", flush=True)
    meta = {"spec": str(spec), "prompt_tokens_o200k": {k: (ledger.counter() or (lambda s: None))(p)
                                                       for k, p in prompts.items()},
            "known_pair": sanity, "variants": variants,
            "baseline": {"tester": os.environ["GAN_TESTER_CMD"], "builder": os.environ["GAN_BUILDER_CMD"]}}
    (out / "results.json").write_text(json.dumps({"meta": meta, "rows": rows}, indent=2) + "\n", encoding="utf-8")
    (out / "table.txt").write_text(table(rows) + "\n", encoding="utf-8")
    print("\n" + table(rows), flush=True)
    print(f"\n   saved: {out / 'results.json'}\n          {out / 'table.txt'}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
