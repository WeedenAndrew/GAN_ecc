"""Planning-only symbol snapshots. No run-loop imports and no repo writes."""
import ast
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
FORMAT = 1
sys.path.insert(0, str(ROOT.parent / "custom_Database" / "tools"))
import cache_helper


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


def cached(repo):
    response = cache_helper.request("GET", NAMESPACE, "values/" + cache_helper.b64(repo))
    value = response.get("value", {}).get("v") if response else None
    return value if isinstance(value, dict) and value.get("format") == FORMAT else None


def source_paths(root, language):
    """Adapter source policy, additionally pruning runtime artifacts and hidden envs."""
    from adapters.python.index import SKIP, source_name
    for folder, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in
                         SKIP | {"run", "integration_test", "_to_delete"})
        for name in dirs + names:
            path = Path(folder) / name
            if path.is_symlink() or path.is_junction():
                raise ValueError("symbol index refuses links: " + str(path))
        for name in sorted(names):
            path = Path(folder) / name
            rel = path.relative_to(root)
            if ((language == "python" and source_name(rel)) or
                    (language == "dart" and name.endswith(".dart") and not name.endswith("_test.dart"))):
                yield path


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

    Uses the same Index.slices/Index.seams as the adapter commands. Re-resolve
    cached syntax too: deleting/rebinding an export must invalidate old edges.
    """
    from adapters.python.index import Index, annotation
    old = previous.get("files", {})
    files, trees, changed = {}, {}, []
    for path in source_paths(root, "python"):
        name = path.relative_to(root).as_posix()
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        prior = old.get(name, {})
        reused = prior.get("sha256") == digest and "syntax" in prior
        if reused:
            tree = unpack(prior["syntax"])
            syntax = prior["syntax"]
        else:
            tree = ast.parse(raw.decode("utf-8-sig"), filename=name)
            syntax = pack(tree)
            tree = unpack(syntax)
            changed.append(name)
        trees[name] = tree
        files[name] = {"sha256": digest, "syntax": syntax,
                       "symbols": prior["symbols"] if reused else [], "edges": []}
    index = Index(root, trees=trees)
    seeds = [{"file": f, "symbol": "*"} for f in changed]
    # Exercise the exact slice and seam operations used by edit mode.
    index.slices(seeds, 0)
    seams = index.seams(seeds)
    signatures = {(r["file"], r["symbol"]): r["signature"] for r in seams}
    def ref(key):
        return {"file": key[0], "name": key[1]}
    for key, node in index.nodes.items():
        if key[0] in changed:
            span = index.span(key)
            files[key[0]]["symbols"].append({"name": key[1], "kind": index.kinds[key],
                "first": span["first"], "last": span["last"], "signature": signatures[key]})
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
    for name, tree in trees.items():
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                scope = index.scopes[id(node)]
                for alias in node.names:
                    binding_name = alias.asname or (alias.name.split(".")[0] if isinstance(node, ast.Import) else alias.name)
                    target = index.resolve(ast.Name(id=binding_name), scope)
                    files[name]["edges"].append({"kind": "import", "source": ref(scope),
                        "target": ref(target) if target in index.nodes else "unknown",
                        "module": getattr(node, "module", "") or "", "name": alias.name, "line": node.lineno})
    return result(files, old, changed)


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


def refresh(repo):
    root = repo_folder(repo)  # Must precede any cache read or write.
    import adapters
    previous = cached(repo) or {}
    language = "dart" if (root / "pubspec.yaml").is_file() else "python"
    value = adapters.load(language).call("seams", project=str(root), symbol_map=True, previous=previous)
    value.update(format=FORMAT, repo=repo, root=str(root), language=language,
                 at=datetime.now(timezone.utc).isoformat())
    cache_helper.put(NAMESPACE, repo, value)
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
    return {"definitions": found, "callers": unique(callers), "callees": unique(callees),
            "affected_symbols": unique(ids + callers),
            "edges": [e for e in edges if e["source"] in ids or e["target"] in ids]}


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
        if len(sys.argv) == 3 and sys.argv[1] == "--validate":
            print(repo_folder(sys.argv[2]))
        elif len(sys.argv) == 2:
            print(json.dumps(refresh(sys.argv[1])))
        else:
            raise ValueError("symbols-index needs filter: <an allowed target repo folder name>")
        return 0
    except (OSError, ValueError, RuntimeError) as error:
        print("REFUSED: " + str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
