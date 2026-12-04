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
  - overseer a scheduled, signed OVERSEER-CARD runs the fixed Overseer CLI for one board card.

Safety:
  - Approval is never given here. A job runs only when its sha256 is in approved-jobs.txt;
    routing a Codex job to Claude needs `route:claude` on that same signed line.
  - An old watcher window that is still open keeps its lock. The `--once` call then exits
    without doing anything, so a job can never run twice. The lane reports it as held.
  - Usage limits: the handoff lane reads the old watcher's own "hit the usage limit; waiting
    until ... (Ns)" line and waits that long. A wait can also be set by hand (POST /wait).
  - Logs are append-only: watcher/state/universal.log. Live state: watcher/state/_alive.json.
  - One-time schedules release staged handoffs into their normal lane at or after an ISO timestamp.
    The schedule records the job hash; editing a prompt or model requires updating the schedule
    and obtaining approval for the new hash. Schedule tools cannot sign jobs.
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

import fsdag_drift_jobs as drift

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
LANES = ("handoff", "research", "checks", "claude", "overseer")
SCHEDULED_LANES = ("handoff", "claude", "overseer")
OVERSEER_MODELS = ("opus", "gpt-6.2-sol")
PANE_OUTPUT = sys.stdout if os.environ.get("GAN_WATCHER_PANE") == "1" else None


def overseer_card(raw: bytes) -> tuple[str, str | None]:
    lines = raw.decode("ascii").strip().splitlines()
    if not lines or not re.fullmatch(r"[0-9a-f]{64}", lines[0]) or len(lines) > 2:
        raise ValueError("OVERSEER-CARD needs one card fingerprint and an optional model")
    model = lines[1] if len(lines) == 2 else None
    if model is not None and model not in OVERSEER_MODELS:
        raise ValueError("unsupported Overseer model")
    return lines[0], model


def bash() -> str:
    for c in (os.environ.get("GAN_BASH"), r"C:\Program Files\Git\bin\bash.exe"):
        if c and Path(c).is_file():
            return c
    return "bash"


def now() -> dt.datetime:
    return dt.datetime.now().astimezone()


def clock_reset(hour: int, minute: int, half: str, zone: str | None = None) -> dt.datetime | None:
    """The next hour:minute am/pm, today or tomorrow, in `zone` (else local); None if not a time."""
    if not (1 <= hour <= 12 and 0 <= minute <= 59):
        return None
    tz = None
    if zone:
        try:
            from zoneinfo import ZoneInfo
            tz = ZoneInfo(zone)
        except Exception:
            tz = None
    current = now().astimezone(tz) if tz else now()
    at = current.replace(hour=hour % 12 + (12 if half == "p" else 0), minute=minute, second=0, microsecond=0)
    if at <= current:
        at += dt.timedelta(days=1)
    return at.astimezone()


def stamp() -> str:
    return now().strftime("%Y-%m-%d %H:%M:%S")


def log(text: str) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    line = f"{stamp()} {text}"
    with open(STATE / "universal.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")
    if PANE_OUTPUT is not None:
        print(line, file=PANE_OUTPUT, flush=True)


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


def report_done(d: Path) -> bool:
    """A Claude job whose report.md ends with "PART RESULT: DONE" finished, even if its final message
    did not repeat the line (job cache-snapshot, 2026-12-01). STOPPED, or no result line, stays STOPPED."""
    try:
        lines = [l.strip() for l in (d / "report.md").read_text(encoding="utf-8", errors="replace").splitlines()]
    except OSError:
        return False
    lines = [l for l in lines if l]
    return bool(lines) and lines[-1] == "PART RESULT: DONE"


def open_job(d: Path) -> bool:
    return d.is_dir() and (d / "READY").exists() and not (d / "STOPPED").exists() and not (d / "DONE").exists() \
        and not (d / ".running").exists()


# --- lanes -------------------------------------------------------------------------------------

class Lane:
    def __init__(self, name: str):
        self.name = name
        self.busy = False
        self.current_job: str | None = None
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
        self.schedule_lock = threading.Lock()
        self.usage_lock = threading.Lock()
        self.usage = self.read_state("usage")
        for name, entry in self.usage.items():
            if name in self.lanes and entry["wait_until"]:
                self.lanes[name].wait_until = dt.datetime.fromisoformat(entry["wait_until"])

    def read_state(self, name: str) -> dict:
        path = STATE / f"{name}.json"
        if not path.exists():
            return {}
        return json.loads(path.read_text(encoding="utf-8"))

    def write_state(self, name: str, data: dict) -> None:
        STATE.mkdir(parents=True, exist_ok=True)
        draft = STATE / f"{name}.json.part"
        draft.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        os.replace(draft, STATE / f"{name}.json")

    def record_wait(self, lane: Lane, until: dt.datetime | None, source: str) -> None:
        with self.usage_lock:
            lane.wait_until = until
            observations = dict(self.usage)
            entry = dict(observations.get(lane.name, {}))
            entry.update(wait_until=until.isoformat() if until else None, source=source,
                         updated_at=now().isoformat())
            if source != "manual":
                entry["last_limit"] = {"observed_at": entry["updated_at"],
                                       "wait_until": entry["wait_until"], "source": source}
            observations[lane.name] = entry
            self.write_state("usage", observations)
            self.usage = observations

    def list_schedules(self) -> list[dict]:
        with self.schedule_lock:
            return sorted(self.read_state("schedules").values(), key=lambda s: (s["run_at"], s["job"]))

    def handoff_folder(self, job: str) -> Path:
        d = H / job
        if (not NAME_OK.fullmatch(job) or job in (".", "..") or not d.is_dir()
                or d.resolve() != H.resolve() / d.name):
            raise ValueError("no such job folder")
        return d

    def schedule_target(self, d: Path) -> tuple[str, str]:
        claude = (d / "CLAUDE-PROMPT.md").is_file()
        codex = (d / "common.md").is_file()
        card = d / "OVERSEER-CARD"
        if card.is_file() and not claude and not codex:
            raw = card.read_bytes()
            overseer_card(raw)
            return "overseer", hashlib.sha256(b"overseer:\0" + raw).hexdigest()
        if claude and not codex and (d / "CLAUDE-PROMPT.md").stat().st_size:
            if card.exists():
                raise ValueError("stage exactly one handoff type")
            return "claude", claude_sha(d)
        if codex and not claude and (d / "common.md").stat().st_size and any(d.glob("part-[0-9][0-9].md")):
            if card.exists():
                raise ValueError("stage exactly one handoff type")
            return "handoff", job_sha(d)
        raise ValueError("stage OVERSEER-CARD, CLAUDE-PROMPT.md, or common.md with part-NN.md files")

    def save_schedule(self, job: str, run_at: str, description: str, paused: bool = False) -> dict:
        when = dt.datetime.fromisoformat(run_at)
        if when.utcoffset() is None:
            raise ValueError("run_at must include a UTC offset")
        if not description.strip():
            raise ValueError("description must not be empty")
        with self.schedule_lock:
            schedules = self.read_state("schedules")
            key = job.casefold()
            if schedules.get(key, {}).get("released_at"):
                raise ValueError("this schedule has been released; stage a new job for another run")
            d = self.handoff_folder(job)
            if any((d / marker).exists() for marker in ("READY", "DONE", "STOPPED", ".running")):
                raise ValueError("schedule a staged job without READY, DONE, STOPPED or .running")
            lane, sha = self.schedule_target(d)
            entry = {"job": job, "lane": lane, "run_at": when.astimezone(dt.timezone.utc).isoformat(),
                     "description": description.strip(), "paused": paused, "sha256": sha,
                     "released_at": None, "blocked": None}
            schedules[key] = entry
            self.write_state("schedules", schedules)
            return entry

    def release_schedules(self, lane: str) -> None:
        with self.schedule_lock:
            schedules = self.read_state("schedules")
            changed = False
            for entry in schedules.values():
                if entry["lane"] != lane or entry["paused"] or entry["released_at"]:
                    continue
                if now() < dt.datetime.fromisoformat(entry["run_at"]):
                    continue
                job = entry["job"]
                try:
                    d = self.handoff_folder(job)
                    ready = d / "READY"
                    if not ready.exists():
                        if any((d / marker).exists() for marker in ("DONE", "STOPPED", ".running")):
                            raise ValueError("job has DONE, STOPPED or .running")
                        if self.schedule_target(d) != (lane, entry["sha256"]):
                            raise ValueError("job content changed; save the schedule again")
                        if not approval_line(entry["sha256"]):
                            raise ValueError("waiting for signed approval")
                        ready.touch(exist_ok=False)
                    # If the watcher stopped after creating READY, record the release on retry.
                    entry["released_at"] = now().astimezone(dt.timezone.utc).isoformat()
                    entry["blocked"] = None
                    changed = True
                    log(f"schedule: {job} released to {lane}")
                except (OSError, ValueError) as exc:
                    if entry["blocked"] != str(exc):
                        entry["blocked"] = str(exc)
                        changed = True
                        log(f"schedule: {job} blocked: {exc}")
            if changed:
                self.write_state("schedules", schedules)

    # each check() says whether the lane has work; each run() does one pass
    def run_script(self, lane: Lane, script: str, held_codes: tuple[int, ...], *, env=None) -> subprocess.CompletedProcess:
        cmd = [bash(), script, "--once"]
        p = subprocess.run(cmd, cwd=REPO, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if p.returncode in held_codes and "another" in (p.stderr + p.stdout):
            lane.held = "held by an old watcher window (its lock is live); nothing was run"
        else:
            lane.held = ""
        return p

    def handoff_check(self) -> bool:
        return H.is_dir() and any(open_job(d) and (d / "common.md").is_file()
                                  and not (d / "CLAUDE-PROMPT.md").is_file()
                                  and not (d / "OVERSEER-CARD").exists() for d in H.iterdir())

    def handoff_run(self, lane: Lane) -> None:
        before = (H / "_handoff-watch.log").read_text(encoding="utf-8", errors="replace") \
            if (H / "_handoff-watch.log").is_file() else ""
        env = {**os.environ, "UNIVERSAL_DRIFT_DIR": (STATE / drift.DIRECTORY).as_posix()}
        p = self.run_script(lane, os.environ.get("UNIVERSAL_HANDOFF_SCRIPT") or "research/handoff-watch.sh", (2,), env=env)
        after = (H / "_handoff-watch.log").read_text(encoding="utf-8", errors="replace") \
            if (H / "_handoff-watch.log").is_file() else ""
        new = after[len(before):] if after.startswith(before) else after[-4000:]
        m = None
        for m in re.finditer(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) (\S+): (\S+) hit the usage limit; waiting until "
                             r"about ([^(]+?) \((\d+)s\)", new, re.M):
            pass
        if m:
            seen = dt.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").astimezone()
            self.record_wait(lane, seen + dt.timedelta(seconds=int(m.group(5))), "codex-limit")
            lane.last = f"{m.group(2)} {m.group(3)} hit the Codex usage limit; waiting until about {m.group(4)}"
        else:
            last = [l for l in new.splitlines() if l.strip()]
            lane.last = (last[-1] if last else f"exit {p.returncode}")[:240]

    def inbox_check(self, inbox: Path, pattern: str) -> bool:
        return inbox.is_dir() and any(inbox.glob(pattern))

    def claude_jobs(self) -> list[Path]:
        return [d for d in sorted(H.iterdir()) if open_job(d) and (d / "CLAUDE-PROMPT.md").is_file()
                and not (d / "OVERSEER-CARD").exists()] \
            if H.is_dir() else []

    def routed_jobs(self) -> list[Path]:
        """Codex jobs signed with route:claude, while the Codex lane waits out a usage limit."""
        if not self.lanes["handoff"].waiting() or not H.is_dir():
            return []
        out = []
        for d in sorted(H.iterdir()):
            if (open_job(d) and (d / "common.md").is_file() and not (d / "CLAUDE-PROMPT.md").is_file()
                    and not (d / "OVERSEER-CARD").exists()):
                line = approval_line(job_sha(d))
                if line and "route:claude" in line:
                    out.append(d)
        return out

    def claude_check(self) -> bool:
        return bool(self.claude_jobs() or self.routed_jobs())

    def claude_cmd(self, d: Path, prompt: str) -> list[str]:
        model, effort = "opus", "medium"
        limits = []
        if (d / "claude-model").is_file():
            parts = (d / "claude-model").read_text(encoding="utf-8").split()
            # Andrew 2026-12-03 9:29 PM: "I bought 5 dollars of usage credits see if we can use fable 5.2".
            # Optional tokens after model and effort: budget=<usd> -> --max-budget-usd, turns=<n> -> --max-turns.
            extra = [x for x in parts if "=" in x]
            parts = [x for x in parts if "=" not in x]
            model, effort = (parts + [effort])[:2] if parts else (model, effort)
            for item in extra:
                key, _, value = item.partition("=")
                if key == "budget" and re.fullmatch(r"\d{1,3}(\.\d{1,2})?", value):
                    limits += ["--max-budget-usd", value]
                elif key == "turns" and re.fullmatch(r"\d{1,4}", value):
                    limits += ["--max-turns", value]
                else:
                    raise ValueError(f"claude-model: unknown or malformed {item!r} (budget=<usd> or turns=<n>)")
        env = os.environ.get("UNIVERSAL_CLAUDE_BIN", "")
        exe = json.loads(env) if env.startswith("[") else [env or shutil.which("claude") or "claude"]
        # Andrew 2026-12-02 3:58 PM: "the research runs are supposed to strictly live off of it" (Codex). Claude-lane
        # jobs build watcher and infrastructure code from a research map; they do not browse. UNIVERSAL_CLAUDE_WEB=1 undoes it.
        web = [] if os.environ.get("UNIVERSAL_CLAUDE_WEB") == "1" else ["--disallowedTools", "WebFetch,WebSearch"]
        return exe + ["-p", prompt, "--model", model, "--effort", effort, "--dangerously-skip-permissions"] + web + limits

    def claude_limit(self, lane: Lane, text: str) -> bool:
        m = re.search(r"usage limit reached\|(\d{9,10})\b", text, re.I) or re.search(
            r"limit reached.*?resets? (?:at )?(\d{9,10})\b", text, re.I)
        if m:
            self.record_wait(lane, dt.datetime.fromtimestamp(int(m.group(1))).astimezone(), "claude-limit")
            lane.last = f"Claude usage limit; waiting until {lane.wait_until:%I:%M %p}"
            return True
        # 2026-12-01: "You've hit your 5-hour limit · resets 1:50am (America/Denver)" did not match
        # and the job was parked. A 12-hour reset time, with or without minutes, is the next such
        # time (today or tomorrow) in the zone the message names, else Andrew's local zone.
        m = re.search(r"you(?:'|’)ve hit your\b[^\n]{0,40}?\blimit\b[^\n]*?\bresets?\s+(?:at\s+)?"
                      r"(\d{1,2})(?::(\d{2}))?\s*([ap])\.?m\.?(?:\s*\(([A-Za-z_]+/[A-Za-z_/]+)\))?", text, re.I)
        if m:
            until = clock_reset(int(m.group(1)), int(m.group(2) or 0), m.group(3).lower(), m.group(4))
            if until is not None:
                self.record_wait(lane, until, "claude-limit")
                lane.last = f"Claude usage limit; waiting until {until:%I:%M %p}, then retrying the same job"
                return True
        if re.search(r"(?:usage|rate|weekly|session) limit|you(?:'|’)ve hit your\b[^\n]{0,40}?\blimit", text, re.I):
            self.record_wait(lane, now() + dt.timedelta(hours=1), "claude-limit-estimated")
            lane.last = "Claude usage limit (no reset time given); waiting an hour"
            return True
        return False

    def drift_release(self, job: str) -> None:
        # Andrew 2026-12-03 12:03 PM: "implement B2 and B3 as a dry run and gurantee A4 as a finalized check"
        try:
            drift.release(STATE, job)
        except FileExistsError:
            pass  # A usage-limit retry or a routed part keeps the original baseline.
        except OSError as error:
            log(f"drift {job}: cannot record release: {error}")

    def claude_run(self, lane: Lane) -> None:
        for d in self.claude_jobs():
            if not approval_line(claude_sha(d)):
                lane.last = f"{d.name}: not approved (claude sha256 {claude_sha(d)} is not in approved-jobs.txt)"
                (d / "STOPPED").write_text(f"not approved: claude sha256 {claude_sha(d)}\n", encoding="utf-8")
                log(f"claude {d.name}: not approved; parked")
                continue
            (d / ".running").mkdir()
            lane.current_job = d.name
            try:
                self.drift_release(d.name)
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
                elif re.search(r"RESULT: DONE", p.stdout) or (report_done(d) and "RESULT: STOPPED" not in p.stdout):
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
            lane.current_job = d.name
            try:
                self.drift_release(d.name)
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

    def overseer_jobs(self) -> list[Path]:
        return [d for d in sorted(H.iterdir()) if open_job(d) and (d / "OVERSEER-CARD").is_file()
                and not (d / "common.md").exists() and not (d / "CLAUDE-PROMPT.md").exists()] \
            if H.is_dir() else []

    def overseer_run(self, lane: Lane) -> None:
        d = self.overseer_jobs()[0]
        lane.current_job = d.name
        card = (d / "OVERSEER-CARD").read_bytes()
        target, sha = self.schedule_target(d)
        with self.schedule_lock:
            entry = self.read_state("schedules").get(d.name.casefold(), {})
            if target != lane.name or not entry.get("released_at") or entry["sha256"] != sha or not approval_line(sha):
                (d / "STOPPED").write_text("Overseer needs the same signed and released schedule.\n", encoding="utf-8")
                lane.last = f"{d.name}: signed schedule required"
                return
        # Pass the same bytes we checked, even if the staged file changes during execution.
        if hashlib.sha256(b"overseer:\0" + card).hexdigest() != sha:
            return
        # The Overseer CLI owns the process lock, including for calls made directly in a terminal.
        fingerprint, model = overseer_card(card)
        env = dict(os.environ, OVERSEER_MODEL=model) if model else None
        p = subprocess.run([bash(), "overseer/run.sh", "--card", fingerprint], env=env,
                           cwd=REPO, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        if p.returncode == 2 and "run.py: another overseer is running" in p.stderr:
            lane.last = f"{d.name}: waiting for the current Overseer invocation"
            return
        with (d / "overseer-output.log").open("a", encoding="utf-8") as output:
            output.write(f"{p.stdout}{p.stderr}\nexit {p.returncode} {stamp()}\n")
        if p.returncode == 75:
            reset = re.search(r"^OVERSEER_WRITER_LIMIT (\d{1,10})$", p.stdout, re.M)
            epoch = int(reset[1]) if reset else 0
            deadline = dt.datetime.fromtimestamp(epoch, dt.timezone.utc) if epoch else None
            if not deadline or deadline <= now():
                self.record_wait(lane, now() + dt.timedelta(hours=1), "overseer-writer-limit-estimated")
            else:
                self.record_wait(lane, deadline, "overseer-writer-limit")
            lane.last = f"{d.name}: spec writer hit a usage limit; will retry after the hold"
            return
        result = {0: "completed", 3: "needs your answer"}.get(p.returncode, "parked; see overseer-output.log")
        marker = "DONE" if p.returncode in (0, 3) else "STOPPED"
        (d / marker).write_text(f"{result} ({stamp()})\n", encoding="utf-8")
        lane.last = f"{d.name}: {result}"

    def pass_once(self, name: str) -> bool:
        """One pass of one lane. Returns True when it did something."""
        lane = self.lanes[name]
        if lane.waiting() or (name == "overseer" and any(self.lanes[n].waiting() for n in ("handoff", "claude"))) \
                or not lane.lock.acquire(blocking=False):
            return False
        try:
            if name in SCHEDULED_LANES:
                try:
                    self.release_schedules(name)
                except (OSError, ValueError) as exc:
                    log(f"schedule: {name} could not read or save schedules: {exc}")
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
            elif name == "overseer" and self.overseer_jobs():
                lane.busy = True
                self.overseer_run(lane)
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
            lane.current_job = None
            lane.lock.release()
            self.write_alive()

    def loop(self, name: str) -> None:
        while not self.stop.is_set():
            self.pass_once(name)
            self.stop.wait(POLL)

    _alive_lock = threading.Lock()

    def write_alive(self) -> None:
        """The heartbeat. Lanes call it one at a time, each through its own temp name, and a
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

    def current_job(self, lane: Lane) -> str | None:
        if not lane.busy:
            return None
        if lane.current_job:
            return lane.current_job
        if lane.name == "handoff":
            claude_job = self.lanes["claude"].current_job
            return next((p.parent.name for p in H.glob("*/.running") if p.parent.name != claude_job
                         and not (p.parent / "CLAUDE-PROMPT.md").exists()), None)
        markers = {
            "research": Path(os.environ.get("RESEARCH_RUNS") or RESEARCH_INBOX.parent) / "_watch.lock/current",
            "checks": Path(os.environ.get("CHECKS_RUNS") or CHECKS_INBOX.parent) / "_lock/current",
        }
        marker = markers.get(lane.name)
        if marker is not None:
            try:
                name = marker.read_text(encoding="utf-8").strip()
                return name if NAME_OK.fullmatch(name) else None
            except OSError:
                pass
        return None

    def status(self) -> dict:
        pending = {
            "handoff": [d.name for d in sorted(H.iterdir()) if open_job(d) and (d / "common.md").is_file()
                        and not (d / "CLAUDE-PROMPT.md").is_file()
                        and not (d / "OVERSEER-CARD").exists()] if H.is_dir() else [],
            "claude": [d.name for d in self.claude_jobs()],
            "overseer": [d.name for d in self.overseer_jobs()],
            "research": sorted(p.name for p in RESEARCH_INBOX.glob("*.md")) if RESEARCH_INBOX.is_dir() else [],
            "checks": sorted(p.name for p in CHECKS_INBOX.glob("*.req")) if CHECKS_INBOX.is_dir() else [],
        }
        with self.usage_lock:
            usage = dict(self.usage)
        return {"at": stamp(), "lanes": {n: {**l.state(), "current_job": self.current_job(l)}
                                          for n, l in self.lanes.items()},
                "pending": pending, "usage": usage}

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

    def check_result(self, name: str) -> dict:
        """The newest run of a check request: still queued, running, or finished with its exit code and output tail."""
        if not NAME_OK.match(name):
            raise ValueError("bad name")
        runs = CHECKS_INBOX.parent
        if (CHECKS_INBOX / f"{name}.req").exists():
            return {"name": name, "state": "queued"}
        done = sorted(d for d in runs.glob(f"{name}-*") if d.is_dir())
        if not done:
            refused = runs / "_refused"
            hit = sorted(refused.glob(f"{name}*")) if refused.is_dir() else []
            return {"name": name, "state": "refused" if hit else "unknown",
                    "detail": hit[-1].read_text(encoding="utf-8", errors="replace")[-800:] if hit and hit[-1].is_file() else ""}
        d = done[-1]
        out = (d / "output.log").read_text(encoding="utf-8", errors="replace") if (d / "output.log").is_file() else ""
        if not (d / "exit").is_file():
            return {"name": name, "state": "running", "folder": d.name}
        return {"name": name, "state": "finished", "folder": d.name,
                "exit": (d / "exit").read_text().strip(), "output_tail": out[-4000:]}

    def ready_handoff(self, job: str) -> str:
        with self.schedule_lock:
            entry = self.read_state("schedules").get(job.casefold())
            if entry and not entry["released_at"]:
                raise ValueError("this job has a schedule; edit its schedule to change release time")
            d = self.handoff_folder(job)
            if (d / "OVERSEER-CARD").exists():
                raise ValueError("Overseer jobs must be released through a schedule")
            (d / "READY").touch()
        log(f"api: {job} marked READY (it runs only if signed)")
        return f"{job} marked READY; it runs only when its sha256 is in approved-jobs.txt"

    def set_wait(self, lane: str, minutes: float | None = None, until: str | None = None) -> str:
        if lane not in self.lanes:
            raise ValueError(f"lane is one of {LANES}")
        l = self.lanes[lane]
        if until:
            deadline = dt.datetime.fromisoformat(until).astimezone()
        elif minutes is not None:
            deadline = now() + dt.timedelta(minutes=float(minutes)) if minutes > 0 else None
        else:
            deadline = None
        self.record_wait(l, deadline, "manual")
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

    class Schedule(BaseModel):
        job: str
        run_at: str
        description: str
        paused: bool = False
except ImportError:                    # the lanes and their tests need no web stack
    BaseModel = None


def make_app(u: Universal):
    from fastapi import FastAPI, HTTPException
    from fastapi.responses import FileResponse

    app = FastAPI(title="GAN_ecc universal watcher", description=__doc__)

    def guard(fn, *a, **k):
        try:
            return {"ok": True, "result": fn(*a, **k)}
        except (ValueError, OSError) as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/status")
    def status():
        return u.status()

    @app.get("/overview")
    def overview():
        return FileResponse(REPO / "watcher" / "overview.html", media_type="text/html",
                            headers={"Cache-Control": "no-store"})

    @app.get("/overview-data")
    def overview_data():
        path = STATE / "overview-data.json"
        if not path.is_file():
            return {"journal": [], "quotas": []}
        return FileResponse(path, media_type="application/json", headers={"Cache-Control": "no-store"})

    @app.post("/research")
    def research(r: Research):
        return guard(u.submit_research, r.name, r.text)

    @app.get("/check/{name}")
    def check_result(name: str):
        return guard(u.check_result, name)

    @app.post("/check")
    def check(c: Check):
        return guard(u.submit_check, c.name, c.job, c.filter)

    @app.post("/handoff/{job}/ready")
    def ready(job: str):
        return guard(u.ready_handoff, job)

    @app.post("/wait")
    def wait(w: Wait):
        return guard(u.set_wait, w.lane, w.minutes, w.until)

    @app.get("/schedule")
    def schedules():
        return guard(u.list_schedules)

    @app.post("/schedule")
    def save_schedule(s: Schedule):
        return guard(u.save_schedule, s.job, s.run_at, s.description, s.paused)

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
    drift_jobs = drift.DriftJobs(REPO, H, STATE, log)
    threading.Thread(target=drift_jobs.run, args=(u.stop,), daemon=True, name="fsdag-drift").start()
    for name in LANES:
        threading.Thread(target=u.loop, args=(name,), daemon=True, name=f"lane-{name}").start()
    import uvicorn
    uvicorn.run(make_app(u), host="127.0.0.1", port=PORT, log_level="warning")
    u.stop.set()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
