"""journal_index() / journal(path) through the lookup cascade, the journal prefill, the backend field and the
Overview's stats file. A temporary journal and an in-memory cache: the real vault and service are never touched."""
import json
import os
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cache_prefill as cp
import gan_memory_mcp as reader
import journal_map
import lookup_cache
from test_lookup_cache import Clock, MemoryStore

DAY = lookup_cache.DAY


@pytest.fixture
def vault(tmp_path, monkeypatch):
    """A whole-vault root: Projects notes, plus Daily/ and Feelings/ that must never be read."""
    root = tmp_path / "vault"
    (root / "Projects").mkdir(parents=True)
    (root / "Projects" / "_Resume.md").write_text("# Resume\nWIP: journal cache\n", encoding="utf-8")
    (root / "Projects" / "_Board.md").write_text("---\ntitle: The Board\n---\n## Shipped\n- x\n", encoding="utf-8")
    (root / "Projects" / "GAN_ecc.md").write_text("# GAN_ecc\nnotes\n", encoding="utf-8")
    for private in ("Daily", "Feelings", "projects-x/daily"):
        (root / private).mkdir(parents=True)
        (root / private / "secret.md").write_text("# PRIVATE-CANARY\n", encoding="utf-8")
    (tmp_path / "outside.md").write_text("# outside\n", encoding="utf-8")
    monkeypatch.setenv("GAN_JOURNAL_DIR", str(root))
    clock = Clock()
    cascade = lookup_cache.Cascade(MemoryStore(clock), clock)
    monkeypatch.setattr(reader, "CACHE", cascade)
    monkeypatch.setattr(reader, "journal_pages", {})
    return root, cascade


@pytest.mark.parametrize("path", ["Daily/secret.md", "daily/secret.md", "Feelings/secret.md", "FEELINGS\\secret.md",
                                  "projects-x/daily/secret.md", "../outside.md", "Projects/../../outside.md",
                                  "Projects/sub/../../../outside.md", "/etc/passwd.md", "C:/Windows/win.md", "Projects/_Resume.txt"])
def test_daily_feelings_and_traversal_are_refused(vault, path):
    with pytest.raises(ValueError, match="refused"):
        reader.journal(path)
    assert not vault[1].store.values  # nothing was read into the cache


def test_absolute_path_outside_root_is_refused(vault, tmp_path):
    with pytest.raises(ValueError, match="refused"):
        reader.journal(str(tmp_path / "outside.md"))


def test_symlink_out_of_the_root_is_refused(vault, tmp_path):
    root, _ = vault
    try:
        os.symlink(tmp_path / "outside.md", root / "Projects" / "link.md")
    except (OSError, NotImplementedError):
        pytest.skip("this account cannot create symlinks")
    with pytest.raises(ValueError, match="refused"):
        reader.journal("Projects/link.md")
    assert "link.md" not in json.dumps(reader.journal_index())


def test_index_never_lists_or_reads_private_folders(vault, monkeypatch):
    opened = []
    real = journal_map.read_note
    monkeypatch.setattr(journal_map, "read_note", lambda path: (opened.append(path), real(path))[1])
    result = reader.journal_index()
    text = json.dumps(result)
    assert "PRIVATE-CANARY" not in text and "secret" not in text
    assert not any(part.lower() in ("daily", "feelings") for p in opened for part in p.parts)
    assert {row[0] for row in result["notes"]} == {"Projects/_Resume.md", "Projects/_Board.md", "Projects/GAN_ecc.md"}
    board = next(row for row in result["notes"] if row[0] == "Projects/_Board.md")
    assert board[1] == "The Board" and board[4] == "Shipped"


def test_index_is_at_most_4000_chars(vault):
    root, _ = vault
    for i in range(300):
        (root / "Projects" / f"note-{i:03d}-with-a-long-name.md").write_text(f"# Heading number {i} " + "w" * 80,
                                                                             encoding="utf-8")
    result = reader.journal_index()
    assert result["count"] == 303 and result.get("truncated")
    assert len(json.dumps(result, ensure_ascii=False)) <= 4000  # the reply exactly as gan-memory sends it


def test_if_sha_returns_unchanged(vault):
    first = reader.journal("Projects/_Resume.md")
    assert first["content"].startswith("# Resume") and first["tier"] == "L3"
    again = reader.journal("Projects\\_Resume.md", if_sha=first["sha"])
    assert again == {"unchanged": True, "sha": first["sha"], "tier": "L1"}
    index = reader.journal_index()
    assert reader.journal_index(if_sha=index["sha"])["unchanged"] is True


def test_a_note_edit_invalidates(vault):
    root, cascade = vault
    first = reader.journal("Projects/_Resume.md")
    (root / "Projects" / "_Resume.md").write_text("# Resume\nWIP: something else entirely\n", encoding="utf-8")
    second = reader.journal("Projects/_Resume.md", if_sha=first["sha"])
    assert "unchanged" not in second and second["tier"] == "L3" and "something else" in second["content"]
    cascade.l1.clear()  # a new gan-memory process: L2 holds the new version, not the old one
    assert reader.journal("Projects/_Resume.md", if_sha=second["sha"])["tier"] == "L2"


def test_pages_reassemble_exactly(vault):
    root, _ = vault
    text = "# Long\n" + "".join(f"line {i}\n" for i in range(2000))
    (root / "Projects" / "Long.md").write_bytes(text.encode("utf-8"))
    got, offset = "", 0
    while True:
        page = reader.journal("Projects/Long.md", offset=offset, max_chars=3000)
        got += page["content"]
        if "next_offset" not in page:
            break
        offset = page["next_offset"]
    assert got == text


def test_no_root_disables_the_tools(vault, monkeypatch):
    monkeypatch.setenv("GAN_JOURNAL_DIR", "")
    for result in (reader.journal_index(), reader.journal("Projects/_Resume.md")):
        assert result["enabled"] is False and "no journal root" in result["reason"]
    monkeypatch.setenv("GAN_JOURNAL_DIR", str(vault[0] / "missing"))
    assert reader.journal_index()["enabled"] is False
    assert not vault[1].store.values


def test_default_root_is_the_overseer_journal(monkeypatch):
    import herdr_overseer
    monkeypatch.delenv("GAN_JOURNAL_DIR", raising=False)
    assert journal_map.DEFAULT_ROOT == herdr_overseer.JOURNAL


def test_journal_tools_are_on_gan_memory():
    names = {tool["name"] for tool in reader.TOOLS}
    assert {"journal_index", "journal"} <= names
    assert all("if_sha" in t["inputSchema"]["properties"] for t in reader.TOOLS if t["name"].startswith("journal"))


# ---- prefill --------------------------------------------------------------------------------------

def prefill(vault, tmp_path, journal=journal_map):
    _, cascade = vault
    clock = cascade.clock
    cold = lookup_cache.ColdStore(MemoryStore(clock), spool=tmp_path / "spool", clock=clock, head=lambda: "abc")
    builders = {k: v for k, v in cp.live_builders(reader).items() if k.startswith("journal")}
    handoffs = tmp_path / "handoffs"
    handoffs.mkdir(exist_ok=True)
    return cp.Prefill(cascade.store, cold, MemoryStore(clock), builders, clock=clock, handoffs=handoffs,
                      ledger=handoffs / "approved-jobs.txt", journal=journal)


def test_prefill_includes_index_resume_and_board(vault, tmp_path, monkeypatch):
    root, cascade = vault
    old = cascade.clock() - 10 * DAY
    os.utime(root / "Projects" / "GAN_ecc.md", (old, old))
    meta = prefill(vault, tmp_path).run()
    assert {"journal_index:{}", 'journal:{"path":"Projects/_Resume.md"}',
            'journal:{"path":"Projects/_Board.md"}'} <= set(meta["keys"])
    assert 'journal:{"path":"Projects/GAN_ecc.md"}' not in meta["keys"]  # unchanged and unread for 10 days
    assert "PRIVATE-CANARY" not in json.dumps(cascade.store.values)


def test_prefill_adds_projects_notes_changed_in_the_window(vault, tmp_path):
    root, cascade = vault
    recent = cascade.clock() - 1 * DAY
    os.utime(root / "Projects" / "GAN_ecc.md", (recent, recent))
    meta = prefill(vault, tmp_path).run()
    assert 'journal:{"path":"Projects/GAN_ecc.md"}' in meta["keys"]


def test_prefill_respects_the_cap(vault, tmp_path, monkeypatch):
    root, _ = vault
    (root / "Projects" / "_Board.md").write_text("# Board\n" + "b" * 4000, encoding="utf-8")
    monkeypatch.setenv("GAN_PREFILL_MAX_KB", "2")
    meta = prefill(vault, tmp_path).run()
    assert meta["bytes"] <= 2048 and 'journal:{"path":"Projects/_Board.md"}' in meta["over_cap"]


def test_prefill_without_a_root_adds_no_journal_entries(vault, tmp_path, monkeypatch):
    monkeypatch.setenv("GAN_JOURNAL_DIR", "")
    meta = prefill(vault, tmp_path).run()
    assert not [k for k in meta["keys"] if k.startswith("journal")]


# ---- backend field and the Overview's stats file ---------------------------------------------------

def test_lookup_stats_reports_the_backend(vault):
    stats = reader.lookup_stats()
    assert stats["backend"] == "memory"  # the in-memory store of these tests


def test_backend_from_config(tmp_path, monkeypatch):
    lookup_cache._backend.clear()
    (tmp_path / "nitric.yaml").write_text("preview:\n  - sql-databases\n", encoding="utf-8")
    store = lookup_cache.HttpStore(helper=None)
    monkeypatch.setenv("CUSTOM_DATABASE_BACKEND", "")
    assert lookup_cache.backend(store, tmp_path)["backend"] == "postgres"
    lookup_cache._backend.clear()
    monkeypatch.setenv("CUSTOM_DATABASE_BACKEND", "kv")
    assert lookup_cache.backend(store, tmp_path)["backend"] == "unknown"
    lookup_cache._backend.clear()
    monkeypatch.setenv("CUSTOM_DATABASE_BACKEND", "postgres")
    (tmp_path / "nitric.yaml").write_text("name: x\n", encoding="utf-8")
    assert lookup_cache.backend(store, tmp_path)["backend"] == "unknown"
    lookup_cache._backend.clear()


def test_stats_file_has_todays_totals_and_is_written_at_most_once_a_minute(vault, tmp_path):
    _, cascade = vault
    reader.journal("Projects/_Resume.md")
    reader.journal("Projects/_Resume.md")
    cascade.flush()
    path = tmp_path / "lookup-stats.json"
    assert lookup_cache.write_stats_file(cascade, path) is True
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["day"] == cascade.day() and data["l1_hits"] == 1 and data["l3_builds"] == 1
    assert data["backend"] == "memory"
    assert lookup_cache.write_stats_file(cascade, path) is False  # within the minute
