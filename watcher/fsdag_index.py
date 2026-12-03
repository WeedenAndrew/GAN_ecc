"""Cache a repository's file dependency graph in gan-fsdag, owned by repo name.

Each file has links_out, links_in and unresolved_out with typed references and
source path:line locations (just the path when the extractor has no line).
File records include the global group and component IDs and the cycle flag.
Folder entries hold direct file summaries and the folder_views component
mapping. read_folder also returns the referenced global components and groups,
keyed by ID, including cross-folder members. The owner's chunk starts route
these lookups to the necessary digest-checked chunks.

Owner metadata records the extractor and DAG core SHA-256 values, the symbols
owner SHA-256, the disk input SHA-256, counts, cycles and the UTC build time.
"""
from argparse import ArgumentParser
from bisect import bisect_right
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

import chunk_manifest
import chunk_store
import fs_dag_views

WATCHER = Path(__file__).resolve().parent
ROOT = WATCHER.parent
DB_TOOLS = ROOT.parent / "custom_Database" / "tools"
sys.path.insert(0, str(ROOT / "harness"))
import fs_links  # noqa: E402
import symbol_map  # noqa: E402

# Andrew 2026-12-03: "replace the watcher window with an ascii redner of the current filesystem with opportunity to click into it to display the dictionary within in a legible way"
NAMESPACE = "gan-fsdag"
STORE = chunk_store.ChunkStore(symbol_map.cache_helper, NAMESPACE)
REPO = "GAN_ecc"
FORMAT = 1
CHUNK_BYTES = 256 * 1024
KINDS = ("import", "markdown_link", "script_call", "config_path")
LINK_SUFFIXES = {".md", ".cmd", ".bat", ".sh", ".toml", ".ps1", ".psm1"}
LINK_FIELDS = ("links_out", "links_in", "unresolved_out")


class MissingMap(ValueError):
    """The owner, indexed path or its required chunk is missing."""


class StaleMap(ValueError):
    """The graph was built from different inputs."""


class UnhealthyCache(RuntimeError):
    """The required cache health probe did not pass."""


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def file_digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def identities(root):
    symbols = symbol_map.cached_metadata(root.name)
    if not symbols:
        raise StaleMap("symbol index is missing or stale")
    files, links = fs_links.inventory(root)
    source_paths = {path.relative_to(root).as_posix()
                    for path in symbol_map.source_paths(root, symbols["language"])}
    expected = symbols["files_sha256"]
    if source_paths != expected.keys():
        raise StaleMap("symbol index source inventory differs from disk")
    observed = {path: file_digest(root / path) for path in source_paths}
    if observed != expected:
        raise StaleMap("symbol index source bytes differ from disk")
    for path in files:
        if path not in observed and Path(path).suffix.lower() in LINK_SUFFIXES:
            observed[path] = file_digest(root / path)
    return {
        "fs_links_sha256": file_digest(Path(fs_links.__file__)),
        "fs_dag_views_sha256": file_digest(Path(fs_dag_views.__file__)),
        "symbol_owner_sha256": digest(symbols),
        "disk_sha256": digest([files, links, observed]),
    }


def build_items(report):
    """Build graph records and counts from one fs_links extraction."""
    edges = report["edges"]
    resolved = [(edge["source"], edge["target"]) for edge in edges if edge["target"] is not None]
    # folder_views calls dependency_order and returns its dependency-first groups.
    views = fs_dag_views.folder_views(report["files"], resolved)
    groups, components = views["groups"], views["components"]
    component_ids = {group: component for component, group_ids in enumerate(components)
                     for group in group_ids}
    files = {}
    for group, members in enumerate(groups):
        for path in members:
            files[path] = {"path": path, "group": group, "cycle": len(members) > 1,
                           "component": component_ids[group], **{name: [] for name in LINK_FIELDS}}

    counts = {kind: {"resolved": 0, "unresolved": 0} for kind in KINDS}
    for edge in edges:
        source, target, kind = edge["source"], edge["target"], edge["kind"]
        location = f"{source}:{edge['line']}" if edge["line"] is not None else source
        link = {"kind": kind, "location": location}
        if target is None:
            files[source]["unresolved_out"].append({**link, "raw": edge["raw"], "reason": edge["reason"]})
            counts[kind]["unresolved"] += 1
        else:
            files[source]["links_out"].append({**link, "target": target})
            files[target]["links_in"].append({**link, "source": source})
            counts[kind]["resolved"] += 1

    items = {f"file/{path}": value for path, value in files.items()}
    for folder, paths in views["folders"].items():
        summaries = []
        for path in sorted(paths):
            row = files[path]
            summaries.append({key: len(value) if key in LINK_FIELDS else value
                              for key, value in row.items()})
        items[f"folder/{folder}"] = {"files": summaries, "components": paths}
    items.update({f"group/{i}": members for i, members in enumerate(groups)})
    items.update({f"component/{i}": members for i, members in enumerate(components)})
    metrics = {
        "file_count": len(files),
        "group_count": len(groups),
        "component_count": len(components),
        "folder_count": len(views["folders"]),
        "link_counts": counts,
        "cycles": [members for members in groups if len(members) > 1],
    }
    return items, metrics


def ping_cache():
    executable = DB_TOOLS / ".venv-nitric" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    try:
        result = subprocess.run([str(executable), str(DB_TOOLS / "cache_helper.py"), "ping"],
                                stdout=subprocess.DEVNULL, timeout=5)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise UnhealthyCache("cache unhealthy") from error
    if result.returncode != 0:
        raise UnhealthyCache("cache unhealthy")


def publish(repo, items, metadata):
    try:
        STORE.publish(repo, items, CHUNK_BYTES, metadata)
    except chunk_store.CacheRefusal as error:
        write_failure = str(error).startswith(("REFUSED: cache PUT ", "REFUSED: cache DELETE "))
        if not write_failure or not isinstance(error.__cause__, TimeoutError):
            raise
        time.sleep(60)
        ping_cache()
        STORE.publish(repo, items, CHUNK_BYTES, metadata)


def refresh(repo):
    root = symbol_map.repo_folder(repo)
    with symbol_map.cache_timeout():
        before = identities(root)
        items, metrics = build_items(fs_links.extract(root))
        manifest, chunks = chunk_manifest.pack(items, CHUNK_BYTES)
        starts = [next(iter(json.loads(body))) for body in chunks.values()]
        metadata = {"format": FORMAT, "root": str(root), "identities": before,
                    "built_at": datetime.now(timezone.utc).isoformat(), "chunk_starts": starts, **metrics}
        if before != identities(root):
            raise StaleMap("graph inputs changed during extraction")
        ping_cache()
        publish(repo, items, metadata)
        owner = {**metadata, chunk_store.MANIFEST_FIELD: manifest}
        sizes = [STORE._put_body(repo + chunk_store.CHUNK_PATH + key, chunk_store.encode_json_value(body))[2]
                 for key, body in chunks.items()]
        return {**metrics, "chunk_count": len(chunks), "largest_chunk_body": max(sizes, default=0),
                "owner_body": STORE._put_body(repo, owner)[2]}


class Reader:
    """Read a current owner and fetch only chunks addressed by the requested keys."""

    def __init__(self, repo=REPO):
        root = symbol_map.repo_folder(repo)
        self.repo = repo
        self.record = STORE.record(repo)
        if self.record is None:
            raise MissingMap("dependency map is missing")
        if (self.record.get("format") != FORMAT or self.record.get("root") != str(root)
                or self.record.get("identities") != identities(root)):
            raise StaleMap("dependency map inputs changed")
        self.manifest = STORE.manifest(repo, self.record)
        self.starts = self.record["chunk_starts"]
        if (len(self.starts) != len(self.manifest["chunks"])
                or any(not isinstance(key, str) for key in self.starts)
                or self.starts != sorted(set(self.starts))):
            raise ValueError("invalid dependency map chunk routing")
        self.items = {}
        self.loaded = set()

    def read_items(self, keys):
        indices = {bisect_right(self.starts, key) - 1 for key in keys} - self.loaded - {-1}
        if indices:
            subset = {**self.manifest, "chunks": [self.manifest["chunks"][i] for i in sorted(indices)]}
            try:
                self.items.update(STORE.read(self.repo, {chunk_store.MANIFEST_FIELD: subset}))
            except chunk_store.CacheRefusal as error:
                if str(error.__cause__) == "a listed chunk is missing":
                    raise MissingMap("dependency map chunk is missing") from error
                raise
            self.loaded.update(indices)
        if any(key not in self.items for key in keys):
            raise MissingMap("path or graph entry is absent from the dependency map")
        return [self.items[key] for key in keys]

    def read_file(self, path):
        return self.read_items([f"file/{path}"])[0]

    def folder_entry(self, folder):
        return self.read_items([f"folder/{folder}"])[0]

    def read_folder(self, folder):
        paths = self.folder_entry(folder)["components"]
        components = sorted(set(paths.values()))
        members = self.read_items([f"component/{i}" for i in components])
        groups = sorted({group for component in members for group in component})
        return {"groups": dict(zip(groups, self.read_items([f"group/{i}" for i in groups]))),
                "components": dict(zip(components, members)), "folders": {folder: paths}}


def main(argv=None):
    parser = ArgumentParser(description="Refresh the cached file dependency map.")
    parser.add_argument("--validate", action="store_true", help="Validate the repo filter without cache access.")
    parser.add_argument("repo", help="repository folder name")
    args = parser.parse_args(argv)
    try:
        if args.validate:
            symbol_map.repo_folder(args.repo)
        else:
            started = time.monotonic()
            result = refresh(args.repo)
            print(json.dumps({"repo": args.repo, **result, "elapsed_seconds": round(time.monotonic() - started, 3)}))
    except UnhealthyCache:
        print("PART RESULT: STOPPED — cache unhealthy", file=sys.stderr)
        return 2
    except (OSError, ValueError, fs_links.SymbolIndexUnavailable, subprocess.SubprocessError) as error:
        print(str(error), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
