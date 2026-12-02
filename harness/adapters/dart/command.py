"""Dart's JSON jobs wrap the existing tooling; shared gates keep their authority."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import dart_grade
import dart_mutate
import dart_units
from adapters import contract_jobs
from edit_slice import TOOLS, _relative



def extract_slice(project, edits, rings=1):
    """Return deduplicated declaration spans; an unresolved target fails closed."""
    if type(rings) is not int or rings < 0:
        raise ValueError("rings must be a nonnegative integer")
    dart = os.environ.get("DART_BIN") or shutil.which("dart") or shutil.which("dart.bat")
    if not dart:
        raise RuntimeError("dart not found on PATH (set DART_BIN); cannot extract edit slice")
    project = Path(project).resolve(strict=True)
    found = {}
    for edit in edits:
        file = _relative(edit["file"])
        if not (project / file).resolve(strict=True).is_relative_to(project):
            raise ValueError(f"file outside project: {file}")
        result = subprocess.run(
            [dart, "run", "bin/slice.dart", str(project), file, edit["symbol"], "--rings", str(rings)],
            cwd=TOOLS, capture_output=True, text=True, encoding="utf-8", errors="replace",
            shell=os.name == "nt" and dart.lower().endswith(".bat"), timeout=180,
        )
        if result.returncode:
            raise RuntimeError(f"slice extractor failed: {result.stderr.strip() or result.stdout.strip()}")
        for span in json.loads(result.stdout)["spans"]:
            found[(span["file"], span["first"], span["last"], span["symbol"])] = span
    return [found[key] for key in sorted(found)]


def command(args, cwd):
    result = subprocess.run(args, cwd=cwd, capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=900,
                            shell=os.name == "nt" and str(args[0]).endswith(".bat"))
    if result.returncode:
        raise ValueError((result.stderr or result.stdout)[-2000:])
    return result.stdout


def project_runner(root):
    manifest = (root / "pubspec.yaml").read_text(encoding="utf-8")
    if re.search(r"sdk:\s*flutter\b", manifest):
        return [shutil.which("flutter") or shutil.which("flutter.bat") or "flutter"]
    return dart_grade._dart()


def events(root, paths=None):
    runner = project_runner(root) if paths is None else dart_grade._dart()
    result = subprocess.run(runner + ["test", "--reporter", "json"] + (paths or []), cwd=root,
                            capture_output=True, text=True, encoding="utf-8", errors="replace",
                            timeout=900, shell=os.name == "nt" and runner[0].endswith(".bat"))
    rows = []
    for line in result.stdout.splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            pass
    if not any(row.get("type") == "done" for row in rows):
        raise ValueError("project tests did not finish: " + result.stderr[-1000:])
    return rows


def remove_dead_code(work, name):
    """Cut the ranges `dart analyze` reports as dead_code from one file.

    `dart fix` has no fix for dead_code, so the analyzer's own machine output
    gives the ranges; no model chooses what goes. A cut that breaks the file
    is caught by the `dart analyze` step after it, so nothing is committed.
    Returns the number of ranges removed.
    """
    result = subprocess.run(dart_grade._dart() + ["analyze", "--format=machine", name], cwd=work,
                            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    ranges = []
    for row in (result.stdout + "\n" + result.stderr).splitlines():
        fields = row.split("|")
        if len(fields) >= 8 and fields[2] == "DEAD_CODE":
            ranges.append((int(fields[4]), int(fields[5]), int(fields[6])))
    if not ranges:
        return 0
    path = work / name
    lines = path.read_bytes().decode("utf-8").splitlines(keepends=True)
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line))
    text = "".join(lines)
    # Last range first, so earlier offsets stay valid.
    for line, column, length in sorted(ranges, reverse=True):
        at = starts[line - 1] + column - 1
        text = text[:at] + text[at + length:]
        # The line the cut left holding only whitespace is dropped whole; it
        # held code before, so this never removes a blank line the author kept.
        first = text.rfind("\n", 0, at) + 1
        end = text.find("\n", at)
        end = len(text) if end < 0 else end + 1
        if not text[first:end].strip():
            text = text[:first] + text[end:]
    path.write_bytes(text.encode("utf-8"))
    return len(ranges)


def merge_tests(old, new):
    units = dart_units._units_with_offsets(new)
    if not units:
        raise ValueError("seam tester returned no readable tests")
    imports = re.findall(r"^import [^\n]+;\s*$", new, re.M)
    old_units = dart_units._units_with_offsets(old)
    for name in units:
        if not name.startswith("seam_"):
            raise ValueError("seam test names must start with seam_")
    additions = [new[a:b] for name, (a, b) in units.items() if name not in old_units]
    # Existing seam tests, especially frozen ones, are never replaced by a map call.
    pos = old.rfind("}")
    if pos < 0:
        raise ValueError("behavior tests need void main()")
    missing = [line.strip() for line in imports if line.strip() not in old]
    return "\n".join(missing) + "\n" + old[:pos] + "\n" + "\n".join(additions) + "\n" + old[pos:]

def source_path(root, name):
    name = _relative(name)
    path = (root / name).resolve(strict=True)
    if not path.is_relative_to(root):
        raise ValueError(f"file outside project: {name}")
    return path


def diagnostics(root, names):
    files = [str(source_path(root, name)) for name in names]
    result = subprocess.run(dart_grade._dart() + ["analyze", "--format=machine", *files],
                            cwd=root, capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=900)
    rows = []
    for line in (result.stdout + "\n" + result.stderr).splitlines():
        fields = line.split("|", 7)
        if len(fields) == 8 and fields[0] in {"ERROR", "WARNING", "INFO"}:
            path = Path(fields[3]).resolve()
            if not path.is_relative_to(root):
                raise ValueError("analyzer diagnostic outside project")
            rows.append({"severity": fields[0], "code": fields[2],
                         "file": path.relative_to(root).as_posix(),
                         "line": int(fields[4]), "column": int(fields[5]),
                         "length": int(fields[6]), "message": fields[7]})
    if result.returncode and not rows:
        raise RuntimeError((result.stderr or result.stdout).strip() or "analyzer did not finish")
    return rows


def dispatch(job, request):
    if job == "literals":
        import anchors
        result = {"words": {"true": "True", "false": "False", "null": "None"},
                  "errors": sorted(anchors.DART_ERRORS)}
        if "text" in request:
            result["text"] = anchors.dart_to_python_literal(request["text"])
        return result
    if job == "merge":
        return {"text": merge_tests(request["old"], request["new"])}
    if job == "mutants" and "source" in request:
        return {"mutants": dart_mutate.mutants(request["source"], request.get("limit", 40))}
    if job == "detect":
        return {"detected": (Path(request["project"]) / "pubspec.yaml").is_file(),
                "jobs": list(contract_jobs.OPTIONAL)}
    root = Path(request["project"]).resolve(strict=True)
    if job == "packages":
        packages = contract_jobs.packages_list(request.get("packages"), r"[a-z_][a-z0-9_]*")
        return contract_jobs.write_manifest(root, "pubspec.yaml", contract_jobs.pubspec, packages,
                                            request.get("apply", True))
    if job == "assets":
        return contract_jobs.assets(root, request.get("assets"))
    if job == "migrate":
        return contract_jobs.migrate(root, request, lambda runner, path: dart_grade._dart() + [
            "run", runner.relative_to(root).as_posix(), str(path)])
    if job == "runner":
        manifest = (root / "pubspec.yaml").read_text(encoding="utf-8")
        runner = ([request["flutter"]] if request.get("flutter")
                  and re.search(r"sdk:\s*flutter\b", manifest) else project_runner(root))
        return {"argv": runner}
    if job == "setup":
        args = request.get("runner") or project_runner(root)
        args = args + ["pub", "get", "--offline"]
        return {"argv": args, "output": "" if request.get("plan") else command(args, root)}
    if job == "slice":
        edits = request.get("edits")
        if edits is None:
            edits = [{"file": request["file"], "symbol": request["symbol"]}]
        return {"spans": extract_slice(root, edits, request.get("rings", 1))}
    if job == "seams":
        if request.get("symbol_map"):
            from symbol_map import dart_map
            return dart_map(root, request.get("previous", {}))
        seeds = sorted({(_relative(s["file"]), s["symbol"]) for s in request["spans"]})
        if not seeds:
            return {"entries": []}
        dart = os.environ.get("DART_BIN") or shutil.which("dart") or shutil.which("dart.bat")
        if not dart:
            raise RuntimeError("dart not found; cannot extract seam map")
        result = subprocess.run([dart, "run", "bin/seams.dart", str(root)], cwd=TOOLS,
                                input=json.dumps([{"file": f, "symbol": s} for f, s in seeds]),
                                capture_output=True, text=True, encoding="utf-8", errors="replace",
                                shell=os.name == "nt" and dart.lower().endswith(".bat"), timeout=180)
        if result.returncode:
            raise RuntimeError(result.stderr.strip() or "seam extraction failed")
        return {"entries": json.loads(result.stdout)}
    if job == "events":
        return {"events": events(root, request.get("ids"))}
    if job == "test":
        rows = request.get("events")
        if rows is None:
            rows = events(root, request.get("ids"))
        report = Path(request["report"])
        counts = dart_grade.convert([json.dumps(row) for row in rows], report)
        return {"events": rows, "counts": counts, "junit": report.read_text(encoding="utf-8")}
    if job in {"compile", "check"}:
        rows = diagnostics(root, request.get("files", ["lib"]))
        errors = []
        for row in rows:
            if row["severity"] != "ERROR":
                continue
            blame = "tester" if row["file"].startswith("test/") else "builder"
            errors.append({**row, "kind": "CONTRACT", "blame": blame,
                           "message": f"DartCompileError ({blame}): " + row["message"]})
        return {"errors": errors}
    if job == "mutants":
        source = source_path(root, request["file"]).read_text(encoding="utf-8")
        return {"mutants": dart_mutate.mutants(source, request.get("limit", 40))}
    if job == "dead":
        source_path(root, request["file"])
        if request.get("apply"):
            return {"removed": remove_dead_code(root, request["file"])}
        rows = diagnostics(root, [request["file"]])
        return {"diagnostics": [row for row in rows if row["code"] == "DEAD_CODE"
                                or row["code"].startswith("UNUSED_")]}
    if job == "cleanup":
        name = request["file"]
        source_path(root, name)
        dart = dart_grade._dart()
        return {"before": [dart + ["fix", "--apply", name]],
                "again": [dart + ["fix", "--apply", name]],
                "after": [dart + ["format", name], dart + ["analyze", name]]}
    raise ValueError(f"unknown Dart adapter job: {job}")


if __name__ == "__main__":
    try:
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("adapter request must be an object")
        response = dispatch(sys.argv[1], payload)
    except subprocess.TimeoutExpired as exc:
        print(json.dumps({"error": {"type": "TimeoutExpired", "message": str(exc),
                                    "cmd": exc.cmd, "timeout": exc.timeout}}))
        sys.exit(2)
    except (ValueError, RuntimeError, OSError, SystemExit, KeyError, TypeError) as exc:
        kind = "ValueError" if isinstance(exc, (ValueError, KeyError, TypeError)) else (
            "OSError" if isinstance(exc, OSError) else "RuntimeError")
        print(json.dumps({"error": {"type": kind, "message": str(exc)}}))
        sys.exit(2)
    print(json.dumps(response))
