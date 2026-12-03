"""Start one hidden universal watcher and retain bounded Windows host logs."""

import argparse
import ctypes
from ctypes import wintypes
from datetime import datetime
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

WATCHER = Path(__file__).resolve().parent
STATE = WATCHER / "state"
PYTHON = WATCHER / ".venv/Scripts/python.exe"
UNIVERSAL = WATCHER / "universal.py"
MUTEX = r"Global\GAN_ecc_universal_watcher_host"
PORT = 8765
LOG_BYTES = 2 * 1024 * 1024
LOG_BACKUPS = 5


# Andrew 2026-12-03: "implement B2 and B3 as a dry run and gurantee A4 as a finalized check"
def pane_mode():
    """Legacy pane output uses '1'; only the explicit explorer value opts in."""
    return "explorer" if os.environ.get("GAN_WATCHER_PANE") == "explorer" else "shell"


def kernel_function(name, result_type, *argument_types):
    function = getattr(ctypes.WinDLL("kernel32", use_last_error=True), name)
    function.restype = result_type
    function.argtypes = argument_types
    return function


def close_handle(handle):
    kernel_function("CloseHandle", wintypes.BOOL, wintypes.HANDLE)(handle)


def host_mutex(*, create):
    """The worker holds the first handle for its entire lifetime."""
    if create:
        fn = kernel_function("CreateMutexW", wintypes.HANDLE, wintypes.LPVOID,
                             wintypes.BOOL, wintypes.LPCWSTR)
        ctypes.set_last_error(0)
        handle = fn(None, False, MUTEX)
        error = ctypes.get_last_error()
        if handle and error == 183:  # ERROR_ALREADY_EXISTS
            close_handle(handle)
            return None
    else:
        fn = kernel_function("OpenMutexW", wintypes.HANDLE, wintypes.DWORD,
                             wintypes.BOOL, wintypes.LPCWSTR)
        handle = fn(0x00100000, False, MUTEX)  # SYNCHRONIZE
        error = ctypes.get_last_error()
        if not handle and error == 2:  # ERROR_FILE_NOT_FOUND
            return None
    if not handle:
        raise ctypes.WinError(error)
    return handle


def pid_alive(pid):
    fn = kernel_function("OpenProcess", wintypes.HANDLE, wintypes.DWORD,
                         wintypes.BOOL, wintypes.DWORD)
    handle = fn(0x00100000, False, pid)  # SYNCHRONIZE
    if not handle:
        error = ctypes.get_last_error()
        if error == 87:  # ERROR_INVALID_PARAMETER: no process with this PID
            return False
        raise ctypes.WinError(error)
    try:
        wait = kernel_function("WaitForSingleObject", wintypes.DWORD,
                               wintypes.HANDLE, wintypes.DWORD)
        result = wait(handle, 0)
        if result not in (0, 258):  # WAIT_OBJECT_0, WAIT_TIMEOUT
            raise ctypes.WinError(ctypes.get_last_error())
        return result == 258
    finally:
        close_handle(handle)


def heartbeat_owner(path):
    try:
        pid = json.loads(path.read_text(encoding="utf-8"))["pid"]
    except FileNotFoundError:
        return None
    if type(pid) is not int or not 0 < pid <= 0xffffffff:
        raise ValueError("invalid watcher heartbeat PID")
    return pid


def port_in_use():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(1)
        return probe.connect_ex(("127.0.0.1", PORT)) == 0


def existing_watcher(heartbeat):
    listening = port_in_use()
    pid = heartbeat_owner(heartbeat)
    if pid is not None and pid_alive(pid):
        return pid
    if listening:
        raise RuntimeError(f"port {PORT} is occupied without a live heartbeat owner")
    return None


class LogStream:
    """File-like stream for universal.main's console output."""

    encoding = "utf-8"

    def __init__(self, handler):
        self.handler = handler

    def write(self, text):
        # Bound even a single record, accounting for UTF-8 and the terminator.
        limit = self.handler.maxBytes - len(os.linesep)
        for line in text.splitlines():
            if line:
                data = line.encode("utf-8", errors="replace")
                message = data[:limit].decode("utf-8", errors="ignore")
                self.handler.handle(logging.LogRecord(
                    "watcher_host", logging.INFO, "", 0, message, (), None))
        return len(text)

    def flush(self):
        self.handler.flush()

    def isatty(self):
        return False


class ByteRotatingHandler(RotatingFileHandler):
    def shouldRollover(self, record):
        if self.stream is None:
            self.stream = self._open()
        size = self.stream.tell()
        record_bytes = len(self.format(record).encode("utf-8")) + len(os.linesep)
        return size > 0 and size + record_bytes > self.maxBytes

    def handleError(self, record):
        # stderr may already be a LogStream backed by this handler.
        raise


def run_universal(acknowledge):
    import builtins

    import universal

    handler = ByteRotatingHandler(STATE / "watcher-host.log", maxBytes=LOG_BYTES,
                                  backupCount=LOG_BACKUPS, encoding="utf-8", delay=True)
    # Preserve the existing universal.log and its readers. Route console output
    # through rotation where universal.main would otherwise open console.log.
    console = LogStream(handler)

    def watcher_open(path, *args, **kwargs):
        if path == STATE / "console.log":
            return console
        return builtins.open(path, *args, **kwargs)

    universal.open = watcher_open
    universal.PANE_OUTPUT = None
    original_log = universal.log

    def log(text):
        console.write(f"{universal.stamp()} {text}")
        original_log(text)

    universal.log = log
    old_stdout, old_stderr = sys.stdout, sys.stderr
    acknowledge("starting hidden universal watcher")
    try:
        return universal.main()
    except SystemExit as exit_request:
        console.write(str(exit_request))
        return exit_request.code if isinstance(exit_request.code, int) else 1
    except Exception:
        import traceback

        traceback.print_exc(file=console)
        return 1
    finally:
        sys.stdout, sys.stderr = old_stdout, old_stderr
        handler.close()


def worker(acknowledge):
    # Andrew 2026-12-03: "implement B2 and B3 as a dry run and gurantee A4 as a finalized check"
    handle = host_mutex(create=True)
    if handle is None:
        acknowledge("already running (watcher host)")
        return 0
    try:
        heartbeat = STATE / "_alive.json"
        if (pid := existing_watcher(heartbeat)) is not None:
            acknowledge(f"already running (watcher heartbeat PID {pid})")
            return 0
        if heartbeat.exists():
            # Universal rejects a fresh heartbeat even if its owner already
            # exited. Archive only after checking its owner and port again.
            if (pid := existing_watcher(heartbeat)) is not None:
                acknowledge(f"already running (watcher heartbeat PID {pid})")
                return 0
            archive = WATCHER.parent / "_to_delete"
            archive.mkdir(exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d%H%M%S%f")
            heartbeat.rename(archive / f"watcher_heartbeat_host_{stamp}.json")
        # Keep readiness, discovery and the worker on the same lane endpoint.
        os.environ.update(UNIVERSAL_STATE=str(STATE), UNIVERSAL_PORT=str(PORT))
        return run_universal(acknowledge)
    finally:
        close_handle(handle)


def worker_command():
    # The absolute universal.py argument also identifies this worker to restart_gan.
    return [str(PYTHON), "-B", str(Path(__file__).resolve()), "--worker", str(UNIVERSAL)]


def dry_run():
    print("Hidden watcher:", subprocess.list2cmdline(worker_command()))
    handle = host_mutex(create=False)
    if handle:
        close_handle(handle)
        print("already running (watcher host)")
    else:
        pid = existing_watcher(STATE / "_alive.json")
        print(f"already running (watcher heartbeat PID {pid})" if pid else "no instance detected")
    return 0


def launch():
    process = subprocess.Popen(worker_command(), cwd=WATCHER.parent, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                               encoding="utf-8", creationflags=subprocess.CREATE_NO_WINDOW)
    with process.stdout:
        message = process.stdout.readline().strip()
    if not message or message.startswith("error:"):
        raise RuntimeError(message or "hidden watcher exited before acknowledging startup")
    print(message, flush=True)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--worker", choices=[str(UNIVERSAL)], help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        if args.dry_run:
            return dry_run()
        if args.worker:
            return worker(lambda message: print(message, flush=True))
        return launch()
    except (OSError, ValueError, KeyError, RuntimeError) as error:
        print(f"error: {error}", flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
