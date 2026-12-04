"""Restart the research cache service and/or the isolated gan-lab VM: the Overseer's restart command.

Andrew 2026-12-02 3:36 PM: "give the overseer a command to restart the cache and vm from its service
through a cmd". Run through watcher\\restart-services.cmd <cache|vm|all> [--dry-run]. The Overseer
queues it as the fixed checks `restart-cache` / `restart-vm` (submit_check), so it runs on Windows in the
checks lane, one check at a time; it is never a model and writes no code.

  cache  stop the "Andrew research cache" window (nitric start) and its process tree, start it again the
         way start-gan.cmd does (start_gan_panes.start_cache) after removing the old Postgres container
         and verifying its named volume. After a good ping, checks run the detached sweep, prefill and
         snapshot. A cache-only --allow-job NAME restart skips those writes for the active handoff.
  vm     `wsl --terminate gan-lab`, then linux_vm_mcp.py --check, which boots the distro again and proves
         isolation (no Windows drives, no interop). Never `wsl --shutdown`: that would stop every WSL
         distro, Docker Desktop and the cache's Postgres with it (recover-wsl.cmd is Andrew's, not this).

Refusals (exit 2, with a Herdr notification):
  - any watcher lane other than checks has a current job, or any research/handoffs/*/.running exists
    (a GAN run, research or job would lose its cache or VM mid-way);
  - the same target was restarted less than COOLDOWN seconds ago (no restart loops);
  - cache: Docker is not answering (that needs recover-wsl.cmd, which Andrew runs himself).
Every attempt is appended to state/restart-services.log with a 12-hour time.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.request

WATCHER = Path(__file__).resolve().parent
REPO = WATCHER.parent
STATE = WATCHER / "state"
LOG = STATE / "restart-services.log"
LAST = STATE / "restart-services.json"
HANDOFFS = REPO / "research" / "handoffs"
DISTRO = "gan-lab"
CACHE_TITLE = "Andrew research cache"
# The name: andre-research-cache project in tools/cache-service/nitric.yaml.
CACHE_VOLUME = "andre-research-cache-local-sql"
CACHE_CONTAINER = f"nitric-{CACHE_VOLUME}"
CACHE_START_WAIT = 300
COOLDOWN = int(os.environ.get("GAN_RESTART_COOLDOWN", "600"))
STOP_WAIT = 30
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
DETACHED = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
STATUS_URL = f"http://127.0.0.1:{os.environ.get('UNIVERSAL_PORT', '8765')}/status"


def stamp(t=None):
    return time.strftime("%Y-%m-%d %I:%M:%S %p", time.localtime(t))


def log(line):
    STATE.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"{stamp()} {line}\n")


def notify(title, body=""):
    try:
        import herdr_switch
        herdr_switch.notify(title, body)
    except Exception:
        print(f"{title}: {body}".rstrip(": "))


def run(args, timeout=60):
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout, creationflags=NO_WINDOW)


# --- guards ---------------------------------------------------------------------------------------
def busy(fetch=None, handoffs=None, allow_job=None):
    """'' when nothing is running, else what is."""
    handoffs = Path(handoffs or HANDOFFS)
    running = sorted(p.parent.name for p in handoffs.glob("*/.running") if p.parent.name != allow_job)
    if running:
        return "job running: " + ", ".join(running)
    try:
        status = fetch() if fetch else json.load(urllib.request.urlopen(STATUS_URL, timeout=10))
    except Exception as exc:
        return f"cannot read the watcher's status ({type(exc).__name__}); not restarting blind"
    lanes = []
    for name, lane in (status.get("lanes") or {}).items():
        job = lane.get("current_job")
        if name == "checks" and allow_job is None:
            continue  # The normal Overseer restart is itself a check.
        if name == "handoff" and allow_job is not None and job == allow_job:
            continue
        if job or lane.get("busy"):
            lanes.append(f"{name}: {job or 'busy'}")
    return ("lane busy: " + "; ".join(lanes)) if lanes else ""


def cooling(target, now=None, last=None):
    """Seconds left before <target> may restart again (0 when it may)."""
    path = Path(last or LAST)
    try:
        when = json.loads(path.read_text(encoding="utf-8")).get(target, 0)
    except (OSError, ValueError):
        when = 0
    left = COOLDOWN - ((now or time.time()) - when)
    return max(0, int(left))


def mark(target, now=None, last=None):
    path = Path(last or LAST)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data[target] = now or time.time()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


# --- the two restarts -----------------------------------------------------------------------------
def docker_up():
    try:
        return run(["docker", "info", "--format", "{{.ServerVersion}}"], timeout=30).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def docker_checked(*args, timeout=30, missing_container_ok=False):
    result = run(["docker", *args], timeout=timeout)
    if result.returncode:
        error = (result.stderr or result.stdout).strip()
        if missing_container_ok and error.lower().endswith((f"no such container: {CACHE_CONTAINER}",
                                                             f"no such object: {CACHE_CONTAINER}")):
            return None
        raise RuntimeError(f"docker {' '.join(args)} failed: {error}")
    return result.stdout.strip()


def remove_cache_container(sleep):
    def status():
        return docker_checked("container", "inspect", "--format", "{{.State.Status}}", CACHE_CONTAINER,
                              missing_container_ok=True)

    state = status()
    if state in {"running", "restarting", "paused"}:
        docker_checked("stop", CACHE_CONTAINER, missing_container_ok=True)
        state = status()
    if state is not None and state != "removing":
        try:
            docker_checked("rm", CACHE_CONTAINER, missing_container_ok=True)
        except RuntimeError as exc:
            if "already in progress" not in str(exc):
                raise
    deadline = time.monotonic() + STOP_WAIT
    while state is not None:
        state = status()
        if state is None:
            break
        if time.monotonic() >= deadline:
            raise RuntimeError(f"{CACHE_CONTAINER} still exists after cleanup ({state})")
        sleep(1)


def restart_cache(dry_run=False, sleep=time.sleep, *, warm=True):
    import start_gan_panes as sgp
    if not docker_up():
        return 2, "Docker is not answering; the cache needs it. Andrew: run watcher\\recover-wsl.cmd."
    plan = [f"stop the '{CACHE_TITLE}' window and its process tree (taskkill /T)",
            f"remove {CACHE_CONTAINER} if present and verify {CACHE_VOLUME}",
            f"start it as start-gan.cmd does and wait for cache_helper ping (up to {CACHE_START_WAIT} s)"]
    if warm:
        plan.append("run sync_overseer_harness.py --sweep detached (sweep, 3-day prefill, snapshot)")
    if dry_run:
        return 0, "dry run, cache: " + "; ".join(plan) + f" (cache answering now: {sgp.cache_up()})"
    try:
        docker_checked("volume", "inspect", "--format", "{{.Name}}", CACHE_VOLUME)
    except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
        return 2, f"cannot verify cache volume before stopping: {exc}"
    stop = run(["taskkill", "/FI", f"WINDOWTITLE eq {CACHE_TITLE}*", "/T", "/F"], timeout=60)
    deadline = time.monotonic() + STOP_WAIT
    while sgp.cache_up() and time.monotonic() < deadline:
        sleep(2)
    if sgp.cache_up():
        return 1, "the cache still answers after taskkill; another nitric is serving it. Left it running. " \
                  + (stop.stdout or stop.stderr).strip()[:200]
    try:
        remove_cache_container(sleep)
        docker_checked("volume", "inspect", "--format", "{{.Name}}", CACHE_VOLUME)
    except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
        return 1, f"cache cleanup failed before launch: {exc}"
    start = time.monotonic()
    result = sgp.start_cache(wait=CACHE_START_WAIT)
    if result == "not answering":
        return 1, f"cache restarted but not answering after {CACHE_START_WAIT} s; check Docker Desktop, then research\\check-cache.cmd"
    msg = f"cache restarted ({result}); first good ping {time.monotonic() - start:.2f} s after starting the launch routine"
    if not warm:
        return 0, msg
    subprocess.Popen([sys.executable, str(WATCHER / "sync_overseer_harness.py"), "--sweep"],
                     cwd=str(WATCHER), creationflags=DETACHED | NO_WINDOW,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    return 0, msg + "; sweep + prefill + snapshot started in the background"


def restart_vm(dry_run=False):
    plan = [f"wsl --terminate {DISTRO} (only this distro; never wsl --shutdown)",
            "linux_vm_mcp.py --check: boot it again and prove isolation"]
    if dry_run:
        return 0, "dry run, vm: " + "; ".join(plan)
    listed = run(["wsl", "-l", "-q"], timeout=60)
    names = (listed.stdout or "").replace("\x00", "").split()
    if DISTRO not in names:
        return 1, f"distro {DISTRO} is not installed; Andrew: run watcher\\setup-gan-lab-wsl.cmd"
    term = run(["wsl", "--terminate", DISTRO], timeout=120)
    if term.returncode:
        return 1, f"wsl --terminate {DISTRO} failed: " + (term.stderr or term.stdout).replace("\x00", "").strip()[:300]
    check = run([sys.executable, str(WATCHER / "linux_vm_mcp.py"), "--check"], timeout=300)
    line = (check.stdout or check.stderr).strip().splitlines()[-1:] or ["no output"]
    return (0 if check.returncode == 0 else 1), f"{DISTRO} restarted; isolation check: {line[0]}"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("target", choices=["cache", "vm", "all"])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--allow-job", metavar="NAME", help="allow this exact handoff job for a cache-only restart")
    a = ap.parse_args(argv)
    if a.allow_job is not None and (not a.allow_job.strip() or a.target != "cache"):
        ap.error("--allow-job requires a job name and the cache target")
    targets = ["cache", "vm"] if a.target == "all" else [a.target]
    why = busy(allow_job=a.allow_job)
    if why:
        log(f"{a.target}: REFUSED ({why})")
        notify("Restart refused", why)
        print(f"REFUSED: {why}")
        return 2
    worst = 0
    for target in targets:
        left = cooling(target)
        if left and not a.dry_run:
            msg = f"{target} was restarted less than {COOLDOWN // 60} min ago; try again in {left} s"
            log(f"{target}: REFUSED ({msg})")
            notify("Restart refused", msg)
            print(f"REFUSED: {msg}")
            worst = max(worst, 2)
            continue
        rc, msg = restart_cache(a.dry_run, warm=a.allow_job is None) if target == "cache" else restart_vm(a.dry_run)
        if not a.dry_run and rc != 2:
            mark(target)
        log(f"{target}: exit {rc} {msg}")
        notify(f"Restart {target}: " + ("done" if rc == 0 else "refused" if rc == 2 else "FAILED"), msg)
        print(("" if rc == 0 else "REFUSED: " if rc == 2 else "FAILED: ") + msg)
        worst = max(worst, rc)
    return worst


if __name__ == "__main__":
    sys.exit(main())
