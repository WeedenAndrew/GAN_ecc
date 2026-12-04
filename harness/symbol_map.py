"""Planning-only symbol snapshots. No run-loop imports and no repo writes."""
import ast
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import tomllib

# The fixed check and its adapter subprocesses must not create bytecode files.
sys.dont_write_bytecode = True
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

ROOT = Path(__file__).resolve().parents[1]
NAMESPACE = "gan-symbols"
FORMAT = 2
# Andrew 2026-12-02 (Grill-Me chunk-manifest): "a"
# The gateway caps HTTP bodies at 4,194,304 bytes. This is the plain JSON
# packing target; the store checks the compressed HTTP body separately.
CHUNK_MAX_BYTES = 4 * 1024 * 1024
sys.path.insert(0, str(ROOT.parent / "custom_Database" / "tools"))
import cache_helper
sys.path.insert(0, str(ROOT / "watcher"))
import chunk_store
import fsdag_roots

STORE = chunk_store.ChunkStore(cache_helper, NAMESPACE)


# 2026-12-02 (Andrew: "finalize it all"): a 4.06 s cache ping left little
# headroom for reading the index. Use the snapshot's 30 s budget for both calls.
@contextmanager
def cache_timeout():
    token = None
    if hasattr(cache_helper, "CALL_TIMEOUT") and "CACHE_TIMEOUT" not in os.environ:
        token = cache_helper.CALL_TIMEOUT.set(30.0)
    try:
        yield
    finally:
        if token is not None:
            cache_helper.CALL_TIMEOUT.reset(token)


def repo_folder(repo):
    """Folder names only: the steward's direct target roots, never arbitrary paths."""
    import re
    if not isinstance(repo, str) or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,119}", repo):
        raise ValueError("symbols-index needs filter: <an allowed target repo folder name>")
    coverage = tomllib.loads((ROOT / "steward/coverage.toml").read_text(encoding="utf-8"))
    roots = [(ROOT / row["root"]).resolve() for row in coverage["codebase"]]
    matches = [p for p in roots if p.name == repo and p.is_dir()]
    if len(matches) != 1:
        raise ValueError("unknown target repo folder or folder outside allowed target roots: " + repo)
    return matches[0]


def python_identity(root, inventory=None):
    from adapters import HERE, digest
    from adapters.python.profile_inputs import VERSION
    if inventory is None:
        inventory = python_inventory(root, list(source_paths(root, "python", candidates=True,
                                                             reject_links=False)))
    return {"adapter_sha256": digest(HERE / "python"), "resolver_version": VERSION,
            "inventory_sha256": inventory.digest}


def same_root(value, root):
    return isinstance(value, str) and os.path.normcase(value) == os.path.normcase(root)


# Andrew 2026-12-03: "move forward with A". Guard the signed Inventory's direct
# evidence reads at the call site, including a manifest that is itself a link.
def python_inventory(root, paths):
    from adapters.python.profile_inputs import Inventory, PROJECT
    manifest = root / PROJECT
    if manifest.is_symlink() or manifest.is_junction():
        raise ValueError("Python launch profiles must be a local regular file")
    if manifest.is_file():
        data = tomllib.loads(manifest.read_text(encoding="utf-8"))
        for name in data.get("evidence", {}).get("files", ()):
            path = root / name
            if fsdag_roots.excluded(name, directory=True) or not path.is_relative_to(root):
                raise ValueError("Python launch profile evidence is outside the allowed scope")
            physical = path.resolve()
            if (not physical.is_relative_to(root) or physical != Path(os.path.abspath(path))
                    or fsdag_roots.excluded(physical.relative_to(root), directory=True)):
                raise ValueError("Python launch profile evidence is outside the allowed scope")
    return Inventory(root, paths)


def _cached_record(repo, root=None):
    record = STORE.record(repo)
    version = record.get("format") if isinstance(record, dict) else None
    if type(version) is not int or version != FORMAT:
        return None
    if record.get("language") == "python":
        root = root if root is not None else repo_folder(repo)
        if not same_root(record.get("root"), root) or record.get("python_identity") != python_identity(root):
            return None
    elif record.get("language") != "dart":
        return None
    return record


def cached_metadata(repo, root=None):
    """Read the current index's file hashes without downloading its chunks."""
    with cache_timeout():
        record = _cached_record(repo, root)
        if record is not None:
            STORE.manifest(repo, record)
        return record


def cached(repo, root=None, *, for_refresh=False):
    with cache_timeout():
        record = _cached_record(repo, root)
        if record is None:
            return None
        files = STORE.read(repo, record)
    value = dict(record, files=files)
    del value[chunk_store.MANIFEST_FIELD]
    value.pop("files_sha256", None)
    if not for_refresh:
        value.pop("python_identity", None)
    return value


def source_paths(root, language, candidates=False, *, reject_links=True):
    """Adapter source policy, additionally pruning runtime artifacts and hidden envs."""
    from adapters.python.index import SKIP
    excluded = SKIP | {"run", "integration_test", "_to_delete", "_reference"}
    if language == "python":
        excluded -= {"test", "tests"}
    paths = []
    for folder, dirs, names in os.walk(root, followlinks=False):
        folder = Path(folder)
        excluded_here = excluded | {"drills"} if folder == root / "harness" else excluded
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in excluded_here
                         and not fsdag_roots.excluded((folder / d).relative_to(root), directory=True))
        names = [n for n in names if not fsdag_roots.excluded((folder / n).relative_to(root))]
        for name in dirs + names:
            path = folder / name
            if path.is_symlink() or path.is_junction():
                if reject_links:
                    raise ValueError("symbol index refuses links: " + str(path))
                (dirs if name in dirs else names).remove(name)
        for name in sorted(names):
            path = folder / name
            if language == "python" and name.endswith(".py"):
                rel = path.relative_to(root)
                if not any(part.endswith(".egg-info") for part in rel.parts[:-1]):
                    paths.append(path)
            if language == "dart" and name.endswith(".dart") and not name.endswith("_test.dart"):
                yield path
    if language == "python":
        if candidates:
            yield from paths
        else:
            yield from python_inventory(root, paths).indexed(paths)


def pack(node):
    """Literal-free JSON syntax facts, never pickle/code execution.

    Only normalized signature type structure survives the literal scrub.
    """
    if isinstance(node, ast.AST):
        from adapters.python.index import annotation
        fields = {}
        for k, v in ast.iter_fields(node):
            if isinstance(node, ast.Constant) and k in {"value", "kind"}:
                fields[k] = {"empty": True}
            elif k in {"annotation", "returns", "bases"} and v is not None:
                def normalized(t):
                    return pack(ast.parse(annotation(t), mode="eval").body)
                fields[k] = [normalized(t) for t in v] if isinstance(v, list) else normalized(v)
            else:
                fields[k] = pack(v)
        return {"ast": type(node).__name__, "fields": fields,
                "position": {k: getattr(node, k) for k in node._attributes if hasattr(node, k)}}
    if isinstance(node, list):
        return [pack(v) for v in node]
    if node is None or not isinstance(node, (str, int, float, bool)):
        return {"empty": True}
    return node


def unpack(value):
    if isinstance(value, list):
        return [unpack(v) for v in value]
    if isinstance(value, dict):
        if "empty" in value:
            return None
        cls = getattr(ast, value["ast"], None)
        if not isinstance(cls, type) or not issubclass(cls, ast.AST):
            raise ValueError("invalid cached AST type")
        node = cls(**{k: unpack(v) for k, v in value["fields"].items()})
        for k, v in value["position"].items():
            if k in node._attributes:
                setattr(node, k, v)
        return node
    return value


def python_map(root, previous):
    """Incremental parse, followed by global conservative binding resolution.

    Re-resolve cached syntax too: deleting or rebinding an export invalidates old edges.
    """
    from adapters.python.index import Index, annotation, signature
    from adapters.python.import_resolver import Resolver
    from adapters.python.profile_inputs import local_path_updates
    paths = list(source_paths(root, "python", candidates=True))
    inventory = python_inventory(root, paths)
    identity = python_identity(root, inventory)
    old = previous.get("files", {}) if previous.get("python_identity") == identity else {}
    files, trees, changed = {}, {}, []
    for path in inventory.indexed(paths):
        name = path.relative_to(root).as_posix()
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        prior = old.get(name, {})
        reused = prior.get("sha256") == digest and "syntax" in prior and "path_updates" in prior
        if reused:
            tree = unpack(prior["syntax"])
            syntax = prior["syntax"]
            updates = prior["path_updates"]
        else:
            tree = ast.parse(raw.decode("utf-8-sig"), filename=name)
            updates = local_path_updates(root, name, tree)
            syntax = pack(tree)
            tree = unpack(syntax)
            changed.append(name)
        trees[name] = tree
        files[name] = {"sha256": digest, "syntax": syntax, "path_updates": updates,
                       "symbols": prior["symbols"] if reused else [], "edges": []}
    index = Index(root, trees=trees)
    changed_set = set(changed)
    def ref(key):
        return {"file": key[0], "name": key[1]}
    for key, node in index.nodes.items():
        if key[0] in changed_set:
            span = index.span(key)
            files[key[0]]["symbols"].append({"name": key[1], "kind": index.kinds[key],
                "first": span["first"], "last": span["last"], "signature": signature(node)})
        annotations = (node.bases if isinstance(node, ast.ClassDef) else
            [a.annotation for a in node.args.posonlyargs + node.args.args + node.args.kwonlyargs]
            + [node.returns] + [a.annotation for a in (node.args.vararg, node.args.kwarg) if a])
        for value in annotations:
            if value is None:
                continue
            text = annotation(value)
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                try:
                    value = ast.parse(value.value, mode="eval").body
                except SyntaxError:
                    continue
            for item in ast.walk(value):
                if isinstance(item, (ast.Name, ast.Attribute)):
                    target = index.resolve(item, index.scopes[id(node)])
                    files[key[0]]["edges"].append({"kind": "signature_type", "source": ref(key),
                        "target": ref(target) if target in index.nodes else "unknown", "text": text})
    for call in index.calls:
        files[call["file"]]["edges"].append({"kind": "call",
            "source": ref((call["file"], call["caller"])),
            "target": ref((call["target_file"], call["callee"])), "line": call["line"]})
    for call in index.unknown:
        files[call["file"]]["edges"].append({"kind": "call",
            "source": ref((call["file"], call["caller"])), "target": "unknown", "line": call["line"]})
    # Andrew 2026-12-03 (Overseer chat): "2" and "a". Resolve the import gap using
    # research/runs/fail-fs_links_extract_1203-1-20261203-033303/map.md.
    Resolver(index, inventory, files).resolve()
    return {**result(files, old, changed), "python_identity": identity}


def result(files, old, changed):
    return {"files": files, "counts": {"reindexed": len(changed), "reused": len(files) - len(changed),
            "deleted": len(set(old) - set(files))}, "reindexed_files": sorted(changed),
            "deleted_files": sorted(set(old) - set(files))}


def dart_map(root, previous):
    """Cache only changed analyzer units; dependency resolution stays analyzer-owned."""
    import shutil
    import subprocess
    from edit_slice import TOOLS
    old = previous.get("files", {})
    hashes = {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in source_paths(root, "dart")}
    changed = sorted(f for f, sha in hashes.items() if old.get(f, {}).get("sha256") != sha)
    fresh = {}
    if changed:
        dart = os.environ.get("DART_BIN") or shutil.which("dart") or shutil.which("dart.bat")
        if not dart:
            raise RuntimeError("dart not found; cannot extract symbol map")
        run = subprocess.run([dart, "--disable-dart-dev", "bin/symbol_map.dart", str(root)], cwd=TOOLS,
            input=json.dumps(changed), capture_output=True, text=True, encoding="utf-8",
            shell=os.name == "nt" and dart.lower().endswith(".bat"), timeout=180)
        if run.returncode:
            raise RuntimeError(run.stderr.strip() or "Dart symbol map failed")
        payload = json.loads(run.stdout)
        fresh = payload["files"]
    files = {f: {**(fresh[f] if f in fresh else old[f]), "sha256": sha} for f, sha in hashes.items()}
    if changed:
        for f, edges in payload["resolved_edges"].items():
            if f in files:
                files[f]["edges"] = edges
    # Deleted declarations never remain as resolved targets in reused units.
    identities = {(f, s["name"]) for f, row in files.items() for s in row["symbols"]}
    for row in files.values():
        for edge in row["edges"]:
            target = edge["target"]
            if isinstance(target, dict) and (target["file"], target["name"]) not in identities:
                edge["target"] = "unknown"
    return result(files, old, changed)


def refresh(repo, *, root_id=None):
    if root_id is None:
        root = repo_folder(repo)
    else:
        root = fsdag_roots.resolve(root_id)
        if repo != fsdag_roots.folder_name(root_id):
            raise ValueError("symbol index owner differs from its allowed root")
        if (root / "pubspec.yaml").is_file():
            raise ValueError("Dart symbols are outside this dependency-map refresh")
    import adapters
    previous = cached(repo, root, for_refresh=True) or {}
    language = "dart" if (root / "pubspec.yaml").is_file() else "python"
    value = adapters.load(language).call("seams", project=str(root), symbol_map=True, previous=previous)
    value.update(format=FORMAT, repo=repo, root=str(root), language=language,
                 at=datetime.now(timezone.utc).isoformat())
    files = value.pop("files")
    if language == "python" and "python_identity" not in value:
        value["python_identity"] = python_identity(root)
    value["files_sha256"] = {path: row["sha256"] for path, row in files.items()}
    with cache_timeout():
        STORE.publish(repo, files, CHUNK_MAX_BYTES, value)
    return {k: value[k] for k in ("repo", "language", "counts", "reindexed_files", "deleted_files")}


def lookup(value, query):
    symbols = [{"file": f, "sha256": row["sha256"], **s}
               for f, row in value["files"].items() for s in row["symbols"]]
    edges = [e for row in value["files"].values() for e in row["edges"]]
    def identity(s):
        return {"file": s["file"], "name": s["name"]}
    if isinstance(query, str):
        found = [s for s in symbols if s["name"] == query or s["name"].split(".")[-1] == query]
    elif isinstance(query, dict) and isinstance(query.get("changes"), list):
        changes = query["changes"]
        for change in changes:
            if (not isinstance(change.get("file"), str) or type(change.get("first")) is not int
                    or type(change.get("last")) is not int or not 1 <= change["first"] <= change["last"]):
                raise ValueError("changes need file and inclusive positive first/last lines")
        found = [s for s in symbols if any(s["file"] == c["file"] and
                 s["first"] <= c["last"] and c["first"] <= s["last"] for c in changes)]
    else:
        raise ValueError("query must be a symbol name or {changes: [{file, first, last}]}")
    ids = [identity(s) for s in found]
    callers = [e["source"] for e in edges if e["kind"] == "call" and e["target"] in ids]
    callees = [e["target"] for e in edges if e["kind"] == "call" and e["source"] in ids]
    def unique(rows):
        return list({json.dumps(r, sort_keys=True): r for r in rows}.values())
    files_found = {s["file"] for s in found}
    if isinstance(query, dict):
        files_found.update(change["file"] for change in changes)

    def touches(edge):
        if edge["source"] in ids or edge["target"] in ids:
            return True
        if edge["kind"] != "import":
            return False
        targets = [edge["target"]] + [row["target"] for row in edge.get("candidates", [])]
        return edge["source"]["file"] in files_found or any(
            isinstance(target, dict) and target["file"] in files_found for target in targets)

    return {"definitions": found, "callers": unique(callers), "callees": unique(callees),
            "affected_symbols": unique(ids + callers), "edges": [e for e in edges if touches(e)]}


def symbols(repo, query):
    root = repo_folder(repo)
    try:
        value = cached(repo)
        if value and value.get("root") == str(root):
            return {"repo": repo, "at": value["at"], "fallback": False, **lookup(value, query)}
        reason = "repo is not indexed; source files remain authoritative; queue symbols-index"
    except (OSError, ValueError, KeyError, TypeError) as error:
        reason = f"cache unavailable or invalid ({type(error).__name__}: {error}); queue symbols-index when available"
    # S3 forbids indexing in the reader, including on a miss. Return source
    # location and an explicit unavailable result, never a fabricated graph.
    language = "dart" if (root / "pubspec.yaml").is_file() else "python"
    try:
        sources = [p.relative_to(root).as_posix() for p in source_paths(root, language)]
    except (ValueError, OSError) as error:
        sources = []
        reason += "; source inventory unavailable: " + str(error)
    return {"repo": repo, "root": str(root), "source_files": sources, "fallback": True, "reason": reason,
            "definitions": [], "callers": [], "callees": [], "affected_symbols": []}


def main():
    try:
        if len(sys.argv) == 3 and sys.argv[1] in ("--validate", "--root"):
            root_id = sys.argv[2]
            if root_id == fsdag_roots.folder_name(fsdag_roots.DEFAULT):
                root_id = fsdag_roots.DEFAULT
            root = fsdag_roots.resolve(root_id)
            if sys.argv[1] == "--validate":
                print(root)
            else:
                print(json.dumps(refresh(fsdag_roots.folder_name(root_id), root_id=root_id)))
        elif len(sys.argv) == 2:
            print(json.dumps(refresh(sys.argv[1])))
        else:
            raise ValueError("symbols-index needs filter: <an allowed target repo folder name>")
        return 0
    except chunk_store.CacheRefusal as error:
        print(str(error), file=sys.stderr)
        return 2
    except (OSError, ValueError, RuntimeError) as error:
        print("REFUSED: " + str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
