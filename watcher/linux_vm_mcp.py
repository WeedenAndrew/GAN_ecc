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
import os
import subprocess
import sys

DISTRO = "gan-lab"
MAX_OUT = 8000            # characters of stdout/stderr returned; keeps the agent's context small
MAX_TIMEOUT = 900
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
CMD_EXE = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "cmd.exe")

# A Windows drive has a drive-letter source (C:\) or sits at /mnt/<letter>; WSL's internal
# /usr/lib/wsl 9p mounts are always present and are not drives.
# BOOT names this start of the distro: interop is read from wsl.conf only when the distro starts.
CHECK = ("awk '$1 ~ /^[A-Za-z]:/ || $2 ~ /^\\/mnt\\/[a-z]$/ {f=1} END {if (f) print \"MOUNTED\"}' /proc/mounts || exit 4; "
         "command -v cmd.exe >/dev/null && echo INTEROP; "
         "echo \"BOOT:$(cat /proc/sys/kernel/random/boot_id):$(sed 's/.*) //' /proc/1/stat | cut -d' ' -f20)\"")

# Interop test: really try to start Windows' cmd.exe (copied in on stdin) through every interop socket.
# The binfmt_misc WSLInterop entry cannot be used: it is shared by all distros on the WSL VM, so it
# shows "enabled" in gan-lab even when gan-lab's interop is off. Only a known refusal counts as OFF.
PROBE = r"""d=$(mktemp -d) || exit 3
trap 'rm -rf "$d"' EXIT
cat > "$d/cmd.exe" && chmod 700 "$d/cmd.exe" && [ "$(head -c 2 "$d/cmd.exe")" = MZ ] && cd "$d" || exit 3
for s in /run/WSL/*_interop; do
  [ -e "$s" ] || s=
  out=$(WSL_INTEROP="$s" timeout 40 ./cmd.exe /d /c ver </dev/null 2>&1); rc=$?
  case "$rc $out" in
    "0 "*|*"Microsoft Windows"*) echo INTEROP; exit 0 ;;
    *"accept4 failed"*|*"Exec format error"*) ;;
    *) echo "UNPROVEN rc=$rc $out"; exit 0 ;;
  esac
done
echo OFF
"""
_proven_boot = None       # the distro start for which the interop test last passed (it takes ~13 s)
# Kept on disk too (2026-11-30, the Overview's once-a-minute check runs a fresh process each time):
# interop is read from wsl.conf only when the distro starts, so one proof per distro start is enough.
PROOF = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state", "gan-lab-proof.txt")


def wsl(script, timeout=60, cwd="~"):
    if any(ch in cwd for ch in "\"'`$;&|\n"):
        raise ValueError("cwd may not contain quotes, $, ;, &, | or backticks")
    # wsl --cd only understands a bare ~, so change directory inside bash ($HOME for a leading ~)
    target = cwd.replace("~", "$HOME", 1) if cwd.startswith("~") else cwd
    script = f'cd "{target}" && {script}'
    # --exec, not --: with -- an outer shell expands every $ before bash sees the script, which broke
    # the awk mount test ($1, $2) so that it passed mounted drives.
    return subprocess.run(["wsl.exe", "-d", DISTRO, "--cd", "~", "--exec", "bash", "-lc", script],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout, creationflags=NO_WINDOW)


def interop_probe():
    """'' when cmd.exe cannot be started from the distro, else the reason."""
    try:
        with open(CMD_EXE, "rb") as f:
            exe = f.read()
        r = subprocess.run(["wsl.exe", "-d", DISTRO, "--cd", "~", "--exec", "bash", "-c", PROBE],
                           input=exe, capture_output=True, timeout=90, creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError) as e:
        return f"interop could not be tested: {e}"
    out = r.stdout.decode("utf-8", "replace").strip()
    if r.returncode == 0 and out == "OFF":
        return ""
    if r.returncode == 0 and out == "INTEROP":
        return "isolation not in force (interop); run watcher\\setup-gan-lab-wsl.cmd"
    detail = out or r.stderr.decode("utf-8", "replace").strip()
    return f"interop could not be proven off (exit {r.returncode}): {detail[:300]}"


def isolation():
    """'' when isolated, else the reason."""
    global _proven_boot
    try:
        r = wsl(CHECK, timeout=60)
    except (OSError, subprocess.SubprocessError) as e:
        return f"distro {DISTRO} not reachable: {e}"
    lines = r.stdout.split()
    boot = next((x for x in lines if x.startswith("BOOT:")), None)
    if r.returncode != 0 or boot is None:
        return f"distro {DISTRO} could not be checked (exit {r.returncode}): {(r.stderr or r.stdout).strip()[:300]}"
    bad = sorted(set(lines) - {boot})
    if bad:
        return "isolation not in force (" + ", ".join(bad).lower() + "); run watcher\\setup-gan-lab-wsl.cmd"
    if _proven_boot is None:
        try:
            with open(PROOF, encoding="utf-8") as f:
                _proven_boot = f.read().strip() or None
        except OSError:
            pass
    if boot != _proven_boot:
        problem = interop_probe()
        if problem:
            return problem
        _proven_boot = boot
        try:
            os.makedirs(os.path.dirname(PROOF), exist_ok=True)
            with open(PROOF, "w", encoding="utf-8") as f:
                f.write(boot)
        except OSError:
            pass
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


def check():
    """--check: one isolation check for the Overview pane; prints one line, exit 0 when ready."""
    import time
    t0 = time.monotonic()
    problem = isolation()
    line = "ready" if not problem else "NOT READY: " + problem
    try:   # the last result, for Claude and for the Overview pane's diagnosis
        with open(os.path.join(os.path.dirname(PROOF), "gan-lab-last-check.txt"), "w", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {time.monotonic() - t0:.1f}s {line}\n")
    except OSError:
        pass
    print(line)
    return 0 if not problem else 1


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
    if "--check" in sys.argv[1:]:
        sys.exit(check())
    main()
