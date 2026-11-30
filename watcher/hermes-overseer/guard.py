"""Model-independent tool guard for the GAN_ecc Overseer chat."""

import json
import os
from pathlib import Path
import re
import sqlite3
import sys

WORKSPACE = Path(__file__).resolve().parent
REPO = WORKSPACE.parent.parent
SPECS = REPO / "harness" / "specs"
JOB = r"[A-Za-z0-9_-][A-Za-z0-9._-]{0,79}"
FINGERPRINT = r"[a-f0-9]{64}"
DATE = r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:Z|[+-]\d{2}:\d{2})"
SAFE_ARGS = re.compile(
    rf'(?:status|schedules|cards|stage-overseer {JOB} {FINGERPRINT}(?: --model (?:opus|gpt-6\.2-sol))?'
    rf'|schedule {JOB} {DATE} "[A-Za-z0-9 .,_()/-]{{1,100}}" --paused)'
)
BLOCKED = {
    "execute_code", "code_execution", "shell", "process_manage", "delegate_task", "cronjob_manage", "cronjob",
    "desktop_project", "manage_catalog", "skill_manage", "patch",
    "apply_patch", "browser_exec", "browser_cdp", "browser_vault", "computer_use", "drive_preview",
}


def block(message: str) -> dict:
    return {"action": "block", "message": message}


def powershell_path(path: Path) -> str:
    return '& "' + path.as_posix() + '" '


def shell_allowed(command: object) -> bool:
    if not isinstance(command, str):
        return False
    launcher = powershell_path(REPO / "watcher" / "gan-schedule.cmd")
    if command.startswith(launcher):
        return bool(SAFE_ARGS.fullmatch(command[len(launcher):]))
    python = powershell_path(REPO / "watcher" / ".venv" / "Scripts" / "python.exe")
    for name in ("spec_check.py", "target.py"):
        prefix = python + '"' + (REPO / "harness" / name).as_posix() + '" --spec "'
        if command.startswith(prefix) and command.endswith('"'):
            path = command[len(prefix):-1]
            return approved_spec_path(path, {"spec.md"})
    return False


def approved_spec_path(value: object, names: set[str]) -> bool:
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9:/\\ _.-]+', value):
        return False
    path = Path(value)
    if not path.is_absolute():
        return False
    resolved = path.resolve()
    return (resolved.name in names and resolved.parent.parent == SPECS.resolve()
            and re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", resolved.parent.name) is not None)


def in_workspace(value: object) -> bool:
    return isinstance(value, str) and bool(value) and Path(value).resolve().is_relative_to(WORKSPACE)


def applies(event: dict) -> bool:
    raw_cwd = event.get("cwd")
    if in_workspace(raw_cwd):
        return True
    session_id = event.get("session_id")
    if not session_id:
        return False
    binding = WORKSPACE.parent / "state" / "hermes-overseer-session.json"
    if binding.is_file() and session_id == json.loads(binding.read_text(encoding="utf-8"))["session_id"]:
        return True
    # The shell hook's cwd can be the gateway process cwd. Use the stored session cwd
    # for a new or compacted chat instead of assuming the client and process agree.
    home = os.environ.get("HERMES_HOME")
    if not home:
        return False
    database = Path(home).resolve() / "state.db"
    if not database.is_file():
        return False
    with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=1) as conn:
        row = conn.execute("SELECT cwd FROM sessions WHERE id = ?", (session_id,)).fetchone()
    return row is not None and in_workspace(row[0])


def decide(event: dict) -> dict:
    if not applies(event):
        return {}
    tool, args = event.get("tool_name"), event.get("tool_input") or {}
    if tool == "terminal" and not shell_allowed(args.get("command")):
        return block("Overseer shell is limited to status, staging a paused handoff, and the two existing spec checks.")
    if tool == "write_file" and not approved_spec_path(args.get("path"), {"spec.md", "intake.md"}):
        return block("Overseer writes are limited to a spec or intake file under harness/specs/<name>.")
    if tool in BLOCKED:
        return block("This tool can run or change work outside the Overseer workflow. Hand off to Andrew.")
    if tool == "desktop_preview":
        action = args.get("action")
        if action == "open" and args.get("url") != "http://127.0.0.1:8765/overview":
            return block("The Overseer Preview is scoped to the GAN_ecc overview.")
    return {}


if __name__ == "__main__":
    print(json.dumps(decide(json.load(sys.stdin))))
