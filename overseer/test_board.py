"""Feature-Board drills (DoD boxes 1-3), on stub boards only. No model, no network,
nothing outside a temporary folder is written.

    box 1  the board is one note with five headings; a card is one list item     test_box1_*
    box 2  the reader lists cards by column and refuses every bad card           test_box2_*
    box 3  writes move cards and add status lines, and nothing else changes      test_box3_*

The box-3 checks here are written separately from board.py's own guard
(check_only_card_changed), so a bug in that guard cannot hide itself.
"""
from __future__ import annotations

import datetime as dt
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import board as B  # noqa: E402

STUBS = HERE / "stubs"
NOW = dt.datetime(2026, 10, 26, 23, 30)


@pytest.fixture
def base(tmp_path: Path) -> Path:
    """The drill's base folder: alpha/ inside it, beta/ beside it, ghost-missing nowhere."""
    b = tmp_path / "gan"
    (b / "alpha").mkdir(parents=True)
    (tmp_path / "beta").mkdir()
    return b


@pytest.fixture
def cov() -> dict:
    return tomllib.loads((STUBS / "coverage.toml").read_text(encoding="utf-8"))


def stub(name: str) -> str:
    return (STUBS / name).read_bytes().decode("utf-8")


def variants(text: str) -> dict[str, str]:
    """The same board as an editor might save it."""
    return {"lf": text, "crlf": text.replace("\n", "\r\n"), "no-final-newline": text.rstrip("\n")}


# --- box 1 --------------------------------------------------------------------------------

def test_box1_the_real_board_reads_as_five_empty_columns(cov, base):
    # stubs/features-empty.md is a byte copy of Projects/_Features.md as of 2026-10-26.
    b = B.parse(stub("features-empty.md"), cov, base)
    assert list(b.headings) == B.COLUMNS, "the five columns, in order"
    assert b.cards == [] and b.refusals == [], "the empty board has no cards and nothing refused"


def test_box1_a_missing_column_stops_the_read(cov, base):
    text = stub("good.md").replace("## Needs you\n", "")
    with pytest.raises(B.BoardError, match="missing column heading.*Needs you"):
        B.parse(text, cov, base)


def test_box1_a_column_twice_stops_the_read(cov, base):
    text = stub("good.md") + "\n## Inbox\n"
    with pytest.raises(B.BoardError, match="`## Inbox` appears twice"):
        B.parse(text, cov, base)


# --- box 2 --------------------------------------------------------------------------------

def test_box2_cards_listed_by_column(cov, base):
    b = B.parse(stub("good.md"), cov, base)
    assert b.refusals == [], "a good board has nothing refused"
    got = {col: [(c.project, c.codebase) for c in b.cards if c.column == col] for col in B.COLUMNS}
    assert got == {
        "Inbox": [("alpha", "alpha"), ("beta_repo", "Beta_Repo"), ("ALPHA", "alpha")],
        "Doing": [("alpha", "alpha")],
        "Needs you": [],
        "Done": [("Beta_Repo", "Beta_Repo")],
        "Parked": [],
    }, "each card under its column, mapped to its codebase (case ignored)"
    beta = next(c for c in b.cards if c.project == "beta_repo")
    assert beta.text == "fix the README typo in the install section", "the card's words, as written"
    assert beta.notes == ["  a note after a blank line still belongs to this card"], \
        "an indented line after a blank line still belongs to the card"
    assert beta.root == (base.parent / "beta").resolve(), "the root, resolved from the base folder"


def test_box2_cards_listed_in_every_line_ending(cov, base):
    for name, text in variants(stub("good.md")).items():
        b = B.parse(text, cov, base)
        assert b.refusals == [], f"{name}: nothing refused"
        assert [c.text for c in b.cards] == [c.text for c in B.parse(stub("good.md"), cov, base).cards], \
            f"{name}: the same cards as the LF board"


# Every refusal the reader makes, keyed by the refused line's text. The set must match
# exactly: a line refused that is not listed here fails the drill too.
REFUSALS = {
    "- alpha: a card above the first column": "a card above the first column",
    "- a card with no project and colon": "no `project:` in it",
    "- : a card with an empty project": "the project is empty",
    "- alpha:": "nothing after `alpha:`",
    "- network_Basilisk: never covered by the steward": "`network_Basilisk` is not a codebase in steward/coverage.toml",
    "- ghost: covered, but its folder does not exist": "maps `ghost` to `ghost-missing`, which is not a folder",
    "1. a numbered item is not a card": "not a card",
    "Just a sentence written under the column.": "not a card",
    "  an indented line with no card above it": "an indented line with no card above it",
    "- alpha: a card under a heading that is not a column": "under `## Ideas`, which is not a column",
}


@pytest.mark.parametrize("line_text,reason", REFUSALS.items(), ids=[r for r in REFUSALS.values()])
def test_box2_every_refusal_names_its_line_and_reason(cov, base, line_text, reason):
    text = stub("refusals.md")
    b = B.parse(text, cov, base)
    lineno = B.split_lines(text).index(line_text + "\n") + 1
    hits = [r for r in b.refusals if r.line == lineno]
    assert len(hits) == 1, f"line {lineno} ({line_text!r}) is refused exactly once"
    assert reason in hits[0].reason, f"line {lineno} gives the reason: {reason}"


def test_box2_nothing_else_is_refused(cov, base):
    b = B.parse(stub("refusals.md"), cov, base)
    assert sorted(r.text for r in b.refusals) == sorted(REFUSALS), \
        "exactly the listed lines are refused: no more, no fewer"
    good = [c for c in b.cards if not c.refused]
    assert [(c.column, c.text) for c in good] == [("Inbox", "a good card among the bad ones")], \
        "the good card among the bad ones is still listed"


def test_box2_cli_lists_and_exits_1_on_refusals(cov, base):
    ok = run_cli(base, STUBS / "good.md")
    assert ok.returncode == 0, ok.stderr
    assert "Inbox (3)" in ok.stdout and "Refused (0)" in ok.stdout, "the list prints counts per column"
    bad = run_cli(base, STUBS / "refusals.md")
    assert bad.returncode == 1, "refusals make the exit code 1"
    assert f"Refused ({len(REFUSALS)}):" in bad.stdout, "every refusal is printed"
    assert "line 3: a card above the first column" in bad.stdout, "a refusal names its line"


# --- box 3: an independent check ----------------------------------------------------------

def block_of(text: str, cov: dict, base: Path, words: str) -> tuple[list[str], int, int]:
    """The board's lines and the [start, end) of the card whose words are `words`."""
    b = B.parse(text, cov, base)
    card = next(c for c in b.cards if c.text == words)
    s, e = b.blocks[card.line]
    return b.lines, s, e


def assert_only_card_moved(old: str, new: str, cov: dict, base: Path, words: str, added: int) -> None:
    ol, os_, oe = block_of(old, cov, base, words)
    nl, ns, ne = block_of(new, cov, base, words)
    old_rest = "".join(ol[:os_] + ol[oe:])
    new_rest = "".join(nl[:ns] + nl[ne:])
    if old.endswith("\n"):
        assert new.endswith("\n"), "a note that ended with a line ending still does"
        assert new_rest == old_rest, "every other line is unchanged, byte for byte, endings included"
    else:
        # The one stated exception: a note with no final line ending keeps none,
        # so the line before a card moved to the very end gains one.
        assert not new.endswith(("\n", "\r")), "a note with no final line ending still has none"
        if new_rest != old_rest:
            assert new_rest.rstrip("\r\n") == old_rest.rstrip("\r\n"), \
                "only the final line ending may differ, nothing else"
    style = "\r\n" if old.split("\n", 1)[0].endswith("\r") else "\n"
    assert all(B.eol_of(x) == style for x in nl[:-1]) and B.eol_of(nl[-1]) in (style, ""), \
        "every line, moved or added, keeps the board's own line ending (no mixed endings)"
    old_card = [B.body(x) for x in ol[os_:oe]]
    new_card = [B.body(x) for x in nl[ns:ne]]
    assert new_card[:len(old_card)] == old_card, "the card's own lines are unchanged"
    extra = new_card[len(old_card):]
    assert len(extra) == added, f"{added} status line(s) added"
    assert all(B.STATUS_RE.match(x) for x in extra), "added lines are status lines"


def run_cli(base: Path, board: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(HERE / "board.py"), "--board", str(board),
                           "--coverage", str(STUBS / "coverage.toml"), "--base", str(base), *args],
                          capture_output=True, text=True, encoding="utf-8")


# --- box 3 --------------------------------------------------------------------------------

@pytest.mark.parametrize("variant", ["lf", "crlf", "no-final-newline"])
def test_box3_every_card_to_every_column_and_back(cov, base, variant):
    text = variants(stub("good.md"))[variant]
    steps = 0
    for words in [c.text for c in B.parse(text, cov, base).cards]:
        home = next(c.column for c in B.parse(text, cov, base).cards if c.text == words)
        for col in [c for c in B.COLUMNS if c != home]:
            b = B.parse(text, cov, base)
            line = next(c.line for c in b.cards if c.text == words)
            moved = B.plan_move(b, line, col, status=f"moved to {col}", now=NOW)
            assert_only_card_moved(text, moved, cov, base, words, added=1)
            assert next(c.column for c in B.parse(moved, cov, base).cards if c.text == words) == col
            b2 = B.parse(moved, cov, base)
            line2 = next(c.line for c in b2.cards if c.text == words)
            back = B.plan_move(b2, line2, home)
            assert_only_card_moved(moved, back, cov, base, words, added=0)
            text = back
            steps += 2
    assert steps == 5 * 4 * 2, "five cards, four other columns each, there and back"
    assert B.parse(text, cov, base).refusals == [], "the board still reads cleanly at the end"


@pytest.mark.parametrize("variant", ["lf", "crlf", "no-final-newline"])
def test_box3_last_card_there_and_back_restores_the_file_exactly(cov, base, variant):
    text = variants(stub("good.md"))[variant]
    words = "second alpha card, project in capitals"          # last card in Inbox
    for col in ["Doing", "Needs you", "Done", "Parked"]:   # Parked is the end of the file
        b = B.parse(text, cov, base)
        moved = B.plan_move(b, next(c.line for c in b.cards if c.text == words), col)
        b2 = B.parse(moved, cov, base)
        back = B.plan_move(b2, next(c.line for c in b2.cards if c.text == words), "Inbox")
        assert back.encode("utf-8") == text.encode("utf-8"), f"via {col}: the file is byte-identical"


def test_box3_status_line_only(cov, base):
    for name, text in variants(stub("good.md")).items():
        b = B.parse(text, cov, base)
        card = next(c for c in b.cards if c.project == "beta_repo")
        new = B.plan_status(b, card.line, "spec written: specs/readme-typo", now=NOW)
        assert_only_card_moved(text, new, cov, base, card.text, added=1)
        after = next(c for c in B.parse(new, cov, base).cards if c.project == "beta_repo")
        assert after.notes[-1] == "  - status 2026-10-26 23:30: spec written: specs/readme-typo", name


def test_box3_a_refused_card_can_be_parked_with_its_reason(cov, base):
    text = stub("refusals.md")
    b = B.parse(text, cov, base)
    card = next(c for c in b.cards if c.project == "network_Basilisk")
    new = B.plan_move(b, card.line, "Parked", status=card.reason, now=NOW)
    assert_only_card_moved(text, new, cov, base, card.text, added=1)


def test_box3_writes_that_are_refused(cov, base, tmp_path):
    text = stub("good.md")
    b = B.parse(text, cov, base)
    intro = B.split_lines(text).index("This introduction is Andrew's text and is never read as cards.\n") + 1
    with pytest.raises(B.BoardError, match="is not a card"):
        B.plan_move(b, intro, "Done")
    first = b.cards[0].line
    with pytest.raises(B.BoardError, match="already in Inbox"):
        B.plan_move(b, first, "inbox")
    with pytest.raises(B.BoardError, match="is not a column"):
        B.plan_move(b, first, "Backlog")
    with pytest.raises(B.BoardError, match="one line"):
        B.plan_status(b, first, "two\nlines")
    # The file changed on disk between reading and writing: nothing is written.
    path = tmp_path / "board.md"
    path.write_bytes(text.encode("utf-8"))
    board, raw = B.read_board(path, cov, base)
    new = B.plan_move(board, first, "Done", status="moved", now=NOW)
    path.write_bytes(raw + b"- alpha: Andrew typed this meanwhile\n")
    with pytest.raises(B.BoardError, match="changed since it was read"):
        B.write_board(path, raw, new)
    assert path.read_bytes() == raw + b"- alpha: Andrew typed this meanwhile\n", "his edit is kept, untouched"


def test_box3_the_guard_refuses_a_change_outside_the_card(cov, base):
    lines = B.split_lines(stub("good.md"))
    tampered = list(lines)
    tampered[0] = "# Features!\n"
    with pytest.raises(B.BoardError, match="outside the card"):
        B.check_only_card_changed(lines, (6, 8), tampered, (6, 8), [])


def test_box3_cli_moves_a_card_on_disk(cov, base, tmp_path):
    path = tmp_path / "board.md"
    original = (STUBS / "good.md").read_bytes()
    path.write_bytes(original)
    line = B.parse(original.decode(), cov, base).cards[0].line
    r = run_cli(base, path, "move", str(line), "Doing", "--status", "taken by the overseer")
    assert r.returncode == 0, r.stderr
    after = path.read_bytes().decode()
    assert_only_card_moved(original.decode(), after, cov, base,
                           "add a --dry-run flag to the loader", added=1)
    r = run_cli(base, path, "move", "1", "Doing")
    assert r.returncode == 2 and "is not a card" in r.stderr, "a bad move exits 2 and says why"
    assert path.read_bytes().decode() == after, "a refused move writes nothing"
