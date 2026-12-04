"""Cache a repository's file dependency graph in gan-fsdag, owned by root ID.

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
import re
from pathlib import Path
import subprocess
import sys
import time
from uuid import uuid4

import chunk_manifest
import chunk_store
import fs_dag_views
import fsdag_roots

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
FORMAT = 2
LEGACY_EXTRACTOR = "9d67bed11046c3226a2c4b1e835034bcf0fc071d10338ea335dfdf5bdf86b6f4"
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


def root_id_for(value):
    return fsdag_roots.DEFAULT if value == REPO else value


def owner_key(root_id):
    return f"{root_id}/v{FORMAT}"


def identities(root, root_id, *, legacy=False):
    repo = fsdag_roots.folder_name(root_id)
    symbols = None
    if not (root / "pubspec.yaml").is_file():
        symbols = symbol_map.cached_metadata(repo, root)
    if symbols is None and root_id == fsdag_roots.DEFAULT:
        raise StaleMap("symbol index is missing or stale")
    files, links = fs_links.inventory(root)
    observed = {}
    if symbols is not None:
        source_paths = {path.relative_to(root).as_posix() for path in
                        symbol_map.source_paths(root, symbols["language"], reject_links=False)}
        expected = symbols["files_sha256"]
        if source_paths != expected.keys():
            raise StaleMap("symbol index source inventory differs from disk")
        observed = {path: file_digest(root / path) for path in source_paths}
        if observed != expected:
            raise StaleMap("symbol index source bytes differ from disk")
    for path in files:
        if path not in observed and Path(path).suffix.lower() in LINK_SUFFIXES:
            observed[path] = file_digest(root / path)
    values = {
        "fs_links_sha256": LEGACY_EXTRACTOR if legacy else file_digest(Path(fs_links.__file__)),
        "fs_dag_views_sha256": file_digest(Path(fs_dag_views.__file__)),
        # Andrew 2026-12-03: "move forward with A". The cache rejects null
        # values, including in the identities of roots without a symbol snapshot.
        "symbol_owner_sha256": digest(symbols) if symbols is not None else "",
        "disk_sha256": digest([files, links, observed]),
    }
    if not legacy:
        values["root_policy_sha256"] = digest([file_digest(Path(fsdag_roots.__file__)), fsdag_roots.CONFIG])
    return values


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


def publish(owner, generation, items, metadata):
    try:
        return STORE.publish(owner, items, CHUNK_BYTES, metadata, generation=generation)
    except chunk_store.CacheRefusal as error:
        write_failure = str(error).startswith(("REFUSED: cache PUT ", "REFUSED: cache DELETE "))
        if not write_failure or not isinstance(error.__cause__, TimeoutError):
            raise
        time.sleep(60)
        ping_cache()
        return STORE.publish(owner, items, CHUNK_BYTES, metadata, generation=generation)


# Andrew 2026-12-03: "all 3 will have access". Only locks for the same root
# contend, including when refreshes come from separate watcher processes.
def refresh(root_id=fsdag_roots.DEFAULT):
    root_id = root_id_for(root_id)
    root = fsdag_roots.resolve(root_id)
    repo = fsdag_roots.folder_name(root_id)
    owner = owner_key(root_id)
    with chunk_store.publication_lock(NAMESPACE, root_id), symbol_map.cache_timeout():
        ping_cache()
        before = identities(root, root_id)
        snapshot = fs_links.current_symbols(root, repo) if before["symbol_owner_sha256"] else None
        report = fs_links.extract(root, snapshot=snapshot, escapes="escapes root")
        items, metrics = build_items(report)
        metrics.update(excluded_path_count=report["excluded_path_count"],
                       escapes_root_count=sum(edge["reason"] == "escapes root" for edge in report["edges"]),
                       escaping_link_count=sum(row["reason"] == "escapes root" for row in report["excluded"]),
                       imports_not_extracted=imports_not_extracted(report["files"], snapshot))
        _, chunks = chunk_manifest.pack(items, CHUNK_BYTES)
        starts = [next(iter(json.loads(body))) for body in chunks.values()]
        generation = uuid4().hex
        metadata = {"format": FORMAT, "root": str(root), "root_id": root_id,
                    "generation": generation, "identities": before,
                    "built_at": datetime.now(timezone.utc).isoformat(), "chunk_starts": starts, **metrics}
        if root != fsdag_roots.resolve(root_id) or before != identities(root, root_id):
            raise StaleMap("graph inputs changed during extraction")
        return {**metrics, **publish(owner, generation, items, metadata)}


IMPORT_LANGUAGES = {"python": {".py"}, "dart": {".dart"}, "rust": {".rs"},
                    "csharp": {".cs"}, "typescript": {".ts", ".tsx", ".mts", ".cts"},
                    "javascript": {".js", ".jsx", ".cjs", ".mjs"}}


def imports_not_extracted(files, snapshot):
    """Count source files awaiting import extraction, without parsing imports."""
    covered = snapshot["files"] if snapshot else {}
    suffixes = [Path(path).suffix.lower() for path in files if path not in covered]
    return {language: sum(suffix in extensions for suffix in suffixes)
            for language, extensions in IMPORT_LANGUAGES.items()}


class Reader:
    """Read a current owner and fetch only chunks addressed by the requested keys."""

    def __init__(self, root_id=fsdag_roots.DEFAULT):
        root_id = root_id_for(root_id)
        root = fsdag_roots.resolve(root_id)
        owner = owner_key(root_id)
        pointer = STORE.record(owner)
        self.legacy = pointer is None and root_id == fsdag_roots.DEFAULT
        generation = pointer.get("generation") if isinstance(pointer, dict) else None
        if pointer is not None and (not isinstance(generation, str) or not re.fullmatch(r"[a-f0-9]{32}", generation)):
            raise ValueError("invalid dependency map generation")
        self.repo = REPO if self.legacy else f"{owner}/{generation}"
        self.record = STORE.record(self.repo) if self.legacy or generation is not None else None
        if self.record is None:
            raise MissingMap("dependency map is missing")
        expected = identities(root, root_id, legacy=self.legacy)
        if (self.record.get("format") != (1 if self.legacy else FORMAT)
                or not symbol_map.same_root(self.record.get("root"), root)
                or (not self.legacy and (self.record.get("root_id") != root_id
                                         or self.record.get("generation") != generation))
                or self.record.get("identities") != expected):
            raise StaleMap("dependency map inputs changed")
        self.manifest = STORE.manifest(self.repo, self.record)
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
        if fsdag_roots.excluded(path):
            raise MissingMap("path or graph entry is absent from the dependency map")
        row = self.read_items([f"file/{path}"])[0]
        if self.legacy:
            unresolved = []
            for link in row["unresolved_out"]:
                if not fsdag_roots.private_reference(link["raw"]):
                    unresolved.append({**link, "reason": "escapes root", "raw": ""}
                                      if link["reason"] == "outside_repo" else link)
            row = {**row, "unresolved_out": unresolved}
        return row

    def folder_entry(self, folder):
        if fsdag_roots.excluded(folder, directory=True):
            raise MissingMap("path or graph entry is absent from the dependency map")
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
    parser.add_argument("root_id", nargs="?", default=fsdag_roots.DEFAULT, help="allowed root ID")
    args = parser.parse_args(argv)
    try:
        if args.validate:
            fsdag_roots.resolve(root_id_for(args.root_id))
        else:
            started = time.monotonic()
            result = refresh(args.root_id)
            print(json.dumps({"root_id": root_id_for(args.root_id), **result,
                              "elapsed_seconds": round(time.monotonic() - started, 3)}))
    except UnhealthyCache:
        print("PART RESULT: STOPPED — cache not answering", file=sys.stderr)
        return 2
    except (OSError, ValueError, fs_links.SymbolIndexUnavailable, subprocess.SubprocessError) as error:
        print(str(error), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
