"""universal.py — one watcher for every GAN_ecc queue, with a small API to drive it.

    start once:  watcher\\start-universal-watcher.cmd      (or: python watcher/universal.py)
    then:        http://127.0.0.1:8765/status, or the MCP tools in watcher/mcp_server.py

It replaces the three watcher windows without changing what they do. Each lane
runs the existing script's own `--once` pass, so every job, approval, report and
log is exactly what the old watcher wrote:
  - handoff  research/handoff-watch.sh --once   (Codex handoff jobs, signed in approved-jobs.txt)
  - research research/watch.sh --once           (question files in research/runs/_inbox)
  - checks   checks/watch.sh --once             (request files in checks/runs/_inbox)
  - claude   Claude Code jobs: a folder in research/handoffs with CLAUDE-PROMPT.md and READY,
             signed like any job (claude_sha below); and the work split: a Codex job whose
             approval line also says `route:claude` continues part by part on Claude Code
             while the Codex lane waits out a usage limit.

Safety:
  - Approval is never given here. A job runs only when its sha256 is in approved-jobs.txt;
    routing a Codex job to Claude needs `route:claude` on that same signed line.
  - An old watcher window that is still open keeps its lock. The `--once` call then exits
    without doing anything, so a job can never run twice. The lane reports it as held.
  - Usage limits: the handoff lane reads the old watcher's own "hit the usage limit; waiting
    until ... (Ns)" line and waits that long. A wait can also be set by hand (POST /wait).
  - Logs are append-only: watcher/state/universal.log. Live state: watcher/state/_alive.json.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PROJECTS = REPO.parent
H = Path(os.environ.get("HANDOFF_DIR") or REPO / "research" / "handoffs")
APPROVED = Path(os.environ.get("HANDOFF_APPROVED") or H / "approved-jobs.txt")
RESEARCH_INBOX = REPO / "research" / "runs" / "_inbox"
CHECKS_INBOX = REPO / "checks" / "runs" / "_inbox"
STATE = Path(os.environ.get("UNIVERSAL_STATE") or REPO / "watcher" / "state")
POLL = float(os.environ.get("UNIVERSAL_POLL", "30"))
PORT = int(os.environ.get("UNIVERSAL_PORT", "8765"))
NAME_OK = re.compile(r"^[A-Za-z0-9._-]{1,80}$")
LANES = ("handoff", "research", "checks", "claude")


def bash() -> str:
    for c in (os.environ.get("GAN_BASH"), r"C:\Program Files\Git\bin\bash.exe"):
        if c and Path(c).is_file():
            return c
    return "bash"


def now() -> dt.datetime:
    return dt.datetime.now().astimezone()


def stamp() -> str:
    return now().strftime("%Y-%m-%d %H:%M:%S")


def log(text: str) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    with open(STATE / "universal.log", "a", encoding="utf-8") as f:
        f.write(f"{stamp()} {text}\n")


# --- approvals (the same sha256 handoff-watch.sh computes) -----------------------------------

def job_sha(d: Path) -> str:
    h = hashlib.sha256()
    if (d / "sandbox").is_file():
        h.update((d / "sandbox").read_bytes())
    if (d / "model").is_file():
        h.update(b"model:" + (d / "model").read_bytes())
    h.update((d / "common.md").read_bytes())
    for p in sorted(d.glob("part-[0-9][0-9].md")):
        h.update(p.read_bytes())
    return h.hexdigest()


def claude_sha(d: Path) -> str:
    """A Claude Code job: its prompt plus its model and effort, so changing any of them needs a new signature."""
    h = hashlib.sha256(b"claude:")
    for name in ("claude-model", "CLAUDE-PROMPT.md"):
        if (d / name).is_file():
            h.update(name.encode() + b":" + (d / name).read_bytes())
    return h.hexdigest()


def approval_line(sha: str) -> str | None:
    if not APPROVED.is_file():
        return None
    for line in APPROVED.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith(sha + " "):
            return line
    return None


def open_job(d: Path) -> bool:
    return d.is_dir() and (d / "READY").exists() and not (d / "STOPPED").exists() and not (d / "DONE").exists() \
        and not (d / ".running").exists()


# --- lanes -------------------------------------------------------------------------------------

class Lane:
    def __init__(self, name: str):
        self.name = name
        self.busy = False
        self.wait_until: dt.datetime | None = None
        self.held = ""                 # "held by an old watcher" or ""
        self.last = ""                 # last result, one line
        self.lock = threading.Lock()

    def waiting(self) -> bool:
        return bool(self.wait_until and now() < self.wait_until)

    def state(self) -> dict:
        return {"busy": self.busy, "waiting_until": self.wait_until.isoformat() if self.waiting() else None,
                "held": self.held, "last": self.last}


class Universal:
    def __init__(self):
        self.lanes = {n: Lane(n) for n in LANES}
        self.stop = threading.Event()

    # each check() says whether the lane has work; each run() does one pass
    def run_script(self, lane: Lane, script: str, held_codes: tuple[int, ...]) -> subprocess.CompletedProcess:
        cmd = [bash(), script, "--once"]
        p = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if p.returncode in held_codes and "another" in (p.stderr + p.stdout):
            lane.held = "held by an old watcher window (its lock is live); nothing was run"
        else:
            lane.held = ""
        return p

    def handoff_check(self) -> bool:
        return any(open_job(d) and (d / "common.md").is_file() for d in H.iterdir()) if H.is_dir() else False

    def handoff_run(self, lane: Lane) -> None:
        before = (H / "_handoff-watch.log").read_text(encoding="utf-8", errors="replace") \
            if (H / "_handoff-watch.log").is_file() else ""
        p = self.run_script(lane, os.environ.get("UNIVERSAL_HANDOFF_SCRIPT") or "research/handoff-watch.sh", (2,))
        after = (H / "_handoff-watch.log").read_text(encoding="utf-8", errors="replace") \
            if (H / "_handoff-watch.log").is_file() else ""
        new = after[len(before):] if after.startswith(before) else after[-4000:]
        m = None
        for m in re.finditer(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) (\S+): (\S+) hit the usage limit; waiting until "
                             r"about ([^(]+?) \((\d+)s\)", new, re.M):
            pass
        if m:
            seen = dt.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").astimezone()
            lane.wait_until = seen + dt.timedelta(seconds=int(m.group(5)))
            lane.last = f"{m.group(2)} {m.group(3)} hit the Codex usage limit; waiting until about {m.group(4)}"
        else:
            last = [l for l in new.splitlines() if l.strip()]
            lane.last = (last[-1] if last else f"exit {p.returncode}")[:240]

    def inbox_check(self, inbox: Path, pattern: str) -> bool:
        return inbox.is_dir() and any(inbox.glob(pattern))

    def claude_jobs(self) -> list[Path]:
        return [d for d in sorted(H.iterdir()) if open_job(d) and (d / "CLAUDE-PROMPT.md").is_file()] \
            if H.is_dir() else []

    def routed_jobs(self) -> list[Path]:
        """Codex jobs signed with route:claude, while the Codex lane waits out a usage limit."""
        if not self.lanes["handoff"].waiting() or not H.is_dir():
            return []
        out = []
        for d in sorted(H.iterdir()):
            if open_job(d) and (d / "common.md").is_file() and not (d / "CLAUDE-PROMPT.md").is_file():
                line = approval_line(job_sha(d))
                if line and "route:claude" in line:
                    out.append(d)
        return out

    def claude_check(self) -> bool:
        return bool(self.claude_jobs() or self.routed_jobs())

    def claude_cmd(self, d: Path, prompt: str) -> list[str]:
        model, effort = "opus", "medium"
        if (d / "claude-model").is_file():
            parts = (d / "claude-model").read_text(encoding="utf-8").split()
            model, effort = (parts + [effort])[:2] if parts else (model, effort)
        env = os.environ.get("UNIVERSAL_CLAUDE_BIN", "")
        exe = json.loads(env) if env.startswith("[") else [env or shutil.which("claude") or "claude"]
        return exe + ["-p", prompt, "--model", model, "--effort", effort, "--dangerously-skip-permissions"]

    def claude_limit(self, lane: Lane, text: str) -> bool:
        m = re.search(r"usage limit reached\|(\d{9,})", text) or re.search(r"limit reached.*?resets? (?:at )?(\d{9,})", text)
        if m:
            lane.wait_until = dt.datetime.fromtimestamp(int(m.group(1))).astimezone()
            lane.last = f"Claude usage limit; waiting until {lane.wait_until:%I:%M %p}"
            return True
        if re.search(r"usage limit|rate limit", text, re.I):
            lane.wait_until = now() + dt.timedelta(hours=1)
            lane.last = "Claude usage limit (no reset time given); waiting an hour"
            return True
        return False

    def claude_run(self, lane: Lane) -> None:
        for d in self.claude_jobs():
            if not approval_line(claude_sha(d)):
                lane.last = f"{d.name}: not approved (claude sha256 {claude_sha(d)} is not in approved-jobs.txt)"
                (d / "STOPPED").write_text(f"not approved: claude sha256 {claude_sha(d)}\n", encoding="utf-8")
                log(f"claude {d.name}: not approved; parked")
                continue
            (d / ".running").mkdir()
            try:
                rel = d.relative_to(PROJECTS).as_posix()
                logf = d / "claude-output.log"
                with open(logf, "w", encoding="utf-8") as f:
                    f.write(f"started {stamp()} (universal watcher)\n")
                p = subprocess.run(self.claude_cmd(d, f"Read {rel}/CLAUDE-PROMPT.md and do exactly what it says."),
                                   cwd=PROJECTS, capture_output=True, text=True, encoding="utf-8", errors="replace")
                with open(logf, "a", encoding="utf-8") as f:
                    f.write(p.stdout + p.stderr + f"\nexit {p.returncode} {stamp()}\n")
                if self.claude_limit(lane, p.stdout + p.stderr):
                    log(f"claude {d.name}: {lane.last}")
                elif re.search(r"RESULT: DONE", p.stdout):
                    (d / "DONE").write_text(f"done {stamp()} (universal watcher, Claude Code)\n", encoding="utf-8")
                    lane.last = f"{d.name}: done"
                else:
                    (d / "STOPPED").write_text(f"stopped: see claude-output.log ({stamp()})\n", encoding="utf-8")
                    lane.last = f"{d.name}: did not finish; parked"
                log(f"claude {d.name}: {lane.last}")
            finally:
                (d / ".running").rmdir()
            return
        for d in self.routed_jobs():
            part = next((p for p in sorted(d.glob("part-[0-9][0-9].md")) if not (d / f"{p.stem}.done").exists()), None)
            if part is None:
                return
            (d / ".running").mkdir()
            try:
                prompt = (d / "common.md").read_text(encoding="utf-8") + "\n" + part.read_text(encoding="utf-8") + \
                    "\n\n(You are Claude Code, standing in for Codex while Codex waits out a usage limit; " \
                    "every rule above applies to you unchanged.)"
                p = subprocess.run(self.claude_cmd(d, prompt), cwd=PROJECTS, capture_output=True, text=True,
                                   encoding="utf-8", errors="replace")
                (d / f"{part.stem}-report.md").write_text(p.stdout, encoding="utf-8")
                (d / f"{part.stem}-claude.log").write_text(p.stderr + f"\nexit {p.returncode} {stamp()}\n",
                                                           encoding="utf-8")
                if self.claude_limit(lane, p.stdout + p.stderr):
                    pass
                elif "PART RESULT: DONE" in p.stdout:
                    (d / f"{part.stem}.done").write_text(f"done (universal watcher, Claude Code {stamp()})\n",
                                                         encoding="utf-8")
                    lane.last = f"{d.name}: {part.stem} done on Claude Code (routed)"
                else:
                    (d / "STOPPED").write_text(f"stopped at {part.stem} on Claude Code: see {part.stem}-report.md\n",
                                               encoding="utf-8")
                    lane.last = f"{d.name}: {part.stem} did not finish on Claude Code; parked"
                log(f"claude (routed) {d.name}: {lane.last}")
            finally:
                (d / ".running").rmdir()
            return

    def pass_once(self, name: str) -> bool:
        """One pass of one lane. Returns True when it did something."""
        lane = self.lanes[name]
        if lane.waiting() or not lane.lock.acquire(blocking=False):
            return False
        try:
            if name == "handoff" and self.handoff_check():
                lane.busy = True
                self.handoff_run(lane)
            elif name == "research" and self.inbox_check(RESEARCH_INBOX, "*.md"):
                lane.busy = True
                p = self.run_script(lane, os.environ.get("UNIVERSAL_RESEARCH_SCRIPT") or "research/watch.sh", (4,))
                lane.last = f"research pass: exit {p.returncode}"
            elif name == "checks" and self.inbox_check(CHECKS_INBOX, "*.req"):
                lane.busy = True
                p = self.run_script(lane, os.environ.get("UNIVERSAL_CHECKS_SCRIPT") or "checks/watch.sh", (2, 4))
                lane.last = f"checks pass: exit {p.returncode}"
            elif name == "claude" and self.claude_check():
                lane.busy = True
                self.claude_run(lane)
            else:
                return False
            if lane.held:
                lane.last = lane.held
            log(f"{name}: {lane.last}")
            return True
        except Exception as exc:          # a lane's failure is logged, never fatal to the others
            lane.last = f"error: {type(exc).__name__}: {exc}"[:240]
            log(f"{name}: {lane.last}")
            return False
        finally:
            lane.busy = False
            lane.lock.release()
            self.write_alive()

    def loop(self, name: str) -> None:
        while not self.stop.is_set():
            self.pass_once(name)
            self.stop.wait(POLL)

    _alive_lock = threading.Lock()

    def write_alive(self) -> None:
        """The heartbeat. Four lanes call it; one at a time, each through its own temp name, and a
        failure here is logged, never allowed to stop the lane that called it."""
        try:
            with self._alive_lock:
                STATE.mkdir(parents=True, exist_ok=True)
                tmp = STATE / f"_alive.json.{threading.get_ident()}.part"
                tmp.write_text(json.dumps({"at": stamp(), "pid": os.getpid(), "lanes": self.status()["lanes"]},
                                          indent=2), encoding="utf-8")
                for attempt in range(5):            # Windows refuses while another process has it open
                    try:
                        os.replace(tmp, STATE / "_alive.json")
                        break
                    except PermissionError:
                        if attempt == 4:
                            raise
                        time.sleep(0.2)
        except OSError as exc:
            log(f"heartbeat not written: {exc}")

    def status(self) -> dict:
        pending = {
            "handoff": [d.name for d in sorted(H.iterdir()) if open_job(d) and (d / "common.md").is_file()
                        and not (d / "CLAUDE-PROMPT.md").is_file()] if H.is_dir() else [],
            "claude": [d.name for d in self.claude_jobs()],
            "research": sorted(p.name for p in RESEARCH_INBOX.glob("*.md")) if RESEARCH_INBOX.is_dir() else [],
            "checks": sorted(p.name for p in CHECKS_INBOX.glob("*.req")) if CHECKS_INBOX.is_dir() else [],
        }
        return {"at": stamp(), "lanes": {n: l.state() for n, l in self.lanes.items()}, "pending": pending}

    # --- what the API and the MCP tools may do (never approve) ---------------------------------
    def submit_research(self, name: str, text: str) -> str:
        if not NAME_OK.match(name):
            raise ValueError("name: letters, digits, dot, dash, underscore only")
        RESEARCH_INBOX.mkdir(parents=True, exist_ok=True)
        part = RESEARCH_INBOX / f"{name}.part"
        part.write_text(text, encoding="utf-8")
        os.replace(part, RESEARCH_INBOX / f"{name}.md")
        log(f"api: research question {name} queued")
        return f"queued research/runs/_inbox/{name}.md"

    def submit_check(self, name: str, job: str, filter: str = "") -> str:
        if not NAME_OK.match(name) or not re.fullmatch(r"[a-z0-9-]{1,40}", job):
            raise ValueError("bad name or job")
        if filter and not re.fullmatch(r"[A-Za-z0-9_ .\-\[\]]{1,120}", filter):
            raise ValueError("bad filter")
        CHECKS_INBOX.mkdir(parents=True, exist_ok=True)
        part = CHECKS_INBOX / f"{name}.part"
        part.write_text(f"job: {job}\n" + (f"filter: {filter}\n" if filter else ""), encoding="utf-8")
        os.replace(part, CHECKS_INBOX / f"{name}.req")
        log(f"api: check {name} ({job}) queued")
        return f"queued checks/runs/_inbox/{name}.req (checks/watch.sh decides whether the job is known)"

    def ready_handoff(self, job: str) -> str:
        d = H / job
        if not NAME_OK.match(job) or not d.is_dir():
            raise ValueError("no such job folder")
        (d / "READY").touch()
        log(f"api: {job} marked READY (it runs only if signed)")
        return f"{job} marked READY; it runs only when its sha256 is in approved-jobs.txt"

    def set_wait(self, lane: str, minutes: float | None = None, until: str | None = None) -> str:
        if lane not in self.lanes:
            raise ValueError(f"lane is one of {LANES}")
        l = self.lanes[lane]
        if until:
            l.wait_until = dt.datetime.fromisoformat(until).astimezone()
        elif minutes is not None:
            l.wait_until = now() + dt.timedelta(minutes=float(minutes)) if minutes > 0 else None
        else:
            l.wait_until = None
        log(f"api: {lane} wait {'cleared' if not l.wait_until else 'until ' + l.wait_until.isoformat()}")
        return f"{lane}: {'no wait' if not l.wait_until else 'waits until ' + l.wait_until.strftime('%Y-%m-%d %I:%M %p')}"


try:                                   # request bodies; module level so FastAPI can resolve them
    from pydantic import BaseModel

    class Research(BaseModel):
        name: str
        text: str

    class Check(BaseModel):
        name: str
        job: str
        filter: str = ""

    class Wait(BaseModel):
        lane: str
        minutes: float | None = None
        until: str | None = None
except ImportError:                    # the lanes and their tests need no web stack
    BaseModel = None


def make_app(u: Universal):
    from fastapi import FastAPI, HTTPException

    app = FastAPI(title="GAN_ecc universal watcher", description=__doc__)

    def guard(fn, *a, **k):
        try:
            return {"ok": True, "result": fn(*a, **k)}
        except (ValueError, OSError) as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/status")
    def status():
        return u.status()

    @app.post("/research")
    def research(r: Research):
        return guard(u.submit_research, r.name, r.text)

    @app.post("/check")
    def check(c: Check):
        return guard(u.submit_check, c.name, c.job, c.filter)

    @app.post("/handoff/{job}/ready")
    def ready(job: str):
        return guard(u.ready_handoff, job)

    @app.post("/wait")
    def wait(w: Wait):
        return guard(u.set_wait, w.lane, w.minutes, w.until)

    @app.post("/kick/{lane}")
    def kick(lane: str):
        if lane not in u.lanes:
            raise HTTPException(status_code=400, detail=f"lane is one of {LANES}")
        threading.Thread(target=u.pass_once, args=(lane,), daemon=True).start()
        return {"ok": True, "result": f"{lane}: one pass started"}

    return app


def single_instance() -> None:
    """Refuse a second copy. The heartbeat file decides, not os.kill: on Windows, os.kill(pid, 0)
    terminates the process instead of probing it."""
    alive = STATE / "_alive.json"
    if alive.is_file() and time.time() - alive.stat().st_mtime < 3 * POLL + 5:
        try:
            pid = json.loads(alive.read_text(encoding="utf-8")).get("pid")
        except ValueError:
            pid = None
        if pid != os.getpid():
            sys.exit(f"another universal watcher is running (pid {pid}; its heartbeat is fresh)")
    STATE.mkdir(parents=True, exist_ok=True)


def main() -> int:
    single_instance()
    # Everything the process would print goes to a file, never the console: on Windows a click in
    # the console window ("Select" mode) freezes any thread that writes to it, and with it a lane.
    console = open(STATE / "console.log", "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = console
    threading.excepthook = lambda a: log(f"thread {a.thread.name} crashed: {a.exc_type.__name__}: {a.exc_value}")
    u = Universal()
    log(f"universal watcher started (pid {os.getpid()}), port {PORT}, poll {POLL:g}s")
    for name in LANES:
        threading.Thread(target=u.loop, args=(name,), daemon=True, name=f"lane-{name}").start()
    import uvicorn
    uvicorn.run(make_app(u), host="127.0.0.1", port=PORT, log_level="warning")
    u.stop.set()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
