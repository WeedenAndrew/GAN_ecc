#!/usr/bin/env python3
"""board.py — reads and writes the feature board (Feature-Board, DoD boxes 1-3).

    python overseer/board.py                          list the cards by column, and every refusal
    python overseer/board.py move LINE COLUMN [--status TEXT]
                                                      move the card on LINE to COLUMN
    python overseer/board.py status LINE TEXT         add a status line under the card on LINE

LINE is the card's line number as the list prints it (the number in the file).
Options for all three: --board PATH (default: the vault's Projects/_Features.md,
or $GAN_BOARD), --coverage PATH (default: steward/coverage.toml), --base DIR
(what coverage roots are relative to; default: the GAN_ecc folder).

The board is Andrew's note. A card is one list item under one of five column
headings, `- <project>: <what you want>`, with optional indented lines under it.

Reading refuses, naming the line and the reason:
  - a card whose project is not a codebase in steward/coverage.toml, or whose
    codebase folder does not exist (case is ignored when matching the name)
  - a list item that is not `- <project>: <what you want>`, or has either half empty
  - a card above the first column, or under a heading that is not a column
  - an indented line with no card above it
  - any other text under a column (only cards and their indented lines belong there)
A board missing a column, or with one twice, is not read at all.

Writing may do exactly two things: move a card (its line and its indented lines)
to the end of another column, and add an indented status line at the end of a card.
Before anything is written, the result is checked: every line that is not the
moved card or a new status line must be unchanged, in the same order, byte for
byte, line endings included. If the check fails, or the file changed on disk
since it was read, nothing is written. A refused card can still be moved (so it
can be parked with its reason); text that is not a card cannot.

One exception, forced by the file itself: if the note does not end with a line
ending and a card is moved to the very end, the line that was last gains a line
ending (and the card, now last, goes without one). Moving it away again takes
that line ending back off.

Exit codes: 0 fine; 1 the list found refusals; 2 the board cannot be read or
the write was refused.
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAN = HERE.parent
COVERAGE = GAN / "steward" / "coverage.toml"
BOARD = GAN.parent / "~~vaults~~" / "engineering_Journal" / "Projects" / "_Features.md"

COLUMNS = ["Inbox", "Doing", "Needs you", "Done", "Parked"]
CARD_FORM = "a card is `- <project>: <what you want>`"
STATUS_RE = re.compile(r"^[ \t]+- status \d{4}-\d{2}-\d{2} \d{2}:\d{2}: ")


class BoardError(Exception):
    """The board cannot be read, or a write was refused. Nothing was written."""


@dataclass
class Card:
    line: int                     # 1-based line number of the card's own line
    column: str
    project: str                  # as Andrew wrote it
    text: str                     # what he wants, as written
    notes: list[str] = field(default_factory=list)      # the indented lines, as written (no line ending)
    codebase: str | None = None   # the coverage.toml name it maps to
    root: Path | None = None
    reason: str | None = None     # set when the card is refused

    @property
    def refused(self) -> bool:
        return self.reason is not None


@dataclass
class Refusal:
    line: int
    text: str
    reason: str


@dataclass
class Board:
    lines: list[str]              # every line with its line ending, exactly as read
    headings: dict[str, int]      # column -> 0-based index of its heading line
    cards: list[Card]
    refusals: list[Refusal]       # every refusal, cards and non-cards, in line order
    blocks: dict[int, tuple[int, int]]   # card line (1-based) -> [start, end) 0-based indices of its block


# --- lines --------------------------------------------------------------------------------

def split_lines(text: str) -> list[str]:
    """Split on \\n only, keeping each line's ending (\\n or \\r\\n). str.splitlines would
    also split on form feeds and Unicode separators, which a note may contain."""
    return re.findall(r"[^\n]*\n|[^\n]+\Z", text)


def body(line: str) -> str:
    return line.rstrip("\r\n")


def eol_of(line: str) -> str:
    return line[len(body(line)):]


def is_blank(line: str) -> bool:
    return body(line).strip() == ""


def is_indented(line: str) -> bool:
    return line[:1] in (" ", "\t") and not is_blank(line)


def heading(line: str) -> str | None:
    m = re.match(r"^## (.*?)[ \t]*$", body(line))
    return m.group(1) if m else None


def column_name(h: str) -> str | None:
    return next((c for c in COLUMNS if c.lower() == h.strip().lower()), None)


def list_item(line: str) -> str | None:
    m = re.match(r"^[-*+][ \t]+(.*)$", body(line))
    return m.group(1) if m else None


# --- coverage -----------------------------------------------------------------------------

def load_coverage(path: Path) -> dict:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise BoardError(f"no coverage file at {path}")
    except tomllib.TOMLDecodeError as e:
        raise BoardError(f"{path} is not valid TOML: {e}")


def map_project(project: str, coverage: dict, base: Path) -> tuple[str | None, Path | None, str | None]:
    """-> (codebase name, its root, refusal reason or None)."""
    codebases = coverage.get("codebase", [])
    cb = next((c for c in codebases if c.get("name", "").lower() == project.lower()), None)
    if cb is None:
        known = ", ".join(c.get("name", "?") for c in codebases) or "none"
        return None, None, (f"project `{project}` is not a codebase in steward/coverage.toml "
                            f"(covered: {known})")
    root = (base / cb.get("root", "")).resolve()
    if not root.is_dir():
        return cb["name"], root, (f"steward/coverage.toml maps `{cb['name']}` to "
                                  f"`{cb.get('root')}`, which is not a folder ({root})")
    return cb["name"], root, None


# --- reading ------------------------------------------------------------------------------

def parse(text: str, coverage: dict, base: Path = GAN) -> Board:
    lines = split_lines(text)
    headings: dict[str, int] = {}
    problems: list[str] = []
    for i, ln in enumerate(lines):
        h = heading(ln)
        col = column_name(h) if h is not None else None
        if col:
            if col in headings:
                problems.append(f"`## {col}` appears twice (lines {headings[col] + 1} and {i + 1})")
            else:
                headings[col] = i
    missing = [c for c in COLUMNS if c not in headings]
    if missing:
        problems.append("missing column heading(s): " + ", ".join(f"`## {c}`" for c in missing))
    if problems:
        raise BoardError("the board cannot be read: " + "; ".join(problems))

    cards: list[Card] = []
    refusals: list[Refusal] = []
    blocks: dict[int, tuple[int, int]] = {}
    section: str | None = None     # None: above the first heading
    known_column = False
    open_card: Card | None = None  # the card indented lines attach to
    open_start = 0
    open_end = 0                   # one past the card's last non-blank line
    after_refused = False          # the last non-blank, non-indented line was refused: its indented lines go with it

    def close() -> None:
        nonlocal open_card
        if open_card is not None:
            blocks[open_card.line] = (open_start, open_end)
            open_card = None

    def refuse(i: int, reason: str) -> None:
        refusals.append(Refusal(i + 1, body(lines[i]), reason))

    for i, ln in enumerate(lines):
        h = heading(ln)
        if h is not None:
            close()
            after_refused = False
            col = column_name(h)
            section, known_column = (col, True) if col else (h, False)
            continue
        if is_blank(ln):
            continue                      # a blank line does not end a card: an indented line may follow
        if is_indented(ln):
            if open_card is not None:
                open_card.notes.extend(body(x) for x in lines[open_end:i + 1] if not is_blank(x))
                open_end = i + 1
            elif section is not None and not after_refused:
                refuse(i, "an indented line with no card above it")
            continue
        close()                           # any other non-blank line ends the card above
        after_refused = False
        item = list_item(ln)
        if section is None:
            if item is not None:
                refuse(i, "a card above the first column; put it under `## Inbox`")
            continue                      # the note's own introduction
        if not known_column:
            refuse(i, f"under `## {section}`, which is not a column (columns: {', '.join(COLUMNS)})")
            after_refused = True
            continue
        if item is None:
            refuse(i, f"not a card; only cards and their indented lines go under a column ({CARD_FORM})")
            after_refused = True
            continue
        project, sep, want = item.partition(":")
        project, want = project.strip(), want.strip()
        card = Card(line=i + 1, column=section, project=project, text=want)
        if not sep:
            card.reason = f"no `project:` in it; {CARD_FORM}"
        elif not project:
            card.reason = f"the project is empty; {CARD_FORM}"
        elif not want:
            card.reason = f"nothing after `{project}:`; say what you want; {CARD_FORM}"
        else:
            card.codebase, card.root, card.reason = map_project(project, coverage, base)
        if card.reason:
            refuse(i, card.reason)
        cards.append(card)
        open_card, open_start, open_end = card, i, i + 1
    close()
    return Board(lines, headings, cards, refusals, blocks)


def read_board(path: Path, coverage: dict, base: Path = GAN) -> tuple[Board, bytes]:
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        raise BoardError(f"no board at {path}")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as e:
        raise BoardError(f"{path} is not UTF-8: {e}")
    return parse(text, coverage, base), raw


# --- writing ------------------------------------------------------------------------------

def card_at(board: Board, line: int) -> Card:
    card = next((c for c in board.cards if c.line == line), None)
    if card is None:
        what = body(board.lines[line - 1]) if 1 <= line <= len(board.lines) else "past the end of the board"
        raise BoardError(f"line {line} is not a card ({what!r}); nothing written")
    return card


def newline_of(lines: list[str]) -> str:
    return "\r\n" if lines and lines[0].endswith("\r\n") else "\n"


def status_line(text: str, nl: str, now: dt.datetime | None = None) -> str:
    if "\n" in text or "\r" in text:
        raise BoardError("a status line is one line; the text has a line break in it; nothing written")
    if not text.strip():
        raise BoardError("the status text is empty; nothing written")
    stamp = (now or dt.datetime.now()).strftime("%Y-%m-%d %H:%M")
    return f"  - status {stamp}: {text.strip()}{nl}"


def end_of_column(lines: list[str], headings_at: int) -> int:
    """Index to insert at: after the column's last non-blank line, or, in an empty
    column, at the column's end (just before the next heading or the end of file)."""
    nxt = next((j for j in range(headings_at + 1, len(lines)) if heading(lines[j]) is not None), len(lines))
    last = max((j for j in range(headings_at + 1, nxt) if not is_blank(lines[j])), default=None)
    return last + 1 if last is not None else nxt


def insert(lines: list[str], at: int, block: list[str]) -> list[str]:
    block = list(block)
    if at == len(lines) and lines and eol_of(lines[-1]) == "" and block:
        # The note ends without a line ending: keep it that way (see the module docstring).
        lines = lines[:-1] + [lines[-1] + newline_of(lines)]
        block[-1] = body(block[-1])
    elif block and eol_of(block[-1]) == "" and at < len(lines):
        block[-1] = block[-1] + newline_of(lines)
    return lines[:at] + block + lines[at:]


def remove(lines: list[str], start: int, end: int) -> list[str]:
    out = lines[:start] + lines[end:]
    if end == len(lines) and eol_of(lines[end - 1]) == "" and out:
        out[-1] = body(out[-1])   # it was the end of a note with no final line ending
    return out


def check_only_card_changed(old: list[str], old_block: tuple[int, int],
                            new: list[str], new_block: tuple[int, int], added: list[str]) -> None:
    """The guard every write passes: outside the card, nothing changed; inside it, only
    status lines were added at its end. Raises BoardError otherwise."""
    o0, o1 = old_block
    n0, n1 = new_block
    old_rest = old[:o0] + old[o1:]
    new_rest = new[:n0] + new[n1:]
    old_card = [body(x) for x in old[o0:o1]]
    new_card = [body(x) for x in new[n0:n1]]
    if new_card != old_card + [body(x) for x in added]:
        raise BoardError("internal check failed: the card's own lines would change; nothing written")
    if "".join(old_rest) == "".join(new_rest):
        return
    # Only allowed difference: the final line ending, when the note has none at its end.
    if ("".join(old).endswith("\n") == "".join(new).endswith("\n")
            and [body(x) for x in old_rest] == [body(x) for x in new_rest]
            and [eol_of(x) for x in old_rest[:-1]] == [eol_of(x) for x in new_rest[:-1]]):
        return
    raise BoardError("internal check failed: a line outside the card would change; nothing written")


def plan_move(board: Board, line: int, to: str, status: str | None = None,
              now: dt.datetime | None = None) -> str:
    """Return the board's new text with the card on `line` moved to the end of column `to`
    (and a status line added under it, if given). Writes nothing."""
    col = column_name(to)
    if col is None:
        raise BoardError(f"`{to}` is not a column (columns: {', '.join(COLUMNS)}); nothing written")
    card = card_at(board, line)
    if card.column == col:
        raise BoardError(f"the card on line {line} is already in {col}; nothing written")
    start, end = board.blocks[line]
    old = board.lines
    added = [status_line(status, newline_of(old), now)] if status is not None else []
    block = [old[k] if eol_of(old[k]) else old[k] + newline_of(old) for k in range(start, end)] + added
    rest = remove(old, start, end)
    h = next(j for j, ln in enumerate(rest) if heading(ln) is not None and column_name(heading(ln)) == col)
    at = end_of_column(rest, h)
    new = insert(rest, at, block)
    check_only_card_changed(old, (start, end), new, (at, at + len(block)), added)
    return "".join(new)


def plan_status(board: Board, line: int, status: str, now: dt.datetime | None = None) -> str:
    """Return the board's new text with a status line added at the end of the card on `line`."""
    card_at(board, line)
    start, end = board.blocks[line]
    old = board.lines
    added = [status_line(status, newline_of(old), now)]
    new = insert(old, end, added)
    check_only_card_changed(old, (start, end), new, (start, end + 1), added)
    return "".join(new)


def write_board(path: Path, read_as: bytes, new_text: str) -> None:
    """Write only if the file is still exactly what was read (Andrew may be editing it)."""
    if path.read_bytes() != read_as:
        raise BoardError(f"{path} changed since it was read; nothing written. Read it again.")
    path.write_bytes(new_text.encode("utf-8"))


# --- the command --------------------------------------------------------------------------

def render(board: Board) -> str:
    out = []
    for col in COLUMNS:
        cards = [c for c in board.cards if c.column == col]
        out.append(f"{col} ({len(cards)})")
        for c in cards:
            if c.refused:
                out.append(f"  line {c.line}  [REFUSED]  {body(board.lines[c.line - 1])}")
            else:
                out.append(f"  line {c.line}  [{c.codebase}]  {c.project}: {c.text}")
            for n in c.notes:
                out.append(f"      {'status' if STATUS_RE.match(n) else 'note  '} | {n.strip()}")
    if board.refusals:
        out.append("")
        out.append(f"Refused ({len(board.refusals)}):")
        for r in board.refusals:
            out.append(f"  line {r.line}: {r.reason}")
            out.append(f"      {r.text.strip()}")
    else:
        out.append("")
        out.append("Refused (0)")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Read and write the feature board.")
    ap.add_argument("--board", type=Path, default=Path(os.environ.get("GAN_BOARD") or BOARD))
    ap.add_argument("--coverage", type=Path, default=COVERAGE)
    ap.add_argument("--base", type=Path, default=GAN, help="what coverage roots are relative to")
    sub = ap.add_subparsers(dest="cmd")
    mv = sub.add_parser("move", help="move a card to another column")
    mv.add_argument("line", type=int)
    mv.add_argument("column")
    mv.add_argument("--status", help="also add this status line under the card")
    st = sub.add_parser("status", help="add a status line under a card")
    st.add_argument("line", type=int)
    st.add_argument("text")
    a = ap.parse_args(argv)
    try:
        coverage = load_coverage(a.coverage)
        board, raw = read_board(a.board, coverage, a.base)
        if a.cmd is None:
            print(f"board: {a.board}")
            print(render(board))
            return 1 if board.refusals else 0
        if a.cmd == "move":
            new = plan_move(board, a.line, a.column, a.status)
            write_board(a.board, raw, new)
            print(f"moved the card on line {a.line} to {column_name(a.column)}")
        else:
            new = plan_status(board, a.line, a.text)
            write_board(a.board, raw, new)
            print(f"added a status line under the card on line {a.line}")
        return 0
    except BoardError as e:
        print(f"board.py: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
