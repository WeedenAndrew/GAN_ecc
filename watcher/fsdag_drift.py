"""Compare the repository's file dependencies using disk snapshots."""

import ast
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath
import sys

import fs_dag_views

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "harness"))
import fs_links
from adapters.python.index import Index
from adapters.python.import_resolver import Resolver
from adapters.python.profile_inputs import Inventory, local_path_updates


MAX_ITEMS = 50
MISSING = {"missing", "case_collision"}
RUN_FOLDERS = {"run", "runs"}
ORPHAN_FOLDERS = {"test", "tests", "__tests__", "integration_test"} | RUN_FOLDERS


def disk_imports(root, paths):
    if (root / "pubspec.yaml").is_file():
        return "dart", fs_links.symbol_map.dart_map(root, {})["files"], set()

    candidates = [root / name for name in sorted(paths.files)
                  if name.endswith(".py") and not in_run_folder(name)]
    inventory = Inventory(root, candidates)
    trees = {path.relative_to(root).as_posix(): ast.parse(path.read_bytes(), filename=str(path))
             for path in inventory.indexed(candidates)}
    rows = {name: {"edges": [], "path_updates": local_path_updates(root, name, tree)}
            for name, tree in trees.items()}
    Resolver(Index(root, trees=trees), inventory, rows).resolve()
    return "python", rows, {name for name in trees if inventory.is_test(name)}


def in_run_folder(name):
    return not RUN_FOLDERS.isdisjoint(PurePosixPath(name.lower()).parts[:-1])


def orphan_candidate(name):
    path = PurePosixPath(name.lower())
    return (ORPHAN_FOLDERS.isdisjoint(path.parts[:-1])
            and path.name != "conftest.py"
            and not path.stem.startswith("test_")
            and not path.stem.endswith(("_test", ".test", ".spec")))


# Andrew 2026-12-03 12:03 PM: "implement B2 and B3 as a dry run and gurantee A4 as a finalized check"
def snapshot(repo) -> dict:
    """Capture files and references without reading or publishing a cache namespace."""
    root = Path(repo).resolve(strict=True)
    if not root.is_dir():
        raise NotADirectoryError(root)
    files, links = fs_links.inventory(root)
    paths = fs_links.Paths(root, files, links)
    language, rows, tests = disk_imports(root, paths)
    edges = list(fs_links.import_edges(paths, {"files": rows, "language": language}))
    powershell = []
    for source in files:
        suffix = PurePosixPath(source).suffix.lower()
        if suffix in {".ps1", ".psm1"}:
            powershell.append(source)
        elif suffix in {".md", ".toml", ".cmd", ".bat", ".sh"}:
            content = (root / source).read_text(encoding="utf-8-sig", errors="replace")
            if suffix == ".md":
                edges.extend(fs_links.markdown_edges(paths, source, content))
            elif suffix == ".toml":
                edges.extend(fs_links.config_edges(paths, source, content))
            else:
                edges.extend(fs_links.script_edges(paths, source, content, batch=suffix != ".sh"))
    edges.extend(fs_links.powershell_edges(paths, powershell))
    edges.sort(key=lambda edge: (edge["source"], edge["line"] or 0, edge["kind"], edge["raw"]))

    resolved = [edge for edge in edges if edge["target"] is not None]
    pairs = [(edge["source"], edge["target"]) for edge in resolved]
    # A fragment-only Markdown link is navigation within the file.
    self_cycles = {edge["source"] for edge in resolved if edge["source"] == edge["target"]
                   and not (edge["kind"] == "markdown_link" and edge["raw"].startswith("#"))}
    groups = fs_dag_views.dependency_order(files, pairs)
    incoming = {target for _, target in pairs}
    outgoing = {source for source, _ in pairs}
    unlinked = {name for name in files if name not in incoming and name not in tests
                and orphan_candidate(name)}
    references = [{key: edge[key] for key in ("source", "line", "kind", "raw", "target", "reason")}
                  for edge in edges]
    return {"files": files, "references": references,
            "cycles": sorted(group for group in groups if len(group) > 1 or group[0] in self_cycles),
            "isolated": sorted(unlinked - outgoing), "no_incoming": sorted(unlinked)}


def reference_groups(snapshot):
    groups = defaultdict(lambda: defaultdict(list))
    for edge in snapshot["references"]:
        key = (edge["source"], edge["kind"], edge["raw"])
        reason = edge["reason"]
        if edge["target"] is not None:
            state = "resolved"
        else:
            state = "missing" if reason in MISSING else "unresolved"
        groups[key][state].append(edge["line"] or 0)
    return groups


def added_lines(before, after):
    """Match exact lines first, then absorb shifts of the same reference."""
    count = len(after) - len(before)
    if count <= 0:
        return []
    unmatched = sorted((Counter(after) - Counter(before)).elements())
    return unmatched[:count]


def broken_changes(before, after):
    old, current = reference_groups(before), reference_groups(after)
    new, fixed = [], []
    for key in old.keys() | current.keys():
        source, kind, raw = key
        previous, latest = old[key], current[key]
        loss = len(previous["resolved"]) - len(latest["resolved"])
        for result, left, right, lost in ((new, previous, latest, loss),
                                          (fixed, latest, previous, -loss)):
            lines = added_lines(left["missing"], right["missing"])
            # Other unresolved references need evidence of a local target in the
            # opposite snapshot. A bare unresolved import may be an installed package.
            if lost > 0:
                lines += added_lines(left["unresolved"], right["unresolved"])[:lost]
            result.extend((source, line, kind, raw) for line in lines)
    return new, fixed


def capped(items):
    return {"total": len(items), "items": items[:MAX_ITEMS]}


def broken_items(items):
    return capped([{"location": f"{source}:{line}" if line else source, "kind": kind, "raw": raw}
                   for source, line, kind, raw in sorted(items)])


def diff(before, after) -> dict:
    """Return six ordered lists with uncapped totals and up to 50 items each."""
    new_broken, fixed_broken = broken_changes(before, after)
    old_cycles = {tuple(files) for files in before["cycles"]}
    current_cycles = {tuple(files) for files in after["cycles"]}
    old_files, current_files = set(before["files"]), set(after["files"])
    old_isolated, current_isolated = set(before["isolated"]), set(after["isolated"])
    new_orphans = (current_isolated - old_isolated) | (set(after["no_incoming"]) - old_files)
    fixed_orphans = (old_isolated - current_isolated) & current_files
    return {
        "new": {"broken": broken_items(new_broken),
                "cycles": capped([list(files) for files in sorted(current_cycles - old_cycles)]),
                "orphans": capped(sorted(new_orphans))},
        "fixed": {"broken": broken_items(fixed_broken),
                  "cycles": capped([list(files) for files in sorted(old_cycles - current_cycles)]),
                  "orphans": capped(sorted(fixed_orphans))},
    }
