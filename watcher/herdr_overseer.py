"""Exclusive, local launcher for the two interactive Herdr Overseer panes."""
import argparse
import ctypes
from ctypes import wintypes
from datetime import datetime
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

WATCHER = Path(__file__).resolve().parent
REPO = WATCHER.parent
JOURNAL = REPO.parent / "~~vaults~~" / "engineering_Journal" / "Projects"
STATE = WATCHER / "state"
CONTEXT = WATCHER / "herdr-overseer"
HERDR = Path(os.environ.get("LOCALAPPDATA", "")) / "herdr/bin/v0.9.5/herdr.exe"
PANE_LABELS = {"codex": "Codex Overseer", "claude": "Claude Code Overseer"}
# One pane can carry both providers (2026-11-29): the saved gan-ecc layout has a
# single "Overseer" pane. Ctrl+Alt+O (herdr_switch.py) flips state/overseer-next.
SHARED_LABEL = "Overseer"
QUOTA_PROVIDERS = {"codex": "openai-codex", "claude": "anthropic"}
LIMIT_NOTICES = {
    "codex": re.compile(r"^\s*[■✕⚠]?\s*you(?:'|’)ve hit your usage limit\b", re.I | re.M),
    "claude": re.compile(r"^\s*[⎿✕⚠]?\s*(?:you(?:'|’)ve hit your limit|usage limit reached)\s*[·.\-—]?\s*(?:resets?|try again)", re.I | re.M),
}
POLL_SECONDS = 5
LOCAL_LIMIT_RETRY_SECONDS = 300


def normalize(value):
    return " ".join(value.strip().strip("\"'").split())


def journal_scope(journal):
    """Read the current handoff and check the board's authoritative project state."""
    try:
        resume = (journal / "_Resume.md").read_text(encoding="utf-8-sig")
        board = (journal / "_Board.md").read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return None

    header = resume.split("---", 2)
    if len(header) != 3 or header[0].strip():
        return None
    fields = dict(re.findall(r"^(wip|next_action):[ \t]*(.*)$", header[1], re.M))
    if set(fields) != {"wip", "next_action"}:
        return None
    project, task = (normalize(fields[key]) for key in ("wip", "next_action"))
    if not task or task.casefold() in {"none", "null", "~"}:
        task = ""
    link = re.search(r"\[\[([^]|#]+)", project)
    name = normalize(link[1] if link else project).casefold()
    headings = re.split(r"^##[ \t]+", board, flags=re.M)
    sections = dict(part.split("\n", 1) for part in headings[1:] if "\n" in part)
    doing = next((body for heading, body in sections.items() if heading.startswith("Doing")), "")
    active = re.match(r"^\s*\*\*\[\[([^]|#]+)", doing)
    shipped = sections.get("Shipped", "")
    shipped_names = re.findall(r"^\s*-\s*(?:\*\*)?\[\[([^]|#]+)", shipped, flags=re.M)
    finished = not name or name in {"none", "null", "~"} or (
        name in {normalize(item).casefold() for item in shipped_names}
        and (active is None or normalize(active[1]).casefold() != name)
    )
    return project, task, finished


def quota_reset(path, provider, now):
    try:
        quotas = json.loads(path.read_text(encoding="utf-8-sig"))["quotas"]
        windows = next((row["windows"] for row in quotas if row["provider"] == provider), [])
        deadlines = []
        for window in windows:
            if window["used_percent"] < 100 or not window["resets_at"]:
                continue
            reset = datetime.fromisoformat(window["resets_at"])
            if reset.tzinfo is not None and reset > now:
                deadlines.append(reset)
        return max(deadlines, default=None)
    except (OSError, ValueError, KeyError, TypeError):
        # The overview can be mid-refresh. A native quota notice is independent.
        return None


class ProviderGate:
    """A Windows share-denied handle, inherited by the one native agent."""

    def __init__(self, path):
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        create = self.kernel.CreateFileW
        create.argtypes = (
            wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
            wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
        )
        create.restype = wintypes.HANDLE
        self.kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        # OPEN_ALWAYS, read access, and no sharing. The kernel closes the
        # inherited copy when the native agent exits, even if the launcher dies.
        handle = create(str(path), 0x80000000, 0, None, 4, 0x80, None)
        if handle == wintypes.HANDLE(-1).value:
            error = ctypes.get_last_error()
            if error != 32:  # ERROR_SHARING_VIOLATION
                raise ctypes.WinError(error)
            handle = None
        self.handle = handle

    def __enter__(self):
        return self

    def __exit__(self, *_):
        if self.handle is not None:
            self.kernel.CloseHandle(self.handle)

    def start(self, args, cwd):
        startup = subprocess.STARTUPINFO(lpAttributeList={"handle_list": [self.handle]})
        os.set_handle_inheritable(self.handle, True)
        try:
            return subprocess.Popen(args, cwd=cwd, close_fds=True, startupinfo=startup)
        finally:
            os.set_handle_inheritable(self.handle, False)


def local_output(args):
    return subprocess.run(
        args, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=10, creationflags=subprocess.CREATE_NO_WINDOW, check=True,
    ).stdout


def native_args(provider):
    if provider == "claude":
        output = local_output([
            "pwsh.exe", "-NoProfile", "-File", str(WATCHER / "start-herdr-claude.ps1"),
            "-LaunchSpec",
        ])
        spec = json.loads(output)
        return [spec["executable"], *spec["arguments"]]

    executable = REPO / (
        "research/runs/_tools/codex-cli-0.172.0/node_modules/@openai/codex-win32-x64/"
        "vendor/x86_64-pc-windows-msvc/bin/codex.exe"
    )
    bridge = str(WATCHER / "mcp_server.py").replace("\\", "/")
    # Andrew 2026-12-02 (Overseer chat): "B": mirror the Claude pane, read tools and sign_fix pre-approved, the rest prompt in the pane
    # On-request also lets Codex ask to run shell commands outside the read-only sandbox, each needing Andrew's answer.
    preapproved_tools = {
        "gan-memory": (
            # Andrew 2026-12-03: "yes stage a3 with the commit". Keep read-only catalog parity.
            "harness", "harness_section", "pins", "symbols", "fsdag", "skills", "skill",
            "lookup_stats", "cold_index", "cold_get", "find_solution", "journal_index",
            "journal", "find_spec", "spec", "spec_index", "find_note",
        ),
        "gan-watcher": ("watcher_status", "list_schedules", "check_result"),
        "linux-vm": ("linux_status",),
        "gan-approvals": ("sign_fix",),
    }
    tool_overrides = [
        argument
        for server, tools in preapproved_tools.items()
        for tool in tools
        for argument in ("-c", f'mcp_servers.{server}.tools.{tool}.approval_mode="approve"')
    ]
    return [
        str(executable), "--model", "gpt-6.2-sol", "--sandbox", "read-only",
        # The user hook is for Herdr telemetry. Native Herdr detection avoids
        # asking for hook trust every time we open a fresh read-only chat.
        "--ask-for-approval", "on-request", "--disable", "hooks",
        "-c", 'forced_login_method="chatgpt"',
        "-c", f'mcp_servers.gan-watcher.args={json.dumps([bridge, "--planner"])}',
        "-c", f'mcp_servers.gan-memory.command={json.dumps(str(WATCHER / ".venv/Scripts/python.exe").replace(chr(92), "/"))}',
        "-c", f'mcp_servers.gan-memory.args={json.dumps([str(WATCHER / "gan_memory_mcp.py").replace(chr(92), "/")])}',
        # The isolated gan-lab WSL distro (2026-11-29): no Windows drives, no interop.
        "-c", f'mcp_servers.linux-vm.command={json.dumps(str(WATCHER / ".venv/Scripts/python.exe").replace(chr(92), "/"))}',
        "-c", f'mcp_servers.linux-vm.args={json.dumps([str(WATCHER / "linux_vm_mcp.py").replace(chr(92), "/"), "--status-only"])}',
        # Staging (2026-11-30): the only write the Overseer has; new job folders, never READY or the ledger.
        "-c", f'mcp_servers.gan-staging.command={json.dumps(str(WATCHER / ".venv/Scripts/python.exe").replace(chr(92), "/"))}',
        "-c", f'mcp_servers.gan-staging.args={json.dumps([str(WATCHER / "staging_mcp.py").replace(chr(92), "/")])}',
        # sign_fix only (fix-1/fix-2 of a job Andrew signed); Andrew 2026-11-30 10:26 AM
        "-c", f'mcp_servers.gan-approvals.command={json.dumps(str(WATCHER / ".venv/Scripts/python.exe").replace(chr(92), "/"))}',
        "-c", f'mcp_servers.gan-approvals.args={json.dumps([str(WATCHER / "approvals_mcp.py").replace(chr(92), "/"), "--fix-only"])}',
        *tool_overrides,
    ]


# What a chat client switches on and, when it is killed (a usage limit: monitor() terminates it), never
# switches off: enhanced key reporting (kitty, modifyOtherKeys, win32-input-mode), bracketed paste, focus and
# mouse reports. 2026-12-01: after the 1:16 AM limit the standby prompt ignored every Enter.
TERMINAL_RESET = ("\x1b[<10u" "\x1b[>4;0m" "\x1b[?9001l" "\x1b[?2004l" "\x1b[?1004l"
                  "\x1b[?1000l" "\x1b[?1002l" "\x1b[?1003l" "\x1b[?1006l" "\x1b[?25h")
# A key the terminal still encodes (CSI ... final byte) typed at standby is not an answer.
ENCODED_KEY = re.compile(r"\x1b\[[0-9;:<=>?]*[ -/]*[@-~]|\x1b[O\]][^\x07\x1b]*")
CONSOLE_COOKED = 0x0001 | 0x0002 | 0x0004   # processed, line and echo input
CONSOLE_VT_INPUT = 0x0200


def restore_terminal(stream=None, console=None):
    """Put the pane back the way a shell prompt needs it: line input with echo, keys sent plainly.
    Never raises; returns the console input mode it set (None off Windows or without a console)."""
    stream = stream or sys.stdout
    try:
        stream.write(TERMINAL_RESET)
        stream.flush()
    except (OSError, ValueError):
        pass
    if console is None:
        if os.name != "nt":
            return None
        console = ctypes.WinDLL("kernel32", use_last_error=True)
    try:
        handle = console.GetStdHandle(-10)          # STD_INPUT_HANDLE
        mode = wintypes.DWORD()
        if not console.GetConsoleMode(handle, ctypes.byref(mode)):
            return None
        wanted = (mode.value | CONSOLE_COOKED) & ~CONSOLE_VT_INPUT
        if wanted != mode.value:
            console.SetConsoleMode(handle, wanted)
        return wanted
    except (OSError, AttributeError, ValueError):
        return None


def standby_answer(raw):
    return ENCODED_KEY.sub("", raw).strip().lower()


def write_state(name, value):
    """Small JSON markers for herdr_switch.py (the hotkey); never part of any gate."""
    STATE.mkdir(exist_ok=True)
    tmp = STATE / f"{name}.tmp"
    tmp.write_text(json.dumps(value), encoding="utf-8")
    os.replace(tmp, STATE / f"{name}.json")


def read_state(name):
    try:
        return json.loads((STATE / f"{name}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def herdr(*args):
    return local_output([str(HERDR), "--session", "gan-ecc", "pane", *args])


class PaneUnreadable(subprocess.SubprocessError, RuntimeError):
    """herdr could not report a pane, even after retries; callers that keep the gate closed on
    SubprocessError treat it like any other brief herdr hiccup."""


def pane_info(pane, tries=3, pause=0.5):
    """herdr's view of one pane. `pane get` can fail for a moment (2026-12-01 3:59 AM: exit 1 on w1:p1 right
    after a chat closed), so retry, then fall back to `pane list`, then raise with herdr's own stderr."""
    error = None
    for attempt in range(tries):
        try:
            return json.loads(herdr("get", pane))["result"]["pane"]
        except subprocess.CalledProcessError as exc:
            error = exc
        except (ValueError, KeyError) as exc:
            error = exc
        if attempt + 1 < tries:
            time.sleep(pause)
    try:
        for entry in list_panes():
            if entry.get("pane_id") == pane:
                return entry
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        pass
    detail = (getattr(error, "stderr", "") or "").strip()
    raise PaneUnreadable(f"herdr cannot read pane {pane}" + (f": {detail[:300]}" if detail else f" ({error})")) from error


def list_panes():
    return json.loads(herdr("list"))["result"]["panes"]


def resolve_pane(pane, label=SHARED_LABEL):
    """The registered pane id if it still carries `label`, else the pane that does (and re-register it).
    A herdr restart can renumber panes (2026-12-01: Overview came back as w1:p6, not w1:p2). None if no
    pane has the label."""
    try:
        if pane and pane_info(pane).get("label") == label:
            return pane
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        pass
    try:
        found = next((p["pane_id"] for p in list_panes() if p.get("label") == label), None)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        return pane          # herdr unreadable: keep the registered id, as before
    if found and found != pane:
        panes = read_state("overseer-panes")
        for key, value in list(panes.items()):
            if value == pane:
                panes[key] = found
        write_state("overseer-panes", panes)
    return found


def usable(provider, now=None):
    """No usage window of this provider is at 100% with a future reset (overview-data.json)."""
    return quota_reset(STATE / "overview-data.json", QUOTA_PROVIDERS[provider],
                       now or datetime.now().astimezone()) is None


def pick_provider(preferred, now=None):
    """`preferred` if it has usage, else the other provider if that has, else None.
    2026-12-01: after a Claude limit the shared pane flips overseer-next to Codex; with Codex out until
    Dec 3, Enter at standby then only printed "Usage limit reached" although Claude had reset."""
    if usable(preferred, now):
        return preferred
    other = "claude" if preferred == "codex" else "codex"
    return other if usable(other, now) else None


def empty_prompt(output, provider):
    # Only the clients' own placeholder or a bare prompt is eligible for
    # automatic task rollover. A draft typed at an idle prompt must survive.
    lines = output.splitlines()
    mark = "›" if provider == "codex" else "❯"
    for index in range(len(lines) - 1, -1, -1):
        line = lines[index].strip()
        if not line.startswith(mark):
            continue
        prompt = line[1:].strip()
        if provider == "codex":
            if prompt not in ("", "Ask Codex to do anything"):
                return False
            footer = "GPT-"
        else:
            if prompt and not re.fullmatch(r'Try "[^"]*"', prompt):
                return False
            footer = "─"
        for following in lines[index + 1:]:
            following = following.strip()
            if following:
                return following.startswith(footer)
        return False
    return False


def end_chat(child, pane, provider, allow_terminate):
    if provider == "claude":
        herdr("run", pane, "/exit")
    else:
        herdr("send-keys", pane, "ctrl+d")
    try:
        child.wait(timeout=4)
    except subprocess.TimeoutExpired:
        if allow_terminate:
            child.terminate()
            child.wait(timeout=5)
    return child.poll() is not None


def monitor(child, pane, provider, original):
    previous_output = None
    seen_native_limit = False
    while child.poll() is None:
        try:
            child.wait(timeout=POLL_SECONDS)
            break
        except subprocess.TimeoutExpired:
            pass

        latest = journal_scope(JOURNAL)
        # First readable journal is the baseline if it was temporarily
        # unavailable at launch. Unreadable or partial edits never rotate.
        if original is None:
            original = latest
        if child.poll() is not None:
            break
        try:
            info = pane_info(pane)
            if info.get("agent") != provider:
                continue
            output = herdr("read", "--source", "visible", pane)
            if previous_output != output and LIMIT_NOTICES[provider].search(output):
                seen_native_limit = True
            previous_output = output
            reset = quota_reset(STATE / "overview-data.json", QUOTA_PROVIDERS[provider], datetime.now().astimezone())
            status = info.get("agent_status")
            blank = empty_prompt(output, provider)
            if (reset or seen_native_limit) and status in {"idle", "blocked", "done"}:
                if blank:
                    if not end_chat(child, pane, provider, allow_terminate=True):
                        continue
                else:
                    # The meter or an actual provider rejection says this
                    # native session has exhausted its usage. Release it.
                    child.terminate()
                    child.wait(timeout=5)
                return "limit", reset
            # A reopened client can inherit Herdr's previous "done" status
            # until its first request. Require the new client's empty prompt.
            if latest is not None and latest != original and status in {"idle", "done"} and blank:
                if end_chat(child, pane, provider, allow_terminate=False):
                    return ("finished" if latest[2] else "next"), latest
        except (OSError, ValueError, KeyError, subprocess.SubprocessError):
            # Keep the gate closed if Herdr briefly disconnects.
            continue
    return "stopped", None


def run_chat(provider, pane, gate, scope):
    args = native_args(provider)
    while True:
        child = gate.start(args, CONTEXT)
        write_state("overseer-active", {"provider": provider, "pane": pane, "since": time.time()})
        try:
            reason, detail = monitor(child, pane, provider, scope)
        finally:
            if child.poll() is None:
                child.terminate()
                child.wait(timeout=5)
            write_state("overseer-active", {"provider": None, "last": provider, "since": time.time()})
            restore_terminal()   # a terminated client leaves raw input and encoded keys behind
        if reason != "next":
            return reason, detail
        scope = detail
        print("Journal handoff changed. Opening a fresh chat.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("provider", choices=[*PANE_LABELS, "auto"])
    parser.add_argument("pane")
    args = parser.parse_args()
    try:
        label = pane_info(args.pane).get("label")
    except PaneUnreadable as exc:
        print(f"{exc}. Check that the gan-ecc herdr session is running, then run start-gan.cmd.")
        return 2
    if args.provider == "auto" and label not in (SHARED_LABEL, *PANE_LABELS.values()):
        parser.error("Use the Overseer pane.")
    if args.provider != "auto" and label != PANE_LABELS[args.provider]:
        parser.error("Use the designated Overseer pane for this provider.")

    STATE.mkdir(exist_ok=True)
    panes = read_state("overseer-panes")
    panes[args.provider] = args.pane
    write_state("overseer-panes", panes)
    fixed = args.provider

    def provider_now():
        if fixed != "auto":
            return fixed
        chosen = read_state("overseer-next").get("provider")
        chosen = chosen if chosen in PANE_LABELS else "codex"
        return pick_provider(chosen) or chosen   # both out: the usual "Usage limit reached" line

    restore_terminal()   # also on a relaunch into a pane a killed chat left raw
    print(f"{'Overseer (Ctrl+Alt+O switches Codex / Claude Code)' if fixed == 'auto' else PANE_LABELS[fixed]} is on standby.")
    retry_after = 0.0
    while True:
        try:
            answer = standby_answer(input(f"Enter to open a fresh {PANE_LABELS[provider_now()]} chat, or Q to leave standby: "))
        except (EOFError, KeyboardInterrupt):
            return
        if answer == "q":
            return
        if answer:
            continue
        args.provider = provider_now()
        try:
            with ProviderGate(STATE / "herdr-overseer.lock") as gate:
                if gate.handle is None:
                    print("The other Overseer is active. Exit that chat before switching.")
                    continue
                reset = quota_reset(
                    STATE / "overview-data.json", QUOTA_PROVIDERS[args.provider], datetime.now().astimezone()
                )
                if reset:
                    print(f"Usage limit reached. Eligible again after {reset:%a %b %d %H:%M %z}.")
                    continue
                if time.monotonic() < retry_after:
                    print("The provider rejected this session for usage. The other Overseer is available.")
                    continue
                reason, detail = run_chat(args.provider, args.pane, gate, journal_scope(JOURNAL))
            if reason == "limit":
                if fixed == "auto":
                    # one pane: the next Enter opens the provider that still has usage
                    write_state("overseer-next", {"provider": "claude" if args.provider == "codex" else "codex"})
                if detail is None:
                    retry_after = time.monotonic() + LOCAL_LIMIT_RETRY_SECONDS
                print("Usage limit reached. The other Overseer can now be activated.")
            elif reason == "finished":
                print("The project is marked shipped. Chat closed and the transcript is saved.")
            else:
                print("Chat closed. Either Overseer can now be activated.")
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
            print(f"Overseer could not continue: {error}")


if __name__ == "__main__":
    main()
