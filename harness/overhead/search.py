#!/usr/bin/env python3
"""search.py — Lottery-Ticket: the smallest CLI setup whose work matches the baseline's.

    & "C:\\Program Files\\Git\\bin\\bash.exe" harness/overhead/search.sh harness/specs/<name> \\
        --known-tests <file> --known-impl <file> [--order-from <probe results.json>]

Like the lottery ticket method (Frankle & Carbin, 2019): start from the whole
setup, prune one piece at a time, keep a cut only while the result still
matches the original, and stop when no cut passes. The pieces are the
single-flag variants in variants.toml (each removes part of the CLI's own
setup). "Matches" is measured, not assumed:

  tester   its tests' MUTATION SCORE (mutate.py): planted bugs in the known-good
           code, caught out of planted. The tolerance is the baseline's own
           run-to-run spread (max - min over its runs), unless --tolerance
           is given.
  builder  its code must pass the known tests and every tester answer's
           tests (each suite's wrong tests left out first).

A cut is also rejected if it makes the call cost more (where the CLI reports
cost): `--tools ''` alone cut Claude's input 61% but raised its cost 27%
(evidence/cli-overhead-20261025), and a cut that costs more is not a saving.

Order: most expensive first, by each cut's input saving in an earlier probe
(--order-from), else the order in variants.toml.

Every answer is kept in <out>/answers/, and <out> is named
`evidence/<spec>-ticket-<stamp>`, which the loop's prior-tests check already
matches (ratchet.prior_tests): the loop refuses that spec until the answers
are moved off the machine. Numbers go to <out>/results.json and table.txt.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
HARNESS = HERE.parent
sys.path[:0] = [str(HERE), str(HARNESS)]
import ledger  # noqa: E402
import mutate  # noqa: E402
import probe  # noqa: E402
import ratchet  # noqa: E402
import rounds  # noqa: E402
import tickets  # noqa: E402


def say(text: str) -> None:
    print("   " + text, flush=True)


def cuts(variants_file: Path, role: str, order_from: Path | None) -> list[dict]:
    """The single-flag variants for `role`, most expensive first."""
    vs = [v for v in probe.load_variants(variants_file) if v["role"] == role and v["name"] != "baseline"
          and "together" not in v.get("source", "") and v["name"] != "all-three-lean"]
    if order_from and order_from.is_file():
        rows = json.loads(order_from.read_text(encoding="utf-8"))["rows"]
        def mean_input(name):
            xs = [r["input_all"] for r in rows if r["role"] == role and r["variant"] == name
                  and isinstance(r.get("input_all"), int)]
            return sum(xs) / len(xs) if xs else float("inf")
        vs.sort(key=lambda v: mean_input(v["name"]))          # lowest input = biggest cut first
    return vs


def call(role: str, cuts_: list[dict], prompt: str) -> dict:
    base = os.environ["GAN_TESTER_CMD" if role == "tester" else "GAN_BUILDER_CMD"]
    p = probe.run_cli(probe.apply(base, role, cuts_), prompt)
    text, usage = ledger.unwrap(p.stdout)
    code = rounds.strip_fences(text) if text.strip() else ""
    rin, cached = ledger.agent_input(usage or {})
    actions = []
    if role == "builder":
        for a in ratchet.codex_actions(p.stderr) + ledger.codex_json_actions(p.stdout):
            if a not in actions:
                actions.append(a)
    return {"exit": p.returncode, "code": code, "input_all": rin, "cached": cached,
            "output": (usage or {}).get("output_tokens"), "cost_usd": (usage or {}).get("total_cost_usd"),
            "reported": usage or {}, "actions": actions}


def mean(xs):
    xs = [x for x in xs if isinstance(x, (int, float))]
    return sum(xs) / len(xs) if xs else None


def answer_dirs(folder: Path, role: str) -> list[tuple[str, int, Path]]:
    """Saved answers in a search folder: answers/<role>-<config>-<rep>/ -> (config, rep, file)."""
    out = []
    name = "test_feature.py" if role == "tester" else "feature.py"
    for d in sorted((folder / "answers").glob(f"{role}-*")):
        config, _, rep = d.name[len(role) + 1:].rpartition("-")
        if rep.isdigit() and (d / name).is_file():
            out.append((config, int(rep), d / name))
    return out


class Search:
    def __init__(self, a, prompts, known_tests, known_impl, out: Path):
        self.a, self.prompts, self.known_tests, self.known_impl, self.out = a, prompts, known_tests, known_impl, out
        self.mutants = mutate.mutants(known_impl, limit=a.mutants)
        self.rows: list[dict] = []
        self.suites: dict[str, str] = {"known": known_tests}       # every tester answer, for the builder's check
        self.kill_table: dict[str, list[bool]] = {}
        self.known_kills: list[bool] | None = None
        self.loaded: list[dict] = []
        self.stopped = ""

    def plant(self):
        if self.known_kills is None:
            say(f"planting bugs: {len(self.mutants)} mutants of the known-good code")
            self.known_kills = mutate.kills(self.known_tests, self.known_impl, [m["source"] for m in self.mutants])["kills"]

    def save(self, role: str, config: str, rep: int, code: str) -> str:
        d = self.out / "answers" / f"{role}-{config}-{rep}"
        d.mkdir(parents=True, exist_ok=True)
        name = "test_feature.py" if role == "tester" else "feature.py"
        (d / name).write_text(code, encoding="utf-8")
        return str((d / name).relative_to(self.out))

    def load(self, folder: Path) -> None:
        """Earlier tester answers, saved by an earlier search, as suites (no new
        call). They are mutation-scored only if the tester search runs
        (score_loaded). Their costs come from that search's results.json."""
        costs = {}
        rj = folder / "results.json"
        if rj.is_file():
            for r in json.loads(rj.read_text(encoding="utf-8")).get("rows", []):
                if r.get("role") == "tester" and not r.get("warmup"):   # a builder row shares the names
                    costs[(r.get("config"), r.get("rep"))] = r
        for config, rep, f in answer_dirs(folder, "tester"):
            code = f.read_text(encoding="utf-8")
            key = f"{folder.name}:{config}#{rep}"
            self.suites[key] = code
            prev = costs.get((config, rep), {})
            self.loaded.append({"role": "tester", "config": config, "rep": rep, "key": key, "loaded_from": folder.name,
                                "cost_usd": prev.get("cost_usd"), "input_all": prev.get("input_all"),
                                "output": prev.get("output"), "scored": False})
            say(f"loaded  {key}")

    def score_loaded(self) -> None:
        """Mutation-score the loaded answers: only the tester search needs it."""
        self.plant()
        for row in self.loaded:
            if row["scored"]:
                continue
            k = mutate.kills(self.suites[row["key"]], self.known_impl, [m["source"] for m in self.mutants])
            self.kill_table[row["key"]] = k["kills"]
            row.update(scored=True, usable=k["tests"] - k["wrong_tests"] > 0, tests=k["tests"],
                       wrong_tests=k["wrong_tests"], killed=sum(k["kills"]))
            say(f"scored  {row['key']:<60} bugs caught {row['killed']}/{len(self.mutants)}, "
                f"wrong tests {row['wrong_tests']}")

    def run_config(self, role: str, config: str, cuts_: list[dict], reps: int, warmup: int = 0) -> list[dict]:
        """`warmup` calls first, recorded but not judged: a new setup's first call
        pays to write its prefix into the CLI's cache, which every later call
        (and the baseline, all day) reads back cheaply."""
        out = []
        for n in range(1, warmup + reps + 1):
            warm = n <= warmup
            rep = n - warmup
            r = call(role, cuts_, self.prompts[role])
            row = {k: v for k, v in r.items() if k != "code"}
            label = f"warmup{n}" if warm else str(rep)
            row.update(role=role, config=config, rep=rep if not warm else 0, warmup=warm,
                       key=f"{config}#{label}",
                       answer=self.save(role, config, rep if not warm else 0, r["code"]) if r["code"] and not warm else "")
            if warm:
                row["note"] = "warm-up: not judged"
            elif r["exit"] != 0 or not r["code"]:
                row.update(usable=False, note=f"no usable answer (exit {r['exit']})")
            elif role == "tester":
                k = mutate.kills(r["code"], self.known_impl, [m["source"] for m in self.mutants])
                self.kill_table[row["key"]] = k["kills"]
                self.suites[row["key"]] = r["code"]
                row.update(usable=k["tests"] - k["wrong_tests"] > 0, tests=k["tests"], wrong_tests=k["wrong_tests"],
                           killed=sum(k["kills"]))
            else:
                fails = [name for name, suite in self.suites.items()
                         if not mutate.passes(suite, self.known_impl, [r["code"]])[0]]
                row.update(usable=True, suites=len(self.suites), suites_failed=fails)
                if r["actions"]:
                    row["note"] = "not trusted: the builder ran commands and may have read tests on disk"
            rep_ = r["reported"]
            split = (f", cache write {rep_.get('cache_creation_input_tokens')} read {rep_.get('cache_read_input_tokens')}"
                     if "cache_read_input_tokens" in rep_ else "")
            cost = f", ${r['cost_usd']:.3f}" if isinstance(r["cost_usd"], (int, float)) else ""
            say(f"{role:<7} {config:<44} {label:>7}: input {row['input_all']}{split}, output {row['output']}{cost}"
                + ("" if warm else (f", bugs caught {row.get('killed')}/{len(self.mutants)}, wrong tests {row.get('wrong_tests')}"
                                    if role == "tester" else f", failed {len(row.get('suites_failed', []))} of {row.get('suites')} suites"))
                + (f"  {row['note']}" if row.get("note") else ""))
            self.rows.append(row)
            if not warm:
                out.append(row)
        return out

    def scores(self, rows: list[dict]) -> list[float]:
        """Mutation scores for these tester rows, against every suite seen so far
        (mutants no suite catches are left out of every denominator)."""
        table = dict(self.kill_table)
        table["known"] = self.known_kills
        sc, _ = mutate.score(table)
        return [sc[r["key"]]["score"] for r in rows if r.get("usable")]

    def passes(self, role: str, kept_now, skip: set[str]):
        """Each cut in order; then, while the kept set keeps changing, every cut
        rejected so far is tried again on top of it. Cuts interact: `--tools ''`
        alone costs more, yet on top of other cuts it may not. Stops when a whole
        pass keeps nothing new (the DoD's "it stops when no cut passes")."""
        dropped = set((tickets.load(self.a.tickets).get(role) or {}).get("dropped") or {})
        todo = [c for c in cuts(self.a.variants, role, self.a.order_from)
                if c["name"] not in skip and c["name"] not in dropped]       # Andrew dropped it: never tried
        tried_on: dict[str, tuple] = {}
        while todo:
            changed = False
            for c in list(todo):
                key = tuple(k["name"] for k in kept_now())
                if tried_on.get(c["name"]) == key:
                    continue
                tried_on[c["name"]] = key
                before = len(kept_now())
                yield c
                if len(kept_now()) > before:
                    todo.remove(c); changed = True
            if not changed:
                return

    def start_cuts(self, role: str) -> list[dict]:
        """--start may list both roles' cuts (or name `tickets` for the current
        tickets.toml). Each role takes its own names; a name neither role has is refused."""
        raw = [n for n in (self.a.start or "").split(",") if n]
        if raw == ["tickets"]:
            t = tickets.load(self.a.tickets)
            raw = (t.get("tester", {}).get("cuts", []) + t.get("builder", {}).get("cuts", []))
        by = {c["name"]: c for c in cuts(self.a.variants, role, None)}
        other = {c["name"] for c in cuts(self.a.variants, "builder" if role == "tester" else "tester", None)}
        unknown = [n for n in raw if n not in by and n not in other]
        if unknown:
            raise SystemExit(f"--start names cuts that variants.toml does not have: {unknown}")
        dropped = set((tickets.load(self.a.tickets).get(role) or {}).get("dropped") or {})
        if raw != [] and set(raw) & dropped & set(by):
            raise SystemExit(f"--start names {role} cuts Andrew dropped (tickets.toml): {sorted(set(raw) & dropped)}")
        return [by[n] for n in dict.fromkeys(raw) if n in by]       # a name listed twice counts once

    def tester(self) -> dict:
        self.plant()
        self.score_loaded()
        base = [r for r in self.loaded if r["config"] == "baseline"] if self.a.reuse_baseline else []
        if base:
            say(f"baseline: {len(base)} answers loaded from an earlier search, no new calls")
        else:
            base = self.run_config("tester", "baseline", [], self.a.baseline_reps)
        bs = self.scores(base)
        if len(bs) < 2:
            raise SystemExit("the baseline gave fewer than two usable answers: no noise to measure")
        tol = self.a.tolerance if self.a.tolerance is not None else max(bs) - min(bs)
        ref, ref_cost = mean(bs), mean([r["cost_usd"] for r in base])
        # The wrong-test bar comes from the baseline's whole record, as the score
        # tolerance does: these runs, plus any baseline tester runs in the earlier
        # probe (--order-from), where a wrong test shows as passed < total against
        # the same known-good code. Three clean runs alone set a bar of 0 that the
        # baseline itself does not meet (the probe's baseline wrote one).
        record = [r["wrong_tests"] for r in base if r.get("usable")]
        probe_rows = []
        if self.a.order_from and self.a.order_from.is_file():
            probe_rows = [r for r in json.loads(self.a.order_from.read_text(encoding="utf-8")).get("rows", [])
                          if r.get("role") == "tester" and r.get("variant") == "baseline" and r.get("total")]
            record += [r["total"] - r["passed"] for r in probe_rows]
        max_wrong = self.a.wrong_allowance if self.a.wrong_allowance is not None else max(record)
        say(f"wrong tests in the baseline's record: {record} ({len(probe_rows)} from the probe)"
            + (f"; bar {max_wrong} (given)" if self.a.wrong_allowance is not None else f"; bar {max_wrong}"))
        say(f"baseline mutation scores {[round(x, 3) for x in bs]}: reference {ref:.3f}, tolerance {tol:.3f}"
            + (" (its own spread)" if self.a.tolerance is None else " (given)")
            + f"; wrong tests at most {max_wrong}"
            + (f"; cost ${ref_cost:.3f}" if ref_cost is not None else ""))
        kept, kept_cost, steps = self.start_cuts("tester"), ref_cost, []

        def judge(rows, cost_bar):
            sc = self.scores(rows)
            cost = mean([r["cost_usd"] for r in rows])
            wrong = [r.get("wrong_tests", 0) for r in rows]
            if len(sc) < len(rows):
                return False, "rejected: an unusable answer", sc, cost
            if mean(sc) < ref - tol:
                return False, f"rejected: mutation score {mean(sc):.3f} < {ref - tol:.3f}", sc, cost
            if max(wrong) > max_wrong:
                return False, f"rejected: wrong tests {wrong}, the baseline's most is {max_wrong}", sc, cost
            if cost is not None and cost_bar is not None and cost > cost_bar:
                return False, f"rejected: costs more (${cost:.3f} against ${cost_bar:.3f})", sc, cost
            return True, "kept", sc, cost

        if kept:
            config = "+".join(k["name"] for k in kept)
            rows = self.run_config("tester", config, kept, self.a.reps, self.a.warmup)
            ok, why, sc, cost = judge(rows, ref_cost)
            steps.append({"cut": "(start) " + config, "config": config, "scores": sc, "cost_usd": cost,
                          "input_all": mean([r["input_all"] for r in rows]), "decision": why})
            say(f"start {config}: {why}")
            if not ok:
                self.stopped = f"the --start setup no longer passes against the baseline: {why}"
                return {"reference": ref, "tolerance": tol, "max_wrong_tests": max_wrong, "baseline_cost_usd": ref_cost,
                        "steps": steps, "ticket": [], "ticket_command": "", "stopped": self.stopped,
                        "final_scores": {"baseline": bs}, "unkilled": []}
            kept_cost = cost if cost is not None else kept_cost
        for c in self.passes("tester", lambda: kept, {k["name"] for k in kept}):
            config = "+".join([k["name"] for k in kept] + [c["name"]])
            rows = self.run_config("tester", config, kept + [c], self.a.reps, self.a.warmup)
            ok, why, sc, cost = judge(rows, kept_cost)
            steps.append({"cut": c["name"], "config": config, "scores": sc, "cost_usd": cost,
                          "input_all": mean([r["input_all"] for r in rows]), "decision": why})
            say(f"cut {c['name']}: {why}")
            if ok:
                kept.append(c); kept_cost = cost if cost is not None else kept_cost
        final = {"baseline": self.scores(base)}
        for s in steps:
            final[s["config"]] = self.scores([r for r in self.rows if r["role"] == "tester" and r["config"] == s["config"]
                                              and not r.get("warmup")])
        kept_steps = [x for x in steps if x["decision"] == "kept"]
        return {"reference": ref, "tolerance": tol, "max_wrong_tests": max_wrong, "baseline_cost_usd": ref_cost,
                "ticket_cost_usd": kept_cost, "ticket_scores": kept_steps[-1]["scores"] if kept_steps else bs,
                "steps": steps, "ticket": [k["name"] for k in kept],
                "ticket_command": probe.apply(os.environ["GAN_TESTER_CMD"], "tester", kept),
                "final_scores": final,
                "unkilled": mutate.score({**self.kill_table, "known": self.known_kills})[1]}

    def builder(self) -> dict:
        base = self.run_config("builder", "baseline", [], self.a.baseline_reps)
        if not all(r["usable"] and not r["suites_failed"] for r in base):
            say("note: the builder baseline itself failed a suite; cuts are judged against the same bar")
        kept, steps = self.start_cuts("builder"), []
        ref_in = mean([r["input_all"] for r in base])

        def bad_rows(rows):
            return [r for r in rows if not r["usable"] or r["suites_failed"] or r.get("note", "").startswith("not trusted")]

        if kept:            # the starting ticket is judged too, not taken on trust
            config = "+".join(k["name"] for k in kept)
            rows = self.run_config("builder", config, kept, self.a.reps, self.a.warmup)
            bad = bad_rows(rows)
            why = "kept" if not bad else "rejected: " + "; ".join(
                r.get("note") or f"failed {', '.join(r['suites_failed'])}" for r in bad)
            steps.append({"cut": "(start) " + config, "config": config,
                          "input_all": mean([r["input_all"] for r in rows]), "decision": why})
            say(f"start {config}: {why}")
            if bad:
                self.stopped = f"the --start builder setup no longer passes: {why}"
                return {"baseline_input": ref_in, "ticket_input": None, "steps": steps, "ticket": [],
                        "ticket_command": "", "stopped": self.stopped}
        for c in self.passes("builder", lambda: kept, {k["name"] for k in kept}):
            config = "+".join([k["name"] for k in kept] + [c["name"]])
            rows = self.run_config("builder", config, kept + [c], self.a.reps, self.a.warmup)
            bad = bad_rows(rows)
            ok = not bad
            why = "kept" if ok else "rejected: " + "; ".join(
                r.get("note") or f"failed {', '.join(r['suites_failed'])}" for r in bad)
            steps.append({"cut": c["name"], "config": config, "input_all": mean([r["input_all"] for r in rows]),
                          "decision": why})
            say(f"cut {c['name']}: {why}")
            if ok:
                kept.append(c)
        kept_steps = [x for x in steps if x["decision"] == "kept"]
        return {"baseline_input": ref_in, "ticket_input": kept_steps[-1]["input_all"] if kept_steps else ref_in,
                "steps": steps, "ticket": [k["name"] for k in kept],
                "ticket_command": probe.apply(os.environ["GAN_BUILDER_CMD"], "builder", kept)}

    def regrade_builder(self, folder: Path) -> dict:
        """Earlier builder answers against EVERY suite now loaded (the known tests
        and every tester answer, each suite's wrong tests left out first). No call."""
        answers = answer_dirs(folder, "builder")
        codes = [f.read_text(encoding="utf-8") for _, _, f in answers]
        # one pass per suite over every answer: the suite's wrong tests are found once
        ok = {name: mutate.passes(suite, self.known_impl, codes) for name, suite in self.suites.items()}
        out = []
        for i, (config, rep, _) in enumerate(answers):
            fails = [name for name in self.suites if not ok[name][i]]
            out.append({"config": config, "rep": rep, "suites": len(self.suites), "suites_failed": fails})
            say(f"regrade builder {config:<52} rep {rep}: failed {len(fails)} of {len(self.suites)} suites"
                + (f" ({', '.join(fails)})" if fails else ""))
        return {"folder": folder.name, "answers": out}


def table(result: dict) -> str:
    lines = []
    t = result.get("tester")
    if t:
        lines += [f"TESTER  reference mutation score {t['reference']:.3f}, tolerance {t['tolerance']:.3f}, "
                  f"wrong tests at most {t['max_wrong_tests']}",
                  f"{'cut':<26} {'input (mean)':>12} {'cost $':>7}  scores  decision"]
        for s in t["steps"]:
            cost = f"{s['cost_usd']:.3f}" if isinstance(s["cost_usd"], (int, float)) else "-"
            lines.append(f"{s['cut']:<26} {s['input_all'] if s['input_all'] is None else round(s['input_all']):>12} "
                         f"{cost:>7}  {[round(x, 3) for x in s['scores']]}  {s['decision']}")
        if t.get("stopped"):
            lines += [f"STOPPED: {t['stopped']}", ""]
        lines += [f"winning ticket: {' + '.join(t['ticket']) or '(the baseline: no cut passed)'}",
                  f"  command: {t['ticket_command']}",
                  "final mutation scores (against every suite seen): "
                  + "; ".join(f"{k} {[round(x, 3) for x in v]}" for k, v in t["final_scores"].items()), ""]
    b = result.get("builder")
    if b:
        lines += [f"BUILDER  baseline input (mean) {round(b['baseline_input'] or 0)}",
                  f"{'cut':<26} {'input (mean)':>12}  decision"]
        for s in b["steps"]:
            lines.append(f"{s['cut']:<26} {s['input_all'] if s['input_all'] is None else round(s['input_all']):>12}  {s['decision']}")
        lines += [f"winning ticket: {' + '.join(b['ticket']) or '(the baseline: no cut passed)'}",
                  f"  command: {b['ticket_command']}"]
    g = result.get("regrade_builder")
    if g:
        lines += ["", f"BUILDER ANSWERS REGRADED ({g['folder']}) against every suite loaded:"]
        for x in g["answers"]:
            lines.append(f"  {x['config']:<52} rep {x['rep']}: failed {len(x['suites_failed'])} of {x['suites']}"
                         + (f"  {x['suites_failed']}" if x["suites_failed"] else ""))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec_dir", type=Path)
    ap.add_argument("--known-tests", type=Path, required=True)
    ap.add_argument("--known-impl", type=Path, required=True)
    ap.add_argument("--variants", type=Path, default=HERE / "variants.toml")
    ap.add_argument("--order-from", type=Path, default=None)
    ap.add_argument("--baseline-reps", type=int, default=3)
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument("--tolerance", type=float, default=None, help="default: the baseline's own spread")
    ap.add_argument("--wrong-allowance", type=int, default=None,
                    help="most wrong tests a run may write; default: the most in the baseline's record")
    ap.add_argument("--mutants", type=int, default=80)
    ap.add_argument("--only", choices=["tester", "builder", "none"],
                    help="none: no new calls at all (with --suites-from / --regrade-builder)")
    ap.add_argument("--warmup", type=int, default=0, help="unjudged first calls per new setup (cache warm-up)")
    ap.add_argument("--start", default="", help="comma-separated cuts already kept (an earlier winning ticket)")
    ap.add_argument("--suites-from", type=Path, action="append", default=[],
                    help="an earlier search folder: its saved tester answers are scored and used as suites")
    ap.add_argument("--reuse-baseline", action="store_true",
                    help="use the baseline answers loaded with --suites-from instead of new baseline calls")
    ap.add_argument("--regrade-builder", type=Path, default=None,
                    help="an earlier search folder: grade its saved builder answers against every suite loaded")
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--write-ticket", action="store_true",
                    help="when the search finishes, update overhead/tickets.toml with its ticket(s)")
    ap.add_argument("--tickets", type=Path, default=tickets.TICKETS, help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    for var in ("GAN_TESTER_CMD", "GAN_BUILDER_CMD"):
        if not os.environ.get(var):
            print(f"{var} is not set; run harness/overhead/search.sh, which sets it", file=sys.stderr)
            return 2
    spec_dir = a.spec_dir.resolve()
    spec_text = (spec_dir / "spec.md").read_text(encoding="utf-8")
    house = subprocess.run([sys.executable, str(HARNESS / "ifc_check.py"), "--spec", str(spec_dir / "spec.md"),
                            "--house-rules"], capture_output=True, text=True, encoding="utf-8").stdout.strip()
    known_tests = a.known_tests.read_text(encoding="utf-8")
    known_impl = a.known_impl.read_text(encoding="utf-8")
    sanity = probe.grade(known_tests, known_impl)
    if not sanity["total"] or sanity["passed"] != sanity["total"]:
        print(f"the known pair does not pass on its own ({sanity['passed']}/{sanity['total']})", file=sys.stderr)
        return 2
    out = a.out or (HARNESS / "evidence" / f"{spec_dir.name}-ticket-{dt.datetime.now():%Y%m%d-%H%M%S}")
    if not out.name.startswith(spec_dir.name + "-"):
        print(f"--out must be named {spec_dir.name}-<something>, so the loop's prior-tests check sees the answers",
              file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    prompts = {"tester": rounds.tests_prompt(house, spec_text), "builder": rounds.build_prompt(house, spec_text)}
    s = Search(a, prompts, known_tests, known_impl, out)
    result: dict = {"spec": str(spec_dir), "mutants": [{"id": m["id"], "what": m["what"]} for m in s.mutants],
                    "baseline_commands": {"tester": os.environ["GAN_TESTER_CMD"], "builder": os.environ["GAN_BUILDER_CMD"]}}
    for folder in a.suites_from:
        s.load(folder)
    if a.only in (None, "tester"):
        result["tester"] = s.tester()
    if a.only in (None, "builder"):
        result["builder"] = s.builder()
    if a.regrade_builder:
        result["regrade_builder"] = s.regrade_builder(a.regrade_builder)
    result["loaded"] = s.loaded
    result["rows"] = s.rows
    if a.write_ticket and not s.stopped:
        evidence = out.resolve()
        try:
            evidence = evidence.relative_to(HARNESS.parent.resolve())
        except ValueError:
            pass
        written = {}
        for role in ("tester", "builder"):
            r = result.get(role)
            if not r:
                continue
            if role == "tester":
                why = (f"{spec_dir.name}: cost ${r['ticket_cost_usd']:.3f} against ${r['baseline_cost_usd']:.3f}, "
                       f"mutation scores {[round(x, 3) for x in r['ticket_scores']]} against {r['reference']:.3f}"
                       if r.get("ticket_cost_usd") is not None and r.get("baseline_cost_usd") is not None
                       else f"{spec_dir.name}: see {evidence.as_posix()}")
            else:
                why = (f"{spec_dir.name}: input {round(r['baseline_input'] or 0)} -> {round(r['ticket_input'] or 0)}, "
                       f"every answer passes every suite")
            kept_sets = [x["config"].split("+") for x in r.get("steps", []) if x["decision"] == "kept"]
            entry = tickets.write(role, r["ticket"], tickets.version_of(os.environ.get(f"GAN_{role.upper()}_VERSION", "")),
                                  spec_dir.name, evidence.as_posix(), why, path=a.tickets, kept_sets=kept_sets)
            written[role] = entry
            say(f"ticket written ({a.tickets.name}): {role} = {' + '.join(entry['cuts']) or '(no cut: the plain baseline)'}"
                + ("  (the biggest set every spec passed as a whole)" if len(entry["specs"]) > 1 else ""))
            if entry.get("pending"):
                say(f"pending: {entry['pending']}")
        result["tickets_written"] = written
    (out / "results.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    (out / "table.txt").write_text(table(result) + "\n", encoding="utf-8")
    print("\n" + table(result), flush=True)
    print(f"\n   saved: {out}\n   The answers in {out / 'answers'} are tests and code for this spec: the loop"
          f" refuses {spec_dir.name} until they are moved off this machine.", flush=True)
    return 3 if s.stopped else 0


if __name__ == "__main__":
    raise SystemExit(main())
