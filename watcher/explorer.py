"""Keyboard-first disk tree and read-only watcher metadata inspector."""

import argparse
import asyncio
from concurrent.futures import Future
from dataclasses import dataclass
import json
import os
from pathlib import Path
import threading
import time
from urllib.error import HTTPError, URLError

from prompt_toolkit.application import Application
from prompt_toolkit.filters import Condition
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import ConditionalContainer, DynamicContainer, HSplit, Layout, VSplit, Window
from prompt_toolkit.layout.controls import FormattedTextControl, UIContent, UIControl
from prompt_toolkit.mouse_events import MouseButton, MouseEventType
from prompt_toolkit.output import create_output
from prompt_toolkit.styles import Style
from prompt_toolkit.widgets import TextArea

import fsdag_index
import fsdag_roots
from fsdag_index import fs_links, symbol_map
from tree_render import format_dict, tree_rows


# Andrew 2026-12-03: "replace the watcher window with an ascii redner of the current filesystem with opportunity to click into it to display the dictionary within in a legible way"
ROOT = Path(__file__).resolve().parents[1]
LANES = ("handoff", "research", "checks", "claude", "overseer")
STATUS_INTERVAL = 5
CACHE_INTERVAL = 60


def scan_folder(root, folder):
    entries = {}
    with os.scandir(root / folder) as children:
        for child in children:
            path = f"{folder}/{child.name}" if folder else child.name
            if any(char in child.name for char in ("\\", ":")):
                continue
            directory = child.is_dir(follow_symlinks=False)
            if (fs_links.excluded(path, directory) or child.is_symlink() or
                    (directory and Path(child.path).is_junction())):
                continue
            if directory or child.is_file(follow_symlinks=False):
                entries.setdefault(path.casefold(), (path, directory))
    return dict(entries.values())


def scan_tree(root, opened=None):
    """Scan reachable open branches, or all branches for an explicit search."""
    entries, errors = {}, {}
    pending = [""]
    while pending:
        folder = pending.pop()
        try:
            children = scan_folder(root, folder)
        except OSError as error:
            errors[folder] = error.strerror or type(error).__name__
            continue
        entries.update(children)
        pending.extend(path for path, directory in children.items()
                       if directory and (opened is None or path in opened))
    return entries, errors


def rows_for(entries, opened, query="", collapsed=()):
    if query:
        matches = {path for path in entries if query.casefold() in path.casefold()}
        ancestors = set()
        for path in matches:
            parent = path.rpartition("/")[0]
            while parent and parent not in ancestors:
                ancestors.add(parent)
                parent = parent.rpartition("/")[0]
        entries = {path: entries[path] for path in matches | ancestors}
        opened = (opened | ancestors) - set(collapsed)

    # tree_rows infers folders from leaves. A hidden synthetic leaf represents
    # each empty or unscanned folder. Its colon-free name cannot clash there.
    parents = {path.rpartition("/")[0] for path in entries}
    placeholders = {f"{path}/.explorer_empty" for path, directory in entries.items()
                    if directory and path not in parents}
    leaves = [path for path, directory in entries.items() if not directory]
    return [row for row in tree_rows(leaves + list(placeholders), list(opened))
            if row[1] not in placeholders]


def viewport(top, target, height, count):
    return max(0, min(max(0, count - height), target, max(top, target - height + 1)))


class Tree:
    def __init__(self, root):
        self.root = root
        self.opened = set()
        self.collapsed = set()
        self.query = ""
        self.search = None
        self.entries, self.errors = scan_tree(root, self.opened)
        self.rows = []
        self.index = self.top = 0
        self.rebuild()

    @property
    def selected(self):
        return self.rows[self.index][1] if self.rows else ""

    @property
    def is_directory(self):
        return not self.selected or self.visible_entries.get(self.selected, False)

    @property
    def visible_entries(self):
        return self.search[0] if self.query and self.search is not None else self.entries

    @property
    def expanded(self):
        return self.is_directory and bool(self.rows) and self.rows[self.index][0].lstrip(" |").startswith("+-- [-] ")

    def rebuild(self):
        selected = self.selected
        self.rows = rows_for(self.visible_entries, self.opened, self.query, self.collapsed)
        indices = {node: index for index, (_, node) in enumerate(self.rows)}
        while selected and selected not in indices:
            selected = selected.rpartition("/")[0]
        self.index = indices.get(selected, 0)

    def move(self, index):
        self.index = max(0, min(index, len(self.rows) - 1))

    def toggle(self):
        node = self.selected
        if not node or not self.is_directory:
            return False
        if self.expanded:
            self.opened.discard(node)
            if self.query:
                self.collapsed.add(node)
        else:
            self.opened.add(node)
            self.collapsed.discard(node)
        if not self.query:
            self.entries, self.errors = scan_tree(self.root, self.opened)
        self.rebuild()
        return True


@dataclass
class Snapshot:
    status: str = "loading"
    data: object = None
    reason: str = ""


# Andrew 2026-12-03: "I want it to be able to host the map at whatever codebase or structure I point it at"
def load_graph(root, root_id=fsdag_roots.DEFAULT):
    if fsdag_roots.resolve(root_id) != root:
        raise fsdag_index.MissingMap("repository outside cache coverage")
    reader = fsdag_index.Reader(root_id)
    # Read every manifest chunk once. Inspector navigation stays local.
    reader.read_items(reader.starts)
    return Snapshot("fresh", reader)


def load_symbols(root, root_id=None):
    repo = fsdag_roots.folder_name(root_id) if root_id else root.name
    owner = symbol_map.STORE.record(repo)
    if owner is None:
        return Snapshot("missing")
    language = owner.get("language")
    if (owner.get("format") != symbol_map.FORMAT or not symbol_map.same_root(owner.get("root"), root) or
            language not in ("python", "dart") or (language == "python" and
            owner.get("python_identity") != symbol_map.python_identity(root))):
        return Snapshot("stale", reason="symbol index format, root, or adapter identity changed")
    hashes = {path.relative_to(root).as_posix(): fsdag_index.file_digest(path)
              for path in symbol_map.source_paths(root, language)}
    expected = owner["files_sha256"]
    files = symbol_map.STORE.read(repo, owner)
    names = {path: [symbol["name"] for symbol in row["symbols"]]
             for path, row in files.items() if hashes.get(path) == row["sha256"] == expected.get(path)}
    if hashes != expected or names.keys() != expected.keys():
        return Snapshot("stale", names, "symbol index inventory or file digests changed")
    return Snapshot("fresh", names)


def cache_failure(error):
    if isinstance(error, fsdag_index.chunk_store.CacheRefusal) and error.__cause__ is not None:
        error = error.__cause__
    if isinstance(error, HTTPError):
        return Snapshot("cache unavailable", reason=f"HTTP {error.code}")
    if isinstance(error, URLError):
        error = error.reason
    if isinstance(error, TimeoutError):
        return Snapshot("cache unavailable", reason="timeout")
    if isinstance(error, ConnectionRefusedError):
        return Snapshot("cache unavailable", reason="connection refused")
    if isinstance(error, ValueError) and str(error) == "a listed chunk is missing":
        return Snapshot("missing", reason="listed chunk is missing")
    return Snapshot("cache unavailable", reason=type(error).__name__)


# Andrew 2026-12-03: "replace the watcher window with an ascii redner of the current filesystem with opportunity to click into it to display the dictionary within in a legible way"
def read_cache(root, loader, root_id=None):
    try:
        covered = fsdag_roots.resolve(root_id) if root_id else symbol_map.repo_folder(root.name)
        if covered != root:
            return Snapshot("missing", reason="repository outside cache coverage")
    except ValueError:
        return Snapshot("missing", reason="repository outside cache coverage")
    try:
        with symbol_map.cache_timeout():
            return loader(root, root_id) if root_id else loader(root)
    except fsdag_index.MissingMap as error:
        return Snapshot("missing", reason=str(error))
    except fsdag_index.StaleMap as error:
        return Snapshot("stale", reason=str(error))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        return cache_failure(error)


def map_header(snapshot, has_record):
    details = [snapshot.reason] if snapshot.reason else []
    if snapshot.status == "stale" and not has_record:
        details.append("no stored record")
    return f"{snapshot.status} ({'; '.join(details)})" if details else snapshot.status


def inspector_lines(path, directory, graph, symbols, width, disk_error=None):
    record = {"path": path or ".", "type": "folder" if directory else "file"}
    width = max(20, width)
    graph_record = False
    if graph.data is not None:
        try:
            if directory:
                entry = graph.data.folder_entry(path)
                view = graph.data.read_folder(path)
                record.update(files=entry["files"], folders=view["folders"],
                              groups={str(key): value for key, value in view["groups"].items()},
                              components={str(key): value for key, value in view["components"].items()})
            else:
                record.update(graph.data.read_file(path))
            graph_record = True
        except fsdag_index.MissingMap:
            if graph.status != "stale":
                graph = Snapshot("missing", reason="path not indexed")
        except (ValueError, KeyError, TypeError, AttributeError):
            graph = Snapshot("cache unavailable", reason="invalid record")
    symbol_record = not directory and symbols.data is not None and path in symbols.data
    if symbol_record:
        record["symbols"] = symbols.data[path]
    if disk_error:
        record["disk error"] = disk_error
    try:
        details = format_dict(record, width)
    except ValueError:
        graph = Snapshot("cache unavailable", reason="invalid record")
        details = format_dict({"path": path or "."}, width)
    return [*format_dict({"gan-fsdag": map_header(graph, graph_record),
                         "gan-symbols": map_header(symbols, symbol_record)}, width),
            "", *details]


def watcher_status(path, now=None):
    try:
        with path.open(encoding="utf-8") as stream:
            age = (time.time() if now is None else now) - os.fstat(stream.fileno()).st_mtime
            if age > 30:
                return "Watcher stale"
            lanes = json.load(stream)["lanes"]
        states = []
        for name in LANES:
            lane = lanes.get(name)
            if not isinstance(lane, dict) or not isinstance(lane.get("busy"), bool):
                states.append(f"{name} | unknown")
                continue

            status = None
            if lane.get("held"):
                status = "held"
            elif lane.get("waiting_until"):
                status = "waiting"

            if lane["busy"]:
                job = lane.get("current_job")
                job = " ".join(job.split()) if isinstance(job, str) else ""
                activity = f"{name} | {job or 'starting or finishing'}"
                if status:
                    activity += f" ({status})"
                states.append(activity)
            elif status:
                states.append(f"{name} | {status}")
        return " / ".join(states) if states else "Watcher idle"
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return "Watcher unavailable"


def pane_layout(width, active):
    return ("tree", "inspector") if width >= 100 else (active,)


def background_call(function, *args):
    """Bound the app's wait without making console exit wait for network I/O."""
    future = Future()

    def run():
        if not future.set_running_or_notify_cancel():
            return
        try:
            result = function(*args)
        except Exception as error:
            future.set_exception(error)
        else:
            future.set_result(result)

    threading.Thread(target=run, daemon=True).start()
    return asyncio.wrap_future(future)


class Pane(UIControl):
    def __init__(self, explorer, name):
        self.explorer = explorer
        self.name = name
        self.height = 1
        self.count = 0

    def is_focusable(self):
        return True

    def create_content(self, width, height):
        self.height = max(1, height)
        explorer = self.explorer
        tree = explorer.tree
        if self.name == "tree":
            self.count = len(tree.rows)
            tree.top = viewport(tree.top, tree.index, self.height, self.count)
            lines = [("class:selected" if index == tree.index else "", line)
                     for index, (line, _) in enumerate(tree.rows[tree.top:tree.top + height], tree.top)]
            if not lines:
                lines = [("", "No matches" if tree.query else "No entries")]
        else:
            all_lines = explorer.inspect(width)
            self.count = len(all_lines)
            explorer.inspector_top = min(explorer.inspector_top, max(0, self.count - self.height))
            lines = [("", line) for line in all_lines[explorer.inspector_top:explorer.inspector_top + height]]
        return UIContent(get_line=lambda index: [lines[index]], line_count=len(lines), show_cursor=False)

    def mouse_handler(self, event):
        if not self.explorer.mouse:
            return NotImplemented
        if event.event_type in (MouseEventType.SCROLL_UP, MouseEventType.SCROLL_DOWN):
            self.explorer.focus(self.name)
            self.explorer.move(-3 if event.event_type == MouseEventType.SCROLL_UP else 3)
        elif event.event_type == MouseEventType.MOUSE_DOWN and event.button == MouseButton.LEFT:
            self.explorer.focus(self.name)
            if self.name == "tree" and event.position.y < self.count - self.explorer.tree.top:
                self.explorer.tree.move(self.explorer.tree.top + event.position.y)
                self.explorer.enter()
        else:
            return NotImplemented


class Explorer:
    def __init__(self, root, mouse=False, input=None, output=None, *, root_id=None):
        self.root_id = root_id
        output = create_output() if output is None else output
        self.tree = Tree(root)
        self.mouse = mouse
        self.active = "tree"
        self.graph = Snapshot()
        self.symbols = Snapshot()
        self.status = "Watcher loading"
        self.inspector_top = 0
        self.inspector_cache = None
        self.search_task = None
        self.panes = {name: Pane(self, name) for name in ("tree", "inspector")}
        windows = {name: Window(pane, style="class:pane") for name, pane in self.panes.items()}
        wide = VSplit([windows["tree"], Window(width=1, char="|"), windows["inspector"]])
        self.editing = False
        self.filter = TextArea(height=1, prompt="/ ", multiline=False)
        self.filter.buffer.on_text_changed += self.filter_changed
        def visible_body():
            panes = pane_layout(output.get_size().columns, self.active)
            return wide if len(panes) == 2 else windows[panes[0]]

        body = DynamicContainer(visible_body)
        title = Window(FormattedTextControl(self.title), height=1, style="class:title")
        footer = Window(FormattedTextControl(lambda: self.status), height=1)
        layout = Layout(HSplit([title, body, ConditionalContainer(self.filter, Condition(lambda: self.editing)),
                                footer]), focused_element=windows["tree"])
        self.app = Application(layout=layout, key_bindings=self.bindings(), full_screen=True,
                               mouse_support=mouse, input=input, output=output,
                               style=Style.from_dict({"selected": "reverse", "title": "bold"}),
                               min_redraw_interval=0.03)

    def title(self):
        text = f"[{self.active}] {self.tree.selected or '.'}"
        if self.tree.errors:
            text += " | disk read error"
        if self.tree.query:
            text += f" | /{self.tree.query}"
        if self.search_task is not None and not self.search_task.done():
            text += " | searching..."
        return text

    def inspect(self, width):
        path = self.tree.selected
        directory = self.tree.is_directory
        errors = self.tree.search[1] if self.tree.query and self.tree.search is not None else self.tree.errors
        error = errors.get(path)
        key = (path, directory, width, id(self.graph), id(self.symbols), error)
        if self.inspector_cache is None or self.inspector_cache[0] != key:
            self.inspector_cache = (key, inspector_lines(path, directory, self.graph, self.symbols, width, error))
        return self.inspector_cache[1]

    def focus(self, name):
        self.editing = False
        self.active = name
        self.app.layout.focus(self.panes[name])

    def move(self, step, absolute=False):
        pane = self.panes[self.active]
        if self.active == "tree":
            self.tree.move(step if absolute else self.tree.index + step)
            self.inspector_top = 0
        else:
            target = step if absolute else self.inspector_top + step
            self.inspector_top = max(0, min(target, pane.count - pane.height))

    def enter(self):
        self.inspector_top = 0
        if not self.tree.toggle() and self.tree.selected:
            self.focus("inspector")

    def filter_changed(self, buffer):
        self.tree.query = buffer.text
        self.tree.collapsed.clear()
        self.tree.rebuild()
        self.inspector_top = 0

    async def search_disk(self):
        self.tree.search = await background_call(scan_tree, self.tree.root)
        if self.tree.query:
            self.tree.rebuild()
            self.inspector_top = 0
        # The task is still running during this callback.
        self.search_task = None
        self.app.invalidate()

    def bindings(self):
        keys = KeyBindings()
        browsing = Condition(lambda: not self.editing)

        @keys.add("q", filter=browsing)
        @keys.add("c-c")
        def quit_app(event):
            event.app.exit()

        @keys.add("tab")
        def switch(event):
            self.focus("inspector" if self.active == "tree" else "tree")

        @keys.add("/", filter=browsing)
        def search(event):
            self.active = "tree"
            self.editing = True
            self.app.layout.focus(self.filter)
            if self.search_task is None:
                self.search_task = self.app.create_background_task(self.search_disk())

        @keys.add("escape", eager=True)
        def clear(event):
            if self.editing or self.tree.query:
                self.filter.buffer.text = ""
                self.focus("tree")

        @keys.add("enter", eager=True)
        def enter(event):
            if self.editing:
                self.focus("tree")
            elif self.active == "tree":
                self.enter()

        @keys.add("up", filter=browsing)
        @keys.add("down", filter=browsing)
        @keys.add("pageup", filter=browsing)
        @keys.add("pagedown", filter=browsing)
        @keys.add("home", filter=browsing)
        @keys.add("end", filter=browsing)
        def navigate(event):
            key = event.key_sequence[0].key.value
            pane = self.panes[self.active]
            step = {"up": -1, "down": 1, "pageup": -pane.height, "pagedown": pane.height,
                    "home": 0, "end": pane.count}
            self.move(step[key], absolute=key in ("home", "end"))

        @keys.add("left", filter=browsing)
        def parent(event):
            if self.active == "tree":
                path = self.tree.selected.rpartition("/")[0]
                if path:
                    self.tree.move(next(index for index, (_, node) in enumerate(self.tree.rows) if node == path))
                    self.inspector_top = 0

        @keys.add("right", filter=browsing)
        def open_node(event):
            if self.active == "tree" and self.tree.rows:
                if self.tree.expanded:
                    index = self.tree.index + 1
                    if index < len(self.tree.rows) and self.tree.rows[index][1].startswith(self.tree.selected + "/"):
                        self.move(1)
                else:
                    self.enter()

        return keys

    async def refresh_status(self):
        path = ROOT / "watcher" / "state" / "_alive.json"
        while True:
            status = watcher_status(path)
            if status != self.status:
                self.status = status
                self.app.invalidate()
            await asyncio.sleep(STATUS_INTERVAL)

    async def refresh_disk(self):
        while True:
            await asyncio.sleep(STATUS_INTERVAL)
            if self.tree.query:
                continue
            opened = set(self.tree.opened)
            entries, errors = await background_call(scan_tree, self.tree.root, opened)
            if opened == self.tree.opened and (entries, errors) != (self.tree.entries, self.tree.errors):
                selected = self.tree.selected
                self.tree.entries, self.tree.errors = entries, errors
                self.tree.rebuild()
                if selected != self.tree.selected:
                    self.inspector_top = 0
                self.app.invalidate()

    async def refresh_cache(self, field, loader):
        while True:
            # Each HTTP request has a timeout. A full snapshot needs several
            # requests, and the application can exit while its daemon reads.
            snapshot = await background_call(read_cache, self.tree.root, loader, self.root_id)
            if getattr(self, field) != snapshot:
                setattr(self, field, snapshot)
                self.app.invalidate()
            await asyncio.sleep(CACHE_INTERVAL)

    def start(self):
        for task in (self.refresh_status(), self.refresh_disk(), self.refresh_cache("graph", load_graph),
                     self.refresh_cache("symbols", load_symbols)):
            self.app.create_background_task(task)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo_root", type=Path, nargs="?")
    parser.add_argument("--root", help="show the disk tree and map for this allowed root ID")
    parser.add_argument("--mouse", action="store_true", help="Enable click and wheel input.")
    args = parser.parse_args(argv)
    if args.root is not None and args.repo_root is not None:
        parser.error("choose --root or a disk directory")
    try:
        root = fsdag_roots.resolve(args.root) if args.root is not None else (args.repo_root or ROOT).resolve()
    except (OSError, ValueError) as error:
        parser.error(str(error))
    if not root.is_dir():
        parser.error(f"directory not found: {root}")
    explorer = Explorer(root, mouse=args.mouse, root_id=args.root)
    explorer.app.run(pre_run=explorer.start)


if __name__ == "__main__":
    main()
