import gzip
import os
from pathlib import Path

import pytest

import cache_history_tidy as tidy


def history(folder, name, mtime, payload):
    path = folder / name
    path.write_bytes(payload)
    os.utime(path, (mtime, mtime))
    return path


def test_compresses_older_files_and_counts_saved_originals(tmp_path, capsys):
    first = b'{"request": "old"}\n' * 70_000
    second = b'{"request": "next"}\n'
    history(tmp_path, "z-first.json", 1, first)
    history(tmp_path, "m-second.json", 2, second)
    newest = history(tmp_path, "a-newest.json", 3, b"{}")
    (tmp_path / "other.txt").write_bytes(b"other")

    assert tidy.tidy(tmp_path) == 0
    archive_bytes = 0
    for name, payload in [("z-first.json", first), ("m-second.json", second)]:
        assert not (tmp_path / name).exists()
        archive = tmp_path / (name + ".gz")
        assert gzip.decompress(archive.read_bytes()) == payload
        assert (tmp_path / tidy.ORIGINALS / name).read_bytes() == payload
        archive_bytes += archive.stat().st_size
    assert newest.read_bytes() == b"{}"
    before = len(first) + len(second)
    output = capsys.readouterr().out
    assert f"Compressed 2 files: {before} bytes before, {archive_bytes} gzip bytes after" in output
    assert f"{before + archive_bytes + 7} bytes" in output
    assert tidy.tidy(tmp_path) == 0
    assert "Compressed 0 files" in capsys.readouterr().out


@pytest.mark.parametrize("limit, expected", [(5, 0), (4, 3)])
def test_dry_run_prints_plan_and_size_alert(tmp_path, capsys, monkeypatch, limit, expected):
    history(tmp_path, "old.json", 1, b"123")
    history(tmp_path, "new.json", 2, b"45")
    monkeypatch.setattr(tidy, "HISTORY", tmp_path)
    monkeypatch.setattr(tidy, "LIMIT_BYTES", limit)

    assert tidy.main(["--dry-run"]) == expected
    assert {path.name for path in tmp_path.iterdir()} == {"old.json", "new.json"}
    output = capsys.readouterr().out
    assert "Would gzip old.json" in output
    assert "Keeping newest: new.json" in output
    assert ("exceeds 500 MB" in output) == (expected == 3)


def test_locked_original_is_named_and_verified_gzip_is_reused(tmp_path, capsys, monkeypatch):
    locked = history(tmp_path, "locked.json", 1, b"locked")
    history(tmp_path, "other.json", 2, b"other")
    history(tmp_path, "new.json", 3, b"newest")
    rename = Path.rename

    def refuse_locked(path, target):
        if path == locked:
            raise PermissionError("file is in use")
        return rename(path, target)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "rename", refuse_locked)
        assert tidy.tidy(tmp_path) == 0
    assert "Skipped locked or inaccessible file: locked.json" in capsys.readouterr().out
    assert locked.read_bytes() == b"locked"
    archive = tmp_path / "locked.json.gz"
    assert gzip.decompress(archive.read_bytes()) == b"locked"
    archive_mtime = archive.stat().st_mtime_ns

    assert tidy.tidy(tmp_path) == 0
    assert archive.stat().st_mtime_ns == archive_mtime
    assert (tmp_path / tidy.ORIGINALS / locked.name).read_bytes() == b"locked"


@pytest.mark.parametrize("existing", [gzip.compress(b"wrong data"), b"invalid gzip"])
def test_verification_failure_preserves_source_and_existing_gzip(tmp_path, capsys, existing):
    old = history(tmp_path, "old.json", 1, b"original")
    history(tmp_path, "new.json", 2, b"newest")
    archive = tmp_path / "old.json.gz"
    archive.write_bytes(existing)

    assert tidy.tidy(tmp_path) == 1
    assert "Could not process old.json" in capsys.readouterr().out
    assert old.read_bytes() == b"original"
    assert archive.read_bytes() == existing
    assert not (tmp_path / tidy.ORIGINALS / old.name).exists()
