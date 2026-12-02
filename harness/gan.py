#!/usr/bin/env python3
"""gan.py — point GAN_ecc at a codebase (Steward-Installed, DoD boxes 3-4).

    harness/gan.sh <target>               1. the steward, BEFORE any spec is written: a plan
    harness/gan.sh <target> --scan        the same, and run the target's tests to find
                                             deprecated calls in its code (minutes, not seconds)
    harness/gan.sh <target> <spec>...     2. ONE run: the plan's fixes, then the specs,
                                             all onto ONE branch gan/<target>-<stamp>
    harness/gan.sh <target> <spec> --resume <branch>
                                          a run that stopped at a sign-off, continued on
                                             its own branch: rounds.py --resume, with the
                                             answer read from stdin (Overseer box 2)
    harness/gan.sh --drill                the whole flow on a planted target, with the
                                             real agents (DoD box 4's real run)

Andrew, 2026-10-25: "ensure that it runs before the the specs are written so
that any changes that are needed can be applied this way we can loop the
fixes into one gan_ecc run".

Before the plan, the install step (Steward-Install; steward/install.py, which
has no command of its own): the target's venvs and GAN_ecc's harness venvs are
brought to their pins, pip/setuptools/wheel upgraded first. Every command is
listed and runs only on a yes; the steward then re-reads each venv and says
"at its pins, tooling current" or what is still wrong. The plan is written
from the venvs as they are after that.

The plan (harness/plans/<target>/<stamp>/plan.json and plan.md) lists:
  pins         pinned packages to move (out of support, or will break), file:line
  constraints  pulled-in packages that can move, as constraint pins
  fixes        deprecated calls in the target's own code, file:line (needs a scan
               at the target's current HEAD: --scan, or a recent detect.py --warnings)
  blocked      what cannot move (protobuf under the Nitric SDK), and why
  drifted      venvs that hold a different version than their pins (reinstall)
  harness      what the steward found in GAN_ecc's own harness (not changed by
               this run: those are GAN_ecc's own notes, steward/note.py)

A spec that builds into the target names it (## Target) and records this plan
(## Steward). The run refuses a spec whose plan is missing or stale.

The run, in a temporary worktree of the target on a new branch:
  1. the plan's pin moves and constraint pins, one commit each;
  2. one FIX ROUND per file with deprecated calls: the builder gets the file,
     each warning (its text and line) and the house rules, and prints the
     whole corrected file. The judge is the target's own tests, and a warnings
     scan showing those warnings gone. Two attempts, then the run stops;
  3. each spec's v1 rounds (rounds.py, sign-offs and all); the module is
     placed at the spec's ## Target path;
  4. the target's gate, on the finished branch. Never main: Andrew merges once.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAN = HERE.parent
sys.path[:0] = [str(HERE), str(GAN / "steward")]
import anchors  # noqa: E402
import ledger  # noqa: E402
import target as T  # noqa: E402
import tandem  # noqa: E402
import detect  # noqa: E402
import note  # noqa: E402

COVERAGE = GAN / "steward" / "coverage.toml"
PLANS = HERE / "plans"
# specs/wordcount predates ## Examples; the drills that build it into a codebase add these
WORDCOUNT_EXAMPLES = ("\n## Examples\n\n- `count_words(\"\")` → `{}`\n- `count_words(\"The the THE\")` → `{\"the\": 3}`\n"
                  "- `count_words(\"hello, world! hello.\")` → `{\"hello\": 2, \"world\": 1}`\n"
                  "- `count_words(42)` raises `ValueError`\n")


# A venv's own installer tooling: upgraded in place, never a constraint pin.
TOOLING = {"pip", "setuptools", "wheel"}


class Stop(Exception):
    """A step failed: the run stops there and keeps the branch as it is, for reading."""


def say(text: str = "") -> None:
    for line in text.splitlines() or [""]:
        print("   " + line, flush=True)


def banner(text: str) -> None:
    print(f"\n\033[1m== {text} ==\033[0m", flush=True)


def codebase(coverage: dict, name: str) -> dict:
    cb = next((c for c in coverage.get("codebase", []) if c["name"] == name), None)
    if cb is None:
        raise SystemExit(f"`{name}` is not in steward/coverage.toml")
    return cb


def rel_where(where: str, name: str) -> list[tuple[str, int | None]]:
    """'custom_Database/requirements.txt:1; custom_Database/tools/x.py' -> [(file, line)] inside `name`."""
    out = []
    for part in where.split("; "):
        if not part.startswith(name + "/"):
            continue
        rest = part[len(name) + 1:].split(" ")[0]
        f, _, ln = rest.rpartition(":")
        out.append((f, int(ln)) if ln.isdigit() else (rest, None))
    return out


# --- 0. the install step (Steward-Install) ---------------------------------------------------------

def install_step(target: str, coverage: dict, base: Path = GAN, net=None, stdin=None, runner=None,
                 env: dict | None = None) -> dict[str, str]:
    """Bring the target's venvs, and GAN_ecc's own harness venvs, to their pins,
    BEFORE the plan is written. This is the only place anything is installed:
    pointing GAN_ecc at a codebase (Andrew, 2026-10-25). Every command is shown
    first and runs only on a yes. -> per venv, the steward's reading afterwards."""
    import install
    names = [target] if target == "GAN_ecc" else ["GAN_ecc", target]
    names = [n for n in names if any(c["name"] == n for c in coverage.get("codebase", []))]
    steps = install.steps_for(coverage, names, base, detect.venv_pins)
    banner(f"the install step: {', '.join(names)}'s venvs to their pins")
    if not steps:
        say("no venvs listed for these codebases in steward/coverage.toml: nothing to install")
        return {}
    say(install.show(steps))
    failed: dict[str, list[str]] = {}
    if any(st.commands for st in steps):
        if install.ask_yes("   run these commands? [y/N] ", stdin):
            failed = install.run(steps, **({"runner": runner} if runner else {}), env=env)
        else:
            say("not run: the plan reads the venvs as they are now")
    net = net or detect.Net()
    result = install.verify(steps, coverage, base, detect.venv_pins, net, failed)
    banner("the venvs now, as the steward reads them")
    for label, verdict in result.items():
        say(f"{label}: {verdict}")
    return result


def toolchain_step(target: str, coverage: dict, base: Path = GAN, stdin=None, languages=None,
                   load=None, provision=None) -> dict[str, dict]:
    """The target's language toolchain, for every language (universal-language-adapter plan,
    item 2; Andrew 2026-12-01 10:49 PM). Each admitted adapter whose detect claims the target
    reports its [toolchain]: on Windows a missing system toolchain is only reported, with the
    gan-lab command, and nothing is installed. With the toolchain present, the adapter's own
    project-local setup (dart pub get, node_modules, ...) is shown and runs only on a yes.
    Python stays with the venv step above (install_step reads its pins). -> {language: state}"""
    sys.path.insert(0, str(HERE))
    import adapters
    from adapters import toolchain
    load = load or adapters.load
    provision = provision or toolchain.provision
    root = (base / codebase(coverage, target)["root"]).resolve()
    if languages is None:
        languages = sorted(p.parent.name for p in adapters.HERE.glob("*/adapter.toml"))
    out: dict[str, dict] = {}
    for language in languages:
        if language == "python":
            continue
        try:
            adapter = load(language)          # admitted adapters only; unsigned ones never run here
        except (ValueError, OSError):
            continue
        try:
            if not adapter.call("detect", project=str(root)).get("detected"):
                continue
        except (RuntimeError, ValueError, OSError, subprocess.TimeoutExpired) as exc:
            out[language] = {"detect_error": str(exc)}
            continue
        banner(f"the {language} toolchain for {target}")
        state = provision(adapter.root)
        say(state["message"])
        out[language] = {"toolchain": state, "setup": None}
        if state["missing"]:
            continue
        say(f"   project-local setup: the {language} adapter's setup job in {root}")
        if install_ask_yes("   run it? [y/N] ", stdin):
            out[language]["setup"] = adapter.call("setup", project=str(root))
            say(f"   setup: {out[language]['setup']}")
        else:
            say("   not run")
    return out


def install_ask_yes(prompt: str, stdin=None) -> bool:
    import install
    return install.ask_yes(prompt, stdin)


# --- 1. the plan ----------------------------------------------------------------------------------

def fresh_warnings(target: str, head: str, reports: Path) -> dict | None:
    """The newest saved report with a warnings scan of `target` at its CURRENT head."""
    for p in sorted(reports.glob("*.json"), reverse=True):
        try:
            r = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if r.get("warnings") is not None and r.get("heads", {}).get(target) == head:
            return r["warnings"]
    return None


def make_plan(target: str, coverage: dict, base: Path = GAN, net=None, scan: bool = False,
              reports: Path = GAN / "steward" / "reports", plans: Path = PLANS, environ=None) -> Path:
    cb = codebase(coverage, target)
    names = [target] if target == "GAN_ecc" else ["GAN_ecc", target]
    cov = detect.only(coverage, [n for n in names if any(c["name"] == n for c in coverage["codebase"])])
    hd = detect.heads(cov, base)
    if not hd.get(target):
        raise SystemExit(f"{target} is not a git repository with a HEAD; nothing to plan against")
    if scan:
        import warnscan
        banner(f"scanning {target}'s tests for deprecated calls")
        warnings = warnscan.scan(detect.only(coverage, [target]), base=base)
        scan_source = f"scanned now, at {target} {hd[target][:10]}"
    else:
        warnings = fresh_warnings(target, hd[target], reports)
        scan_source = (f"the newest saved scan at {target} {hd[target][:10]}" if warnings is not None else
                       f"none at {target} {hd[target][:10]}: run `harness/gan.sh {target} --scan`")
    findings, problems = detect.run(cov, detect.load_policy(), net or detect.Net(), dict(environ or os.environ),
                                    warnings, clis=False, base=base)
    plan = {"target": target, "head": hd[target], "made": dt.datetime.now().isoformat(timespec="seconds"),
            "scan": scan_source, "fixes_known": warnings is not None,
            "pins": [], "constraints": [], "code_constraints": [], "fixes": [], "blocked": [], "drifted": [],
            "tooling": [],
            "harness": [], "problems": problems}
    for f in findings:
        mine = f.codebase == target
        if f.kind == "library" and f.verdict in ("out of support", "will break") and f.latest:
            for file, line in rel_where(f.where, f.codebase):
                entry = {"name": f.name, "from": f.pinned, "to": f.latest, "file": file, "line": line,
                         "why": "; ".join(f.why)}
                (plan["pins"] if mine else plan["harness"]).append(entry)
        elif f.kind == "library" and f.verdict == "drifted":
            plan["drifted"].append({"codebase": f.codebase, "name": f.name, "pin": f.pinned, "installed": f.latest,
                                    "where": f.where})
        elif f.kind == "dependency" and f.name in TOOLING:
            plan["tooling"].append({"name": f.name, "installed": f.pinned, "to": f.latest, "why": "; ".join(f.why),
                                    "places": f.where.split("; ")})
        elif f.kind == "dependency":
            places = [p for p in f.where.split("; ")]
            here = [p for p in places if p.startswith(target + "/")]
            entry = {"name": f.name, "installed": f.pinned, "why": "; ".join(f.why), "places": places}
            if f.blocked:
                plan["blocked"].append(entry)
            elif here:
                files, code = note.constraint_places({"where": "; ".join(here)}, coverage)
                for c, rel in files:
                    plan["constraints"].append({**entry, "file": rel, "moves": f.moves})
                for c, rel in code:
                    plan["code_constraints"].append({**entry, "file": rel, "moves": f.moves})
            else:
                plan["harness"].append({**entry, "moves": f.moves})
    for w in (warnings or {}).get(f"ours:{target}", []):
        root = (base / cb["root"]).resolve()
        for place in w.get("places") or [w["where"]]:
            file, _, line = place.rpartition(":")
            try:
                rel = Path(file).resolve().relative_to(root).as_posix()
            except ValueError:
                continue
            plan["fixes"].append({"file": rel, "line": int(line) if line.isdigit() else None,
                                  "category": w["category"], "message": w["message"]})
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = plans / target / stamp
    out.mkdir(parents=True, exist_ok=True)
    (out / "plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    (out / "plan.md").write_text(plan_md(plan, out, base), encoding="utf-8")
    return out / "plan.json"


def plan_md(plan: dict, out: Path, base: Path) -> str:
    rel = (out / "plan.json").resolve()
    try:
        rel = rel.relative_to(GAN.resolve())          # a plan inside GAN_ecc is written relative to it
    except ValueError:
        pass                                          # elsewhere (the drill's temp folder): the full path
    L = [f"# GAN_ecc plan — {plan['target']} at {plan['head'][:10]}", "",
         f"Made {plan['made']} by `harness/gan.sh`, before any spec is written. Deprecated-call scan: {plan['scan']}.", "",
         "**A spec written against this plan puts this in its `## Steward` section:**", "",
         "```", "## Steward", "", f"- plan `{rel.as_posix() if hasattr(rel, 'as_posix') else rel}`", "```", ""]

    def block(title, items, fmt):
        L.append(f"## {title} ({len(items)})")
        L.append("")
        L.extend(fmt(i) for i in items) if items else L.append("None.")
        L.append("")
    block("Pins to move (this run applies them)", plan["pins"],
          lambda i: f"- `{i['file']}:{i['line']}` {i['name']} {i['from']} → {i['to']} — {i['why']}")
    block("Constraint pins for pulled-in packages (this run applies them)", plan["constraints"],
          lambda i: f"- `{i['file']}`: " + ", ".join(f"{k}=={v}" for k, v in i["moves"].items()) + f" — {i['name']} {i['installed']}")
    block("Deprecated calls in our code (one fix round per file)", plan["fixes"],
          lambda i: f"- `{i['file']}:{i['line']}` {i['category']}: {i['message'][:160]}")
    block("Needs a code change to pin (built by code, not a requirements file)", plan["code_constraints"],
          lambda i: f"- `{i['file']}`: {i['name']} {i['installed']} → " + ", ".join(f"{k}=={v}" for k, v in i["moves"].items()))
    block("Blocked (printed; the run goes on)", plan["blocked"], lambda i: f"- {i['name']} {i['installed']}: {i['why']}")
    block("Venv tooling to upgrade in place (not pinned: `<venv python> -m pip install -U <name>`)", plan["tooling"],
          lambda i: f"- {i['name']} {i['installed']} → {i['to']} in {', '.join(i['places'])}: {i['why'][:200]}")
    block("Drifted venvs (reinstall from the pins)", plan["drifted"],
          lambda i: f"- {i['where']}: {i['name']} pin {i['pin']}, installed {i['installed'] or 'nothing'}")
    block("GAN_ecc's own harness (not changed by this run; steward/note.py)", plan["harness"],
          lambda i: f"- {i['name']} {i.get('from') or i.get('installed')}: {i['why']}")
    if not plan["fixes_known"]:
        L += ["**Deprecated calls in our code are not known yet** (no scan at this HEAD). A run refuses this plan "
              f"until it has one: `harness/gan.sh {plan['target']} --scan`.", ""]
    return "\n".join(L)


def latest_plan(target: str, plans: Path = PLANS) -> Path | None:
    ps = sorted((plans / target).glob("*/plan.json"))
    return ps[-1] if ps else None


# --- 2. the run --------------------------------------------------------------------------------------

def sh(cmd: list[str], cwd: Path, env: dict | None = None, timeout: int = 7200, stdin=None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=stdin is None, text=True, encoding="utf-8", errors="replace",
                          env=env, timeout=timeout, stdin=stdin)


def commit(tree: Path, message: str, paths: list[str]) -> str:
    """Commit exactly `paths`. Never `git add -A`: running the target's tests in
    the worktree leaves __pycache__ and the like, which must not land on the
    branch (found in the first real run, 2026-10-25)."""
    sh(["git", "add", "--", *paths], tree)
    r = sh(["git", "commit", "-q", "-m", message], tree)
    if r.returncode != 0 and "nothing to commit" not in (r.stdout + r.stderr):
        raise RuntimeError(f"git commit failed: {(r.stderr or r.stdout).strip()[-300:]}")
    return sh(["git", "rev-parse", "--short", "HEAD"], tree).stdout.strip()


def edit_bytes(path: Path, fn) -> None:
    b = path.read_bytes()
    nl = b"\r\n" if b"\r\n" in b else b"\n"
    path.write_bytes(fn(b, nl))


def target_tests(cb: dict, main_root: Path, tree: Path, env: dict) -> tuple[bool, str]:
    """The target's own tests, run in the worktree, with the venv the main checkout already has."""
    import warnscan
    py = warnscan.python_for(cb, main_root) or sys.executable
    log = []
    for cmd in cb.get("tests", []):
        argv = [py if c == "$PY" else c for c in cmd]
        p = sh(argv, tree, env)
        log.append(f"$ {' '.join(argv[1:])}  -> exit {p.returncode}")
        log.append("\n".join((p.stdout + p.stderr).strip().splitlines()[-8:]))
        if p.returncode != 0:
            return False, "\n".join(log)
    return True, "\n".join(log)


def still_warns(cb: dict, tree: Path, fixes: list[dict]) -> list[dict]:
    """Which of these warnings the target's tests still raise, in the worktree."""
    import warnscan
    cov = {"codebase": [{**cb, "root": str(tree)}]}
    found = warnscan.scan(cov, base=Path("/"))
    ours = found.get(f"ours:{cb['name']}", [])
    left = []
    for fx in fixes:
        for w in ours:
            places = [w["where"]]
            if w["category"] == fx["category"] and w["message"] == fx["message"] and \
                    any(Path(p.rpartition(":")[0]).name == Path(fx["file"]).name for p in places):
                left.append(fx)
                break
    return left


FIX_PROMPT = """Fix the deprecated call(s) in the file below. Print ONLY the whole corrected file:
no prose, no markdown fences, no explanation. Change only what the warnings need, and keep every
other line and the behaviour exactly as they are.

{house}

The file is `{file}` in the codebase `{codebase}`. When its own tests run, Python warns:
{warnings}
{retry}
--- {file} ---
{content}"""


def fix_round(cb: dict, main_root: Path, tree: Path, file: str, fixes: list[dict], house: str, env: dict,
              attempts: int = 2) -> tuple[bool, str]:
    import agent_run
    import sealed
    path = tree / file
    original = path.read_text(encoding="utf-8")
    warns = "\n".join(f"- line {f['line']}: {f['category']}: {f['message']}" for f in fixes)
    retry, log = "", []
    for n in range(1, attempts + 1):
        prompt = FIX_PROMPT.format(house=house, file=file, codebase=cb["name"], warnings=warns, retry=retry,
                                   content=original)
        box = tempfile.mkdtemp(prefix="gan-fix-")
        try:
            argv = [os.environ.get("GAN_BASH", "bash"), "-c", os.environ["GAN_BUILDER_CMD"]]
            rc, so, se, timed_out = agent_run.run_limited(argv, prompt, box, sealed.agent_env())
            p = subprocess.CompletedProcess(argv, rc, so, se)
        finally:
            shutil.rmtree(box, ignore_errors=True)
        # The builder may answer in `codex exec --json` form (Token-Ledger): unwrap it to its text.
        text, usage = ledger.unwrap(p.stdout)
        log.append(f"attempt {n}: builder exit {p.returncode}"
                   + (f" (timed out after {agent_run.limit()}s, GAN_AGENT_TIMEOUT)" if timed_out else "")
                   + (f"; reported {', '.join(f'{k} {v}' for k, v in usage.items())}" if usage else ""))
        if p.returncode != 0:
            log.append((p.stderr or p.stdout).strip()[-600:])
            continue
        new = "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("```")) + "\n"
        path.write_text(new, encoding="utf-8")
        ok, tlog = target_tests(cb, main_root, tree, env)
        log.append(tlog)
        left = still_warns(cb, tree, fixes) if ok else fixes
        if ok and not left:
            return True, "\n".join(log)
        retry = ("\nYour previous fix did not pass: " +
                 ("the codebase's own tests failed." if not ok else
                  "these warnings are still raised: " + "; ".join(f"line {f['line']}: {f['message']}" for f in left)) +
                 " Start again from the file as given.\n")
        path.write_text(original, encoding="utf-8")
    return False, "\n".join(log)


def resume_problem(target: str, specs: list[Path], main_root: Path, plan: dict, branch: str) -> str:
    """Why a run cannot be resumed on `branch`, or "" when it can."""
    if len(specs) != 1:
        return "resume takes exactly one spec"
    if not branch.startswith(f"gan/{target}-"):
        return f"`{branch}` is not a gan/{target}-<stamp> branch"
    tip = sh(["git", "-C", str(main_root), "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"], main_root)
    if tip.returncode != 0:
        return f"there is no branch `{branch}` in {main_root}"
    if tip.stdout.strip() == plan["head"] and (plan["pins"] or plan["constraints"] or plan["fixes"]):
        return f"`{branch}` has none of the plan's pins or fixes: that run stopped before its specs. Start a new run."
    if not (specs[0] / "run" / "run.json").is_file():
        return f"{specs[0].name} has no stopped run to resume (no run/run.json)"
    return ""


def run(target: str, specs: list[Path], coverage: dict, base: Path = GAN, plans: Path = PLANS,
        env: dict | None = None, resume: str | None = None, answers: str | None = None) -> int:
    """One run onto one branch (run_guarded), with the guard held meanwhile (tandem.py): one
    run per codebase at a time. Two runs on two codebases go side by side; a second run on
    the same codebase would race the first for its branches and worktrees, so it is refused
    here, with exit 2, before a worktree is made or any agent is called."""
    main_root = (base / codebase(coverage, target)["root"]).resolve()
    try:
        guard = tandem.claim("target", main_root, f"gan.py run on {target}")
    except tandem.Busy as busy:
        print(f"REFUSED: another GAN_ecc run is already working on {target} ({busy}). Two runs on one codebase "
              "would race for its branches and worktrees. Wait for it to finish, or give both specs to one run.",
              file=sys.stderr)
        return 2
    try:
        return run_guarded(target, specs, coverage, base, plans, env, resume, answers)
    finally:
        guard.release()


def run_guarded(target: str, specs: list[Path], coverage: dict, base: Path = GAN, plans: Path = PLANS,
                env: dict | None = None, resume: str | None = None, answers: str | None = None) -> int:
    """One run onto one branch. `resume` names the branch of a run whose spec stopped at a
    sign-off: its pins and fixes are already committed there, so only the spec's rounds
    continue (rounds.py --resume). `answers` is fed to the sign-offs; None leaves them
    on this process's stdin."""
    cb = codebase(coverage, target)
    main_root = (base / cb["root"]).resolve()
    plan_path = latest_plan(target, plans)
    if plan_path is None:
        print(f"no plan for {target} yet. Make one first, before writing specs: harness/gan.sh {target}", file=sys.stderr)
        return 2
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    now = T.head(main_root)
    if plan["head"] != now:
        print(f"the newest plan for {target} is stale ({plan['head'][:10]}; {target} is at {now[:10]}). "
              f"Make a new one: harness/gan.sh {target}", file=sys.stderr)
        return 2
    if not plan["fixes_known"]:
        print(f"the plan does not know the deprecated calls in {target}'s code yet: harness/gan.sh {target} --scan",
              file=sys.stderr)
        return 2
    rel_plan = plan_path.resolve()
    graders: dict[Path, dict] = {}
    for s in specs:
        text = (s / "spec.md").read_text(encoding="utf-8")
        t = T.target_of(text)
        probs = T.problems(s / "spec.md", coverage, base)
        if t is None or t.get("codebase") != target:
            probs.append(f"its ## Target is not `{target}`")
        elif plan_of_spec(text, base) != rel_plan:
            probs.append(f"its ## Steward plan is not this run's plan ({plan_path})")
        try:                                   # Quest-Checks: no agent runs on examples nobody can grade
            anchors.examples(text)
        except anchors.ExampleError as exc:
            probs.append(str(exc))
        if not probs:
            # The interpreter that will grade this spec: the target's own venv (target.grader).
            # A venv that is missing or cannot grade stops the run here, before any agent.
            graders[s] = T.grader(s / "spec.md", coverage, base, nitric=anchors.runner(s / "spec.md") == "nitric")
            if graders[s]["problem"]:
                probs.append(graders[s]["problem"])
        if probs:
            print(f"REFUSED {s.name}: " + "; ".join(probs), file=sys.stderr)
            return 2
    env = dict(env or os.environ)
    cov_file = Path(tempfile.mkstemp(prefix="gan-coverage-", suffix=".json")[1])
    cov_file.write_text(json.dumps(coverage), encoding="utf-8")
    env.update(GAN_COVERAGE=str(cov_file), GAN_BASE=str(base))
    # These house rules go to the agent that fixes deprecated calls in the target. The project is
    # the target's own folder, so an exception block in its AGENTS.md is shown to that agent too;
    # a block that cannot be used is refused here, before any agent runs. (Each spec's rounds get
    # the project from the spec's ## Target, inside rounds.py.)
    hr = subprocess.run([sys.executable, str(HERE / "ifc_check.py"), "--house-rules", "--spec",
                         str(specs[0] / "spec.md") if specs else str(HERE / "specs" / "wordcount" / "spec.md"),
                         "--project", str(main_root)],
                        capture_output=True, text=True, encoding="utf-8")
    if hr.returncode == 2 and "EXCEPTION REFUSED" in hr.stdout:
        print(hr.stdout.strip(), file=sys.stderr)
        return 2
    house = hr.stdout.strip()

    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    if resume:
        problem = resume_problem(target, specs, main_root, plan, resume)
        if problem:
            print(f"cannot resume: {problem}", file=sys.stderr)
            return 2
        branch = resume
    else:
        branch = f"gan/{target}-{stamp}"
    work = Path(tempfile.mkdtemp(prefix="gan-run-"))
    tree = work / "repo"
    if resume:
        sh(["git", "-C", str(main_root), "worktree", "prune"], main_root)
        r = sh(["git", "-C", str(main_root), "worktree", "add", "-q", str(tree), branch], main_root)
    else:
        r = sh(["git", "-C", str(main_root), "worktree", "add", "-q", "-b", branch, str(tree), plan["head"]], main_root)
    if r.returncode != 0:
        print(f"could not make the worktree: {r.stderr.strip()}", file=sys.stderr)
        return 2
    log = [f"# GAN_ecc run — {target}, branch `{branch}`" + (" (resumed)" if resume else ""), "",
           f"Plan: `{plan_path}`", ""]
    ok = True
    try:
        if resume:
            banner(f"1-2. resumed: the plan's pins and fixes are already on {branch}")
            log.append(f"- resumed on `{branch}`: steps 1-2 were done by the run that stopped")
        else:
            banner(f"1. the plan's pins ({len(plan['pins'])}) and constraint pins ({len(plan['constraints'])})")
            for p in plan["pins"]:
                def pin(b, nl, p=p):
                    lines = b.split(b"\n")
                    i = (p["line"] - 1) if p["line"] else next(n for n, l in enumerate(lines) if f"{p['name']}=={p['from']}".encode() in l)
                    lines[i] = lines[i].replace(f"{p['name']}=={p['from']}".encode(), f"{p['name']}=={p['to']}".encode(), 1)
                    return b"\n".join(lines)
                edit_bytes(tree / p["file"], pin)
                msg = "gan: pin {} {} -> {}".format(p["name"], p["from"], p["to"])
                log.append(f"- pin `{p['file']}`: {p['name']} {p['from']} → {p['to']} ({commit(tree, msg, [p['file']])})")
                say(log[-1])
            for c in plan["constraints"]:
                add = [f"{k}=={v}   # gan: constraint, pulled in; fixes {c['name']} {c['installed']}" for k, v in c["moves"].items()]
                edit_bytes(tree / c["file"], lambda b, nl, add=add: (b if b.endswith(b"\n") or not b else b + nl) +
                           nl.join(x.encode() for x in add) + nl)
                log.append(f"- constraints in `{c['file']}`: {', '.join(add)} ({commit(tree, 'gan: constraint pins for ' + c['name'], [c['file']])})")
                say(log[-1])

            by_file: dict[str, list[dict]] = {}
            for fx in plan["fixes"]:
                by_file.setdefault(fx["file"], []).append(fx)
            banner(f"2. fix rounds: {len(by_file)} file(s) with deprecated calls")
            for file, fixes in by_file.items():
                good, flog = fix_round(cb, main_root, tree, file, fixes, house, env)
                log += [f"- fix round `{file}` ({len(fixes)} warning(s)): {'fixed' if good else 'NOT fixed'}", "```", flog, "```"]
                say(f"fix round {file}: {'fixed' if good else 'NOT fixed'}")
                if not good:
                    ok = False
                    raise Stop
                log.append(f"  commit {commit(tree, 'gan: fix deprecated call(s) in ' + file, [file])}")

        banner(f"3. the specs ({len(specs)})")
        for s in specs:
            t = T.target_of((s / "spec.md").read_text(encoding="utf-8"))
            cmd = [sys.executable, str(HERE / "rounds.py"), str(s)] + (["--resume"] if resume else [])
            p = subprocess.run(cmd, env=env, **({"input": answers, "text": True} if answers is not None else {}))
            log.append(f"- spec `{s.name}`: rounds.py exit {p.returncode}")
            log.append(f"  graded with `{graders[s]['python']}` (Python {graders[s]['version']})"
                       + (f", {target}'s own environment" if graders[s]["own"] else ", the harness's interpreter"))
            if p.returncode != 0:
                ok = False
                raise Stop
            # Quest-Checks box 2: the spec's own examples, run on the accepted code, before it is placed
            a = subprocess.run([sys.executable, str(HERE / "anchors.py"), "--spec", str(s / "spec.md"),
                                "--impl", str(s / "run" / "impl" / "feature.py")],
                               env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
            (s / "run" / "anchors.txt").write_text(a.stdout + a.stderr, encoding="utf-8")
            last = (a.stdout.strip().splitlines() or ["(no output)"])[-1]
            log.append(f"  anchors: {last} (exit {a.returncode})")
            if a.returncode != 0:
                why = "; ".join(x.split(": ", 1)[1] for x in a.stdout.splitlines()
                                if x.startswith(("ANCHOR FAILED: ", "REFUSED: "))) or last
                (s / "run" / "quest.json").write_text(json.dumps({"verdict": "ANCHOR", "anchors": last, "why": why}),
                                                      encoding="utf-8")
                banner(f"ANCHOR  {s.name}: {last}; not placed")
                say(why[:600])
                ok = False
                raise Stop
            say(f"anchors {s.name}: {last.removeprefix('anchors: ')}")
            # Quest-Checks box 3: bugs planted in the accepted code must be caught by the tester's tests
            m = subprocess.run([sys.executable, str(HERE / "mutation.py"), "--spec", str(s / "spec.md"),
                                "--run-dir", str(s / "run")],
                               env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
            mline = next((x.removeprefix("REFUSED: ") for x in reversed(m.stdout.splitlines())
                          if x.startswith(("mutation score", "REFUSED: "))), "(no output)")
            log.append(f"  {mline} (exit {m.returncode})")
            if m.returncode != 0:
                (s / "run" / "quest.json").write_text(json.dumps({"verdict": "WEAK-TESTS", "mutation": mline}),
                                                      encoding="utf-8")
                banner(f"WEAK-TESTS  {s.name}: {mline}; not placed")
                ok = False
                raise Stop
            say(f"{s.name}: {mline}")
            dest = tree / t["path"]
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(s / "run" / "impl" / "feature.py", dest)
            log.append(f"  placed at `{t['path']}` ({commit(tree, 'gan: ' + s.name + ' -> ' + t['path'], [t['path']])})")
            say(log[-1].strip())
    except Stop:
        pass
    finally:
        sh(["git", "-C", str(main_root), "worktree", "remove", "--force", str(tree)], main_root)
        shutil.rmtree(work, ignore_errors=True)

    if ok:
        banner("4. the gate, on the finished branch")
        gate_env = dict(env, GAN_CUSTOM_DATABASE=env.get("GAN_CUSTOM_DATABASE",
                                                          str((GAN.parent / "custom_Database").resolve())))
        ok, glog = note.run_gate(main_root, branch, cb, gate_env)
        log += ["", f"## Gate: {'PASSED' if ok else 'FAILED'}", "", "```", glog, "```"]
    for b in plan["blocked"]:
        log.append(f"- blocked, not changed: {b['name']} {b['installed']} — {b['why']}")
    verdict = "PASSED" if ok else "STOPPED"
    log += ["", f"**{verdict}.** " + (f"To merge, if Andrew agrees: `git -C {main_root} merge --no-ff {branch}`" if ok
                                     else "Do not merge. The branch is kept as it stopped, for reading.")]
    out = plan_path.parent / f"run-{stamp}.md"
    out.write_text("\n".join(log) + "\n", encoding="utf-8")
    banner(f"{verdict}: branch {branch}")
    say(f"run record: {out}")
    return 0 if ok else 1


def plan_of_spec(text: str, base: Path) -> Path | None:
    p = T.plan_of(text)
    return (base / p).resolve() if p else None


def drill(coverage_out: Path | None = None) -> int:
    """The real-agent drill (DoD box 4's ONE real run): the planted target in
    drills/gan/target/ is copied into a temporary git repo, then the whole
    flow runs with the REAL agents: the plan with a scan, one spec written
    against it (wordcount, with ## Target and ## Steward), and ONE run."""
    import tempfile as _t
    work = Path(_t.mkdtemp(prefix="gan-drill-"))
    repo = work / "drill-target"
    shutil.copytree(HERE / "drills" / "gan" / "target", repo)
    for c in (["git", "init", "-q", "-b", "main", str(repo)], ["git", "-C", str(repo), "add", "-A"],
              ["git", "-C", str(repo), "commit", "-qm", "the planted drill target"]):
        subprocess.run(c, check=True, capture_output=True)
    tests = [["$PY", "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"]]
    coverage = {"codebase": [{"name": "drill-target", "root": str(repo), "requirements": ["requirements.txt"],
                              "tests": tests, "gate": [["$HOST_PYTHON"] + tests[0][1:]], "python": ["$HOST_PYTHON"]}]}
    plans = work / "plans"
    banner(f"the drill target: {repo}")
    p = make_plan("drill-target", coverage, base=Path("/"), scan=True, reports=work / "none", plans=plans)
    say((p.parent / "plan.md").read_text(encoding="utf-8"))
    spec = work / "specs" / "wordcount-into-drill"
    spec.mkdir(parents=True)
    spec.joinpath("spec.md").write_text((HERE / "specs" / "wordcount" / "spec.md").read_text(encoding="utf-8")
                                        + WORDCOUNT_EXAMPLES + f"\n## Target\n\n- codebase `drill-target`\n- path `wordcount.py`\n\n"
                                          f"## Steward\n\n- plan `{p}`\n", encoding="utf-8")
    rc = run("drill-target", [spec], coverage, base=Path("/"), plans=plans)
    say(f"drill target kept for reading: {repo}")
    say(f"its branch: git -C {repo} log --oneline main..gan/drill-target-*")
    return rc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", help="a codebase named in steward/coverage.toml, or --drill")
    ap.add_argument("specs", nargs="*", type=Path, help="spec folders; none = make the plan")
    ap.add_argument("--scan", action="store_true", help="with no specs: also scan the target's tests (minutes)")
    ap.add_argument("--coverage", type=Path, default=COVERAGE)
    ap.add_argument("--resume", metavar="BRANCH", help="with one spec: continue its stopped run on BRANCH")
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["--drill"]:
        return drill()
    a = ap.parse_args(args)
    coverage = tomllib.loads(a.coverage.read_text(encoding="utf-8"))
    if not a.specs:
        codebase(coverage, a.target)               # an unknown target is refused before anything runs
        net = detect.Net()
        install_step(a.target, coverage, net=net)
        toolchain_step(a.target, coverage)
        banner(f"the steward on GAN_ecc and {a.target}, before any spec is written")
        p = make_plan(a.target, coverage, net=net, scan=a.scan)
        say((p.parent / "plan.md").read_text(encoding="utf-8"))
        say(f"plan: {p}")
        return 0
    if a.resume and not a.specs:
        print("--resume needs the spec whose run stopped", file=sys.stderr)
        return 2
    return run(a.target, [s.resolve() for s in a.specs], coverage, resume=a.resume)


if __name__ == "__main__":
    raise SystemExit(main())
