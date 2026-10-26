"""agent_run.py — run one agent CLI with a time limit (rounds.py and gan.py).

A real agent call takes minutes. With no limit, a CLI that waits on something
(a retry, a login, the network) holds the run forever: on 2026-10-26 a real
tester call sat idle for 20 minutes. Past the limit the call and every process
it started are killed, and the call reports exit code 124, so the loop treats
it as a failed call (AGENT) instead of hanging.

    GAN_AGENT_TIMEOUT=<seconds>   default 900 (15 minutes)
"""
from __future__ import annotations

import os
import subprocess

DEFAULT = 900
TIMED_OUT = 124                                   # the exit code a timed-out call reports


def limit() -> int:
    """The limit in seconds, read when a call starts."""
    return int(os.environ.get("GAN_AGENT_TIMEOUT", str(DEFAULT)))


def run_limited(argv: list[str], prompt: str, cwd: str, env: dict, seconds: int | None = None) -> tuple[int, str, str, bool]:
    """Run one agent CLI. Returns (exit code, stdout, stderr, timed out). On
    timeout the CLI and everything it started are killed: killing only the bash
    wrapper would leave the CLI itself running."""
    seconds = limit() if seconds is None else seconds
    group = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt"
             else {"start_new_session": True})
    p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=cwd,
                         env=env, text=True, encoding="utf-8", errors="replace", **group)
    try:
        out, err = p.communicate(prompt, timeout=seconds)
        return p.returncode, out, err, False
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
        else:
            import signal
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        out, err = p.communicate()
        return TIMED_OUT, out, (err or "") + f"\n[GAN_ecc] timed out after {seconds}s; the call's processes were killed\n", True
