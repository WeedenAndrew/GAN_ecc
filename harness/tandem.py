#!/usr/bin/env python3
"""tandem.py — two GAN_ecc runs at the same time, kept apart.

    harness/tandem.sh <spec-dir> <spec-dir>      start two runs together, wait for both

Each run is one spec folder. A spec with a `## Target` runs as a codebase run
(`gan.sh <codebase> <spec>`: its own worktree and its own gan/<codebase>-<stamp>
branch); a spec without one runs as a plain round loop (`rounds.sh <spec>`).
Each run gets its own log file, and nothing on stdin: a run that reaches a
sign-off stops there (as the overseer's runs do) and is continued on its own
afterwards with its usual --resume.

What keeps two runs apart (also when they are started by hand, in two windows):

  per run     the state folder (state_store.for_run: harness/.state/<run id>/),
              the run folder (<spec>/run), the worktree and branch, the temp
              folders, the log.
  the guard   two runs on the same codebase, or on the same spec, refuse: the
              second one stops with a plain message and exit 2 before any agent
              is called (claim()).
  the lock    `nitric start` is one at a time on this machine (nitric_start()).
              Why: the Nitric CLI names its local Postgres container after the
              project (`nitric-gan-ecc-state-local-sql`, `nitric-gan-ecc-grade-
              local-sql`), and both state_store.py and nitric_pytest.py remove a
              container of that name before they start, as left over. Two starts
              at once would remove each other's container. The lock is held only
              while one `nitric start` is up (one save, or one grading), never
              for a whole run.

A lock is a folder made with one `mkdir` (which only one process can win), with
the holder's process id inside. It is released when its holder finishes, also
on an error. A lock whose holder is no longer running is stale and is taken
over, the way research/watch.sh does. The locks live outside any one checkout
(~/.gan_ecc/locks, or $GAN_LOCK_DIR), so a run started from a worktree of
GAN_ecc (the steward's gate) and a run started from the main checkout still
see each other.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
WIN = os.name == "nt"
YOUNG = 15          # seconds a lock folder may exist without its holder's note before it counts as abandoned


def locks_dir() -> Path:
    return Path(os.environ.get("GAN_LOCK_DIR") or Path.home() / ".gan_ecc" / "locks")


def alive(pid: int) -> bool:
    """Is this process still running? A process that has ended but whose parent
    still holds it open counts as not running."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if WIN:
        import ctypes
        from ctypes import wintypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.OpenProcess.restype = wintypes.HANDLE
        k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k.GetExitCodeProcess.restype = wintypes.BOOL
        k.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = k.OpenProcess(0x1000, False, pid)           # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ctypes.get_last_error() == 5              # access denied: it exists, it is not ours
        try:
            code = wintypes.DWORD()
            if not k.GetExitCodeProcess(handle, ctypes.byref(code)):
                return True
            return code.value == 259                         # STILL_ACTIVE
        finally:
            k.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    try:                                                     # ended, but not yet collected by its parent
        with open(f"/proc/{pid}/stat") as f:
            return f.read().split(") ", 1)[1][0] != "Z"
    except (OSError, IndexError):
        return True


def lock_name(kind: str, path) -> str:
    """One name per folder, however the path is spelled (case, slashes, a symlink)."""
    key = os.path.normcase(str(Path(path).resolve()))
    return f"{kind}-{hashlib.sha1(key.encode('utf-8')).hexdigest()[:16]}"


class Busy(Exception):
    """Someone else holds the lock. str() says who, in plain words."""

    def __init__(self, holder: dict):
        self.holder = holder
        super().__init__(describe(holder))


class LockTimeout(Exception):
    pass


def describe(holder: dict) -> str:
    if not holder.get("pid"):
        return holder.get("what") or "a run that is just starting"
    since = f", since {holder['since']}" if holder.get("since") else ""
    return f"{holder.get('what') or 'a run'}, process {holder['pid']}{since}"


class Lock:
    def __init__(self, name: str, what: str):
        self.name, self.what, self.held = name, what, False
        self.dir = locks_dir() / name

    def _holder(self) -> dict | None:
        try:
            return json.loads((self.dir / "holder.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def try_take(self) -> dict | None:
        """Take the lock. None: it is ours. Otherwise: who holds it."""
        locks_dir().mkdir(parents=True, exist_ok=True)
        holder = None
        for _ in range(5):
            try:
                os.mkdir(self.dir)                           # only one process can make it
            except FileExistsError:
                holder = self._holder()
                if holder is not None and alive(holder.get("pid")):
                    return holder
                if holder is None:
                    try:
                        age = time.time() - self.dir.stat().st_mtime
                    except OSError:
                        continue                             # released just now: try again
                    if age < YOUNG:                          # its holder is still writing its note
                        return {"pid": 0, "what": "a run that is just starting"}
                # Stale: its holder is gone. Move it aside (only one process can), then take it.
                grave = self.dir.with_name(f"{self.name}.stale-{os.getpid()}-{uuid.uuid4().hex[:8]}")
                try:
                    os.rename(self.dir, grave)
                except OSError:
                    time.sleep(0.2)
                    continue
                shutil.rmtree(grave, ignore_errors=True)
                continue
            except OSError as exc:
                raise LockTimeout(f"cannot make the lock {self.dir}: {exc}") from exc
            (self.dir / "holder.json").write_text(json.dumps({
                "pid": os.getpid(), "what": self.what,
                "since": dt.datetime.now().isoformat(timespec="seconds")}), encoding="utf-8")
            self.held = True
            return None
        return holder or {"pid": 0, "what": "a run that is just starting"}

    def wait(self, timeout: float, note=None) -> None:
        """Take the lock, waiting for whoever holds it. `note(holder)` is called once, the first time it has to wait."""
        t0, told = time.time(), False
        while True:
            holder = self.try_take()
            if holder is None:
                return
            if time.time() - t0 > timeout:
                raise LockTimeout(f"waited {int(timeout)}s for {describe(holder)}")
            if note and not told:
                note(holder)
                told = True
            time.sleep(1)

    def release(self) -> None:
        if not self.held:
            return
        self.held = False
        holder = self._holder()
        if holder is None or holder.get("pid") == os.getpid():      # never remove a lock someone took over
            shutil.rmtree(self.dir, ignore_errors=True)


def sweep() -> None:
    """Remove the guard locks of runs that are no longer running (a killed run leaves one)."""
    try:
        entries = list(locks_dir().iterdir())
    except OSError:
        return
    for d in entries:
        if not d.is_dir() or ".stale-" in d.name or not d.name.startswith(("spec-", "target-")):
            continue
        try:
            holder = json.loads((d / "holder.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not alive(holder.get("pid")):
            grave = d.with_name(f"{d.name}.stale-{os.getpid()}-{uuid.uuid4().hex[:8]}")
            try:
                os.rename(d, grave)
            except OSError:
                continue
            shutil.rmtree(grave, ignore_errors=True)


def claim(kind: str, path, what: str) -> Lock:
    """The guard: one run per codebase ("target") and per spec folder ("spec").
    Returns the held lock (release() it when the run ends), or raises Busy."""
    sweep()
    lock = Lock(lock_name(kind, path), what)
    holder = lock.try_take()
    if holder is not None:
        raise Busy(holder)
    return lock


@contextlib.contextmanager
def nitric_start(what: str):
    """Hold the machine's one `nitric start` slot for as long as the block runs."""
    lock = Lock("nitric-start", what)
    limit = float(os.environ.get("GAN_NITRIC_LOCK_WAIT", "7200"))
    lock.wait(limit, lambda h: print(f"   [tandem] waiting for another run's nitric start to finish ({describe(h)})",
                                     flush=True))
    try:
        yield
    finally:
        lock.release()


# --- starting two runs ---------------------------------------------------------------------------

@dataclass
class Run:
    name: str
    argv: list[str]
    env: dict | None = None
    cwd: str | None = None
    log: Path | None = None
    proc: subprocess.Popen | None = field(default=None, repr=False)


def launch(runs: list[Run], logs: Path) -> list[Run]:
    """Start every run now, each writing to its own log file, with nothing on stdin."""
    logs.mkdir(parents=True, exist_ok=True)
    for n, r in enumerate(runs, 1):
        r.log = logs / f"{n}-{r.name}.log"
        out = open(r.log, "w", encoding="utf-8", errors="replace")
        kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if WIN else {"start_new_session": True}
        try:
            r.proc = subprocess.Popen(r.argv, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                      env=r.env, cwd=r.cwd, **kw)
        finally:
            out.close()                                      # the child has its own handle
    return runs


def stop(runs: list[Run]) -> None:
    """Stop every run that is still going, and everything it started."""
    for r in runs:
        if r.proc is None or r.proc.poll() is not None:
            continue
        if WIN:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(r.proc.pid)], capture_output=True)
        else:
            import signal
            try:
                os.killpg(r.proc.pid, signal.SIGKILL)
            except OSError:
                pass
        try:
            r.proc.wait(30)
        except subprocess.TimeoutExpired:
            pass


def wait(runs: list[Run], timeout: float | None = None) -> list[int]:
    """Wait for every run. -> their exit codes, in order. Past `timeout` the rest are stopped (exit 124)."""
    t0 = time.time()
    try:
        while any(r.proc.poll() is None for r in runs):
            if timeout is not None and time.time() - t0 > timeout:
                stop(runs)
                break
            time.sleep(0.5)
    except KeyboardInterrupt:
        stop(runs)
        raise
    return [124 if r.proc.returncode is None else r.proc.returncode for r in runs]


def plan_run(spec_dir: Path, bash: str) -> tuple[Run, tuple[str, str]]:
    """One spec folder -> the command that runs it, and what it would collide on."""
    sys.path.insert(0, str(HERE))
    import target as T
    text = (spec_dir / "spec.md").read_text(encoding="utf-8")
    t = T.target_of(text)
    if t and t.get("codebase"):
        argv = [bash, (HERE / "gan.sh").as_posix(), t["codebase"], spec_dir.as_posix()]
        return Run(f"{t['codebase']}-{spec_dir.name}", argv), ("codebase", t["codebase"])
    return Run(spec_dir.name, [bash, (HERE / "rounds.sh").as_posix(), spec_dir.as_posix()]), ("spec", str(spec_dir))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("specs", nargs=2, type=Path, metavar="spec-dir", help="two spec folders: one run each")
    a = ap.parse_args(argv)
    dirs = [s.resolve() for s in a.specs]
    for d in dirs:
        if not (d / "spec.md").is_file():
            print(f"no spec.md in {d}", file=sys.stderr)
            return 2
    if os.path.normcase(str(dirs[0])) == os.path.normcase(str(dirs[1])):
        print(f"REFUSED: both runs name the same spec ({dirs[0]}). Two runs on one spec would share its run folder.",
              file=sys.stderr)
        return 2
    bash = os.environ.get("GAN_BASH", "bash")
    runs, keys = [], []
    for d in dirs:
        run, key = plan_run(d, bash)
        runs.append(run)
        keys.append(key)
    if keys[0] == keys[1] and keys[0][0] == "codebase":
        print(f"REFUSED: both specs build into the same codebase ({keys[0][1]}). Two runs on one codebase would race "
              "for its branches and worktrees. Give both specs to ONE run instead: "
              f"harness/gan.sh {keys[0][1]} <spec> <spec>", file=sys.stderr)
        return 2
    if runs[0].name == runs[1].name:                           # two spec folders with one name: keep the logs apart
        runs[1].name += "-2"
    root = Path(os.environ.get("GAN_TANDEM_LOGS") or HERE / ".tandem")
    logs = root / f"{dt.datetime.now():%Y%m%d-%H%M%S}-{os.getpid()}"
    launch(runs, logs)
    for n, r in enumerate(runs, 1):
        print(f"   run {n}  {r.name}  ->  {r.log}", flush=True)
    print("   both started; waiting for both. Neither has a terminal: a run that reaches a sign-off stops there.",
          flush=True)
    codes = wait(runs)
    for n, (r, code) in enumerate(zip(runs, codes), 1):
        print(f"   run {n}  {r.name}: exit {code}" + ("  (stopped at a sign-off: continue it on its own with --resume)"
                                                       if code == 8 else ""), flush=True)
    return 0 if all(c == 0 for c in codes) else 1


if __name__ == "__main__":
    raise SystemExit(main())
