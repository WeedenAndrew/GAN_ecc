"""MCP tools over stdio: run commands in the isolated `gan-lab` WSL distro.

Andrew 2026-11-29 10:40 PM: "give both codex and the claude code cli access to the linux vm in our
backend" (he chose WSL on this PC). The distro is made by watcher/setup-gan-lab-wsl.cmd with drive
automount and Windows interop OFF, so nothing run here can read or write Windows files or start
Windows programs. This server refuses to run anything if those two settings are not in force.

Tools
  linux_status  distro present, isolation in force, kernel and free disk
  linux_run     bash -lc COMMAND in the distro (cwd ~/work by default), bounded output
"""
import json
import subprocess
import sys

DISTRO = "gan-lab"
MAX_OUT = 8000            # characters of stdout/stderr returned; keeps the agent's context small
MAX_TIMEOUT = 900
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def wsl(script, timeout=60, cwd="~"):
    if any(ch in cwd for ch in "\"'`$;&|\n"):
        raise ValueError("cwd may not contain quotes, $, ;, &, | or backticks")
    # wsl --cd only understands a bare ~, so change directory inside bash ($HOME for a leading ~)
    target = cwd.replace("~", "$HOME", 1) if cwd.startswith("~") else cwd
    script = f'cd "{target}" && {script}'
    return subprocess.run(["wsl.exe", "-d", DISTRO, "--cd", "~", "--", "bash", "-lc", script],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout, creationflags=NO_WINDOW)


def isolation():
    """'' when isolated, else the reason."""
    try:
        # A Windows drive has a drive-letter source (C:\) or sits at /mnt/<letter>; WSL's internal
        # /usr/lib/wsl 9p mounts are always present and are not drives.
        r = wsl("awk '$1 ~ /^[A-Za-z]:/ || $2 ~ /^\\/mnt\\/[a-z]$/ {f=1} END {if (f) print \"MOUNTED\"}' /proc/mounts; command -v cmd.exe >/dev/null && echo INTEROP; "
                "test -r /proc/sys/fs/binfmt_misc/WSLInterop && grep -q enabled /proc/sys/fs/binfmt_misc/WSLInterop && echo INTEROP; true",
                timeout=60)
    except (OSError, subprocess.SubprocessError) as e:
        return f"distro {DISTRO} not reachable: {e}"
    if r.returncode != 0:
        return f"distro {DISTRO} not reachable (exit {r.returncode}): {(r.stderr or r.stdout).strip()[:300]}"
    bad = sorted(set(r.stdout.split()))
    if bad:
        return "isolation not in force (" + ", ".join(bad).lower() + "); run watcher\\setup-gan-lab-wsl.cmd"
    return ""


def clip(text):
    return text if len(text) <= MAX_OUT else f"[{len(text) - MAX_OUT} chars cut]\n" + text[-MAX_OUT:]


def call(name, args):
    problem = isolation()
    if name == "linux_status":
        if problem:
            return "NOT READY: " + problem
        r = wsl("uname -sr; df -h ~ | tail -1; mkdir -p ~/work && echo work=~/work")
        return f"ready: {DISTRO}, drives unmounted, interop off\n" + r.stdout.strip()
    if problem:
        return "REFUSED: " + problem
    command = str(args.get("command", "")).strip()
    if not command:
        return "REFUSED: command is empty"
    timeout = max(1, min(int(args.get("timeout_s") or 120), MAX_TIMEOUT))
    cwd = str(args.get("cwd") or "~/work")
    try:
        wsl("mkdir -p ~/work", timeout=30)
        r = wsl(command, timeout=timeout, cwd=cwd)
    except subprocess.TimeoutExpired:
        return f"TIMEOUT after {timeout}s"
    except ValueError as e:
        return f"REFUSED: {e}"
    return f"exit {r.returncode}\n--- stdout ---\n{clip(r.stdout)}\n--- stderr ---\n{clip(r.stderr)}"


TOOLS = [
    {"name": "linux_status", "description": f"Check the isolated {DISTRO} WSL distro is present and isolated (no Windows drives, no interop).",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "linux_run", "description": f"Run a bash command in the isolated {DISTRO} WSL distro (Linux only; Windows files are not reachable). Output is cut to the last {MAX_OUT} characters.",
     "inputSchema": {"type": "object", "properties": {
         "command": {"type": "string", "description": "bash command line"},
         "cwd": {"type": "string", "description": "Linux working directory, default ~/work"},
         "timeout_s": {"type": "integer", "description": f"seconds, at most {MAX_TIMEOUT}, default 120"}},
         "required": ["command"]}},
]


def main():
    # --status-only (the planning-only Overseer, 2026-11-29): only linux_status is offered or callable.
    tools = [t for t in TOOLS if "--status-only" not in sys.argv[1:] or t["name"] == "linux_status"]
    names = {t["name"] for t in tools}
    for line in sys.stdin:
        try:
            req = json.loads(line)
        except ValueError:
            continue
        rid, method = req.get("id"), req.get("method")
        if method == "initialize":
            result = {"protocolVersion": req.get("params", {}).get("protocolVersion", "2024-11-05"),
                      "capabilities": {"tools": {}}, "serverInfo": {"name": "linux-vm", "version": "1"}}
        elif method == "tools/list":
            result = {"tools": tools}
        elif method == "tools/call":
            p = req.get("params", {})
            if p.get("name") not in names:
                result = {"isError": True, "content": [{"type": "text", "text": f"Tool unavailable: {p.get('name')}"}]}
            else:
                text = call(p.get("name"), p.get("arguments") or {})
                result = {"content": [{"type": "text", "text": text}], "isError": text.startswith(("REFUSED", "NOT READY", "TIMEOUT"))}
        elif rid is None:
            continue
        else:
            result = {}
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": rid, "result": result}) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
