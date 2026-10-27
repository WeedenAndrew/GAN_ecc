#!/usr/bin/env python3
"""run.py — the overseer takes the top Inbox card to a branch (Overseer, DoD box 1).

    & "C:\\Program Files\\Git\\bin\\bash.exe" overseer/run.sh        (run.sh starts this)

One card per run, in this order:
  0. Refused cards at the top of Inbox (board.py's refusals) go to Parked with
     their reason; the first good card is taken.
  1. The card moves to Doing, with a status line naming its log folder.
  2. The plan: `gan.sh <codebase> --scan`, with nothing on stdin, so the install
     step's yes/no is answered no (install.py: no answer is a no). Logged.
  3. The spec: the spec writer (any model: a command that reads a prompt on
     stdin and prints text) gets the Grill-Me rules, the card, the plan path and
     a reference spec. No one is asked: each question is answered by the
     assumption it states, and every assumption goes into intake.md.
     The overseer refuses a ## Target path that already exists in the codebase:
     the loop copies its module over that path whole (gan.py:464).
  4. The checks: harness/spec_check.py and harness/target.py on the spec.
  5. The run: `gan.sh <codebase> <spec>`, again with nothing on stdin, so a
     round sign-off is answered no (rounds.py: no answer never continues). It
     makes its own branch gan/<codebase>-<stamp>; this script never pushes,
     never checks out, never touches main.
  6. PASSED: the card moves to Done with its branch. Anything else: the card
     stays in Doing with a status line saying where it stopped (box 2 decides
     what happens next).

Each card gets one log folder, overseer/logs/<stamp>-<slug>/: log.md (every step,
command and exit code) and the raw output of each outside call.

Every outside call can be replaced (the drills use stubs; any model can write specs):
  OVERSEER_WRITER        the spec writer               default: claude -p
  OVERSEER_GAN           the gan.sh call               default: $OVERSEER_BASH harness/gan.sh
  OVERSEER_SPEC_CHECK    spec_check.py                 default: python harness/spec_check.py
  OVERSEER_TARGET_CHECK  target.py                     default: python harness/target.py
Each is a JSON list (["codex", "exec", "-"]) or a plain command line.
Also: GAN_BOARD (the board), OVERSEER_COVERAGE, OVERSEER_BASE, OVERSEER_SPECS,
OVERSEER_LOGS, OVERSEER_SKILL, OVERSEER_EXAMPLE.

Exit codes: 0 a card reached a branch, or Inbox had nothing to take; 1 the card
stopped somewhere (said on its status line and in its log); 2 the board or a
setting is broken, and nothing was taken.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAN = HERE.parent
sys.path.insert(0, str(HERE))
import board as B  # noqa: E402

SPEC_NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
BLOCK_RE = re.compile(r"^===(SPEC NAME|SPEC|INTAKE|END)===[ \t]*$", re.M)


# --- settings -------------------------------------------------------------------------------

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
    gan: list[str]
    spec_check: list[str]
    target_check: list[str]

    @staticmethod
    def from_env() -> "Settings":
        env = os.environ
        py = sys.executable
        bash = env.get("OVERSEER_BASH") or "bash"
        return Settings(
            board=Path(env.get("GAN_BOARD") or B.BOARD),
            coverage=Path(env.get("OVERSEER_COVERAGE") or B.COVERAGE),
            base=Path(env.get("OVERSEER_BASE") or GAN),
            specs=Path(env.get("OVERSEER_SPECS") or GAN / "harness" / "specs"),
            logs=Path(env.get("OVERSEER_LOGS") or HERE / "logs"),
            skill=Path(env.get("OVERSEER_SKILL") or GAN / ".claude" / "skills" / "grill-me" / "SKILL.md"),
            example=Path(env.get("OVERSEER_EXAMPLE") or GAN / "harness" / "specs" / "iaa-margin" / "spec.md"),
            writer=command("OVERSEER_WRITER", ["claude", "-p"]),
            gan=command("OVERSEER_GAN", [bash, (GAN / "harness" / "gan.sh").as_posix()]),
            spec_check=command("OVERSEER_SPEC_CHECK", [py, str(GAN / "harness" / "spec_check.py")]),
            target_check=command("OVERSEER_TARGET_CHECK", [py, str(GAN / "harness" / "target.py")]),
        )


# --- the card's log -------------------------------------------------------------------------

class Log:
    def __init__(self, folder: Path):
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=False)
        self.path = folder / "log.md"
        self.path.write_text("", encoding="utf-8")

    def line(self, text: str) -> None:
        stamp = dt.datetime.now().strftime("%H:%M:%S")
        with self.path.open("a", encoding="utf-8") as f:
            f.write(f"- {stamp} {text}\n")
        print(text, flush=True)

    def save(self, name: str, text: str) -> Path:
        p = self.folder / name
        p.write_text(text, encoding="utf-8")
        return p


def call(cmd: list[str], log: Log, name: str, stdin_text: str | None = None,
         cwd: Path | None = None) -> subprocess.CompletedProcess:
    """Run one outside command. With no stdin_text, stdin is empty and closed, so
    any yes/no prompt reads no answer, which every GAN_ecc prompt treats as no."""
    log.line(f"run: {' '.join(cmd)}" + ("  (stdin: the prompt)" if stdin_text is not None else "  (stdin: empty)"))
    exe = shutil.which(cmd[0]) or cmd[0]      # on Windows this finds claude.cmd and the like
    try:
        r = subprocess.run([exe] + cmd[1:], input=stdin_text if stdin_text is not None else "", capture_output=True,
                           text=True, encoding="utf-8", errors="replace", cwd=cwd)
    except FileNotFoundError as e:
        r = subprocess.CompletedProcess(cmd, 127, "", f"could not start: {e}")
    log.save(f"{name}.out.txt", r.stdout)
    log.save(f"{name}.err.txt", r.stderr)
    log.line(f"exit {r.returncode}; output in {name}.out.txt / {name}.err.txt")
    return r


# --- the board ------------------------------------------------------------------------------

def load_coverage(s: Settings) -> dict:
    return B.load_coverage(s.coverage)


def find(board: B.Board, column: str, project: str, text: str) -> B.Card:
    for c in board.cards:
        if c.column == column and c.project == project and c.text == text:
            return c
    raise B.BoardError(f"the card `{project}: {text}` is no longer in {column}; nothing written")


def board_move(s: Settings, cov: dict, column: str, card: B.Card, to: str, status: str) -> None:
    b, raw = B.read_board(s.board, cov, s.base)
    c = find(b, column, card.project, card.text)
    B.write_board(s.board, raw, B.plan_move(b, c.line, to, status=status))


def board_status(s: Settings, cov: dict, column: str, card: B.Card, status: str) -> None:
    b, raw = B.read_board(s.board, cov, s.base)
    c = find(b, column, card.project, card.text)
    B.write_board(s.board, raw, B.plan_status(b, c.line, status))


def one_line(text: str, limit: int = 300) -> str:
    t = " ".join(text.split())
    return t if len(t) <= limit else t[: limit - 3] + "..."


# --- the spec -------------------------------------------------------------------------------

def writer_prompt(s: Settings, card: B.Card, codebase: str, plan_rel: str) -> str:
    skill = s.skill.read_text(encoding="utf-8")
    example = s.example.read_text(encoding="utf-8")
    notes = "\n".join(card.notes) or "(none)"
    return f"""You are the overseer's spec writer. Andrew is not here and nobody can answer.

Follow the Grill-Me rules below to turn ONE card into ONE GAN_ecc spec, with these
overrides, which come from the Overseer Definition of Done Andrew signed:
- Nobody answers questions. Each question you would ask is answered by the
  assumption it states. Write every such assumption into the intake.
- Each requirement counts as approved by the overseer on its stated assumptions,
  never by Andrew. Say exactly that in the intake for each requirement.
- You cannot run commands or read files. Everything you need is in this prompt.
  Do not show commands for Andrew; the overseer runs the checks itself.
- The spec builds into the covered codebase `{codebase}`. Write:
    ## Target
    - codebase `{codebase}`
    - path `<a NEW file path inside {codebase}>`
    ## Steward
    - plan `{plan_rel}`
  The path must be a file that does not exist yet: the loop copies the finished
  module over that path whole, so an existing file would be replaced entirely.
- Output exactly these blocks and nothing else:
===SPEC NAME===
<one lowercase-hyphenated name>
===SPEC===
<the whole spec.md>
===INTAKE===
<the intake: the card, every question with its assumption, every requirement with
 "approved by the overseer on assumption", anything you could not decide>
===END===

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


def parse_writer(out: str) -> tuple[str, str, str]:
    """-> (name, spec, intake). Raises ValueError with the reason."""
    parts = BLOCK_RE.split(out)
    # split gives: [before, 'SPEC NAME', body, 'SPEC', body, 'INTAKE', body, 'END', after]
    found = {parts[i]: parts[i + 1] for i in range(1, len(parts) - 1, 2)}
    for k in ("SPEC NAME", "SPEC", "INTAKE", "END"):
        if k not in found and not (k == "END" and "END" in parts):
            raise ValueError(f"the writer's output has no ==={k}=== block")
    name = found["SPEC NAME"].strip()
    spec = found["SPEC"].strip("\n") + "\n"
    intake = found["INTAKE"].strip("\n") + "\n"
    if not SPEC_NAME_RE.match(name):
        raise ValueError(f"the spec name {name!r} is not lowercase-hyphenated")
    if not spec.strip():
        raise ValueError("the spec is empty")
    return name, spec, intake


def target_problem(spec: str, codebase: str, root: Path, plan_rel: str) -> str | None:
    """The overseer's own checks before the harness's: the spec builds into this card's
    codebase, names this run's plan, and its path is a new file."""
    sys.path.insert(0, str(GAN / "harness"))
    import target as T  # noqa: E402  (harness/target.py: the same parser the loop uses)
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
                f"whole file (gan.py:464), so a card that edits an existing file cannot go through it")
    return None


def free_name(specs: Path, name: str) -> str:
    if not (specs / name).exists():
        return name
    n = 2
    while (specs / f"{name}-{n}").exists():
        n += 1
    return f"{name}-{n}"


# --- one card -------------------------------------------------------------------------------

def slug(text: str) -> str:
    words = re.findall(r"[a-z0-9]+", text.lower())[:5]
    return "-".join(words) or "card"


def take(s: Settings) -> int:
    cov = load_coverage(s)
    b, _ = B.read_board(s.board, cov, s.base)

    # 0. refused cards at the top of Inbox go to Parked with their reason
    inbox = [c for c in b.cards if c.column == "Inbox"]
    while inbox and inbox[0].refused:
        bad = inbox.pop(0)
        board_move(s, cov, "Inbox", bad, "Parked", f"refused before any work: {one_line(bad.reason or '')}")
        print(f"parked a refused card: {bad.project}: {bad.text} ({bad.reason})")
    if not inbox:
        print("Inbox has no card to take: nothing to do")
        return 0
    card = inbox[0]
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    log = Log(s.logs / f"{stamp}-{slug(card.text)}")
    rel_log = log.folder.as_posix()
    log.line(f"card: {card.project}: {card.text}")
    log.save("card.md", f"- {card.project}: {card.text}\n" + "".join(n + "\n" for n in card.notes))

    def stop(why: str) -> int:
        log.line(f"STOPPED: {why}")
        board_status(s, cov, "Doing", card, f"overseer stopped: {one_line(why)} (log {rel_log})")
        return 1

    # 1. to Doing
    board_move(s, cov, "Inbox", card, "Doing", f"taken by the overseer; log {rel_log}")
    log.line("moved to Doing")
    codebase = card.codebase or ""
    root = card.root or (s.base / ".").resolve()

    # 2. the plan, with the install step answered no
    r = call(s.gan + [codebase, "--scan"], log, "plan", cwd=s.base)
    if "[y/N]" in r.stdout:
        log.line("the install step asked yes/no; it was answered no (nothing on stdin), as the DoD says")
    plans = re.findall(r"^plan: (.+?)\s*$", r.stdout, re.M)
    if r.returncode != 0 or not plans:
        return stop(f"gan.sh {codebase} --scan made no plan (exit {r.returncode})")
    plan = Path(plans[-1])
    try:
        plan_rel = plan.resolve().relative_to(s.base.resolve()).as_posix()
    except ValueError:
        plan_rel = plan.as_posix()
    log.line(f"plan: {plan_rel}")

    # 3. the spec, with no one to ask
    prompt = writer_prompt(s, card, codebase, plan_rel)
    log.save("writer.prompt.md", prompt)
    r = call(s.writer, log, "writer", stdin_text=prompt, cwd=s.base)
    if r.returncode != 0:
        return stop(f"the spec writer failed (exit {r.returncode})")
    try:
        name, spec, intake = parse_writer(r.stdout)
    except ValueError as e:
        return stop(f"the spec writer's output was refused: {e}")
    problem = target_problem(spec, codebase, root, plan_rel)
    if problem:
        return stop(problem)
    name = free_name(s.specs, name)
    folder = s.specs / name
    folder.mkdir(parents=True)
    (folder / "spec.md").write_bytes(spec.encode("utf-8"))
    head = (f"<!-- Written by the overseer with no one to ask (Overseer DoD box 1). Card: "
            f"{card.project}: {card.text}. Log: {rel_log} -->\n\n")
    (folder / "intake.md").write_bytes((head + intake).encode("utf-8"))
    log.line(f"spec written: {folder.as_posix()}/spec.md (+ intake.md)")
    board_status(s, cov, "Doing", card, f"spec written: {folder.as_posix()}")

    # 4. the checks
    for label, cmd in (("spec_check", s.spec_check), ("target_check", s.target_check)):
        r = call(cmd + ["--spec", str(folder / "spec.md")], log, label, cwd=s.base)
        if r.returncode != 0:
            return stop(f"{label.replace('_check', '')} check refused the spec (exit {r.returncode}): "
                        f"{one_line(r.stdout + ' ' + r.stderr, 200)}")

    # 5. the run, sign-offs answered no
    r = call(s.gan + [codebase, folder.as_posix()], log, "gan", cwd=s.base)
    m = re.findall(r"(PASSED|STOPPED): branch (\S+)", r.stdout)
    verdict, branch = m[-1] if m else ("", "")
    if r.returncode == 0 and verdict == "PASSED":
        log.line(f"PASSED: branch {branch}")
        board_move(s, cov, "Doing", card, "Done", f"branch {branch} ready, not merged (log {rel_log})")
        return 0
    where = f"{verdict}: branch {branch}" if verdict else "no branch reported"
    return stop(f"gan.sh exit {r.returncode}, {where}")


def main() -> int:
    try:
        s = Settings.from_env()
        return take(s)
    except B.BoardError as e:
        print(f"run.py: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
