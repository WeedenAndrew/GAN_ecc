"""Restart only the Watcher pane's universal watcher, the way start_gan_panes.py starts it.

Andrew 2026-12-01 2:55 AM: "establish a claude code run to refresh the watcher window". Run through
watcher\\refresh-watcher.cmd. It:

1. refuses (exit 2) when any lane is busy or holds a job, or when a job has READY and no DONE/STOPPED;
2. ends the running universal watcher (its process tree: the venv launcher and its child);
3. waits for the pane labelled Watcher to show its shell prompt, then runs the same command
   start_gan_panes.py runs there (run-watcher-in-herdr.ps1, which archives the old heartbeat);
4. waits for a fresh _alive.json from a new pid and prints that pid.

--after JOB waits (up to 30 minutes) until JOB has DONE or STOPPED and the Claude lane is idle, then
refreshes; a job launches it detached as its last step, since the watcher running that job must not be
restarted from inside it (restart_gan.py's rule stays). --dry-run checks the same refusals and prints the plan.

It never touches the cache, the job notifier, the Overview or the Overseer panes. Output is also appended to
watcher/state/refresh-watcher.log.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import urlopen

WATCHER = Path(__file__).resolve().parent
REPO = WATCHER.parent
STATE = WATCHER / "state"
HANDOFFS = REPO / "research" / "handoffs"
LOG = STATE / "refresh-watcher.log"
AFTER_WAIT = 30 * 60
STOP_WAIT = 25
PROMPT_WAIT = 30
ALIVE_WAIT = 90
LANES = ("handoff", "research", "checks", "claude", "overseer")


def log(text):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}"
    print(line, flush=True)
    try:
        STATE.mkdir(exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as stream:
            stream.write(line + "\n")
    except OSError:
        pass


def lane_state():
    """{lane: {busy, current_job, ...}} from the live watcher, else its heartbeat; None if neither."""
    try:
        with urlopen("http://127.0.0.1:8765/status", timeout=5) as response:
            lanes = json.load(response)["lanes"]
    except Exception:
        try:
            lanes = json.loads((STATE / "_alive.json").read_text(encoding="utf-8"))["lanes"]
        except (OSError, ValueError, KeyError):
            return None
    return lanes if isinstance(lanes, dict) else None


def heartbeat():
    try:
        path = STATE / "_alive.json"
        return json.loads(path.read_text(encoding="utf-8")).get("pid"), path.stat().st_mtime
    except (OSError, ValueError):
        return None, 0.0


def open_jobs(handoffs=HANDOFFS, skip=None):
    """Jobs with READY and neither DONE nor STOPPED: the watcher would pick them up or is running them."""
    out = []
    for d in sorted(handoffs.iterdir()) if handoffs.is_dir() else ():
        if d.is_dir() and d.name != skip and (d / "READY").exists() \
                and not (d / "DONE").exists() and not (d / "STOPPED").exists():
            out.append(d.name)
    return out


def finished(job, handoffs=HANDOFFS):
    return (handoffs / job / "DONE").exists() or (handoffs / job / "STOPPED").exists()


def processes():
    value = subprocess.run(["powershell.exe", "-NoProfile", "-Command",
                            "Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId,Name,CommandLine"
                            " | ConvertTo-Json -Compress"], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                           check=True).stdout
    rows = json.loads(value)
    return rows if isinstance(rows, list) else [rows]


def watchers(rows):
    """The universal watcher's processes (as restart_gan.Machine finds them)."""
    home = str(WATCHER).lower().replace("\\", "/")
    return [p for p in rows if "universal.py" in (p.get("CommandLine") or "")
            and home in (p.get("CommandLine") or "").lower().replace("\\", "/")
            and (p.get("Name") or "").lower() in ("python.exe", "pythonw.exe")]


def tops(found):
    """Stop each tree once: skip a process whose parent is also a watcher process (the venv launcher pair)."""
    ids = {p["ProcessId"] for p in found}
    return [p for p in found if p["ParentProcessId"] not in ids]


def kill(pid):
    subprocess.run(["taskkill.exe", "/PID", str(pid), "/T", "/F"], capture_output=True, text=True,
                   timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=True)


class Herdr:
    """The Watcher pane, found by its label (start_gan_panes.py's helpers)."""

    def __init__(self):
        import start_gan_panes as sgp
        self.sgp = sgp

    def pane(self):
        return self.sgp.resolve("Watcher", self.sgp.pane_list())

    def command(self):
        return next(cmd for _, what, cmd in self.sgp.PANES if what == "Watcher")

    def at_prompt(self, pane):
        return self.sgp.idle(pane, "Watcher")

    def run(self, pane, command):
        result = self.sgp.herdr("pane", "run", pane, command)
        if result.returncode:
            raise RuntimeError(result.stderr or f"herdr pane run exited {result.returncode}")


def refusals(lanes, after=None, handoffs=HANDOFFS):
    out = []
    if lanes is None:
        out.append("the watcher's lane state could not be read (no /status, no _alive.json)")
    else:
        for name, lane in lanes.items():
            if isinstance(lane, dict) and (lane.get("busy") or lane.get("current_job")):
                out.append(f"lane {name} is busy ({lane.get('current_job') or 'no job name'})")
    out += [f"job {job} has READY and no DONE/STOPPED" for job in open_jobs(handoffs, skip=after)]
    return out


def wait_after(job, handoffs=HANDOFFS, read_lanes=lane_state, now=time.monotonic, sleep=time.sleep,
               limit=AFTER_WAIT):
    end = now() + limit
    while True:
        lanes = read_lanes() or {}
        claude = lanes.get("claude") or {}
        if finished(job, handoffs) and not claude.get("busy") and not claude.get("current_job"):
            return True
        if now() > end:
            return False
        sleep(10)


def refresh(dry_run=False, after=None, handoffs=HANDOFFS, read_lanes=lane_state, list_processes=processes,
            stop=kill, pane_ops=None, read_heartbeat=heartbeat, now=time.monotonic, clock=time.time,
            sleep=time.sleep):
    if after:
        if not (handoffs / after).is_dir():
            log(f"refused: no job folder {after}")
            return 2
        log(f"waiting up to {AFTER_WAIT // 60} min for {after} to have DONE or STOPPED and the Claude lane to be idle")
        if not wait_after(after, handoffs, read_lanes, now, sleep):
            log(f"stopped: {after} did not finish (or the Claude lane stayed busy) within {AFTER_WAIT // 60} min; "
                "nothing was restarted")
            return 1
        log(f"{after}: " + ("DONE" if (handoffs / after / "DONE").exists() else "STOPPED"))
    lanes = read_lanes()
    blocked = refusals(lanes, after, handoffs)
    pane_ops = pane_ops or Herdr()
    pane = pane_ops.pane()
    if pane is None:
        blocked.append("no pane is labelled Watcher")
    found = watchers(list_processes())
    old_pid, _ = read_heartbeat()
    command = pane_ops.command()
    plan = [f"lanes idle, no READY job open: {'yes' if not blocked else 'NO'}",
            "end the universal watcher: " + (", ".join(f"taskkill /PID {p['ProcessId']} /T /F" for p in tops(found))
                                             or "none running"),
            f"wait up to {PROMPT_WAIT}s for the Watcher pane {pane} to show its shell prompt",
            f"herdr pane run {pane} {command}",
            f"wait up to {ALIVE_WAIT}s for a fresh _alive.json from a new pid (old pid {old_pid})",
            "nothing else: not the cache, the notifier, the Overview or the Overseer panes"]
    if dry_run:
        log("dry run: would refresh the Watcher pane only:")
        for n, step in enumerate(plan, 1):
            log(f"  {n}. {step}")
    if blocked:
        for reason in blocked:
            log(f"refused: {reason}")
        return 2
    if dry_run:
        return 0

    for p in tops(found):
        log(f"ending universal watcher pid {p['ProcessId']} (tree)")
        stop(p["ProcessId"])
    ids = {p["ProcessId"] for p in found}
    end = now() + STOP_WAIT
    while ids & {p["ProcessId"] for p in watchers(list_processes())}:
        if now() > end:
            log("stopped: the old watcher did not exit; nothing was started")
            return 1
        sleep(0.5)
    end = now() + PROMPT_WAIT
    while not pane_ops.at_prompt(pane):
        if now() > end:
            log(f"stopped: pane {pane} did not return to a shell prompt; start it with start-gan.cmd")
            return 1
        sleep(1)
    started = clock()
    pane_ops.run(pane, command)
    log(f"started in {pane}: {command}")
    end = now() + ALIVE_WAIT
    while True:
        pid, at = read_heartbeat()
        if pid and pid != old_pid and at >= started:
            log(f"watcher running: pid {pid}")
            return 0
        if now() > end:
            log("stopped: no fresh _alive.json from a new watcher; see watcher/state/console.log")
            return 1
        sleep(1)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="check the refusals and print the plan only")
    parser.add_argument("--after", metavar="JOB", help="wait for JOB's DONE/STOPPED and an idle Claude lane first")
    args = parser.parse_args(argv)
    try:
        return refresh(dry_run=args.dry_run, after=args.after)
    except Exception as error:
        log(f"stopped: {type(error).__name__}: {error}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
