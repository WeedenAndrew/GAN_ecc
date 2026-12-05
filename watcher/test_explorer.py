import asyncio
import json
import os
import threading
from unittest.mock import Mock
from urllib.error import URLError

from prompt_toolkit.data_structures import Point, Size
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.mouse_events import MouseButton, MouseEvent, MouseEventType
from prompt_toolkit.output import DummyOutput
import pytest

import explorer


# Andrew 2026-12-03: "yes" (stage B2).
@pytest.fixture
def repo(tmp_path):
    (tmp_path / "src" / "deep").mkdir(parents=True)
    (tmp_path / "empty").mkdir()
    (tmp_path / "node_modules").mkdir()
    for name in ("src/main.py", "src/deep/worker.py", "README.md", "test.log", "node_modules/index.js"):
        (tmp_path / name).touch()
    return tmp_path


def test_lazy_rows_and_exclusions(repo, monkeypatch):
    scan = Mock(wraps=explorer.scan_folder)
    monkeypatch.setattr(explorer, "scan_folder", scan)
    model = explorer.Tree(repo)
    assert scan.call_count == 1
    assert model.rows == [["+-- [+] empty/", "empty"], ["+-- [+] src/", "src"], ["+-- README.md", "README.md"]]
    model.toggle()
    assert model.rows[0] == ["+-- [-] empty/", "empty"]
    assert len(model.rows) == 3
    model.move(1)
    model.toggle()
    assert [path for _, path in model.rows] == ["empty", "src", "src/deep", "src/main.py", "README.md"]
    assert "src/deep" not in [call.args[1] for call in scan.call_args_list]
    model.move(2)
    model.toggle()
    assert model.selected == "src/deep"
    assert any(path == "src/deep/worker.py" for _, path in model.rows)


def test_filter_matches_nested_paths_and_can_collapse_parents(repo):
    model = explorer.Tree(repo)
    model.search = explorer.scan_tree(repo)
    model.query = "DEEP/WORK"
    model.rebuild()
    assert [path for _, path in model.rows] == ["src", "src/deep", "src/deep/worker.py"]
    model.toggle()
    assert [path for _, path in model.rows] == ["src"]
    model.toggle()
    assert model.rows[-1][1] == "src/deep/worker.py"
    model.query = "missing"
    model.rebuild()
    model.move(99)
    assert model.rows == [] and model.index == 0


def test_selection_and_viewport(repo):
    model = explorer.Tree(repo)
    model.move(100)
    assert model.selected == "README.md"
    model.move(-100)
    assert model.selected == "empty"
    assert explorer.viewport(0, 8, 3, 10) == 6
    assert explorer.viewport(6, 2, 3, 10) == 2
    assert explorer.viewport(6, 1, 4, 3) == 0


@pytest.mark.parametrize(("width", "active", "expected"), [
    (99, "tree", ("tree",)), (99, "inspector", ("inspector",)),
    (100, "tree", ("tree", "inspector")), (140, "inspector", ("tree", "inspector")),
])
def test_layout_threshold(width, active, expected):
    assert explorer.pane_layout(width, active) == expected


def test_file_inspector_keeps_graph_fields_and_symbol_names():
    reader = Mock()
    reader.read_file.return_value = {
        "path": "src/main.py", "group": 1, "component": 3, "cycle": True,
        "links_out": [{"location": "src/main.py:4", "kind": "import", "target": "lib.py"}],
        "links_in": [{"location": "test.py:25", "kind": "import", "source": "test.py"}],
        "unresolved_out": [{"location": "src/main.py:6", "reason": "unresolved_symbol"}],
    }
    graph = explorer.Snapshot("fresh", reader)
    symbols = explorer.Snapshot("stale", {"src/main.py": ["main"]})
    lines = explorer.inspector_lines("src/main.py", False, graph, symbols, 48)
    assert lines[:2] == ["gan-fsdag    fresh", "gan-symbols  stale"]
    text = "\n".join(lines)
    for word in ("links_out", "links_in", "unresolved_out", "src/main.py:4", "import", "test.py:25",
                 "unresolved_symbol", "group", "component", "true", "- main", "stale"):
        assert word in text
    assert max(map(len, lines)) <= 48


def test_folder_inspector_shows_group_members_and_component_ids():
    reader = Mock()
    reader.folder_entry.return_value = {"files": [{"path": "src/main.py"}]}
    reader.read_folder.return_value = {"groups": {1: ["src/main.py", "lib.py"]}, "components": {3: [1]},
                                       "folders": {"src": {"src/main.py": 3}}}
    lines = explorer.inspector_lines("src", True, explorer.Snapshot("fresh", reader), explorer.Snapshot(), 12)
    assert max(map(len, lines)) <= 20
    assert {"files", "groups", "components", "folders"}.issubset(lines)
    assert any("lib.py" in line for line in lines)


def test_map_statuses_and_unindexed_path():
    missing = explorer.Snapshot("missing")
    stale = explorer.Snapshot("stale")
    lines = explorer.inspector_lines("src/main.py", False, missing, stale, 70)
    assert lines[:2] == ["gan-fsdag    missing", "gan-symbols  stale (no stored record)"]
    reader = Mock()
    reader.read_file.side_effect = explorer.fsdag_index.MissingMap()
    lines = explorer.inspector_lines("src/main.py", False, explorer.Snapshot("fresh", reader), missing, 70)
    assert "missing (path not indexed)" in lines[0]


@pytest.mark.parametrize(("error", "expected"), [
    (ConnectionRefusedError(), "cache unavailable (connection refused)"),
    (URLError(ConnectionRefusedError()), "cache unavailable (connection refused)"),
    (TimeoutError(), "cache unavailable (timeout)"),
    (URLError(TimeoutError()), "cache unavailable (timeout)"),
    (explorer.fsdag_index.MissingMap("owner missing"), "missing (owner missing)"),
    (explorer.fsdag_index.StaleMap("inputs changed"), "stale (inputs changed; no stored record)"),
])
def test_cache_reader_reports_state_and_cause(repo, monkeypatch, error, expected):
    monkeypatch.setattr(explorer.symbol_map, "repo_folder", lambda name: repo)
    if isinstance(error, OSError):
        # The actual chunk reader wraps exceptions from urllib.
        wrapper = explorer.fsdag_index.chunk_store.CacheRefusal("failed to read")
        wrapper.__cause__ = error
        error = wrapper
    snapshot = explorer.read_cache(repo, Mock(side_effect=error))
    lines = explorer.inspector_lines("README.md", False, snapshot, snapshot, 80)
    assert lines[:2] == [f"gan-fsdag    {expected}", f"gan-symbols  {expected}"]
    assert explorer.Tree(repo).rows[-1][1] == "README.md"


def test_symbols_join_only_verified_file_bytes(repo, monkeypatch):
    path = "src/main.py"
    digest = explorer.fsdag_index.file_digest(repo / path)
    owner = {"root": str(repo), "format": explorer.symbol_map.FORMAT, "language": "python",
             "files_sha256": {path: digest, "deleted.py": digest}, "python_identity": {}}
    store = Mock()
    store.record.return_value = owner
    store.read.return_value = {name: {"sha256": digest, "symbols": [{"name": name}]}
                               for name in owner["files_sha256"]}
    monkeypatch.setattr(explorer.symbol_map, "STORE", store)
    monkeypatch.setattr(explorer.symbol_map, "python_identity", lambda root: {})
    monkeypatch.setattr(explorer.symbol_map, "source_paths", lambda root, language: [repo / path])
    snapshot = explorer.load_symbols(repo)
    assert snapshot.status == "stale" and snapshot.data == {path: [path]}
    (repo / path).write_text("def new(): pass", encoding="utf-8")
    snapshot = explorer.load_symbols(repo)
    assert snapshot.status == "stale" and snapshot.data == {}
    lines = explorer.inspector_lines(path, False, explorer.Snapshot(), snapshot, 100)
    assert lines[0] == "gan-fsdag    loading"
    assert lines[1].endswith("no stored record)")


def test_stale_graph_keeps_returned_record():
    reader = Mock()
    reader.read_file.return_value = {"cycle": True}
    graph = explorer.Snapshot("stale", reader, "inputs changed")
    lines = explorer.inspector_lines("README.md", False, graph, explorer.Snapshot(), 80)
    assert lines[0] == "gan-fsdag    stale (inputs changed)"
    assert "cycle  true" in lines


@pytest.mark.parametrize(("lanes", "expected"), [
    ({}, "Watcher idle"),
    ({"handoff": {"busy": True, "current_job": "index_docs"}}, "handoff | index_docs"),
    ({"research": {"busy": True, "current_job": "map_dependencies"},
      "handoff": {"busy": True, "current_job": "index_docs"}},
     "handoff | index_docs / research | map_dependencies"),
    ({"research": {"busy": True}}, "research | starting or finishing"),
    ({"research": {"busy": True, "current_job": " \r\n "}}, "research | starting or finishing"),
    ({"checks": {"busy": False, "held": "old watcher"},
      "claude": {"busy": False, "waiting_until": "later"}}, "checks | held / claude | waiting"),
    ({"checks": {"busy": True, "current_job": "verify_index", "held": "old watcher"},
      "claude": {"busy": True, "current_job": "review_index", "waiting_until": "later"}},
     "checks | verify_index (held) / claude | review_index (waiting)"),
    ({"overseer": None, "claude": {"busy": "false"}}, "claude | unknown / overseer | unknown"),
])
def test_status_heartbeat_activity(tmp_path, lanes, expected):
    path = tmp_path / "_alive.json"
    heartbeat_lanes = {name: {"busy": False} for name in explorer.LANES}
    heartbeat_lanes.update(lanes)
    path.write_text(json.dumps({"lanes": heartbeat_lanes}), encoding="utf-8")
    os.utime(path, (100, 100))
    assert explorer.watcher_status(path, now=105) == expected


def test_status_heartbeat_stale_and_unavailable(tmp_path):
    path = tmp_path / "_alive.json"
    path.write_text(json.dumps({"lanes": {"handoff": {"busy": True, "current_job": "index_docs"}}}),
                    encoding="utf-8")
    os.utime(path, (100, 100))
    assert explorer.watcher_status(path, now=105) == (
        "handoff | index_docs / research | unknown / checks | unknown / claude | unknown / overseer | unknown")
    assert explorer.watcher_status(path, now=131) == "Watcher stale"
    path.write_text("{}", encoding="utf-8")
    assert explorer.watcher_status(path, now=105) == "Watcher unavailable"
    assert explorer.watcher_status(tmp_path / "missing") == "Watcher unavailable"


class Screen(DummyOutput):
    columns = 99

    def get_size(self):
        return Size(rows=8, columns=self.columns)


async def until(predicate):
    async with asyncio.timeout(3):
        while not predicate():
            await asyncio.sleep(0.01)


def test_keyboard_navigation_filter_resize_and_quit(repo):
    async def scenario():
        with create_pipe_input() as pipe:
            screen = Screen()
            view = explorer.Explorer(repo, input=pipe, output=screen)
            app = view.app
            task = asyncio.create_task(app.run_async())
            await until(lambda: app.is_running and view.panes["tree"].count == 3)
            pipe.send_text("\x1b[B\r")  # Down, Enter.
            await until(lambda: view.tree.expanded)
            pipe.send_text("\x1b[C\x1b[B")  # Right into the folder, then Down to main.py.
            await until(lambda: view.tree.selected == "src/main.py")
            pipe.send_text("\r")
            await until(lambda: app.layout.current_control is view.panes["inspector"] and
                        view.panes["inspector"].count > 0)
            screen.columns = 100
            app.invalidate()
            await until(lambda: view.panes["tree"].count == 5 and len(app.layout.visible_windows) == 5)
            pipe.send_text("\t\x1b[H\x1b[6~")  # Tab, Home, PageDown.
            await until(lambda: view.active == "tree" and view.tree.selected == "README.md")
            pipe.send_text("\x1b[5~")  # PageUp.
            await until(lambda: view.tree.selected == "empty")
            pipe.send_text("\x1b[F")  # End.
            await until(lambda: view.tree.selected == "README.md")
            pipe.send_text("/deep/worker\r")
            await until(lambda: not view.editing and view.tree.rows and view.tree.rows[-1][1] == "src/deep/worker.py")
            pipe.send_text("\x1b")
            await until(lambda: not view.tree.query)
            pipe.send_text("q")
            await asyncio.wait_for(task, 3)

    asyncio.run(scenario())


@pytest.mark.parametrize("finish_read", [True, False])
def test_slow_cache_keeps_keys_live_and_allows_exit(repo, monkeypatch, finish_read):
    release = threading.Event()
    reading = threading.Event()
    monkeypatch.setattr(explorer.symbol_map, "repo_folder", lambda name: repo)
    monkeypatch.delenv("CACHE_TIMEOUT", raising=False)

    def slow_cache(root):
        assert explorer.symbol_map.cache_helper.CALL_TIMEOUT.get() == 30
        reading.set()
        assert release.wait(5)
        return explorer.Snapshot("fresh", {"README.md": ["example"]})

    monkeypatch.setattr(explorer, "load_symbols", slow_cache)
    monkeypatch.setattr(explorer, "load_graph", lambda root: explorer.Snapshot("missing"))

    async def scenario():
        with create_pipe_input() as pipe:
            view = explorer.Explorer(repo, input=pipe, output=Screen())
            task = asyncio.create_task(view.app.run_async(pre_run=view.start))
            await until(lambda: reading.is_set() and view.panes["tree"].count == 3)
            pipe.send_text("\x1b[F\r")
            await until(lambda: view.active == "inspector" and view.tree.selected == "README.md")
            assert view.inspect(60)[1] == "gan-symbols  loading"
            if finish_read:
                release.set()
                await until(lambda: view.symbols.status == "fresh")
                assert view.inspect(60)[1] == "gan-symbols  fresh"
                assert "  - example" in view.inspect(60)
            pipe.send_text("q")
            await asyncio.wait_for(task, 3)

    try:
        asyncio.run(scenario())
    finally:
        release.set()


def test_mouse_opt_in_click_and_wheel(repo):
    def event(kind, y, button=MouseButton.NONE):
        return MouseEvent(Point(x=0, y=y), kind, button, frozenset())

    with create_pipe_input() as pipe:
        view = explorer.Explorer(repo, input=pipe, output=Screen())
        tree = view.panes["tree"]
        tree.create_content(80, 2)
        click = event(MouseEventType.MOUSE_DOWN, 1, MouseButton.LEFT)
        assert tree.mouse_handler(click) is NotImplemented
        view.mouse = True
        tree.mouse_handler(click)
        assert view.tree.selected == "src" and view.tree.expanded
        tree.mouse_handler(event(MouseEventType.SCROLL_DOWN, 1))
        assert view.tree.selected == "README.md"
