"""Bring the gan-ecc herdr session to life: research cache first, then Watcher, Overview, Overseer.

Andrew 2026-11-29 10:31 PM: "establish the herdr window to automatically run these panes and before
the overseer the cache startup". start-gan.cmd (repo root) starts this in the background, then attaches.
On Windows a herdr restart brings the layout back without its programs, so each pane is started
only if it is sitting at a bare shell prompt; a pane already running something is left alone.
"""
import argparse
import json
import os
from pathlib import Path, PureWindowsPath
import re
import subprocess
import sys
import time

# A direct dry run should not create local bytecode caches.
if __name__ == "__main__" and "--dry-run" in sys.argv[1:]:
    sys.dont_write_bytecode = True

import watcher_host

WATCHER = Path(__file__).resolve().parent
REPO = WATCHER.parent
DB_TOOLS = REPO.parent / "custom_Database" / "tools"
HERDR = Path(os.environ.get("LOCALAPPDATA", "")) / "herdr/bin/v0.9.5/herdr.exe"
SESSION = "gan-ecc"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
PYTHON = WATCHER / ".venv/Scripts/python.exe"
EXPLORER = WATCHER / "explorer.py"
PANES = [  # (pane, what, command typed into that pane's shell)
    ("w1:p3", "Watcher", f"pwsh -NoProfile -File '{WATCHER / 'run-watcher-in-herdr.ps1'}'"),
    ("w1:p2", "Overview", f"pwsh -NoProfile -File '{WATCHER / 'show-herdr-overview.ps1'}'"),
    ("w1:p1", "Overseer", f"& '{WATCHER / '.venv/Scripts/python.exe'}' '{WATCHER / 'herdr_overseer.py'}' auto w1:p1"),
]
# Any shell prompt (PowerShell, cmd, oh-my-posh / starship styles): a short last line ending in a prompt
# character. A chat's input line can look the same, so the Overseer pane is never "idle" while a chat is
# open in it (state/overseer-active.json).
SHELL_PROMPT = re.compile(r"^.{0,200}[>$#\u276f\u203a]\s*$")
POWERSHELL_INPUT = re.compile(r"^(?:>>|PS (?:[A-Za-z]:\\|\\\\)[^>]*>\s*\S)")
PRIMARY_POWERSHELL_PROMPT = re.compile(r"PS (?:[A-Za-z]:\\|\\\\)[^>]*>")
STALE_EXPLORER_FOOTER = "Watcher idle"


def herdr_command(*args):
    return [str(HERDR) if HERDR.exists() else "herdr.exe", "--session", SESSION, *args]


def herdr(*args, timeout=15):
    return subprocess.run(herdr_command(*args), capture_output=True, text=True,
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
    r = herdr("pane", "list")
    if r.returncode:
        raise RuntimeError(r.stderr or f"herdr pane list exited {r.returncode}")
    return json.loads(r.stdout)["result"]["panes"]


def resolve(label, panes):
    """The pane carrying `label`. A herdr restart can renumber panes: on 2026-11-30 the Overview came back
    as w1:p6 and every start logged "pane w1:p2 not found". The id in PANES is only what it used to be."""
    return next((p["pane_id"] for p in panes if p.get("label") == label), None)


def resolve_explorer_pane(panes):
    """Directory and the legacy Watcher label identify the same logical pane."""
    matches = [p for p in panes if p.get("label") in ("Directory", "Watcher")]
    if not matches:
        raise RuntimeError("no pane is labelled Directory or Watcher")
    if len(matches) > 1:
        candidates = ", ".join(f"{p['label']} ({p['pane_id']})" for p in matches)
        raise RuntimeError(f"ambiguous Explorer pane: {candidates}")
    return matches[0]["pane_id"]


def resolve_shell_panes(panes):
    """Resolve the existing rollback layout without guessing or creating a pane."""
    if not isinstance(panes, list):
        raise ValueError("invalid Herdr pane list")
    ids = set()
    for pane in panes:
        if not isinstance(pane, dict) or "label" not in pane:
            raise ValueError("invalid Herdr pane identity")
        pane_id = pane.get("pane_id")
        label = pane["label"]
        if not isinstance(pane_id, str) or not re.fullmatch(r"w\d+:p[0-9A-Za-z]+", pane_id):
            raise ValueError("invalid Herdr pane ID")
        if label is not None and not isinstance(label, str):
            raise ValueError(f"invalid Herdr label for {pane_id}")
        if pane_id in ids:
            raise RuntimeError(f"duplicate Herdr pane ID {pane_id}")
        ids.add(pane_id)
    resolved = {"Watcher": resolve_explorer_pane(panes)}
    for label in ("Overview", "Overseer"):
        matches = [pane["pane_id"] for pane in panes if pane["label"] == label]
        if len(matches) != 1:
            raise RuntimeError(f"expected exactly one pane labelled {label}, found {len(matches)}")
        resolved[label] = matches[0]
    return resolved


def create_overview(panes, host=None):
    """Split the watcher pane and label the new pane Overview."""
    before = {p["pane_id"] for p in panes}
    host = host or next((p["pane_id"] for p in panes if p.get("label") == "Watcher"), None) or panes[-1]["pane_id"]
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
        return bool(json.loads((WATCHER / "state" / "overseer-active.json").read_text(encoding="utf-8")).get("provider"))
    except (OSError, ValueError):
        return False


def idle(pane, what=None, *, strict=False):
    """True when the pane shows nothing or only a bare shell prompt."""
    if (what == "Overseer" or (what is None and pane == PANES[-1][0])) and chat_open():
        log(f"pane {pane}: an Overseer chat is open -> leave")
        return False
    return visible_prompt(pane, what, strict=strict)[0]


def visible_prompt(pane, what, *, strict=False, primary=False):
    r = herdr("pane", "read", "--source", "visible", pane)
    if strict and r.returncode:
        reason = r.stderr.strip() or f"exit {r.returncode}"
        raise RuntimeError(f"cannot read pane {pane}: {reason}")
    lines = [l for l in r.stdout.splitlines() if l.strip()]
    last = lines[-1].strip() if lines else ""
    answer = not lines or bool(SHELL_PROMPT.match(last))
    if what == "Explorer" and POWERSHELL_INPUT.match(last):
        answer = False
    if primary:
        answer = answer and bool(PRIMARY_POWERSHELL_PROMPT.fullmatch(last))
    log(f"pane {pane}: rc={r.returncode} lines={len(lines)} last={last[-120:]!r} -> {'start' if answer else 'leave'}"
        + (f" stderr={r.stderr.strip()[:200]!r}" if r.returncode else ""))
    return answer, last


def cache_up():
    try:
        return subprocess.run(CACHE_PING, capture_output=True,
                              timeout=20, creationflags=NO_WINDOW).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def start_cache(wait=150):
    """Same steps as research/start-cache-service.cmd, without its pause."""
    if cache_up():
        return "already up"
    subprocess.run(CACHE_ROTATE,
                   input="\n", text=True, capture_output=True, timeout=60, creationflags=NO_WINDOW)
    subprocess.Popen(CACHE_START, creationflags=NO_WINDOW)
    end = time.monotonic() + wait
    while time.monotonic() < end:
        time.sleep(5)
        if cache_up():
            return "started"
    return "not answering"


CACHE_PING = [str(DB_TOOLS / ".venv-nitric/Scripts/python.exe"),
              str(DB_TOOLS / "cache_helper.py"), "ping"]
CACHE_ROTATE = ["cmd", "/c", str(REPO / "research" / "rotate-nitric-history.cmd")]
CACHE_START = ["cmd", "/c", "start", "Andrew research cache", "/min", "/D",
               str(DB_TOOLS / "cache-service"), "cmd", "/k", "nitric start --no-browser"]
SYNC = [str(PYTHON), str(WATCHER / "sync_overseer_harness.py")]
UPDATE = [str(PYTHON), "-B", str(WATCHER / "update_clis.py")]


def notifier_command():
    pythonw = WATCHER / ".venv/Scripts/pythonw.exe"
    return [str(pythonw if pythonw.exists() else PYTHON), str(WATCHER / "job_notifier.py")]


# Andrew 2026-12-03: "implement B2 and B3 as a dry run and gurantee A4 as a finalized check"
def pane_commands(mode, shell_panes=None):
    if mode == "shell":
        if shell_panes is not None:
            return [(shell_panes[label], label,
                     command.replace(f"auto {default}", f"auto {shell_panes[label]}")
                     if label == "Overseer" else command)
                    for default, label, command in PANES]
        return PANES
    python = str(PYTHON).replace("'", "''")
    explorer = str(EXPLORER).replace("'", "''")
    return [(PANES[0][0], "Watcher", f"& '{python}' -B '{explorer}'"), *PANES[1:]]


def watcher_pane_state(pane):
    return watcher_pane_processes(pane)[0]


def watcher_pane_processes(pane):
    result = herdr("pane", "process-info", "--pane", pane)
    if result.returncode:
        reason = result.stderr.strip() or f"exit {result.returncode}"
        raise RuntimeError(f"process-info failed: {reason}")
    info = json.loads(result.stdout)["result"]["process_info"]
    shell_pid = info["shell_pid"]
    foreground = info["foreground_processes"]
    if type(shell_pid) is not int or shell_pid <= 0 or not isinstance(foreground, list) or not foreground:
        raise RuntimeError("process-info did not identify the shell and foreground processes")
    pids = set()
    explorers = set()
    shell_argv = ()
    for process in foreground:
        if not isinstance(process, dict):
            raise RuntimeError("process-info returned an invalid foreground process")
        pid = process["pid"]
        if type(pid) is not int or pid <= 0 or pid in pids:
            raise RuntimeError("process-info returned ambiguous foreground PIDs")
        pids.add(pid)
        argv = process.get("argv")
        if argv is None:
            continue
        if not isinstance(argv, list) or any(not isinstance(arg, str) for arg in argv):
            raise RuntimeError(f"process-info returned invalid arguments for PID {pid}")
        if pid == shell_pid:
            shell_argv = tuple(argv)
        if pid != shell_pid and str(EXPLORER).casefold() in [arg.casefold() for arg in argv]:
            explorers.add(pid)
    if len(explorers) == 1 and pids - {shell_pid} == explorers:
        return "explorer", None
    if pids == {shell_pid}:
        return "shell", (shell_pid, shell_argv)
    return "busy", None


def explorer_pane_identity(pane, panes):
    if not isinstance(panes, list) or any(not isinstance(row, dict) for row in panes):
        raise RuntimeError("invalid pane list during guided recovery")
    if resolve_explorer_pane(panes) != pane:
        raise RuntimeError("resolved Directory pane identity changed")
    matches = [row for row in panes if row.get("pane_id") == pane]
    if len(matches) != 1 or not isinstance(pane, str) or not re.fullmatch(r"w\d+:p[0-9A-Za-z]+", pane):
        raise RuntimeError("invalid or ambiguous Directory pane ID during guided recovery")
    row = matches[0]
    return pane, row["label"], row.get("workspace_id"), row.get("tab_id")


def recover_explorer_prompt(pane, panes, shell, guide):
    identity = explorer_pane_identity(pane, panes)
    guide(identity[1], pane, shell[0])
    if explorer_pane_identity(pane, pane_list()) != identity:
        raise RuntimeError("resolved Directory pane identity changed")
    if watcher_pane_processes(pane) != ("shell", shell):
        raise RuntimeError("Directory foreground shell identity changed during guided recovery")
    ready, last = visible_prompt(pane, "Explorer", strict=True, primary=True)
    if ready:
        return True
    if last == STALE_EXPLORER_FOOTER:
        raise RuntimeError("stale Explorer footer is still visible; bare primary PowerShell prompt could not be verified")
    if POWERSHELL_INPUT.match(last):
        raise RuntimeError("PowerShell input or continuation is visible after guided recovery")
    raise RuntimeError("bare primary PowerShell prompt is not visible after guided recovery")


def watcher_pane_idle(pane, *, wait=False, guide=None, panes=None):
    deadline = time.monotonic() + (25 if wait else 0)
    while True:
        try:
            state, shell = watcher_pane_processes(pane)
        except (ValueError, KeyError, TypeError) as error:
            raise RuntimeError(f"invalid process-info response: {error}") from error
        if state == "explorer":
            return False
        if state == "shell":
            if guide is None:
                if idle(pane, "Explorer", strict=True):
                    return True
            else:
                ready, last = visible_prompt(pane, "Explorer", strict=True)
                if ready:
                    return True
                if last == STALE_EXPLORER_FOOTER:
                    argv = shell[1]
                    if not argv or PureWindowsPath(argv[0]).name.casefold() not in (
                            "pwsh", "pwsh.exe", "powershell", "powershell.exe"):
                        raise RuntimeError("stale Explorer footer is visible; foreground PowerShell could not be verified")
                    return recover_explorer_prompt(pane, panes, shell, guide)
        if time.monotonic() >= deadline:
            if state == "shell":
                raise RuntimeError("foreground shell found, but an empty prompt could not be verified")
            raise RuntimeError("Watcher pane is occupied; explorer could not be started")
        time.sleep(.5)


def show_command(label, argv, *, timeout=None):
    limit = f" (subprocess timeout {timeout} s)" if timeout is not None else ""
    print(f"{label}{limit}: {json.dumps(argv)}")


def describe_cache():
    show_command("Cache ping", CACHE_PING, timeout=20)
    print("A successful ping keeps the cache running. A failed ping or subprocess error triggers recovery.")
    show_command("If cache down, rotate history (newline on stdin)", CACHE_ROTATE, timeout=60)
    print("Ignore rotation's exit code. A rotation or launch exception aborts recovery.")
    show_command("If cache down, start cache and repeat ping", CACHE_START)
    print("Allow 150 s for recovery, sleeping 5 s before each ping.")


def describe(mode, *, from_start_cmd=False, watcher_readiness=None, shell_panes=None, guide_seconds=None):
    print(f"DRY RUN: GAN_WATCHER_PANE={mode}")
    if from_start_cmd:
        print("start-gan.cmd first checks for pinned herdr. If absent: where herdr.exe >nul 2>nul")
        print("If also missing from PATH, print an error, pause and exit 1. Otherwise use herdr.exe.")
        show_command("CLI update, synchronous with idle checks", UPDATE)
        show_command("Background pane starter", [
            "start", "GAN_ecc pane starter", "/min", str(PYTHON), str(Path(__file__).resolve())])
        print("The wrapper continues independently of the updater and background starter exit codes.")
    show_command("Poll session", herdr_command("pane", "list"), timeout=15)
    print("Wait up to 90 s for pane list to succeed, sleeping 2 s after each failure or subprocess error. "
          "If the session never answers, print an error and exit 1.")
    show_command("Notifications", herdr_command("notification", "show", "<title>", "--body",
                                               "<body>", "--position", "top-right"), timeout=15)
    print("Log and print each notification. Ignore notification exceptions and log write errors.")
    print("Notify GAN_ecc starting before checking cache.")
    describe_cache()
    print("Notify the cache result. If it still does not answer or recovery raises an error, exit 1 before sync.")
    show_command("Sync harness", SYNC, timeout=45)
    print("Notify sync outcome with stdout on success or the last 200 stderr characters on failure. "
          "A nonzero exit or subprocess error fails the starter.")
    if mode == "explorer":
        print("Launch watcher host in process: watcher_host.launch()")
        show_command("Hidden worker (unless already running)", watcher_host.worker_command())
        print("The worker holds the single-instance mutex and checks for an existing heartbeat owner "
              "and occupied status port. Wait for its stdout acknowledgement. Empty or error "
              "acknowledgement fails the launch.")
        if watcher_readiness:
            print(watcher_readiness)
        print("If host launch or readiness raises an OS, runtime or subprocess error, notify and exit 1.")
    show_command("Resolve pane IDs by label", herdr_command("pane", "list"), timeout=15)
    print("If pane list fails or its JSON cannot supply panes, notify and exit 1.")
    if shell_panes is not None:
        print("Require the same resolved pane IDs before starting any pane. Preserve the layout and labels.")
    elif mode == "explorer":
        print("Require exactly one pane labelled Directory or legacy Watcher. "
              "Use its existing ID and label. Refuse missing or ambiguous matches.")
    if shell_panes is None:
        show_command("If Overview is missing", herdr_command(
            "pane", "split", "<Directory or Watcher id>" if mode == "explorer" else "<Watcher id or last pane id>",
            "--direction", "down", "--cwd", str(REPO)),
            timeout=15)
        print("A nonzero split exit fails Overview startup.")
        show_command("After split, find new pane ID", herdr_command("pane", "list"), timeout=15)
        print("Require exactly one new pane ID. Any other count fails Overview startup.")
        show_command("Rename new pane", herdr_command("pane", "rename", "<new pane id>", "Overview"), timeout=15)
        print("Use the new ID for Overview and continue after a nonzero rename exit. " +
              ("A missing Overseer label fails that pane." if mode == "explorer" else
               "Missing Watcher or Overseer labels fail those panes."))
    print("Layout (resolved IDs):" if shell_panes is not None else "Layout (resolve by label; historical IDs shown):")
    for pane, label, command in pane_commands(mode, shell_panes):
        print(f"  {label} {pane}: {command}")
        target = pane if shell_panes is not None else f"<{label} id>"
        if mode == "explorer" and label == "Watcher":
            target = "<Directory or Watcher id>"
            show_command("    Watcher foreground check",
                         herdr_command("pane", "process-info", "--pane", target), timeout=15)
            print("    Keep a confirmed running Explorer. Check the visible prompt only when the shell "
                  "is the sole foreground process. Refuse an occupied pane or an unverified prompt "
                  "at startup, or retry every 0.5 s for up to 25 s during restart. Unreadable or "
                  "invalid process info fails the pane. Reject visible PowerShell input and continuation "
                  "lines. The Explorer footer cannot verify an empty prompt.")
        if label == "Overseer":
            print("    Read overseer-active.json first. A provider leaves the pane alone. "
                  "Unreadable or malformed state is treated as no open chat.")
            if shell_panes is None:
                command = command.replace(f"auto {pane}", "auto <Overseer id>")
        show_command("    Idle check", herdr_command("pane", "read", "--source", "visible", target),
                     timeout=15)
        print("    An empty pane or a last nonblank line matching the bare shell-prompt pattern is idle. "
              + ("A failed read fails startup for that pane. "
                 if shell_panes is not None or (mode == "explorer" and label == "Watcher") else
                 "Use stdout even on a nonzero read exit. ") + "Leave a non-idle pane alone.")
        if mode == "explorer" and label == "Watcher" and guide_seconds is not None:
            print(f"    If Watcher idle obscures a verified foreground PowerShell, offer one {guide_seconds} s "
                  "operator recheck. Re-resolve Directory, verify the original shell identity and require a "
                  "readable bare primary PowerShell prompt immediately before launch. "
                  "Cancel, timeout or a failed recheck refuses Explorer launch.")
        show_command("    Start if idle", herdr_command("pane", "run", target, command), timeout=15)
    print("A nonzero pane run, OS error, runtime error or subprocess error notifies and continues "
          "with the next pane. Record failure for the final exit.")
    if mode == "shell":
        print("Shell mode propagates per-pane value, key and type errors, including malformed split JSON.")
    else:
        print("Explorer mode also notifies and continues on per-pane value, key and type errors.")
    show_command("Detached notifier", notifier_command())
    print("Use pythonw.exe if present, otherwise use python.exe. Notify and record failure on launch error.")
    print("On any pane or notifier failure, notify GAN_ecc startup incomplete and exit 1. "
          "On success, notify GAN_ecc ready with the started panes or already-running message and exit 0.")
    if from_start_cmd:
        print("In the wrapper, independently of the background starter, probe for an attached gan-ecc client:")
        print(r'''powershell -NoProfile -Command "if (Get-CimInstance Win32_Process -Filter \"Name='herdr.exe'\" | Where-Object { ($_.CommandLine -replace [char]34) -match '\battach\s+gan-ecc(?:\s|$)|\s--session(?:=|\s+)gan-ecc\s*$' }) { exit 0 } else { exit 1 }"''')
        print("If attached, print status, wait via timeout /t 3 >nul and exit 0.")
        print("If detached: title Gan_Herd")
        show_command("Attach", [herdr_command()[0], "session", "attach", SESSION])
        print("Return herdr attach's exit code.")


def main(*, dry_run=False, from_start_cmd=False, watcher_readiness=None, resolved_panes=None,
         shell_panes=None, raise_on_failure=False, explorer_guide=None):
    """Start panes and optionally report the label-to-ID mapping to an in-process caller."""
    mode = watcher_host.pane_mode()
    if dry_run:
        describe(mode, from_start_cmd=from_start_cmd, shell_panes=shell_panes)
        return 0

    failures = []

    def report_failure(component, reason):
        failures.append(f"{component}: {reason}")
        notify(component, reason[:200])

    def failure_exit():
        if raise_on_failure:
            raise RuntimeError("; ".join(failures))
        return 1

    if not wait_for_session():
        reason = "The gan-ecc session did not answer; open it with start-gan.cmd."
        print(reason)
        failures.append(reason)
        return failure_exit()
    notify("GAN_ecc starting", "Research cache first, then Watcher, Overview, Overseer")
    try:
        cache = start_cache()
    except (OSError, subprocess.SubprocessError) as error:
        report_failure("Research cache startup failed", str(error))
        return failure_exit()
    notify("Research cache " + cache, "" if cache != "not answering" else "Docker Desktop running? research\\check-cache.cmd")
    if cache == "not answering":
        failures.append("Research cache: not answering")
        return failure_exit()
    try:
        sync = subprocess.run(SYNC,
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=45, creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError) as error:
        report_failure("Overseer harness sync failed", str(error))
        return failure_exit()
    if sync.returncode:
        report_failure("Overseer harness sync failed",
                       sync.stderr.strip()[-200:] or f"sync exited {sync.returncode}")
        return failure_exit()
    notify("Overseer harness synced", sync.stdout.strip())
    if mode == "explorer":
        try:
            watcher_host.launch()
        except (OSError, RuntimeError, subprocess.SubprocessError) as error:
            report_failure("Watcher host not started", str(error))
            return failure_exit()
        if watcher_readiness is not None:
            try:
                watcher_readiness()
            except (OSError, RuntimeError, subprocess.SubprocessError) as error:
                report_failure("Watcher host readiness failed", str(error))
                return failure_exit()
    started = []
    try:
        panes = pane_list()
        if shell_panes is not None and resolve_shell_panes(panes) != shell_panes:
            raise RuntimeError("rollback pane identities changed")
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as error:
        report_failure("Panes not started", f"herdr pane list failed: {error}")
        return failure_exit()
    explorer_pane = None
    if mode == "explorer":
        try:
            explorer_pane = resolve_explorer_pane(panes)
        except (KeyError, TypeError, RuntimeError) as error:
            report_failure("Explorer pane not started", str(error))
            return failure_exit()
    for default, what, command in pane_commands(mode, shell_panes):
        try:
            if shell_panes is not None:
                pane = default
            else:
                pane = explorer_pane if what == "Watcher" and mode == "explorer" else resolve(what, panes)
            if pane is None and what == "Overview":
                pane = create_overview(panes, explorer_pane)
            if pane is None:
                raise RuntimeError(f"no pane is labelled {what}")
            if resolved_panes is not None:
                resolved_panes[what] = pane
            if pane != default:
                log(f"{what}: labelled pane is {pane} (was {default})")
            if what == "Overseer":
                # The Overseer runs as "auto <pane>": its own id, whatever herdr numbered it.
                command = command.replace(f"auto {default}", f"auto {pane}")
            if what == "Watcher" and mode == "explorer":
                available = watcher_pane_idle(pane, wait=watcher_readiness is not None,
                                              guide=explorer_guide, panes=panes)
            elif shell_panes is not None:
                available = idle(pane, what, strict=True)
            else:
                available = idle(pane, what)
            if available:
                result = herdr("pane", "run", pane, command)
                if result.returncode:
                    raise RuntimeError(result.stderr or f"herdr exited {result.returncode}")
                started.append(what)
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as error:
            if mode == "shell" and isinstance(error, (ValueError, KeyError, TypeError)):
                raise
            component = f"{what} pane"
            if what == "Watcher" and mode == "explorer":
                component = f"Explorer pane {explorer_pane}"
            report_failure(f"{component} not started", str(error))
    # 2026-11-30: wake the Overseer when a watcher job finishes (one instance; it exits if one runs).
    try:
        subprocess.Popen(notifier_command(),
                         creationflags=NO_WINDOW | getattr(subprocess, "DETACHED_PROCESS", 0), close_fds=True)
    except OSError as error:
        report_failure("Job notifier not started", str(error))
    if failures:
        notify("GAN_ecc startup incomplete", ("Started: " + ", ".join(started)) if started else "No panes started")
        return failure_exit()
    notify("GAN_ecc ready", ("Started: " + ", ".join(started)) if started else "All panes were already running")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--from-start-cmd", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    sys.exit(main(dry_run=args.dry_run, from_start_cmd=args.from_start_cmd))
