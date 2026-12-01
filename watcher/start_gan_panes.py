"""Bring the gan-ecc herdr session to life: research cache first, then Watcher, Overview, Overseer.

Andrew 2026-11-29 10:31 PM: "establish the herdr window to automatically run these panes and before
the overseer the cache startup". start-gan.cmd (repo root) starts this in the background, then attaches.
On Windows a herdr restart brings the layout back without its programs, so each pane is started
only if it is sitting at a bare shell prompt; a pane already running something is left alone.
"""
import os
from pathlib import Path
import re
import subprocess
import sys
import time

WATCHER = Path(__file__).resolve().parent
REPO = WATCHER.parent
DB_TOOLS = REPO.parent / "custom_Database" / "tools"
HERDR = Path(os.environ.get("LOCALAPPDATA", "")) / "herdr/bin/v0.9.5/herdr.exe"
SESSION = "gan-ecc"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
PANES = [  # (pane, what, command typed into that pane's shell)
    ("w1:p3", "Watcher", f"pwsh -NoProfile -File '{WATCHER / 'run-watcher-in-herdr.ps1'}'"),
    ("w1:p2", "Overview", f"pwsh -NoProfile -File '{WATCHER / 'show-herdr-overview.ps1'}'"),
    ("w1:p1", "Overseer", f"& '{WATCHER / '.venv/Scripts/python.exe'}' '{WATCHER / 'herdr_overseer.py'}' auto w1:p1"),
]
# Any shell prompt (PowerShell, cmd, oh-my-posh / starship styles): a short last line ending in a prompt
# character. A chat's input line can look the same, so the Overseer pane is never "idle" while a chat is
# open in it (state/overseer-active.json).
SHELL_PROMPT = re.compile(r"^.{0,200}[>$#\u276f\u203a]\s*$")


def herdr(*args, timeout=15):
    exe = str(HERDR) if HERDR.exists() else "herdr.exe"
    return subprocess.run([exe, "--session", SESSION, *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, creationflags=NO_WINDOW)


LOG = WATCHER / "state" / "start-gan.log"


def log(text):
    """Everything this starter decides, for diagnosis (its own window closes when it is done)."""
    try:
        LOG.parent.mkdir(exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}\n")
    except OSError:
        pass


def notify(title, body=""):
    log(f"{title} {body}".strip())
    try:
        herdr("notification", "show", title, "--body", body, "--position", "top-right")
    except Exception:
        pass
    print(f"{title} {body}".strip(), flush=True)


def wait_for_session(seconds=90):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            if herdr("pane", "list").returncode == 0:
                return True
        except (OSError, subprocess.SubprocessError):
            pass
        time.sleep(2)
    return False


def pane_list():
    import json
    r = herdr("pane", "list")
    if r.returncode:
        raise RuntimeError(r.stderr or f"herdr pane list exited {r.returncode}")
    return json.loads(r.stdout)["result"]["panes"]


def resolve(label, panes):
    """The pane carrying `label`. A herdr restart can renumber panes: on 2026-11-30 the Overview came back
    as w1:p6 and every start logged "pane w1:p2 not found". The id in PANES is only what it used to be."""
    return next((p["pane_id"] for p in panes if p.get("label") == label), None)


def create_overview(panes):
    """No pane is labelled Overview: split the Watcher pane and label the new pane Overview."""
    before = {p["pane_id"] for p in panes}
    host = next((p["pane_id"] for p in panes if p.get("label") == "Watcher"), None) or panes[-1]["pane_id"]
    r = herdr("pane", "split", host, "--direction", "down", "--cwd", str(REPO))
    if r.returncode:
        raise RuntimeError(r.stderr or f"herdr pane split exited {r.returncode}")
    new = [p["pane_id"] for p in pane_list() if p["pane_id"] not in before]
    if len(new) != 1:
        raise RuntimeError(f"split made {len(new)} new panes")
    herdr("pane", "rename", new[0], "Overview")
    log(f"Overview: no pane had the label; split {host} into {new[0]} and labelled it Overview")
    return new[0]


def chat_open():
    try:
        import json
        return bool(json.loads((WATCHER / "state" / "overseer-active.json").read_text(encoding="utf-8")).get("provider"))
    except (OSError, ValueError):
        return False


def idle(pane, what=None):
    """True when the pane shows nothing or only a bare shell prompt."""
    if (what == "Overseer" or (what is None and pane == PANES[-1][0])) and chat_open():
        log(f"pane {pane}: an Overseer chat is open -> leave")
        return False
    r = herdr("pane", "read", "--source", "visible", pane)
    lines = [l for l in r.stdout.splitlines() if l.strip()]
    last = lines[-1].strip() if lines else ""
    answer = not lines or bool(SHELL_PROMPT.match(last))
    log(f"pane {pane}: rc={r.returncode} lines={len(lines)} last={last[-120:]!r} -> {'start' if answer else 'leave'}"
        + (f" stderr={r.stderr.strip()[:200]!r}" if r.returncode else ""))
    return answer


def cache_up():
    py = DB_TOOLS / ".venv-nitric" / "Scripts" / "python.exe"
    try:
        return subprocess.run([str(py), str(DB_TOOLS / "cache_helper.py"), "ping"], capture_output=True,
                              timeout=20, creationflags=NO_WINDOW).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def start_cache(wait=150):
    """Same steps as research/start-cache-service.cmd, without its pause."""
    if cache_up():
        return "already up"
    subprocess.run(["cmd", "/c", str(REPO / "research" / "rotate-nitric-history.cmd")],
                   input="\n", text=True, capture_output=True, timeout=60, creationflags=NO_WINDOW)
    subprocess.Popen(["cmd", "/c", "start", "Andrew research cache", "/min", "/D",
                      str(DB_TOOLS / "cache-service"), "cmd", "/k", "nitric start --no-browser"],
                     creationflags=NO_WINDOW)
    end = time.monotonic() + wait
    while time.monotonic() < end:
        time.sleep(5)
        if cache_up():
            return "started"
    return "not answering"


def main():
    if not wait_for_session():
        print("The gan-ecc session did not answer; open it with start-gan.cmd.")
        return 1
    notify("GAN_ecc starting", "Research cache first, then Watcher, Overview, Overseer")
    cache = start_cache()
    notify("Research cache " + cache, "" if cache != "not answering" else "Docker Desktop running? research\\check-cache.cmd")
    if cache == "not answering":
        return 1
    sync = subprocess.run([str(WATCHER / ".venv/Scripts/python.exe"), str(WATCHER / "sync_overseer_harness.py")],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=45, creationflags=NO_WINDOW)
    notify("Overseer harness " + ("synced" if sync.returncode == 0 else "sync failed"),
           sync.stdout.strip() if sync.returncode == 0 else sync.stderr[-200:])
    if sync.returncode:
        return 1
    started = []
    failed = False
    try:
        panes = pane_list()
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as error:
        notify("Panes not started", f"herdr pane list failed: {str(error)[:100]}")
        return 1
    for default, what, command in PANES:
        try:
            pane = resolve(what, panes)
            if pane is None and what == "Overview":
                pane = create_overview(panes)
            if pane is None:
                raise RuntimeError(f"no pane is labelled {what}")
            if pane != default:
                log(f"{what}: labelled pane is {pane} (was {default})")
            if what == "Overseer":
                # The Overseer runs as "auto <pane>": its own id, whatever herdr numbered it.
                command = command.replace(f"auto {default}", f"auto {pane}")
            if idle(pane, what):
                result = herdr("pane", "run", pane, command)
                if result.returncode:
                    raise RuntimeError(result.stderr or f"herdr exited {result.returncode}")
                started.append(what)
        except (OSError, RuntimeError, subprocess.SubprocessError) as error:
            failed = True
            notify(f"{what} pane not started", str(error)[:120])
    # 2026-11-30: wake the Overseer when a watcher job finishes (one instance; it exits if one runs).
    try:
        subprocess.Popen([str(WATCHER / ".venv/Scripts/pythonw.exe" if (WATCHER / ".venv/Scripts/pythonw.exe").exists()
                              else WATCHER / ".venv/Scripts/python.exe"), str(WATCHER / "job_notifier.py")],
                         creationflags=NO_WINDOW | getattr(subprocess, "DETACHED_PROCESS", 0), close_fds=True)
    except OSError as error:
        failed = True
        notify("Job notifier not started", str(error)[:120])
    notify("GAN_ecc ready", ("Started: " + ", ".join(started)) if started else "All panes were already running")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
