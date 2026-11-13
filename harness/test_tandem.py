"""Tandem runs: two GAN_ecc runs at the same time, kept apart (tandem.py).

    run through harness/drill-rounds.sh (the loop's venv, Git Bash, Docker Desktop running)

The quick tests are the lock and the guard on their own. The drill at the end
starts two stub runs together, on two fixture codebases in the temp folder
(each its own small git repository), lets each save a round and stop at its
sign-off, resumes both together, and reads what each one wrote.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "steward")]
import gan  # noqa: E402
import state_store  # noqa: E402
import tandem  # noqa: E402
import test_gan as TG  # noqa: E402   (its git helper and its stub agents)
import test_installed as TI  # noqa: E402   (its recorded-PyPI Net)


@pytest.fixture
def locks(tmp_path, monkeypatch):
    monkeypatch.setenv("GAN_LOCK_DIR", str(tmp_path / "locks"))
    return tmp_path / "locks"


def ended_pid() -> int:
    """The process id of a process that has ended."""
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait(60)
    return p.pid


# ---- the lock and the guard, on their own ----

def test_a_running_process_is_alive_and_an_ended_one_is_not():
    assert tandem.alive(os.getpid())
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait(60)
    assert not tandem.alive(p.pid), "ended, though this test still holds it open"
    assert not tandem.alive(0) and not tandem.alive(None)


def test_the_guard_refuses_a_second_claim_and_lets_it_through_after_release(locks, tmp_path):
    first = tandem.claim("target", tmp_path, "the first run")
    with pytest.raises(tandem.Busy) as busy:
        tandem.claim("target", tmp_path, "the second run")
    assert "the first run" in str(busy.value) and f"process {os.getpid()}" in str(busy.value)
    other = tandem.claim("target", tmp_path / "elsewhere", "a run on another codebase")   # not the same folder: fine
    tandem.claim("spec", tmp_path, "a spec run on the same folder").release()             # not the same kind: fine
    other.release()
    first.release()
    tandem.claim("target", tmp_path, "the second run, later").release()
    assert not list(locks.iterdir()), "every lock was given back"


def test_one_folder_has_one_lock_however_it_is_spelled(tmp_path):
    (tmp_path / "Proj").mkdir()
    assert tandem.lock_name("target", tmp_path / "Proj") == tandem.lock_name("target", tmp_path / "x" / ".." / "Proj")


def test_a_lock_left_by_a_dead_process_is_taken_over(locks, tmp_path):
    name = tandem.lock_name("target", tmp_path)
    (locks / name).mkdir(parents=True)
    (locks / name / "holder.json").write_text(json.dumps({"pid": ended_pid(), "what": "a run that was killed"}))
    lock = tandem.claim("target", tmp_path, "the next run")           # no Busy: the old holder is gone
    assert json.loads((locks / name / "holder.json").read_text())["pid"] == os.getpid()
    lock.release()
    assert not list(locks.iterdir())


def test_a_killed_runs_guard_is_swept_away_by_the_next_claim(locks, tmp_path):
    stale = locks / tandem.lock_name("spec", tmp_path / "old-spec")
    stale.mkdir(parents=True)
    (stale / "holder.json").write_text(json.dumps({"pid": ended_pid(), "what": "a run that was killed"}))
    tandem.claim("spec", tmp_path / "new-spec", "another run").release()
    assert not stale.exists()


def test_nitric_start_is_one_at_a_time_and_always_given_back(locks):
    with tandem.nitric_start("the first start"):
        second = tandem.Lock("nitric-start", "the second start")
        told = []
        with pytest.raises(tandem.LockTimeout):
            second.wait(1.5, told.append)                              # it waits, then gives up
        assert told and told[0]["what"] == "the first start"
    second.wait(5)                                                     # the first is done: no waiting
    second.release()
    with pytest.raises(RuntimeError):
        with tandem.nitric_start("a start that fails"):
            raise RuntimeError("nitric start went wrong")
    with tandem.nitric_start("the next start"):                        # given back, though the last one failed
        pass
    assert not list(locks.iterdir())


def test_each_run_gets_its_own_state_folder_unless_one_is_given(tmp_path, monkeypatch):
    monkeypatch.setattr(state_store, "PROJ", state_store.PROJ)         # put back after the test
    monkeypatch.delenv("GAN_STATE_DIR", raising=False)
    monkeypatch.setenv("GAN_STATE_ROOT", str(tmp_path / "state"))
    a, b = state_store.for_run("aaaaaaaaaaaa"), state_store.for_run("bbbbbbbbbbbb")
    assert a == tmp_path / "state" / "aaaaaaaaaaaa" and b == tmp_path / "state" / "bbbbbbbbbbbb"
    assert state_store.PROJ == b
    # a resumed run with no folder of its own was started before runs had one: the old shared folder
    old = tmp_path / "old-shared"
    old.mkdir()
    monkeypatch.setattr(state_store, "OLD_PROJ", old)
    assert state_store.for_run("cccccccccccc", resume=True) == old
    (tmp_path / "state" / "dddddddddddd").mkdir(parents=True)
    assert state_store.for_run("dddddddddddd", resume=True) == tmp_path / "state" / "dddddddddddd"
    # a folder that is given is used as given
    given = tmp_path / "given"
    monkeypatch.setattr(state_store, "PROJ", given)
    monkeypatch.setenv("GAN_STATE_DIR", str(given))
    assert state_store.for_run("eeeeeeeeeeee") == given and state_store.PROJ == given


def test_tandem_refuses_the_same_spec_twice_and_two_specs_into_one_codebase(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("GAN_TANDEM_LOGS", str(tmp_path / "logs"))
    spec = tmp_path / "wc"
    spec.mkdir()
    shutil.copy(HERE / "specs" / "wordcount" / "spec.md", spec / "spec.md")
    assert tandem.main([str(spec), str(spec)]) == 2
    assert "both runs name the same spec" in capsys.readouterr().err
    for name in ("one", "two"):
        d = tmp_path / name
        d.mkdir()
        (d / "spec.md").write_text((spec / "spec.md").read_text(encoding="utf-8")
                                   + "\n## Target\n\n- codebase `somewhere`\n- path `a.py`\n", encoding="utf-8")
    assert tandem.main([str(tmp_path / "one"), str(tmp_path / "two")]) == 2
    assert "both specs build into the same codebase (somewhere)" in capsys.readouterr().err
    assert not (tmp_path / "logs").exists(), "nothing was started"


# ---- the drill: two stub runs, started together ----

DRIVER = '''"""Written by harness/test_tandem.py: one gan.py run, as its own process."""
import json, sys
from pathlib import Path
sys.path[:0] = [sys.argv[1], sys.argv[2]]
import gan
a = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
raise SystemExit(gan.run(a["target"], [Path(a["spec"])], a["coverage"], base=Path("/"), plans=Path(a["plans"]),
                         resume=a.get("resume"), answers=a.get("answers")))
'''


def make_side(tmp: Path, name: str, token: str) -> dict:
    """One run's own corner of the temp folder: its codebase (a small git repository, the
    same planted one test_gan.py uses), its plan, its spec, its temp folder, its prompt log."""
    home = tmp / f"home-{name}-{token}"
    repo = home / name
    (repo / "tests").mkdir(parents=True)
    (repo / "requirements.txt").write_text("cryptography==46.0.7\n")
    (repo / "clock.py").write_text(textwrap.dedent('''\
        import datetime


        def now_naive():
            """UTC now, without a timezone."""
            return datetime.datetime.utcnow()
        '''))
    (repo / "tests" / "test_clock.py").write_text(textwrap.dedent('''\
        import sys, pathlib
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
        from clock import now_naive


        def test_now_is_naive():
            assert now_naive().tzinfo is None
        '''))
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    TG.git(repo, "add", "-A"); TG.git(repo, "commit", "-qm", "base")
    tests = [["$PY", "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"]]
    coverage = {"codebase": [{"name": name, "root": str(repo), "requirements": ["requirements.txt"], "tests": tests,
                              "gate": [["$HOST_PYTHON", "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"]],
                              "python": ["$HOST_PYTHON"]}]}
    plans = home / "plans"
    plan = gan.make_plan(name, coverage, base=Path("/"), net=TI.Net(), scan=True, reports=home / "no-reports",
                         plans=plans, environ={})
    systmp = home / "tmp"
    systmp.mkdir()
    # This run's own stub agents: wrong in round 1, right in round 2, so the run goes past
    # round 1 and saves it (the same agents as test_gan.py's resume drill).
    agents = home / "agents"
    shutil.copytree(TG.AGENTS, agents)
    (agents / "builder_2.py").write_text((TG.AGENTS / "builder_1.py").read_text())
    (agents / "builder_1.py").write_text("def count_words(text):\n    return {}\n")
    return {"name": name, "token": token, "home": home, "repo": repo, "coverage": coverage, "plans": plans,
            "plan": plan, "systmp": systmp, "agents": agents, "log": home / "prompts.log"}


def spec_for(side: dict, spec_name: str) -> Path:
    d = side["home"] / "specs" / spec_name
    d.mkdir(parents=True)
    text = (HERE / "specs" / "wordcount" / "spec.md").read_text() + gan.WORDCOUNT_EXAMPLES
    text += f"\n## Target\n\n- codebase `{side['name']}`\n- path `wordcount.py`\n\n## Steward\n\n- plan `{side['plan']}`\n"
    (d / "spec.md").write_text(text)
    return d


def env_for(side: dict, shared: Path, **extra) -> dict:
    stub = f'"{sys.executable}" "{HERE / "stub_agent.py"}"'
    env = dict(os.environ,
               GAN_TESTER_CMD=f'{stub} tester "{side["agents"]}"', GAN_BUILDER_CMD=f'{stub} builder "{side["agents"]}"',
               GAN_BASH=os.environ.get("GAN_BASH", "bash"), STUB_LOG=str(side["log"]),
               GAN_STATE_ROOT=str(shared / "state"), GAN_LOCK_DIR=str(shared / "locks"),
               TMPDIR=str(side["systmp"]), TEMP=str(side["systmp"]), TMP=str(side["systmp"]),
               GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
    # No GAN_STATE_DIR: each run must make its own state folder. The drill's agents only.
    for var in ("GAN_STATE_DIR", "GAN_TESTER_TICKET", "GAN_READER_CMD"):
        env.pop(var, None)
    env.update(extra)
    return env


def driver_argv(tmp: Path, side: dict, spec: Path, tag: str, resume: str | None = None,
                answers: str | None = None) -> list[str]:
    driver = tmp / "driver.py"
    driver.write_text(DRIVER, encoding="utf-8")
    args = tmp / f"args-{tag}.json"
    args.write_text(json.dumps({"target": side["name"], "spec": str(spec), "coverage": side["coverage"],
                                "plans": str(side["plans"]), "resume": resume, "answers": answers}),
                    encoding="utf-8")
    return [sys.executable, str(driver), str(HERE), str(HERE.parent / "steward"), str(args)]


def listing(root: Path) -> dict[str, tuple[int, int]]:
    """Every file under a folder, with its size and the time it was last written."""
    out = {}
    for p in root.rglob("*") if root.is_dir() else []:
        try:
            if p.is_file():
                st = p.stat()
                out[p.relative_to(root).as_posix()] = (st.st_size, st.st_mtime_ns)
        except OSError:
            continue
    return out


def names(folder: Path) -> list[str]:
    return sorted(p.name for p in folder.iterdir()) if folder.is_dir() else []


def tail(run: tandem.Run, n: int = 40) -> str:
    try:
        return "\n".join(run.log.read_text(encoding="utf-8", errors="replace").splitlines()[-n:])
    except OSError:
        return "(no log)"


def test_two_runs_at_once_stay_apart_and_a_third_on_a_busy_codebase_is_refused(tmp_path):
    """Two gan.py runs, started together through tandem.launch, on two codebases.

    A run saves a round through the state store only when the run goes on past
    that round (rounds.py saves after a CONTINUE verdict, before the sign-off); a
    run that passes in round 1 never opens the store. So each run here is wrong
    in round 1 and right in round 2, as in test_gan.py's resume drill:

      first    both runs together. Each saves round 1 into its own state folder,
               named by its run id (two `nitric start`s wanting the same turn),
               and stops at the sign-off, since neither has a terminal. While
               they run, a third run on the first codebase is refused before any
               agent is called.
      then     both runs resumed together, with the answer. Each reads its own
               saved round back and finishes on its own gan/ branch.

    Each has its own state folder, branch and logs; nothing either one wrote
    names the other's folders, and nothing was written outside the two runs' own
    places."""
    work = tmp_path / "w"              # everything the two runs share lives here: state root, locks, logs
    work.mkdir()
    a = make_side(work, "alpha", "7f3a")
    b = make_side(work, "beta", "9c1d")
    spec_a, spec_b = spec_for(a, "wc"), spec_for(b, "wc")
    spec_a2 = spec_for(a, "wc-again")                               # the third run: same codebase as the first

    before = {s["name"]: listing(s["home"]) for s in (a, b)}
    before_top = names(work)
    harness_before = {d: names(HERE / d) for d in (".state", ".tandem", "plans")}
    old_shared_before = listing(HERE / ".state-project")

    # ---- first: both together, each to its round 1 sign-off ----
    runs = tandem.launch([
        tandem.Run("alpha", driver_argv(work, a, spec_a, "alpha", answers=""), env=env_for(a, work)),
        tandem.Run("beta", driver_argv(work, b, spec_b, "beta", answers=""), env=env_for(b, work)),
    ], work / "logs")
    try:
        assert runs[0].log != runs[1].log and runs[0].proc.pid != runs[1].proc.pid

        # The third run, on the codebase the first one is working on, once the first holds its guard.
        guard = work / "locks" / tandem.lock_name("target", a["repo"]) / "holder.json"
        t0 = time.time()
        while not guard.is_file() and runs[0].proc.poll() is None and time.time() - t0 < 300:
            time.sleep(0.5)
        assert guard.is_file(), f"the first run never took its guard:\n{tail(runs[0])}"
        third_log = work / "third-prompts.log"
        third_tmp = work / "third-tmp"
        third_tmp.mkdir()
        third = subprocess.run(driver_argv(work, a, spec_a2, "third", answers=""), stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600,
                               env=env_for(a, work, STUB_LOG=str(third_log), TMPDIR=str(third_tmp),
                                           TEMP=str(third_tmp), TMP=str(third_tmp)))
        assert runs[0].proc.poll() is None, "the first run had already ended: the refusal proves nothing"
        assert third.returncode == 2, third.stdout + third.stderr
        assert "REFUSED: another GAN_ecc run is already working on alpha" in third.stderr, third.stderr
        assert not third_log.exists(), "the refused run called an agent"
        assert not (spec_a2 / "run").exists(), "the refused run made a run folder"

        codes = tandem.wait(runs, timeout=2700)
    finally:
        tandem.stop(runs)
    both = lambda rs, cs: "\n\n".join(f"--- {r.name} (exit {c}) ---\n{tail(r)}" for r, c in zip(rs, cs))  # noqa: E731
    assert codes == [1, 1], "each run stops at round 1's sign-off (nobody answers):\n" + both(runs, codes)
    assert names(work / "locks") == [], "a lock or a guard was left behind by the stopped runs"

    # Each stopped on its own gan/ branch, in its own repository, before its spec was placed.
    branch = {}
    for side in (a, b):
        branches = [x.strip(" *") for x in TG.git(side["repo"], "branch", "--list", "gan/*").splitlines()]
        assert len(branches) == 1 and branches[0].startswith(f"gan/{side['name']}-"), branches
        branch[side["name"]] = branches[0]
        assert TG.git(side["repo"], "log", "--format=%s", f"main..{branches[0]}").splitlines() == \
            ["gan: fix deprecated call(s) in clock.py", "gan: pin cryptography 46.0.7 -> 50.0.2"]

    # Each run's state is its own and named by its run id: one state folder per run id, and no
    # other; each holds that run's own nitric project and log; each run's log says where it saved.
    ids = {s["name"]: json.loads((spec / "run" / "run.json").read_text())["run_id"]
           for s, spec in ((a, spec_a), (b, spec_b))}
    assert ids["alpha"] != ids["beta"]
    assert names(work / "state") == sorted(ids.values()), \
        "one state folder per run, named by its run id:\n" + both(runs, codes)
    for run_id in ids.values():
        assert (work / "state" / run_id / "nitric.yaml").is_file()
        assert (work / "state" / run_id / "nitric-start.log").is_file()
    for side, other, run in ((a, b, runs[0]), (b, a, runs[1])):
        said = run.log.read_text(encoding="utf-8", errors="replace")
        assert f"round 1 saved to custom_Database (namespace gan-run-{ids[side['name']]})" in said, tail(run)
        # The one place a run may name the other: the note it prints while it waits for the
        # machine's nitric start lock, which says who holds it (tandem.nitric_start). That is
        # the lock being shared as designed, not the other run's state reaching this one.
        own = "\n".join(l for l in said.splitlines()
                         if "[tandem] waiting for another run's nitric start" not in l)
        assert ids[other["name"]] not in own, f"{side['name']}'s log names {other['name']}'s run"

    # ---- then: both resumed together, with the answer ----
    again = tandem.launch([
        tandem.Run("alpha", driver_argv(work, a, spec_a, "alpha-resume", resume=branch["alpha"], answers="y\n"),
                   env=env_for(a, work)),
        tandem.Run("beta", driver_argv(work, b, spec_b, "beta-resume", resume=branch["beta"], answers="y\n"),
                   env=env_for(b, work)),
    ], work / "logs-resume")
    try:
        codes2 = tandem.wait(again, timeout=2700)
    finally:
        tandem.stop(again)
    assert codes2 == [0, 0], both(again, codes2)

    # Each finished on the branch it started, with its spec placed; still one branch each.
    for side in (a, b):
        branches = [x.strip(" *") for x in TG.git(side["repo"], "branch", "--list", "gan/*").splitlines()]
        assert branches == [branch[side["name"]]], branches
        assert "def count_words" in TG.git(side["repo"], "show", f"{branches[0]}:wordcount.py")
        assert TG.git(side["repo"], "log", "--format=%s", f"main..{branches[0]}").splitlines() == \
            ["gan: wc -> wordcount.py", "gan: fix deprecated call(s) in clock.py",
             "gan: pin cryptography 46.0.7 -> 50.0.2"]
        assert "--- Round 2 ---" in side["log"].read_text(encoding="utf-8", errors="replace"), \
            "the resumed run reached round 2's builder"
    # The resumed runs read their own saved rounds: the same run ids, still exactly those two
    # state folders, and nothing went to the old shared folder.
    assert {s["name"]: json.loads((spec / "run" / "run.json").read_text())["run_id"]
            for s, spec in ((a, spec_a), (b, spec_b))} == ids
    assert names(work / "state") == sorted(ids.values())
    assert listing(HERE / ".state-project") == old_shared_before, "a run wrote into the old shared state folder"

    # Each had its own logs, and its own record of what its agents were shown.
    for side, first, second in ((a, runs[0], again[0]), (b, runs[1], again[1])):
        assert first.log.stat().st_size > 0 and second.log.stat().st_size > 0 and side["log"].stat().st_size > 0
        assert f"gan/{side['name']}-" in second.log.read_text(encoding="utf-8", errors="replace")

    # The listing. Nothing new at the top but the shared places, and every guard and lock given back.
    assert sorted(set(names(work)) - set(before_top)) == \
        sorted(["logs", "logs-resume", "locks", "state", "driver.py", "args-alpha.json", "args-beta.json",
                "args-third.json", "args-alpha-resume.json", "args-beta-resume.json", "third-tmp"]), names(work)
    assert names(work / "locks") == [], "a lock or a guard was left behind"
    assert {d: names(HERE / d) for d in (".state", ".tandem", "plans")} == harness_before, \
        "the runs wrote into the harness's own folders"
    # What each run wrote: the files that are new or changed in its home, its state folder, its logs.
    # None of them names the other run's home (its repository, plan, spec, temp folder all sit there).
    written = {}
    for side, other, logs in ((a, b, [runs[0].log, again[0].log]), (b, a, [runs[1].log, again[1].log])):
        after = listing(side["home"])
        changed = [side["home"] / rel for rel, stamp in after.items() if before[side["name"]].get(rel) != stamp]
        changed += [p for p in (work / "state" / ids[side["name"]]).rglob("*") if p.is_file()] + logs
        assert len(changed) > 3, "a run that wrote almost nothing did not run"
        written[side["name"]] = len(changed)
        needle = f"home-{other['name']}-{other['token']}".encode()
        for p in changed:
            try:
                if p.stat().st_size > 20_000_000:
                    continue
                data = p.read_bytes()
            except OSError:
                continue
            assert needle not in data, f"{side['name']}'s file {p} names {other['name']}'s folders"
    print(f"\n   files written — alpha: {written['alpha']}, beta: {written['beta']}; "
          f"state folders: {', '.join(sorted(ids.values()))}")
