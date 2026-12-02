"""Python JSON jobs use only the AST index and the target's own interpreter."""
import ast
import builtins
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import symtable
import uuid
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from edit_slice import _relative
from adapters.python.index import Index, module_name, source_files
from adapters import contract_jobs


def path_in(root, name):
    name = _relative(name)
    path = root / name
    if not path.resolve(strict=True).is_relative_to(root) or path.is_symlink():
        raise ValueError("file outside project: " + name)
    return path


def runner(root):
    return root / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def environment(root):
    return dict(os.environ, PYTHONPATH=os.pathsep.join([str(root / "src"), str(root)]),
                PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1", PYTEST_ADDOPTS="",
                PIP_CACHE_DIR=str(root / ".venv" / "pip-cache"))


def run(args, root, **kwargs):
    return subprocess.run([str(a) for a in args], cwd=root, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=900,
                          env=environment(root), **kwargs)


def setup(root):
    python = runner(root)
    if not python.is_file():
        result = run([sys.executable, "-m", "venv", str(root / ".venv")], root)
        if result.returncode:
            raise ValueError(result.stderr[-2000:])
    (root / ".venv" / ".gitignore").write_text("*\n", encoding="utf-8")
    # The marker describes dependency inputs, never source behavior. Each
    # worktree installs its own editable package, avoiding baseline imports.
    inputs = [(p.name, p.read_bytes().hex()) for p in sorted(root.iterdir())
              if p.name in {"pyproject.toml", "setup.py", "setup.cfg", "requirements.txt"}]
    digest = hashlib.sha256(json.dumps(inputs).encode()).hexdigest()
    marker = root / ".venv" / "gan-setup"
    if not marker.is_file() or marker.read_text() != digest:
        args = [python, "-m", "pip", "install", "--disable-pip-version-check", "-e", ".", "pytest"]
        result = run(args, root)
        if result.returncode:
            raise ValueError("Python project setup failed: " + (result.stderr or result.stdout)[-2000:])
        marker.write_text(digest, encoding="utf-8")
    return {"argv": [str(python)], "output": "isolated editable project and pytest ready"}


def tests(root, report, ids=None):
    python = runner(root)
    if not python.is_file():
        raise ValueError("Python project venv is missing; run setup")
    for identity in ids or []:
        path_in(root, identity.split("::", 1)[0])
    report.parent.mkdir(parents=True, exist_ok=True)
    result = run([python, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider",
                  "--assert=plain", "-o", "junit_family=xunit1", "--junit-xml", report,
                  *(ids or [])], root)
    if result.returncode not in {0, 1, 2} or not report.is_file():
        raise ValueError("pytest did not finish with a JUnit report")
    tree = ET.parse(report)
    inventory, failures = {}, []
    for case in tree.iter("testcase"):
        name = case.get("name", "")
        identity = (case.get("classname", "") + "::" + name).lstrip(":")
        if identity in inventory:
            raise ValueError("duplicate project test identity: " + identity)
        error = case.find("error")
        if error is None:
            error = case.find("failure")
        inventory[identity] = error is None and case.find("skipped") is None
        if error is not None:
            failures.append({"id": identity, "name": name,
                             "detail": (error.get("message") or "") + "\n" + (error.text or "")})
    if not inventory:
        raise ValueError("pytest produced no test results")
    return {"inventory": inventory, "failures": failures, "junit": report.read_text(encoding="utf-8"),
            "counts": {"passed": sum(inventory.values()), "failed": len(failures),
                       "total": len(inventory)}}


CHECK = """
import contextlib, importlib, io, json, pathlib, py_compile, sys
root = pathlib.Path.cwd()
errors = []
for name in json.loads(sys.argv[1]):
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            py_compile.compile(name, cfile=str(root / '.venv' / 'gan-check.pyc'), doraise=True)
            parts = list(pathlib.Path(name).with_suffix('').parts)
            if len(parts) > 1 and parts[0] == 'src': parts.pop(0)
            if parts[-1] == '__init__': parts.pop()
            module = importlib.import_module('.'.join(parts))
            if pathlib.Path(getattr(module, '__file__', '')).resolve() != (root / name).resolve():
                raise ImportError('touched module resolved to another source file')
    except BaseException as exc:
        cause = getattr(exc, 'exc_value', exc)
        errors.append(dict(file=name, line=getattr(cause, 'lineno', None) or 1,
                           code=type(cause).__name__))
print(json.dumps(errors))
"""


def check(root, names):
    for name in names:
        path_in(root, name)
        module_name(name)
    result = run([runner(root), "-B", "-c", CHECK, json.dumps(names)], root)
    if result.returncode:
        raise RuntimeError("Python compile/import check did not finish")
    errors = []
    for row in json.loads(result.stdout):
        blame = "tester" if "tests" in Path(row["file"]).parts or Path(row["file"]).name.startswith("test_") else "builder"
        errors.append({**row, "kind": "CONTRACT", "blame": blame,
                       "message": f"PythonCompileError ({blame}): " + row["code"]})
    return {"errors": errors}


def dead(root, name, apply=False):
    path = path_in(root, name)
    text = path.read_text(encoding="utf-8")
    tree = ast.parse(text)
    lines = text.splitlines(keepends=True)
    ranges = []
    for parent in ast.walk(tree):
        for _, value in ast.iter_fields(parent):
            if not isinstance(value, list) or not value or not all(isinstance(n, ast.stmt) for n in value):
                continue
            stop = None
            for node in value:
                if stop is not None and node.lineno > stop.end_lineno:
                    first = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
                    # A same-line live statement cannot be cut by a line range.
                    if not lines[first - 1][:node.col_offset].strip():
                        ranges.append((first, node.end_lineno))
                if isinstance(node, (ast.Return, ast.Raise, ast.Break, ast.Continue)):
                    stop = node
    merged = []
    for first, last in sorted(ranges):
        if merged and first <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(last, merged[-1][1]))
        else:
            merged.append((first, last))
    diagnostics = [{"file": name, "first": a, "last": b, "code": "UNREACHABLE"}
                   for a, b in merged]
    index = Index(root)
    referenced = {b for a in index.edges for b in index.edges[a]}
    diagnostics += [{"file": name, "symbol": key[1], "code": "UNUSED_CANDIDATE"}
                    for key in index.nodes if key[0] == name and key not in referenced and "." not in key[1]]
    if apply and merged:
        kept = "".join(line for i, line in enumerate(lines, 1) if not any(a <= i <= b for a, b in merged))
        ast.parse(kept)
        path.write_bytes(kept.encode("utf-8"))
    # An unreferenced name may still be public or reached by reflection.
    return {"diagnostics": diagnostics, "removed": len(merged) if apply else 0}


def merge(old, new):
    import ratchet
    tree = ast.parse(new)
    units = ratchet.test_units(new)
    if not units or any(not name.startswith("test_seam_") for name in units):
        raise ValueError("seam test names must start with test_seam_")
    # Only imports and test declarations may be added. Arbitrary module-level
    # assignments could silently change globals used by frozen behavior tests.
    if any(not isinstance(n, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef))
           for n in tree.body):
        raise ValueError("seam additions must contain imports and test functions only")
    existing = ratchet.test_units(old)
    old_imports = {ast.dump(n) for n in ast.parse(old).body if isinstance(n, (ast.Import, ast.ImportFrom))}
    frozen_names = {s.get_name() for s in symtable.symtable(old, "frozen", "exec").get_symbols()
                    if s.is_assigned() or s.is_imported() or s.is_namespace()}
    for node in tree.body:
        if not isinstance(node, (ast.Import, ast.ImportFrom)) or ast.dump(node) in old_imports:
            continue
        # Future imports alter the meaning of frozen code, and star imports
        # have no statically bounded set of names to check for rebinding.
        if isinstance(node, ast.ImportFrom) and (node.module == "__future__" or
                                                any(a.name == "*" for a in node.names)):
            raise ValueError("seam imports must not change frozen module semantics")
        names = {a.asname or (a.name.split(".")[0] if isinstance(node, ast.Import) else a.name)
                 for a in node.names}
        if names & frozen_names:
            raise ValueError("seam import would rebind a frozen name")
    old_bindings = {}
    for source in (old, new):
        for n in ast.parse(source).body:
            if isinstance(n, (ast.Import, ast.ImportFrom)):
                for alias in n.names:
                    binding = alias.asname or (alias.name.split(".")[0] if isinstance(n, ast.Import) else alias.name)
                    identity = ast.dump(n)
                    if binding in old_bindings and old_bindings[binding] != identity:
                        raise ValueError("seam import would rebind a frozen name")
                    old_bindings[binding] = identity
    imports = [ast.get_source_segment(new, n) for n in tree.body
               if isinstance(n, (ast.Import, ast.ImportFrom)) and ast.dump(n) not in old_imports]
    lines = new.splitlines(keepends=True)
    additions = ["".join(lines[a - 1:b]) for name, (a, b) in units.items() if name not in existing]
    # Preserve every old byte; new future imports were refused above.
    return old + "\n\n" + "\n".join(imports + additions) + "\n"


def dispatch(job, request):
    if job == "detect":
        root = Path(request["project"])
        return {"detected": any((root / name).is_file() for name in ("pyproject.toml", "setup.py")),
                "jobs": list(contract_jobs.OPTIONAL)}
    if job == "literals":
        result = {"words": {"True": "True", "False": "False", "None": "None"},
                  "errors": sorted(name for name, value in vars(builtins).items()
                                   if isinstance(value, type) and issubclass(value, BaseException))}
        if "text" in request:
            result["text"] = request["text"]
        return result
    if job == "merge":
        return {"text": merge(request["old"], request["new"])}
    if job == "mutants" and "source" in request:
        import mutation
        return {"mutants": mutation.M.mutants(request["source"], request.get("limit", 80))}
    root = Path(request["project"]).resolve(strict=True)
    if job == "runner":
        return {"argv": [str(runner(root))]}
    if job == "setup":
        return setup(root)
    if job == "packages":
        packages = contract_jobs.packages_list(request.get("packages"), r"[A-Za-z0-9][A-Za-z0-9._-]*")
        if (root / "pyproject.toml").is_file():
            name, edit = "pyproject.toml", contract_jobs.pyproject
        elif any(p["dev"] for p in packages):
            raise ValueError("dev packages need pyproject.toml optional-dependencies")
        else:
            name, edit = "requirements.txt", contract_jobs.requirements
        return contract_jobs.write_manifest(root, name, edit, packages, request.get("apply", True))
    if job == "assets":
        return contract_jobs.assets(root, request.get("assets"))
    if job == "migrate":
        if not runner(root).is_file():
            raise ValueError("Python project venv is missing; run setup")
        return contract_jobs.migrate(root, request, lambda script, path: [runner(root), "-B", script, path])
    if job in {"slice", "seams", "index"}:
        if job == "seams" and request.get("symbol_map"):
            from symbol_map import python_map
            return python_map(root, request.get("previous", {}))
        index = Index(root)
        if job == "index":
            return {"symbols": index.records(), "unknown": index.unknown}
        seeds = request.get("edits", [{"file": request.get("file"), "symbol": request.get("symbol")}])
        if job == "slice":
            return {"spans": index.slices(seeds, request.get("rings", 1)), "unknown": index.unknown}
        try:
            return {"entries": index.seams(request["spans"])}
        except ValueError as exc:
            raise RuntimeError("edited Python symbol cannot be resolved") from exc
    if job in {"test", "events"}:
        report = Path(request["report"]) if request.get("report") else root / ".venv" / ("gan-report-" + uuid.uuid4().hex + ".xml")
        return tests(root, report, request.get("ids"))
    if job in {"compile", "check"}:
        return check(root, request.get("files", [p.relative_to(root).as_posix() for p in source_files(root)]))
    if job == "dead":
        return dead(root, request["file"], request.get("apply", False))
    if job == "mutants":
        import mutation
        return {"mutants": mutation.M.mutants(path_in(root, request["file"]).read_text(encoding="utf-8"), request.get("limit", 80))}
    if job == "cleanup":
        path_in(root, request["file"])
        return {"before": [], "again": [], "after": []}
    raise ValueError("unknown Python adapter job: " + job)


if __name__ == "__main__":
    try:
        request = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        if not isinstance(request, dict):
            raise ValueError("adapter request must be an object")
        response = dispatch(sys.argv[1], request)
    except subprocess.TimeoutExpired as exc:
        print(json.dumps({"error": {"type": "TimeoutExpired", "message": str(exc),
                                   "cmd": exc.cmd, "timeout": exc.timeout}}))
        sys.exit(2)
    except (ValueError, RuntimeError, OSError, SyntaxError, KeyError, TypeError) as exc:
        kind = "ValueError" if isinstance(exc, (ValueError, KeyError, TypeError)) else (
            "OSError" if isinstance(exc, OSError) else "RuntimeError")
        message = "Python source cannot be parsed" if isinstance(exc, SyntaxError) else str(exc)
        print(json.dumps({"error": {"type": kind, "message": message}}))
        sys.exit(2)
    print(json.dumps(response))
