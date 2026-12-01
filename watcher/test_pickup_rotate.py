from collections import Counter
from pathlib import Path

import pytest

import pickup_rotate


PREAMBLE = b"# Pickup\r\nStatus: done\r\n\r\n"
DONE_FIRST = b"## Finished first\r\nStatus: done\r\nRepeated line\r\n\r\n"
OPEN = (b"## Status: done\nStatus: pending\n- Status: done\nStatus: done later\n"
        b" Status: done\nRepeated line\n\n")
DONE_LAST = b"## Finished last\n### Notes\nRepeated line\nStatus: done"
ORIGINAL = PREAMBLE + DONE_FIRST + OPEN + DONE_LAST


@pytest.fixture
def pickup(tmp_path, monkeypatch):
    path = tmp_path / "PICKUP.md"
    path.write_bytes(ORIGINAL)
    monkeypatch.setattr(pickup_rotate, "PICKUP", path)
    # main() cold-saves rotated sections; keep tests off the real gan-lookup-cold.
    monkeypatch.setattr(pickup_rotate, "cold_save", lambda sections, cold=None: [])
    return path


def test_moves_exact_done_sections_in_order_without_losing_lines(pickup):
    archive = pickup.with_name("PICKUP-archive.md")
    previous = b"## Previously archived\nStatus: done\n"
    archive.write_bytes(previous)

    assert pickup_rotate.rotate(pickup, dry_run=False) == ["## Finished first", "## Finished last"]

    retained = pickup.read_bytes()
    appended = archive.read_bytes()[len(previous):]
    assert archive.read_bytes().startswith(previous)
    assert retained == PREAMBLE + OPEN
    assert appended == DONE_FIRST + DONE_LAST
    assert Counter(retained.splitlines(keepends=True) + appended.splitlines(keepends=True)) == (
        Counter(ORIGINAL.splitlines(keepends=True))
    )


def test_creates_archive_and_second_run_changes_nothing(pickup, capsys):
    archive = pickup.with_name("PICKUP-archive.md")
    assert pickup_rotate.main([]) == 0
    assert capsys.readouterr().out.splitlines() == ["Archived:", "## Finished first", "## Finished last"]
    assert archive.read_bytes() == DONE_FIRST + DONE_LAST
    paths = (pickup, archive)
    before = [(path.read_bytes(), path.stat().st_mtime_ns) for path in paths]

    assert pickup_rotate.main([]) == 0
    assert capsys.readouterr().out == "No completed PICKUP sections.\n"
    assert [(path.read_bytes(), path.stat().st_mtime_ns) for path in paths] == before


@pytest.mark.parametrize("previous", [None, b"Existing archive without newline"])
def test_dry_run_only_prints_headings(pickup, capsys, previous):
    archive = pickup.with_name("PICKUP-archive.md")
    if previous is not None:
        archive.write_bytes(previous)
    before = {path.name: (path.read_bytes(), path.stat().st_mtime_ns) for path in pickup.parent.iterdir()}

    assert pickup_rotate.main(["--dry-run"]) == 0

    assert capsys.readouterr().out.splitlines() == ["Would archive:", "## Finished first", "## Finished last"]
    assert {path.name: (path.read_bytes(), path.stat().st_mtime_ns) for path in pickup.parent.iterdir()} == before


def test_appending_after_archive_without_terminal_newline(pickup):
    archive = pickup.with_name("PICKUP-archive.md")
    previous = b"## Previously archived\nStatus: done"
    archive.write_bytes(previous)

    pickup_rotate.rotate(pickup, dry_run=False)

    assert archive.read_bytes() == previous + b"\n" + DONE_FIRST + DONE_LAST


def test_failed_pickup_replace_leaves_files_intact(pickup, monkeypatch):
    archive = pickup.with_name("PICKUP-archive.md")
    previous = b"## Previously archived\nStatus: done"
    archive.write_bytes(previous)

    def fail_replace(self, target):
        raise PermissionError("test replace failure")

    monkeypatch.setattr(Path, "replace", fail_replace)
    with pytest.raises(PermissionError, match="test replace failure"):
        pickup_rotate.rotate(pickup, dry_run=False)

    assert pickup.read_bytes() == ORIGINAL
    assert archive.read_bytes() == previous
    assert set(pickup.parent.iterdir()) == {pickup, archive}
