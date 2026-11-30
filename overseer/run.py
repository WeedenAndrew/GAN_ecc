#!/usr/bin/env python3
"""run.py — the overseer takes Inbox cards to branches (Overseer, DoD boxes 1 and 2).

    & "C:\\Program Files\\Git\\bin\\bash.exe" overseer/run.sh                    the top Inbox card
    & "C:\\Program Files\\Git\\bin\\bash.exe" overseer/run.sh --all              every Inbox card, in order
    & "C:\\Program Files\\Git\\bin\\bash.exe" overseer/run.sh answer LINE WORDS  Andrew's answer to the
                                                                               card on LINE in Needs you

Box 1, one card:
  0. Refused cards at the top of Inbox (board.py's refusals) go to Parked with
     their reason; the first good card is taken.
  1. The card moves to Doing, with a status line naming its log folder.
  2. The plan: `gan.sh <codebase> --scan`, with nothing on stdin, so the install
     step's yes/no is answered no (install.py: no answer is a no). Logged.
  3. The spec: the spec writer (any model: a command that reads a prompt on
     stdin and prints text) gets the Grill-Me rules, the card, the plan path and
     a reference spec, and runs in a read-only copy of the codebase (no tests,
     evidence, drills, stubs, runs, specs, plans or logs). A choice about the
     new code is answered by the assumption it states, in intake.md; a fact
     about existing code is never guessed: it is cited as path:line: exact
     text, and the overseer checks every citation (Andrew, 2026-10-27 11:05),
     or the writer asks under ===CANNOT=== and the card goes to Needs you. A
     ## Target path that already exists is refused: the loop copies its module
     over that path whole (gan.py:464).
  4. The checks: harness/spec_check.py and harness/target.py on the spec.
  5. The run: `gan.sh <codebase> <spec>`, with nothing on stdin, so a round
     sign-off is answered no. It makes its own branch gan/<codebase>-<stamp>;
     this script never pushes, never checks out, never touches main.

Box 2, how each run ends is handled by the table in overseer/TABLE.md (the
same rows as TABLE below), with at most OVERSEER_TRIES tries per card
(default 3), then Parked:
  - on its own it runs again, continues a stopped run (`gan.sh --resume`),
    writes the spec again, or parks the card with the reason;
  - a card too big for one spec is parked with a proposed split, checked by a
    light prune first; the overseer never writes cards (Feature-Board box 3);
  - a spec-fault, or a round 1 that failed only on behaviour (maybe a wrong
    test), goes to Needs you: the card gets a status line, the question is
    printed for the session running this (any session or model) to put to
    Andrew, it is saved in the card's log, and a Windows notification ping is
    sent. Andrew answers with `run.sh answer <line> ...`, and the card goes on
    from where it stopped. With --all, the next card starts meanwhile.

The overseer sees only what the builder may (harness/AGENTS.md): verdicts,
reasons, failing names and, through overseer/feedback.py, exception types and
hand-written messages. It never opens a test or the code.

Each card has one log folder, overseer/logs/<stamp>-<slug>/: log.md, state.json
(its tries, its step, its spec, its branch, the open question) and every outside
call's prompt and output.

Box 4, reset at any moment: all the overseer's state is the board plus each card's
log. Only one overseer runs at a time, behind an OS file lock on
<logs>/overseer.lock that the OS releases when the process ends, even when killed
(one `nitric start` at a time, harness/state_store.py:10-14). A fresh overseer
first picks up any card a stopped one left in Doing: a saved question goes back
to Needs you and is asked again; otherwise the step that was cut off is tried
again (that try counts). A `gan/` branch the killed run made is renamed
`gan-killed/...` (moved, never deleted) and its leftover worktree in the system
temp folder is removed, so nothing half-done is left in the way.

Every outside call can be replaced (the drills use stubs; any model can write specs):
  OVERSEER_WRITER        the spec writer               default: Claude Opus, read-only tools
  OVERSEER_PRUNER        the split's prune check       default: Claude Opus, tools disabled
  OVERSEER_GAN           the gan.sh call               default: $OVERSEER_BASH harness/gan.sh
  OVERSEER_SPEC_CHECK    spec_check.py                 default: python harness/spec_check.py
  OVERSEER_TARGET_CHECK  target.py                     default: python harness/target.py
  OVERSEER_FEEDBACK      names, types, messages        default: python overseer/feedback.py
  OVERSEER_PING          the Windows notification      default: a PowerShell toast (Windows only)
Each is a JSON list (["codex", "exec", "-"]) or a plain command line.
Also: GAN_BOARD (the board), OVERSEER_TRIES, OVERSEER_COVERAGE, OVERSEER_BASE,
OVERSEER_SPECS, OVERSEER_LOGS, OVERSEER_SKILL, OVERSEER_EXAMPLE,
OVERSEER_MODEL and OVERSEER_EFFORT (default: opus and high).

Exit codes: 0 a card reached Done, or nothing to take; 1 a card was parked;
3 a card waits in Needs you; 2 the board, a setting or an answer is wrong, and
  nothing was changed; 75 the spec writer hit a provider limit. With --all: 0
  unless something was wrong (2) or the writer hit a limit (75).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAN = HERE.parent
sys.path.insert(0, str(HERE))
import board as B  # noqa: E402

SPEC_NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
# The spec writer reads, and only reads (Andrew, 2026-10-27 11:05: "allow for tool usage ... and
# reinforce the refusal of guessing"). --restricted confines Read, Grep and Glob to the working
# folder and ignores the repo's settings; nothing can write or run. The folder is a copy of the
# codebase without anything that tests a spec (SNAPSHOT_SKIP). The prune check needs no files.
READ_ONLY = ["-p", "--restricted", "--tools", "Read,Grep,Glob", "--permission-prompts", "none"]
NO_TOOLS = ["-p", "--tools", ""]                               # "" turns every tool off
# folders left out of the writer's copy: tests of earlier runs and anything the loop's sides
# must not share (harness/AGENTS.md rule 3; ratchet.prior_tests), and the overseer's own logs
SNAPSHOT_SKIP = {".git", ".claude", "evidence", "drills", "stub", "stubs", "run", "specs", "logs", "plans",
                 "node_modules", "__pycache__"}
SOURCE_RE = re.compile(r"^`?([^`:\s][^`:]*?)`?:(\d+):[ \t]?(.*?)\s*$")
FILE_RE = re.compile(r"(?<![\w/.-])([\w./-]*[\w-]\.(?:py|json|jsonl|toml|md|sh|txt|ya?ml|xml|csv|ini|cfg|ps1))\b")
ANSI = re.compile(r"\x1b\[[0-9;]*m")
# Box 3: of gan.sh's output the overseer keeps only these lines, which the harness writes itself:
# banners, verdicts and branches, pass counts, failing test NAMES by kind, fix-round results, and
# the sign-off's own question and answer. Everything else (pytest's failure lines, which can hold
# test values, the builder's commands, tracebacks) is dropped before it is saved or read.
GAN_KEEP = re.compile(r"^\s*(?:== [^=].* ==|=+ (?:PASSED|STOPPED): branch \S+ =+|passed \d+ of \d+[^=]*"
                      r"|(?:behaviour|contract-builder|contract-tester|contract-spec): [\w.\[\], -]+"
                      r"|fix round \S+: (?:fixed|NOT fixed)|run record: \S+|resumed: round \d+ .*"
                      r"|round \d+: Andrew judged [\w, ]+ wrong; rewritten from the spec alone"
                      r"|Continue to the next round\? \[[^\]]*\] ?[\w ]*)$")
GAN_KEEP_ERR = re.compile(r"^(?:REFUSED \S+: |cannot resume: |no plan for |the newest plan for |the plan does not "
                          r"|could not make the worktree|--resume needs )")
BLOCK_RE = re.compile(r"^===(SPEC NAME|SPEC|INTAKE|SOURCES|CANNOT|END)===[ \t]*$", re.M)
LOG_RE = re.compile(r"taken by the overseer; log (.+?)\s*$")
BASH = r'& "C:\Program Files\Git\bin\bash.exe"'

# row -> (action, what the overseer does). The same rows as overseer/TABLE.md.
TABLE: dict[str, tuple[str, str]] = {
    "PASSED": ("done", "Done, with the branch; not merged"),
    "AGENT": ("again", "run the spec again on a new branch"),
    "STOPPED-wrong-test": ("ask-tests", "Needs you: maybe a wrong test; code, test <names> or park"),
    "STOPPED": ("resume", "continue the stopped run with y: a fix round"),
    "HALT-spec-fault": ("ask-spec", "Needs you: the spec needs a decision; yes, edit <decision> or park"),
    "HALT-answer": ("ask-tests", "Needs you again: the named tests were not failing"),
    "HALT": ("park", "Parked with the reason"),
    "STALL": ("park-split", "Parked with a pruned split"),
    "CAP": ("park-split", "Parked with a pruned split"),
    "SPEC-REFUSED": ("respec", "write the spec again with the reasons"),
    "WRITER-FAILED": ("respec", "ask the writer again"),
    "WRITER-CANNOT": ("ask-facts", "Needs you: the writer could not find a fact and would not guess"),
    "NO-PLAN": ("fresh", "make the plan again"),
    "GAN-REFUSED": ("park", "Parked with gan.sh's reason"),
    "FIX-ROUND-FAILED": ("park", "Parked: the plan's own fix round failed"),
    "GATE-FAILED": ("park", "Parked: the gate failed on the branch"),
    "ANCHOR": ("again", "run the spec again on a new branch: the code failed one of the spec's own examples"),
    "WEAK-TESTS": ("again", "run the spec again on a new branch: the tests caught too few planted bugs"),
}

TOAST = r"""$ErrorActionPreference = 'Stop'
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
$t = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
$x = $t.GetElementsByTagName('text')
$null = $x.Item(0).AppendChild($t.CreateTextNode('Overseer needs you'))
$null = $x.Item(1).AppendChild($t.CreateTextNode($env:OVERSEER_PING_TEXT))
$app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show([Windows.UI.Notifications.ToastNotification]::new($t))
"""


# --- settings -------------------------------------------------------------------------------

SOL = "gpt-6.2-sol"
SNAPSHOT_ENV = "GAN_OVERSEER_SNAPSHOT"


def lead_command(model: str | None = None) -> list[str]:
    model = model or os.environ.get("OVERSEER_MODEL") or "opus"
    if model == SOL:
        pinned = (GAN / "research/runs/_tools/codex-cli-0.172.0/node_modules/@openai"
                  / "codex-win32-x64/vendor/x86_64-pc-windows-msvc/bin/codex.exe")
        binary = os.environ.get("OVERSEER_CODEX_BIN") or (str(pinned) if pinned.is_file() else "codex")
        effort = json.dumps(os.environ.get("OVERSEER_EFFORT") or "high")
        return [binary, "--model", model, "-c", f"model_reasoning_effort={effort}"]
    return ["claude", "--model", model,
            "--effort", os.environ.get("OVERSEER_EFFORT") or "high"]


def command(env_name: str, default: list[str]) -> list[str]:
    raw = os.environ.get(env_name, "").strip()
    if not raw:
        return default
    if raw.startswith("["):
        cmd = json.loads(raw)
        if not (isinstance(cmd, list) and cmd and all(isinstance(x, str) for x in cmd)):
            raise B.BoardError(f"{env_name} must be a JSON list of strings")
        return cmd
    return shlex.split(raw, posix=(os.name != "nt"))


@dataclass
class Settings:
    board: Path
    coverage: Path
    base: Path
    specs: Path
    logs: Path
    skill: Path
    example: Path
    writer: list[str]
    pruner: list[str]
    gan: list[str]
    spec_check: list[str]
    target_check: list[str]
    feedback: list[str]
    ping: list[str]
    tries: int
    lead_model: str = ""

    @staticmethod
    def from_env(model: str | None = None) -> "Settings":
        env = os.environ
        py = sys.executable
        bash = env.get("OVERSEER_BASH") or "bash"
        model = model or env.get("OVERSEER_MODEL") or "opus"
        lead = lead_command(model)
        writer_default, pruner_default = lead + READ_ONLY, lead + NO_TOOLS
        if model == SOL:
            headless = [lead[0], "exec", *lead[1:], "--sandbox", "read-only", "--ephemeral", "--skip-git-repo-check",
                               "--ignore-user-config", "--disable", "shell_tool", "--disable", "unified_exec",
                               "--disable", "plugins", "-c", 'approval_policy="never"', "-c", 'web_search="disabled"',
                               "-c", 'forced_login_method="chatgpt"']
            args = json.dumps(["-I", str(HERE / "snapshot_mcp.py")])
            snapshot_tools = ["-c", f"mcp_servers.snapshot.command={json.dumps(py)}",
                              "-c", f"mcp_servers.snapshot.args={args}",
                              "-c", f'mcp_servers.snapshot.env_vars=["{SNAPSHOT_ENV}"]',
                              "-c", "mcp_servers.snapshot.required=true"]
            writer_default = headless + snapshot_tools + ["-"]
            pruner_default = headless + ["-"]
        writer = command("OVERSEER_WRITER", writer_default)
        toast = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", TOAST] if os.name == "nt" else []
        try:
            tries = int(env.get("OVERSEER_TRIES") or 3)
        except ValueError:
            raise B.BoardError("OVERSEER_TRIES must be a whole number")
        if tries < 1:
            raise B.BoardError("OVERSEER_TRIES must be 1 or more")
        return Settings(
            board=Path(env.get("GAN_BOARD") or B.BOARD),
            coverage=Path(env.get("OVERSEER_COVERAGE") or B.COVERAGE),
            base=Path(env.get("OVERSEER_BASE") or GAN),
            specs=Path(env.get("OVERSEER_SPECS") or GAN / "harness" / "specs"),
            logs=Path(env.get("OVERSEER_LOGS") or HERE / "logs"),
            skill=Path(env.get("OVERSEER_SKILL") or GAN / ".claude" / "skills" / "grill-me" / "SKILL.md"),
            example=Path(env.get("OVERSEER_EXAMPLE") or GAN / "harness" / "specs" / "iaa-margin" / "spec.md"),
            writer=writer,
            pruner=command("OVERSEER_PRUNER", writer if env.get("OVERSEER_WRITER") else pruner_default),
            gan=command("OVERSEER_GAN", [bash, (GAN / "harness" / "gan.sh").as_posix()]),
            spec_check=command("OVERSEER_SPEC_CHECK", [py, str(GAN / "harness" / "spec_check.py")]),
            target_check=command("OVERSEER_TARGET_CHECK", [py, str(GAN / "harness" / "target.py")]),
            feedback=command("OVERSEER_FEEDBACK", [py, str(HERE / "feedback.py")]),
            ping=command("OVERSEER_PING", toast) if env.get("OVERSEER_PING") else toast,
            tries=tries,
            lead_model=model,
        )


# --- the card's log -------------------------------------------------------------------------

class Log:
    def __init__(self, folder: Path, new: bool = True):
        self.folder = folder
        if new:
            folder.mkdir(parents=True, exist_ok=False)
            (folder / "log.md").write_text("", encoding="utf-8")
        self.path = folder / "log.md"
        self.n = len(list(folder.glob("[0-9][0-9]-*.out.txt")))

    def line(self, text: str) -> None:
        stamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self.path.open("a", encoding="utf-8") as f:
            f.write(f"- {stamp} {text}\n")
        print(text, flush=True)

    def save(self, name: str, text: str) -> Path:
        p = self.folder / name
        p.write_text(text, encoding="utf-8")
        return p

    def numbered(self, name: str) -> str:
        self.n += 1
        return f"{self.n:02d}-{name}"


def withhold(text: str, keep: re.Pattern) -> tuple[str, int]:
    kept, dropped = [], 0
    for ln in ANSI.sub("", text).splitlines():
        if keep.match(ln):
            kept.append(ln)
        elif ln.strip():
            dropped += 1
    return "".join(x + "\n" for x in kept), dropped


def call(cmd: list[str], log: Log, name: str, stdin_text: str | None = None, cwd: Path | None = None,
         env: dict | None = None, timeout: int | None = None,
         keep: tuple[re.Pattern, re.Pattern] | None = None) -> subprocess.CompletedProcess:
    """Run one outside command. With no stdin_text, stdin is empty and closed, so
    any yes/no prompt reads no answer, which every GAN_ecc prompt treats as no.
    With `keep`, only the lines it allows of stdout and stderr are ever saved or
    returned (box 3)."""
    tag = log.numbered(name)
    if stdin_text is not None:
        log.save(f"{tag}.prompt.md", stdin_text)
    log.line(f"run: {' '.join(cmd[:4])}{' ...' if len(cmd) > 4 else ''}"
             + ("  (stdin: the prompt)" if stdin_text is not None else "  (stdin: empty)"))
    exe = shutil.which(cmd[0]) or cmd[0]      # on Windows this finds claude.cmd and the like
    try:
        r = subprocess.run([exe] + cmd[1:], input=stdin_text if stdin_text is not None else "", capture_output=True,
                           text=True, encoding="utf-8", errors="replace", cwd=cwd, env=env, timeout=timeout)
    except FileNotFoundError as e:
        r = subprocess.CompletedProcess(cmd, 127, "", f"could not start: {e}")
    except subprocess.TimeoutExpired:
        r = subprocess.CompletedProcess(cmd, 124, "", f"timed out after {timeout} s")
    if keep:
        out, d1 = withhold(r.stdout, keep[0])
        err, d2 = withhold(r.stderr, keep[1])
        r = subprocess.CompletedProcess(r.args, r.returncode, out, err)
        if d1 + d2:
            log.line(f"withheld {d1 + d2} line(s) of its output: only the harness's own summary lines are kept (box 3)")
    log.save(f"{tag}.out.txt", r.stdout)
    log.save(f"{tag}.err.txt", r.stderr)
    log.line(f"exit {r.returncode}; output in {tag}.out.txt / {tag}.err.txt")
    return r


def skipped(rel: str) -> bool:
    parts = rel.replace("\\", "/").split("/")
    return any(p in SNAPSHOT_SKIP or p.startswith((".venv", "venv")) for p in parts[:-1]) or \
        parts[-1].endswith((".pyc", ".bad"))


def codebase_files(root: Path) -> list[str]:
    """The codebase's files as the writer may read them: git's tracked files (so no venvs, no
    untracked runs), or every file where git cannot say; without SNAPSHOT_SKIP."""
    r = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], capture_output=True)
    if r.returncode == 0:
        rels = [x for x in r.stdout.decode("utf-8", "replace").split("\0") if x]
    else:
        rels = [p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()]
    return sorted(x for x in rels if not skipped(x) and (root / x).is_file())


def snapshot(root: Path, into: Path) -> int:
    n = 0
    for rel in codebase_files(root):
        dest = into / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / rel, dest)
        n += 1
    return n


def model_call(cmd: list[str], log: Log, name: str, prompt: str, files: Path | None = None
               ) -> subprocess.CompletedProcess:
    """A model call (writer, proposal, split, prune): the prompt on stdin, run in a temporary
    folder, as the loop runs its agents (harness/rounds.py:182). With `files` (the writer), the
    folder holds a read-only copy of that codebase without its tests, evidence, drills, stubs,
    runs, specs, plans and logs; otherwise it is empty. Found on the first real run
    (2026-10-27): `claude -p` started in the repo tried to open the run folder."""
    with tempfile.TemporaryDirectory(prefix="overseer-call-") as box:
        if files is not None:
            log.line(f"{name}: a copy of {snapshot(files, Path(box))} file(s) of the codebase to read "
                     f"(tests, evidence, drills, stubs, runs, specs, plans and logs left out)")
        env = dict(os.environ, **{SNAPSHOT_ENV: box})
        return call(cmd, log, name, stdin_text=prompt, cwd=Path(box), env=env)


def one_line(text: str, limit: int = 300) -> str:
    t = " ".join(text.split())
    return t if len(t) <= limit else t[: limit - 3] + "..."


def tail(text: str, n: int = 3) -> str:
    return one_line(" / ".join(x.strip() for x in text.strip().splitlines()[-n:]), 240)


# --- one at a time, and git leftovers (box 4) ----------------------------------------------

class Lock:
    """One overseer at a time: an OS lock on <logs>/overseer.lock, held while this process
    runs and released by the OS when it ends, even if it is killed."""

    def __init__(self, folder: Path):
        folder.mkdir(parents=True, exist_ok=True)
        self.path = folder / "overseer.lock"
        self.f = open(self.path, "a+", encoding="utf-8")
        try:
            if os.name == "nt":
                import msvcrt
                self.f.seek(1 << 20)          # lock a byte past the note, so the note stays readable
                msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            try:
                self.f.seek(0)
                who = self.f.read().strip()
            except OSError:
                who = ""
            self.f.close()
            raise B.BoardError(f"another overseer is running ({who or 'its lock is held'}): one GAN_ecc run at "
                               f"a time (harness/state_store.py:10-14); nothing changed")
        self.f.seek(0)
        self.f.truncate()
        self.f.write(f"pid {os.getpid()} since {dt.datetime.now():%Y-%m-%d %H:%M:%S}\n")
        self.f.flush()


def git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def gan_branches(root: Path, codebase: str) -> list[str]:
    r = git(root, "branch", "--list", f"gan/{codebase}-*", "--format=%(refname:short)")
    return sorted(x.strip() for x in r.stdout.splitlines() if x.strip()) if r.returncode == 0 else []


def worktrees_of(root: Path, branch: str) -> list[str]:
    r = git(root, "worktree", "list", "--porcelain")
    out, path = [], None
    for ln in r.stdout.splitlines():
        if ln.startswith("worktree "):
            path = ln[len("worktree "):]
        elif ln == f"branch refs/heads/{branch}" and path and Path(path).resolve() != root.resolve():
            out.append(path)
    return out


def in_temp(path: str) -> bool:
    try:
        Path(path).resolve().relative_to(Path(tempfile.gettempdir()).resolve())
        return True
    except ValueError:
        return False


# --- one card's job -------------------------------------------------------------------------

@dataclass
class Outcome:
    row: str
    why: str
    branch: str = ""
    names: list[str] = field(default_factory=list)
    reset_epoch: int | None = None


class Job:
    """One card: where it is on the board, its log, and its state (state.json)."""

    def __init__(self, s: Settings, cov: dict, card: B.Card, column: str, log: Log, state: dict):
        self.s, self.cov, self.card, self.column, self.log, self.state = s, cov, card, column, log, state

    def save(self) -> None:
        self.log.save("state.json", json.dumps(self.state, indent=2) + "\n")

    @property
    def rel_log(self) -> str:
        return self.log.folder.as_posix()

    @property
    def root(self) -> Path:
        return Path(self.state["root"])

    def spec_dir(self) -> Path | None:
        return Path(self.state["spec"]) if self.state.get("spec") else None

    # board writes: only moves and status lines (board.py's guard checks every one)
    def _find(self) -> B.Card:
        b, _ = B.read_board(self.s.board, self.cov, self.s.base)
        for c in b.cards:
            if c.column == self.column and c.project == self.card.project and c.text == self.card.text:
                return c
        raise B.BoardError(f"the card `{self.card.project}: {self.card.text}` is no longer in {self.column}; "
                           f"nothing written")

    def move(self, to: str, status: str) -> None:
        b, raw = B.read_board(self.s.board, self.cov, self.s.base)
        c = self._find()
        B.write_board(self.s.board, raw, B.plan_move(b, c.line, to, status=status))
        self.column = to

    def status(self, text: str) -> None:
        b, raw = B.read_board(self.s.board, self.cov, self.s.base)
        c = self._find()
        B.write_board(self.s.board, raw, B.plan_status(b, c.line, text))

    def line_now(self) -> int:
        return self._find().line

    def drop_worktrees(self, branch: str) -> None:
        for path in worktrees_of(self.root, branch):
            if in_temp(path):
                git(self.root, "worktree", "remove", "--force", path)
                self.log.line(f"removed the leftover worktree of {branch} in the temp folder: {path}")
            else:
                self.log.line(f"left alone, not in the system temp folder: the worktree of {branch} at {path}")
        git(self.root, "worktree", "prune")

    def tidy(self) -> None:
        """After a reset: what a killed gan.sh run left is moved out of the way, never deleted."""
        before = self.state.get("branches_before")
        if before is not None:
            for b in gan_branches(self.root, self.state["codebase"]):
                if b not in before:
                    self.drop_worktrees(b)
                    r = git(self.root, "branch", "-m", b, f"gan-killed/{b}")
                    self.log.line(f"renamed the killed run's branch {b} to gan-killed/{b}" if r.returncode == 0
                                  else f"could not rename {b}: {r.stderr.strip()}")
            self.state["branches_before"] = None
        if self.state.get("branch"):
            self.drop_worktrees(self.state["branch"])
        self.save()


# --- the plan, the spec, the run ------------------------------------------------------------

def make_plan(job: Job) -> Outcome | None:
    s, log = job.s, job.log
    r = call(s.gan + [job.state["codebase"], "--scan"], log, "plan", cwd=s.base)
    if "[y/N]" in r.stdout:
        log.line("the install step asked yes/no; it was answered no (nothing on stdin), as the DoD says")
    plans = re.findall(r"^\s*plan: (.+?)\s*$", r.stdout, re.M)      # gan.py's say() indents every line
    if r.returncode != 0 or not plans:
        return Outcome("NO-PLAN", f"gan.sh {job.state['codebase']} --scan made no plan (exit {r.returncode}): "
                                  f"{tail(r.stdout + chr(10) + r.stderr)}")
    plan = Path(plans[-1])
    try:
        job.state["plan"] = plan.resolve().relative_to(s.base.resolve()).as_posix()
    except ValueError:
        job.state["plan"] = plan.as_posix()
    log.line(f"plan: {job.state['plan']}")
    job.save()
    return None


def andrews_notes(card: B.Card) -> list[str]:
    """The card's own notes, without the status lines a program added (a retried card has them)."""
    return [n for n in card.notes if not B.STATUS_RE.match(n)]


def card_fingerprint(card: B.Card) -> str:
    data = json.dumps([card.project, card.text, andrews_notes(card)], ensure_ascii=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def writer_prompt(job: Job, note: str = "") -> str:
    s, card, codebase, plan_rel = job.s, job.card, job.state["codebase"], job.state["plan"]
    skill = s.skill.read_text(encoding="utf-8")
    example = s.example.read_text(encoding="utf-8")
    read_tools = "the snapshot list_files and read_lines tools" if s.lead_model == SOL else "Read, Grep and Glob"
    notes = "\n".join(andrews_notes(card)) or "(none)"
    # Andrew's answers hold for every later go, not only the one right after (fourth real run:
    # a refused respec handed the next go only the refusal, and his decision fell out of the prompt)
    decided = "".join(f"- {d}\n" for d in job.state.get("decisions") or [])
    if decided:
        notes += f"\n\nANDREW'S DECISIONS ON THIS CARD (each one holds; keep every one in the spec):\n{decided}"
    again = ""
    if note:
        current = (job.spec_dir() / "spec.md").read_text(encoding="utf-8") if job.spec_dir() else "(none yet)"
        again = f"""
THIS IS A SECOND GO. Write the whole spec again, changing only what this asks for:
{note}

The spec as it stands:
-----
{current}
-----
"""
    return f"""You are the overseer's spec writer. Andrew is not here and nobody can answer.

Follow the Grill-Me rules below to turn ONE card into ONE GAN_ecc spec, with these
overrides, which come from the Overseer Definition of Done Andrew signed:
- Nobody answers questions about what the NEW code should do. Each such
  question (a choice, not a fact) is answered by the assumption it states.
  Write every such assumption into the intake.
- NEVER GUESS A FACT. Your working folder is a read-only copy of `{codebase}`
  (its tests of earlier runs, evidence, drills, stubs, run folders, specs,
  plans and logs are left out). Read it with {read_tools}. Anything
  the spec or intake says about what ALREADY EXISTS (a file, a function, a
  format, a field, a value, a command) must come from a file you read there,
  and each such fact is listed under ===SOURCES=== as one line:
      <path in the copy>:<line number>: <the exact text of that line>
  The overseer checks every source line against the file: one that does not
  match, a path that is not in the copy, or a file the spec names without a
  source line naming it refuses the spec. Write `none` under ===SOURCES===
  only if the spec says nothing about anything that already exists.
- A path the spec's own examples or edge cases make up (a test fixture that
  does not exist) is not a fact: list it under
  ===SOURCES=== as one line:
      fixture: <the path>
  A fixture that is a real file in the copy refuses the spec: cite that file.
- A fact that comes only from Andrew (the card, its notes, or his decisions
  above), such as a note of his that is not in the copy, is listed as one line:
      andrew: <his exact words>
  The overseer checks the words against what he wrote. His words never stand
  in for a file of the copy: a file in the copy still needs its own line.
- If the card needs a fact you cannot find in the copy, do NOT write a spec
  and do NOT assume it. Output only:
===CANNOT===
<each fact you could not find, as a question for Andrew, one per line>
===END===
- Each requirement counts as approved by the overseer on its stated assumptions,
  never by Andrew. Say exactly that in the intake for each requirement.
- You cannot run commands or change files. Do not show commands for Andrew;
  the overseer runs the checks itself.
- The spec builds into the covered codebase `{codebase}`. Write:
    ## Target
    - codebase `{codebase}`
    - path `<a NEW file path inside {codebase}>`
    ## Steward
    - plan `{plan_rel}`
  The path must be a file that does not exist yet: the loop copies the finished
  module over that path whole, so an existing file would be replaced entirely.
- The Contract's Module is always `feature`: write `- **Module:** `feature``.
  The loop grades the code as feature.py and then copies it to the Target path,
  so the tests must import `feature`, whatever the file is called in the end.
- List the worked examples under `## Examples`, one per line, in exactly one
  of two forms (they become fixed tests that grade the finished code):
      - `<call>` → `<value>`
      - `<call>` raises `<Error>`
  `<call>` calls the Contract's **Public** names with literal arguments only,
  no other names; `<value>` is a Python literal; `<Error>` is a built-in
  exception or a Public one. At least one. spec_check.py refuses anything else.
- Output exactly these blocks and nothing else:
===SPEC NAME===
<one lowercase-hyphenated name>
===SPEC===
<the whole spec.md>
===INTAKE===
<the intake: the card, every question with its assumption, every requirement with
 "approved by the overseer on assumption", anything you could not decide>
===SOURCES===
<one line per fact about what already exists, as above; or none>
===END===
{again}
THE CARD (Andrew's words; do not change what it asks for):
{card.project}: {card.text}
Notes under it:
{notes}

A REFERENCE SPEC for the Contract format (do not copy its content):
-----
{example}
-----

THE GRILL-ME RULES:
-----
{skill}
-----
"""


def writer_blocks(out: str) -> dict[str, str]:
    parts = BLOCK_RE.split(out)
    return {parts[i]: parts[i + 1] for i in range(1, len(parts) - 1, 2)}


def given_names(prompt: str) -> set[str]:
    """File names the overseer's own instructions give the writer (its rules, the reference
    spec, the Grill-Me rules): naming one is not a guessed fact. Found on Quest-Checks box 5's
    real run (2026-10-28): the writer wrote "spec_check.py was not run here", a file its own
    prompt names three times, and the spec was refused twice for it. Left out on purpose:
    the card and Andrew's notes, and a second go's note and spec as they stood, so a file the
    card asks about (rounds.json) or a refusal names still needs a source line."""
    cut = len(prompt)
    for marker in ("\nTHIS IS A SECOND GO.", "\nTHE CARD (Andrew's words"):
        i = prompt.find(marker)
        if i != -1:
            cut = min(cut, i)
    j = prompt.find("\nA REFERENCE SPEC for the Contract format")
    rules = prompt[:cut] + (prompt[j:] if j != -1 else "")
    return {n for n in FILE_RE.findall(rules)} | {n.rsplit("/", 1)[-1] for n in FILE_RE.findall(rules)}


def parse_writer(out: str) -> tuple[str, str, str, str]:
    """-> (name, spec, intake, sources). Raises ValueError with the reason."""
    found = writer_blocks(out)
    for k in ("SPEC NAME", "SPEC", "INTAKE", "SOURCES", "END"):
        if k not in found:
            raise ValueError(f"the writer's output has no ==={k}=== block")
    name = found["SPEC NAME"].strip()
    spec = found["SPEC"].strip("\n") + "\n"
    intake = found["INTAKE"].strip("\n") + "\n"
    if not SPEC_NAME_RE.match(name):
        raise ValueError(f"the spec name {name!r} is not lowercase-hyphenated")
    if not spec.strip():
        raise ValueError("the spec is empty")
    sources = found["SOURCES"].strip()
    if not sources:
        raise ValueError("the ===SOURCES=== block is empty; write `none` if the spec states no existing fact")
    return name, spec, intake, sources


def source_problem(sources: str, spec: str, intake: str, root: Path, exempt: set[str], said: str = "") -> str | None:
    """Andrew, 2026-10-27 11:05: refuse guessing. Every source line must quote its file exactly,
    from the copy the writer could read; every file the spec or intake names must have a source
    line naming it (its path or its text), except the spec's own new names in `exempt`.
    Every problem is reported at once (Wrong-Tests box 5's fourth real run: one refusal per go, each
    naming the next file only, used all three tries on one card)."""
    problems: list[str] = []
    cited: list[tuple[str, str]] = []
    fixtures: set[str] = set()
    if sources.lower().strip(" .`") != "none":
        for ln in sources.splitlines():
            if not ln.strip():
                continue
            t = ln.strip()
            if t.startswith("- "):
                t = t[2:].strip()
            if len(t) >= 2 and t[0] == t[-1] == "`":
                t = t[1:-1]
            an = re.match(r"^andrew:\s*(.+?)\s*$", t, re.I)
            if an:
                # Wrong-Tests box 5's real run, try 2: the card's own note names Lean-Agents.md, a vault
                # note outside the copy, and the check wanted a source line the writer could not give.
                quote = an.group(1).strip().strip("`\"'").strip()
                if not quote or " ".join(quote.split()) not in " ".join(said.split()):
                    problems.append(f"`{one_line(quote, 120)}` is not in Andrew's words (the card, its notes "
                                    f"or his answers): quote him exactly")
                    continue
                cited.append(("andrew:", quote))
                continue
            fx = re.match(r"^fixture:\s*`?([^`\s]+)`?\s*$", t, re.I)
            if fx:
                # Wrong-Tests box 5's real run (2026-10-28): the spec's own edge case named a made-up
                # path (`evidence/a/b/run.txt`), and the check wanted a source for it on two tries.
                rel = fx.group(1).replace("\\", "/")
                if (root / rel).is_file() and not skipped(rel):
                    problems.append(f"the fixture `{rel}` is a real file in the copy: cite the line you mean instead")
                    continue
                fixtures.add(rel)
                continue
            m = SOURCE_RE.match(t)
            if not m:
                problems.append(f"the source line `{one_line(ln, 120)}` is not `<path>:<line>: <exact text>`")
                continue
            rel, num, quoted = m.group(1).strip(), int(m.group(2)), m.group(3).strip()
            if len(quoted) >= 2 and quoted[0] == quoted[-1] and quoted[0] in "`\"'":
                quoted = quoted[1:-1].strip()
            rel = rel.replace("\\", "/")
            while rel.startswith("./"):
                rel = rel[2:]
            f = (root / rel).resolve()
            if root.resolve() not in f.parents or skipped(rel) or not f.is_file():
                problems.append(f"the source `{rel}` is not a file in the copy the writer could read")
                continue
            lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
            if not quoted or not 1 <= num <= len(lines) or " ".join(lines[num - 1].split()) != " ".join(quoted.split()):
                have = one_line(lines[num - 1], 120) if 1 <= num <= len(lines) else f"(it has {len(lines)} lines)"
                problems.append(f"the source `{rel}:{num}` does not match its file: it reads `{have}`, "
                                f"not `{one_line(quoted, 120)}`")
                continue
            cited.append((rel, quoted))
    missing: list[str] = []
    # "in the copy" means the files the writer was given, not the whole folder: the fifth real run's
    # spec named run.txt, which exists only under evidence/ (never copied), so Andrew's words were the
    # only source the writer had, and they were refused.
    copied = set(codebase_files(root))
    copied_bases = {f.rsplit("/", 1)[-1] for f in copied}
    for name in sorted(set(FILE_RE.findall(spec + "\n" + intake))):
        base = name.rsplit("/", 1)[-1]
        if name in exempt or base in exempt or name in fixtures:
            continue
        # cited when a source line is that file, or its text names the file: code builds paths in
        # pieces, as `run / "rounds.json"` (Quest-Checks box 5's run: the writer cited that line)
        named = re.compile(rf"(?<![\w.-]){re.escape(base)}(?![\w-])")
        in_copy = name in copied or base in copied_bases
        if not any((rel != "andrew:" or not in_copy) and
                   (name in rel or base == rel.rsplit("/", 1)[-1] or name in q or named.search(q)) for rel, q in cited):
            missing.append(name)
    for name in missing:
        problems.append(f"the spec names `{name}` with no source line for it: read where it is defined or written "
                        f"and cite that line; if the spec made the path up (an example or a pattern), list it as "
                        f"`fixture: {name}`; or ask under ===CANNOT===")
    if len(problems) > 1:
        return f"{len(problems)} problems, fix them all: " + " | ".join(f"({i}) {x}" for i, x in enumerate(problems, 1))
    return problems[0] if problems else None


def target_problem(spec: str, codebase: str, root: Path, plan_rel: str) -> str | None:
    """The overseer's own checks before the harness's: the spec builds into this card's
    codebase, names this run's plan, and its path is a new file."""
    sys.path.insert(0, str(GAN / "harness"))
    import target as T  # noqa: E402  (harness/target.py: the same parser the loop uses)
    m = re.search(r"^\s*-\s+\*\*Module:\*\*\s+`?([\w.]+)`?", spec, re.M)
    if not m or m.group(1) != "feature":
        return (f"the Contract's Module is `{m.group(1) if m else '(none)'}`, but the loop always grades the code "
                f"as feature.py (harness/rounds.py:232) and gan.py copies it to the Target path: write "
                f"- **Module:** `feature`")
    t = T.target_of(spec)
    if t is None or not t.get("codebase") or not t.get("path"):
        return "the spec has no complete ## Target (codebase and path)"
    if t["codebase"] != codebase:
        return f"the spec's ## Target is `{t['codebase']}`, but the card is for `{codebase}`"
    if (T.plan_of(spec) or "") != plan_rel:
        return f"the spec's ## Steward plan is not this run's plan ({plan_rel})"
    dest = (root / t["path"]).resolve()
    if root.resolve() not in dest.parents:
        return f"the ## Target path `{t['path']}` is outside {codebase}"
    if dest.exists():
        return (f"the ## Target path `{t['path']}` already exists in {codebase}; the loop would replace the "
                f"whole file (gan.py:464); use a new file")
    return None


def free_name(specs: Path, name: str) -> str:
    if not (specs / name).exists():
        return name
    n = 2
    while (specs / f"{name}-{n}").exists():
        n += 1
    return f"{name}-{n}"


def write_spec(job: Job, note: str = "") -> Outcome | None:
    s, log, card = job.s, job.log, job.card
    prompt = writer_prompt(job, note)
    r = model_call(s.writer, log, "writer", prompt, files=job.root)
    if r.returncode != 0:
        text = r.stdout + "\n" + r.stderr
        reset = re.search(r"usage limit reached\|(\d{9,10})\b", text, re.I)
        if reset or re.search(r"(?im)^\s*(?:error:\s*)?(?:claude ai )?(?:usage limit reached|"
                              r"you(?:'|’)ve hit your (?:(?:chatgpt|weekly|session|usage) )*limit)\b", text):
            return Outcome("WRITER-LIMIT", "the spec writer hit a usage limit",
                           reset_epoch=int(reset[1]) if reset else None)
        return Outcome("WRITER-FAILED", f"the spec writer failed (exit {r.returncode}): {tail(r.stderr)}")
    blocks = writer_blocks(r.stdout)
    if "CANNOT" in blocks and "END" in blocks and "SPEC" not in blocks:
        asks = [x.strip(" -\t") for x in blocks["CANNOT"].splitlines() if x.strip(" -\t")]
        if asks:
            job.state["cannot"] = asks
            job.save()
            return Outcome("WRITER-CANNOT", "the writer could not find: " + " | ".join(asks))
    try:
        name, spec, intake, sources = parse_writer(r.stdout)
    except ValueError as e:
        return Outcome("WRITER-FAILED", f"the spec writer's output was refused: {e}")
    problem = target_problem(spec, job.state["codebase"], job.root, job.state["plan"])
    if problem:
        return Outcome("SPEC-REFUSED", problem)
    sys.path.insert(0, str(GAN / "harness"))
    import target as T  # noqa: E402
    tgt = (T.target_of(spec) or {}).get("path") or ""
    exempt = {tgt, tgt.rsplit("/", 1)[-1], job.state["plan"], "feature.py", "test_feature.py", "spec.md", "intake.md"}
    exempt |= given_names(prompt)
    said = "\n".join([f"{job.card.project}: {job.card.text}", *andrews_notes(job.card),
                      *(job.state.get("decisions") or [])])
    problem = source_problem(sources, spec, intake, job.root, exempt, said)
    if problem:
        return Outcome("SPEC-REFUSED", problem)
    intake = intake + "\n## Sources (each line checked against the file by the overseer)\n\n" + \
        ("".join(f"- {x.strip()}\n" for x in sources.splitlines() if x.strip()))
    folder = job.spec_dir()
    if folder is None:
        folder = s.specs / free_name(s.specs, name)
        job.state["spec"] = folder.as_posix()      # recorded first: a reset rewrites this folder, never a new one
        job.save()
        folder.mkdir(parents=True)
        head = (f"<!-- Written by the overseer with no one to ask (Overseer DoD box 1). Card: "
                f"{card.project}: {card.text}. Log: {job.rel_log} -->\n\n")
        (folder / "intake.md").write_bytes((head + intake).encode("utf-8"))
    else:
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / "intake.md").open("a", encoding="utf-8") as f:
            f.write(f"\n## Written again by the overseer ({dt.datetime.now():%Y-%m-%d %H:%M})\n\n"
                    f"Because: {note}\n\n{intake}")
    (folder / "spec.md").write_bytes(spec.encode("utf-8"))
    job.state["branch"] = ""
    job.save()
    log.line(f"spec written: {folder.as_posix()}/spec.md (+ intake.md)")
    job.status(f"spec written: {folder.as_posix()}")
    for label, cmd in (("spec_check", s.spec_check), ("target_check", s.target_check)):
        r = call(cmd + ["--spec", str(folder / "spec.md")], log, label, cwd=s.base)
        if r.returncode != 0:
            return Outcome("SPEC-REFUSED", f"{label.replace('_check', '')} check refused the spec "
                                           f"(exit {r.returncode}): {tail(r.stdout + chr(10) + r.stderr)}")
    return None


def quest_of(qj: Path) -> dict:
    """run/quest.json, cut to what the overseer may see (box 3): gan.py's verdict for the
    spec's own examples (ANCHOR, with the failing examples, which are spec text) or the
    mutation score (WEAK-TESTS, the score line only). Never run/mutation.json: its
    surviving bugs are pieces of the builder's code."""
    raw = json.loads(qj.read_text(encoding="utf-8"))
    v = str(raw.get("verdict", ""))
    why = raw.get("why", "") if v == "ANCHOR" else raw.get("mutation", "")
    return {"verdict": v, "why": one_line(str(why), 400)}


def classify(rc: int, out: str, err: str, rounds: dict | None, quest: dict | None = None) -> Outcome:
    m = re.findall(r"(PASSED|STOPPED): branch (\S+)", out)
    verdict, branch = m[-1] if m else ("", "")
    if rc == 0 and verdict == "PASSED":
        return Outcome("PASSED", f"branch {branch} ready, not merged", branch)
    if rc == 2:
        return Outcome("GAN-REFUSED", f"gan.sh refused the run: {tail(err or out)}", branch)
    if rounds is None:
        return Outcome("FIX-ROUND-FAILED", f"the run stopped before its spec ran: {tail(out)}", branch)
    v, reason = rounds.get("verdict", ""), rounds.get("reason", "")
    history = rounds.get("rounds") or []
    last = history[-1] if history else {}
    failing = last.get("failing") or {}
    if v == "PASS" and quest and quest["verdict"] in ("ANCHOR", "WEAK-TESTS"):
        return Outcome(quest["verdict"], quest["why"] or quest["verdict"], branch)      # Quest-Checks: not placed
    if v == "PASS":
        return Outcome("GATE-FAILED", f"the spec passed but the gate failed on {branch}: {tail(out)}", branch)
    if v == "STOPPED":
        if last.get("round") == 1 and set(failing) == {"behaviour"} and not last.get("ifc_blocked"):
            # Wrong-Tests box 5 (the DoD's default): Andrew is asked only about failures the second
            # reading could not decide. One it confirmed is the code's: a fix round, as at any sign-off.
            confirmed = set((last.get("second_reading") or {}).get("confirmed") or [])
            open_ = [n for n in failing["behaviour"] if n not in confirmed]
            if not open_:
                return Outcome("STOPPED", f"{reason}; a second reading confirmed every failure as the code's", branch)
            return Outcome("STOPPED-wrong-test", reason, branch, open_)
        return Outcome("STOPPED", reason, branch)
    if v == "HALT":
        if reason.startswith("spec-fault"):
            return Outcome("HALT-spec-fault", reason, branch)
        if reason.startswith("Andrew's answer"):
            return Outcome("HALT-answer", reason, branch, list(failing.get("behaviour", [])))
        return Outcome("HALT", reason, branch)
    if v in ("AGENT", "STALL", "CAP"):
        return Outcome(v, reason, branch)
    return Outcome("HALT", f"unknown verdict {v!r}: {reason}", branch)


def summary_of(rj: Path) -> dict:
    """rounds.json, cut to what the overseer may see (box 3): the verdict, the reason's
    first line (a reason can carry the grader's text on later lines), and per round
    only its number, counts, whether IFC blocked, and the failing names by kind."""
    raw = json.loads(rj.read_text(encoding="utf-8"))
    reason = (str(raw.get("reason", "")).splitlines() or [""])[0][:300]
    rounds = [{"round": h.get("round"), "passed": h.get("passed"), "total": h.get("total"),
               "ifc_blocked": h.get("ifc_blocked"),
               "failing": {str(k): [str(n) for n in v] for k, v in (h.get("failing") or {}).items()},
               "second_reading": {str(k): [str(n) for n in v] for k, v in (h.get("second_reading") or {}).items()
                                  if k in ("replaced", "confirmed", "undecided")}}
              for h in raw.get("rounds") or []]
    # Wrong-Tests box 3: the wrong tests the loop caught, as names and labels only.
    wrong = [{k: str(w.get(k, "")) for k in ("name", "round", "how", "ticket", "effort")}
             for w in raw.get("wrong_tests") or [] if isinstance(w, dict)]
    return {"verdict": str(raw.get("verdict", "")), "reason": reason, "rounds": rounds, "wrong_tests": wrong}


def run_gan(job: Job, resume: bool = False, answers: str = "") -> Outcome:
    s, log, folder = job.s, job.log, job.spec_dir()
    assert folder is not None
    cmd = s.gan + [job.state["codebase"], folder.as_posix()]
    if resume:
        cmd += ["--resume", job.state["branch"]]
        log.line(f"resume {job.state['branch']} with the answer: {answers.strip() or '(none)'}")
    started = time.time()
    job.state["branches_before"] = gan_branches(job.root, job.state["codebase"])
    job.save()
    r = call(cmd, log, "gan", stdin_text=answers if resume else None, cwd=s.base, keep=(GAN_KEEP, GAN_KEEP_ERR))
    job.state["branches_before"] = None
    rj = folder / "run" / "rounds.json"
    rounds = summary_of(rj) if rj.is_file() and rj.stat().st_mtime >= started - 1 else None
    if rounds and rounds["wrong_tests"]:
        log.line("wrong tests the loop caught: " + "; ".join(
            f"{one_line(w['name'], 80)} ({w['how']}, round {w['round']}; tester {w['ticket']}, effort {w['effort']})"
            for w in rounds["wrong_tests"]))
    qj = folder / "run" / "quest.json"
    quest = quest_of(qj) if qj.is_file() and qj.stat().st_mtime >= started - 1 else None
    out = classify(r.returncode, r.stdout, r.stderr, rounds, quest)
    if out.branch:
        job.state["branch"] = out.branch
    job.save()
    return out


def plan_moved(job: Job) -> str | None:
    """Why the card's plan no longer fits its codebase (the codebase has new commits since the
    plan was made), or None. Found on the fourth real run (2026-10-27 09:56): Andrew answered
    after a commit, the spec was written again on the old plan, and target.py refused it as
    stale on every try. Where git cannot say (not a repo), the harness's own checks decide."""
    rel = job.state.get("plan")
    if not rel:
        return None
    p = Path(rel) if Path(rel).is_absolute() else job.s.base / rel
    try:
        made = str(json.loads(p.read_text(encoding="utf-8")).get("head") or "")
    except (OSError, ValueError):
        return f"the plan {rel} cannot be read"
    r = git(job.root, "rev-parse", "HEAD")
    now = r.stdout.strip() if r.returncode == 0 else ""
    if now and made != now:
        return f"it was made at {made[:10]}, and {job.state['codebase']} is now at {now[:10]}"
    return None


def attempt(job: Job, action: str, answers: str = "", note: str = "") -> Outcome:
    if action == "resume" and job.state.get("branch"):
        # a stopped run continues only on the plan it was made with; if the codebase moved,
        # gan.py refuses (exit 2) and the card parks with its reason (GAN-REFUSED)
        return run_gan(job, resume=True, answers=answers or "y\n")
    moved = plan_moved(job) if action in ("again", "respec") else None
    if moved:
        job.log.line(f"the plan is out of date ({moved}): a new plan first")
    if action == "again" and job.spec_dir() and not moved:
        return run_gan(job)
    if action == "respec" and job.state.get("plan") and not moved:
        return write_spec(job, note) or run_gan(job)
    # fresh: the plan, the spec, the run. A spec written before names the old plan, so it is written again.
    if job.spec_dir():
        note = (note + "\n" if note else "") + "A new plan was made; put its path in ## Steward."
    return make_plan(job) or write_spec(job, note) or run_gan(job)


# --- Needs you, the ping, the split ---------------------------------------------------------

def ping(job: Job, text: str) -> None:
    if not job.s.ping:
        job.log.line("no Windows ping on this system (not Windows, and OVERSEER_PING is not set)")
        return
    r = call(job.s.ping, job.log, "ping", env=dict(os.environ, OVERSEER_PING_TEXT=text), timeout=60)
    if r.returncode != 0:
        job.log.line("the Windows ping failed; the question is still on the card and in the log")


def ask(job: Job, kind: str, out: Outcome) -> int:
    s, log, card = job.s, job.log, job.card
    folder = job.spec_dir()
    if kind == "ask-tests":
        r = call(s.feedback + [folder.as_posix()], log, "feedback", cwd=s.base)
        try:
            fb = [f for f in json.loads(r.stdout or "[]") if f.get("name") in out.names]
        except json.JSONDecodeError:
            fb = []
        by = {f["name"]: f for f in fb}
        lines = []
        for n in out.names:
            f = by.get(n, {})
            msg = f' — "{f["message"]}"' if f.get("message") else " — (no hand-written message)"
            lines.append(f"  - {n} — {f.get('type', '?')}{msg}")
        review = (folder / "run" / "tests" / "test_feature.py").as_posix()
        lead = ("Your answer named tests that were not failing: " + one_line(out.why, 160) + ".\n"
                if out.row == "HALT-answer" else "")
        body = (f"{lead}Round 1 failed only on behaviour failures, and its second reading could not decide "
                f"these, so no fix round was started.\nFailing:\n" + "\n".join(lines) +
                f"\nRead the tests yourself: {review}\n")
        choices = ["code", f"test {' '.join(out.names)}", "park"]
        job.state["waiting"] = {"kind": "tests", "names": out.names, "question": body}
        short = f"maybe a wrong test: {', '.join(out.names)}"
    elif kind == "ask-facts":
        asks = job.state.get("cannot") or [out.why]
        body = ("The spec writer would not guess. It read the codebase and could not find:\n" +
                "".join(f"  - {one_line(a, 300)}\n" for a in asks) +
                "Give the facts (where they are, or what they are), or park the card.\n")
        choices = ["edit <the facts>", "park"]
        job.state["waiting"] = {"kind": "facts", "asks": asks, "question": body}
        short = f"the writer could not find a fact: {one_line(asks[0], 120)}"
    else:
        spec = (folder / "spec.md").read_text(encoding="utf-8")
        prompt = (f"PROPOSE A SPEC EDIT.\nThe GAN_ecc loop halted on this spec: {out.why}\n"
                  f"Propose the smallest edit to the spec that settles it, in one short paragraph of plain "
                  f"words. Andrew decides; do not write the whole spec.\n\nThe spec:\n-----\n{spec}\n-----\n")
        r = model_call(s.writer, log, "proposal", prompt, files=job.root)
        proposal = one_line(r.stdout, 800) if r.returncode == 0 and r.stdout.strip() else "(no proposal: the writer failed)"
        body = (f"The spec needs a technical decision: {one_line(out.why, 300)}\n"
                f"Proposed edit: {proposal}\nSpec: {folder.as_posix()}/spec.md\n")
        choices = ["yes", "edit <your decision>", "park"]
        job.state["waiting"] = {"kind": "spec", "proposal": proposal, "question": body}
        short = f"the spec needs a decision: {one_line(out.why, 120)}"
    job.save()
    job.move("Needs you", f"needs you: {short}; answer with overseer/run.sh answer <its line> "
                          f"{' | '.join(choices)} (log {job.rel_log})")
    line = job.line_now()
    commands = "\n".join(f"  cd {GAN}\n  {BASH} overseer/run.sh answer {line} {c}" for c in choices)
    question = (f"=== OVERSEER NEEDS YOU ===\nCard (Needs you, line {line}): {card.project}: {card.text}\n"
                f"{body}Answer with one of:\n{commands}\n=== END ===")
    log.save("question.md", question + "\n")
    log.line("asked Andrew; question in question.md")
    print(question, flush=True)
    ping(job, f"{card.project}: {short}")
    return 3


def card_ok(text: str, job: Job) -> tuple[str, str] | None:
    m = re.match(r"^\s*-\s+([^:\n]+?)\s*:\s*(.+?)\s*$", text)
    if not m:
        return None
    project, want = m.group(1), m.group(2)
    _, _, problem = B.map_project(project, job.cov, job.s.base)
    return None if problem else (project, want)


def propose_split(job: Job, out: Outcome) -> str:
    s, log, card = job.s, job.log, job.card
    prompt = (f"PROPOSE A SPLIT.\nThis card was too big for one GAN_ecc spec ({out.row}: {out.why}).\n"
              f"Propose two to four smaller cards that together ask for exactly what it asks for, each one "
              f"small enough for one spec that builds one NEW module. One per line, in this form only:\n"
              f"- {card.project}: <what this piece is>\n\nTHE CARD:\n{card.project}: {card.text}\n"
              + ("Notes under it:\n" + "\n".join(andrews_notes(card)) + "\n" if andrews_notes(card) else ""))
    r = model_call(s.writer, log, "split", prompt, files=job.root)
    if r.returncode != 0:
        return f"no clean split found: the writer failed (exit {r.returncode})"
    # the light prune, 1: code drops what the board would refuse, repeats and the card itself
    pieces: list[tuple[str, str]] = []
    seen = {" ".join(card.text.lower().split())}
    dropped = []
    for ln in r.stdout.splitlines():
        if not ln.strip().startswith("-"):
            continue
        ok = card_ok(ln, job)
        key = " ".join(ok[1].lower().split()) if ok else ""
        if not ok:
            dropped.append(f"not a card the board accepts: {one_line(ln, 80)}")
        elif key in seen:
            dropped.append(f"a repeat or the card itself: {one_line(ln, 80)}")
        else:
            seen.add(key)
            pieces.append(ok)
    pieces = pieces[:4]
    for d in dropped:
        log.line(f"prune (code) dropped: {d}")
    if len(pieces) < 2:
        return f"no clean split found: {len(pieces)} usable piece(s) after the code checks"
    # the light prune, 2: a separate call keeps or drops each piece and says if they cover the card
    listing = "\n".join(f"{i}. {p}: {w}" for i, (p, w) in enumerate(pieces, 1))
    prompt = (f"PRUNE THE SPLIT.\nA card was split into smaller cards. Check the split; you did not write it.\n"
              f"For each numbered piece answer one line: KEEP <n>, or DROP <n>: <why> (drop a piece that is not "
              f"needed for the card, repeats another, or is still too big for one new module).\nThen one line: "
              f"COVERS: yes, if the kept pieces together ask for everything the card asks for; otherwise "
              f"COVERS: no: <what is missing>.\n\nTHE CARD:\n{card.project}: {card.text}\n\nTHE PIECES:\n{listing}\n")
    r = model_call(s.pruner, log, "prune", prompt)
    if r.returncode != 0:
        return f"no clean split found: the prune check failed (exit {r.returncode})"
    keep = {int(n) for n in re.findall(r"^\s*KEEP\s+(\d+)\s*$", r.stdout, re.M | re.I)}
    drop = {int(n) for n in re.findall(r"^\s*DROP\s+(\d+)\b", r.stdout, re.M | re.I)}
    covers = re.search(r"^\s*COVERS:\s*(yes|no)\b(.*)$", r.stdout, re.M | re.I)
    kept = [p for i, p in enumerate(pieces, 1) if i in keep and i not in drop]
    for i, p in enumerate(pieces, 1):
        if p not in kept:
            log.line(f"prune (check) dropped piece {i}: {p[0]}: {p[1]}")
    if not covers or covers.group(1).lower() != "yes":
        why = one_line(covers.group(2).strip(" :"), 120) if covers else "the check gave no COVERS line"
        return f"no clean split found: the kept pieces do not cover the card ({why or 'no reason given'})"
    if len(kept) < 2:
        return f"no clean split found: {len(kept)} piece(s) kept by the prune check"
    return "proposed split (pruned; add them yourself): " + " | ".join(f"{p}: {w}" for p, w in kept)


# --- the table loop -------------------------------------------------------------------------

def work(job: Job, action: str, answers: str = "", note: str = "") -> int:
    """Try, look the outcome up in TABLE, act; until Done, Parked or Needs you."""
    while True:
        if job.state["tries"] >= job.s.tries:
            reason = f"used {job.state['tries']} of {job.s.tries} tries; last: {job.state.get('last', '?')}"
            job.log.line(f"PARKED: {reason}")
            job.move("Parked", f"overseer parked it: {one_line(reason)} (log {job.rel_log})")
            return 1
        job.state["tries"] += 1
        job.state.update(step=action, note=note, resume_with=answers)
        job.save()
        n = job.state["tries"]
        job.log.line(f"try {n} of {job.s.tries}: {action}")
        out = attempt(job, action, answers, note)
        if out.row == "WRITER-LIMIT":
            job.state["tries"] -= 1
            if job.state.get("plan"):
                job.state["step"] = "respec"
            job.state["last"] = out.why
            job.save()
            job.status("spec writer reached its usage limit; waiting to resume")
            print(f"OVERSEER_WRITER_LIMIT {out.reset_epoch or 0}", flush=True)
            return 75
        answers, note = "", ""
        do, words = TABLE[out.row]
        job.state["last"] = f"{out.row}: {one_line(out.why, 200)}"
        job.state.update(step="", note="", resume_with="")
        job.save()
        job.log.line(f"try {n}: {out.row} -> {words}")
        if do == "done":
            job.move("Done", f"{out.why} (log {job.rel_log})")
            return 0
        job.status(f"try {n}: {out.row}: {one_line(out.why, 200)}")
        if do == "park":
            job.move("Parked", f"overseer parked it: {out.row}: {one_line(out.why, 200)} (log {job.rel_log})")
            return 1
        if do == "park-split":
            split = propose_split(job, out)
            job.log.line(split)
            job.move("Parked", f"overseer parked it: {out.row}; {one_line(split, 600)} (log {job.rel_log})")
            return 1
        if do in ("ask-tests", "ask-spec", "ask-facts"):
            return ask(job, do, out)
        action = do
        note = out.why if do == "respec" else ""


# --- the commands ---------------------------------------------------------------------------

def slug(text: str) -> str:
    words = re.findall(r"[a-z0-9]+", text.lower())[:5]
    return "-".join(words) or "card"


def card_log(card: B.Card) -> Path | None:
    """The card's current log: its LAST "taken by the overseer" line. A card run again (put back
    after a park, say) carries one such line per run; the first is an old, finished run's log.
    Found on the third real run (2026-10-27 09:4x): `answer` read the first and refused."""
    logs = [m.group(1) for n in card.notes if (m := LOG_RE.search(n))]
    return Path(logs[-1]) if logs and (Path(logs[-1]) / "state.json").is_file() else None


def list_cards(s: Settings) -> list[dict]:
    board, _ = B.read_board(s.board, B.load_coverage(s.coverage), s.base)
    rows = []
    for card in board.cards:
        if card.refused or card.column not in ("Inbox", "Needs you"):
            continue
        row = {"line": card.line, "column": card.column, "project": card.project,
               "text": card.text, "fingerprint": card_fingerprint(card)}
        if card.column == "Needs you":
            folder = card_log(card)
            if folder and folder.resolve().parent == s.logs.resolve():
                question = folder / "question.md"
                if question.is_file() and question.resolve().parent == folder.resolve():
                    row["question"] = question.read_text(encoding="utf-8")
        rows.append(row)
    return rows


def orphan(s: Settings, cov: dict) -> tuple[B.Card, Path] | None:
    """A card a stopped overseer left in Doing (only one overseer runs, so any is left over)."""
    b, _ = B.read_board(s.board, cov, s.base)
    for c in b.cards:
        if c.column != "Doing":
            continue
        folder = card_log(c)
        if folder:
            return c, folder
    return None


def recover(s: Settings, cov: dict, card: B.Card, folder: Path) -> int:
    log = Log(folder, new=False)
    state = json.loads((folder / "state.json").read_text(encoding="utf-8"))
    if state.get("lead_model") and state["lead_model"] != s.lead_model:
        s = Settings.from_env(state["lead_model"])
    job = Job(s, cov, card, "Doing", log, state)
    log.line("picked up after a reset: a stopped overseer left this card in Doing (box 4)")
    job.status("picked up after a reset")
    job.tidy()
    waiting = state.get("waiting")
    if waiting:
        qf = folder / "question.md"
        question = qf.read_text(encoding="utf-8") if qf.is_file() else waiting.get("question", "")
        job.move("Needs you", f"needs you (asked again after a reset; see {job.rel_log}/question.md)")
        print(question, flush=True)
        ping(job, f"{card.project}: asked again after a reset")
        return 3
    return work(job, state.get("step") or "fresh", state.get("resume_with", ""), state.get("note", ""))


def take(s: Settings, fingerprint: str | None = None) -> int | None:
    """A card left by a stopped overseer first; else the top Inbox card, from start to Done,
    Parked or Needs you. None: nothing to take."""
    cov = B.load_coverage(s.coverage)
    left = orphan(s, cov)
    if left:
        if fingerprint and card_fingerprint(left[0]) != fingerprint:
            raise B.BoardError("a different card is already in progress")
        return recover(s, cov, *left)
    b, _ = B.read_board(s.board, cov, s.base)
    inbox = [c for c in b.cards if c.column == "Inbox"]
    if fingerprint:
        inbox = [c for c in inbox if not c.refused and card_fingerprint(c) == fingerprint]
        if len(inbox) != 1:
            raise B.BoardError("scheduled card changed, was moved, or is ambiguous")
    while inbox and inbox[0].refused:
        bad = inbox.pop(0)
        b2, raw = B.read_board(s.board, cov, s.base)
        c = next(x for x in b2.cards if x.column == "Inbox" and x.project == bad.project and x.text == bad.text)
        B.write_board(s.board, raw, B.plan_move(b2, c.line, "Parked",
                                                status=f"refused before any work: {one_line(bad.reason or '')}"))
        print(f"parked a refused card: {bad.project}: {bad.text} ({bad.reason})")
    if not inbox:
        print("Inbox has no card to take: nothing to do")
        return None
    card = inbox[0]
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    name, n = f"{stamp}-{slug(card.text)}", 2
    while (s.logs / name).exists():                 # the same card twice in one second
        name, n = f"{stamp}-{slug(card.text)}-{n}", n + 1
    log = Log(s.logs / name)
    state = {"project": card.project, "text": card.text, "codebase": card.codebase or "",
             "root": str(card.root or s.base.resolve()), "plan": "", "spec": "", "branch": "",
             "tries": 0, "last": "", "waiting": None, "answers": [], "decisions": [], "step": "", "note": "",
             "resume_with": "", "branches_before": None, "lead_model": s.lead_model}
    job = Job(s, cov, card, "Inbox", log, state)
    job.save()
    log.line(f"card: {card.project}: {card.text}")
    log.save("card.md", f"- {card.project}: {card.text}\n" + "".join(n + "\n" for n in andrews_notes(card)))
    job.move("Doing", f"taken by the overseer; log {job.rel_log}")
    log.line("moved to Doing")
    return work(job, "fresh")


def answer(s: Settings, line: int, words: list[str]) -> int:
    cov = B.load_coverage(s.coverage)
    b, _ = B.read_board(s.board, cov, s.base)
    card = next((c for c in b.cards if c.line == line), None)
    if card is None or card.column != "Needs you":
        raise B.BoardError(f"line {line} is not a card in Needs you; nothing changed")
    folder = card_log(card)
    if folder is None:
        raise B.BoardError(f"the card on line {line} has no overseer log; nothing changed")
    log = Log(folder, new=False)
    state = json.loads((log.folder / "state.json").read_text(encoding="utf-8"))
    if state.get("lead_model") and state["lead_model"] != s.lead_model:
        s = Settings.from_env(state["lead_model"])
    waiting = state.get("waiting") or {}
    reply = " ".join(words).strip()
    kind = waiting.get("kind")
    if kind == "tests":
        names = reply.split()[1:]
        if reply == "code":
            action, answers, note = "resume", "y\n", ""
        elif reply.split()[:1] == ["test"] and names and set(names) <= set(waiting.get("names", [])):
            action, answers, note = "resume", f"test {' '.join(names)}\n", ""
        elif reply == "park":
            action, answers, note = "park", "", ""
        else:
            raise B.BoardError(f"answer `code`, `test <names>` (from: {', '.join(waiting.get('names', []))}) "
                               f"or `park`; nothing changed")
    elif kind == "spec":
        if reply == "yes":
            action, answers, note = "respec", "", f"Andrew's decision on the spec: {waiting.get('proposal', '')}"
        elif reply.split()[:1] == ["edit"] and len(reply.split()) > 1:
            action, answers, note = "respec", "", f"Andrew's decision on the spec: {reply[len('edit'):].strip()}"
        elif reply == "park":
            action, answers, note = "park", "", ""
        else:
            raise B.BoardError("answer `yes`, `edit <your decision>` or `park`; nothing changed")
    elif kind == "facts":
        if reply.split()[:1] == ["edit"] and len(reply.split()) > 1:
            action, answers, note = "respec", "", f"Andrew's answer to what the writer could not find: {reply[len('edit'):].strip()}"
        elif reply == "park":
            action, answers, note = "park", "", ""
        else:
            raise B.BoardError("answer `edit <the facts>` or `park`; nothing changed")
    else:
        raise B.BoardError(f"the card on line {line} is not waiting for an answer; nothing changed")
    job = Job(s, cov, card, "Needs you", log, state)
    state["answers"].append({"at": dt.datetime.now().isoformat(timespec="seconds"), "answer": reply})
    state["waiting"] = None
    if kind in ("spec", "facts") and action == "respec":
        state.setdefault("decisions", []).append(note.split(": ", 1)[1])
    job.save()
    log.line(f"Andrew answered: {reply}")
    if action == "park":
        job.move("Parked", f"Andrew: park (log {job.rel_log})")
        return 1
    job.move("Doing", f"Andrew answered: {reply}")
    return work(job, action, answers, note)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        if argv[:1] == ["--grill"] and len(argv) <= 2:
            prompt = ("Read and follow .claude/skills/grill-me/SKILL.md for an interactive interview. "
                      "Ask one question at a time.")
            if len(argv) > 1:
                prompt += f" Interview topic: {argv[1]}"
            interactive = ["--sandbox", "workspace-write"] if os.environ.get("OVERSEER_MODEL") == SOL else []
            return subprocess.call(lead_command() + interactive + ["--", prompt], cwd=GAN)
        s = Settings.from_env()
        if argv == ["--list-cards"]:
            print(json.dumps(list_cards(s), ensure_ascii=False, indent=2))
            return 0
        lock = Lock(s.logs)  # noqa: F841  (held until this process ends)
        if len(argv) == 2 and argv[0] == "--card" and re.fullmatch(r"[0-9a-f]{64}", argv[1]):
            return take(s, argv[1]) or 0
        if argv[:1] == ["answer"]:
            if len(argv) < 3 or not argv[1].isdigit():
                raise B.BoardError("usage: run.sh answer <line> <answer...>")
            return answer(s, int(argv[1]), argv[2:])
        if argv[:1] == ["--all"]:
            while True:
                r = take(s)
                if r is None:
                    return 0
                if r == 75:
                    return r
        if argv:
            raise B.BoardError(f"unknown arguments: {' '.join(argv)}")
        r = take(s)
        return 0 if r is None else r
    except B.BoardError as e:
        print(f"run.py: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
