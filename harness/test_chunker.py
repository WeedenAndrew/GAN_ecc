"""codebase-chunker: declarations as chunks, line runs otherwise, ranked search, cached by content."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import chunker  # noqa: E402

PY = '''"""mod."""
import os


def add(a, b):
    return a + b


class Table:
    def deal(self):
        return 1

    def stand(self):
        return 2
'''
DART = '''import 'package:x/x.dart';

const int unlock = 10000;

int highWaterMark(int previous, int balance) {
  return previous > balance ? previous : balance;
}

class Ladder {
  final List<String> ids = ['goblin', 'dwarf'];
  bool canEnter(String id) {
    return ids.contains(id);
  }
}
'''


def make(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "table.py").write_text(PY)
    (tmp_path / "lib").mkdir()
    (tmp_path / "lib" / "ladder.dart").write_text(DART)
    (tmp_path / "README.md").write_text("# Game\n\nSplit and double down are missing.\n")
    (tmp_path / ".hidden").mkdir()
    (tmp_path / ".hidden" / "skip.py").write_text("def nope(): pass\n")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "x.js").write_text("var a = 1;\n")
    return tmp_path


def test_python_declarations(tmp_path):
    root = make(tmp_path)
    cs = chunker.chunk_file(root, root / "app" / "table.py")
    syms = {c["symbol"]: (c["kind"], c["start"], c["end"]) for c in cs}
    assert syms["add"] == ("function", 5, 6) and syms["Table"][0] == "class" and "(module)" in syms


def test_long_python_class_is_cut_into_methods(tmp_path, monkeypatch):
    monkeypatch.setattr(chunker, "MAX_CHUNK", 40)
    root = make(tmp_path)
    syms = {c["symbol"] for c in chunker.chunk_file(root, root / "app" / "table.py")}
    assert {"Table.deal", "Table.stand"} <= syms


def test_dart_top_level_declarations(tmp_path):
    root = make(tmp_path)
    cs = chunker.chunk_file(root, root / "lib" / "ladder.dart")
    syms = {c["symbol"]: (c["start"], c["end"]) for c in cs}
    assert syms["highWaterMark"] == (5, 7) and syms["Ladder"] == (9, 14) and syms["unlock"] == (3, 3)


def test_hidden_and_vendor_folders_are_skipped(tmp_path):
    root = make(tmp_path)
    files = {c["file"] for c in chunker.index(root, use_cache=False)}
    assert files == {"app/table.py", "lib/ladder.dart", "README.md"}


def test_search_and_outline(tmp_path):
    root = make(tmp_path)
    cs = chunker.index(root, use_cache=False)
    assert chunker.search(cs, "deal stand table", k=1)[0]["symbol"] == "Table"
    out = chunker.outline(cs)
    assert "app/table.py: add, Table" in out and "def " not in out
    assert chunker.outline(cs, budget=20).endswith("more files")


def test_long_chunks_split_by_lines(tmp_path, monkeypatch):
    monkeypatch.setattr(chunker, "MAX_CHUNK", 60)
    (tmp_path / "big.md").write_text("\n".join(f"line {i} of a long paragraph" for i in range(20)))
    cs = chunker.chunk_file(tmp_path, tmp_path / "big.md")
    assert len(cs) > 1 and all(len(c["text"]) <= 60 for c in cs)
    assert cs[0]["start"] == 1 and cs[-1]["end"] == 20


def test_cache_roundtrip_by_content(tmp_path):
    import edit_cache
    root = make(tmp_path)
    first = chunker.index(root)
    assert edit_cache.get("chunks", root, "app/table.py") is not None
    (root / "app" / "table.py").write_text(PY + "\n\ndef extra():\n    return 3\n")
    assert edit_cache.get("chunks", root, "app/table.py") is None          # a changed file misses
    assert "extra" in {c["symbol"] for c in chunker.index(root)} and len(first) > 0
