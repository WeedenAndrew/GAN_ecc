"""Tooling for edit rounds. Replacements use baseline, inclusive line numbers.

Builder output is JSON: {"replacements": [{"file": "lib/x.dart", "first": 1,
"last": 3, "text": "...\n"}], "new_files": {"lib/new.dart": "...\n"}}.
Each replacement must name one complete advertised span. Omitted spans stay
unchanged. Every round is applied to the same baseline, never a prior patch.
"""
from pathlib import Path
import base64
import json
import os
import re
import shutil
import subprocess
import time
import uuid

import dart_grade
import dart_units
import edit_cache
import edit_slice
import ratchet


def command(args, cwd):
    result = subprocess.run(args, cwd=cwd, capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=900,
                            shell=os.name == "nt" and str(args[0]).endswith(".bat"))
    if result.returncode:
        raise ValueError((result.stderr or result.stdout)[-2000:])
    return result.stdout


def pub(root):
    command(project_runner(root) + ["pub", "get", "--offline"], root)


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


def test_identities(rows):
    suites = {r["suite"]["id"]: r["suite"]["path"].replace("\\", "/")
              for r in rows if r.get("type") == "suite"}
    tests = {r["test"]["id"]: r["test"] for r in rows if r.get("type") == "testStart"}
    return {tid: ("test/" + suites[test["suiteID"]].split("/test/", 1)[-1]
                  if "/test/" in suites.get(test["suiteID"], "") else suites.get(test["suiteID"], ""))
            + "::" + test["name"] for tid, test in tests.items()}


def inventory(rows):
    identities = test_identities(rows)
    out = {}
    for row in rows:
        if row.get("type") != "testDone" or row.get("hidden"):
            continue
        key = identities[row["testID"]]
        if key in out:
            raise ValueError("duplicate project test identity: " + key)
        out[key] = row.get("result") == "success" and not row.get("skipped")
    return out


def frozen_errors(rows, regressions):
    identities = test_identities(rows)
    files = {name.split("::", 1)[0] for name in regressions}
    failed = set(regressions)
    # A suite that cannot load has no individual testDone records. Its load
    # error still explains the disappearance of previously passing tests.
    for identity in identities.values():
        file, _, name = identity.partition("::")
        if file in files and name.startswith("loading "):
            failed.add(identity)
    return [r for r in rows if r.get("type") == "error"
            and identities.get(r.get("testID")) in failed]


def prepare(config, run):
    root = Path(config["project"])
    if command(["git", "status", "--porcelain"], root).strip():
        raise ValueError("edit project must be clean so the worktree has an exact baseline")
    repo = run / "edit-baseline"
    command(["git", "clone", "--no-hardlinks", str(root), str(repo)], run)
    pub(repo)
    passed = sorted(k for k, ok in inventory(events(repo)).items() if ok)
    config = {**config, "baseline": str(repo), "passed_before": passed, "rings": 1}
    config["spans"] = edit_slice.slice(repo, config["edits"])
    (run / "edit.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
    return config


def build_prompt(config, spec, rnd, feedback=(), refusal=""):
    slices = [{**span, "text": edit_cache.slice_text(config["baseline"], span)} for span in config["spans"]]
    return ("Edit the Dart specification below. Print ONLY JSON, no fences.\n"
            'Format: {"replacements":[{"file":"lib/x.dart","first":1,"last":3,"text":"replacement\\n"}],'
            '"new_files":{}}. Replace whole advertised spans only; omit unchanged spans. '
            "All line numbers refer to the baseline. Supply all edits again on every round.\n"
            + spec + f"\n--- Round {rnd} ---\n"
            + "Allowed slice:\n" + json.dumps(slices) + "\nAllowed new files:\n"
            + json.dumps(config["new_files"]) + "\nFeedback:\n" + json.dumps(list(feedback))
            + "\nSlice gate:\n" + refusal)


def apply(config, output, work):
    # Reject links before writing: a post-write gate cannot undo a replacement
    # that followed a source symlink back into the target checkout.
    edit_slice._files(work)
    patch = json.loads(output)
    if not isinstance(patch, dict) or set(patch) != {"replacements", "new_files"}:
        raise ValueError("expected replacements and new_files JSON fields")
    if not isinstance(patch["replacements"], list) or not isinstance(patch["new_files"], dict):
        raise ValueError("replacements must be a list and new_files an object")
    allowed = {(s["file"], s["first"], s["last"]): s for s in config["spans"]}
    groups, touched = {}, []
    for rep in patch["replacements"]:
        if not isinstance(rep, dict) or set(rep) != {"file", "first", "last", "text"}:
            raise ValueError("invalid replacement fields")
        if type(rep["first"]) is not int or type(rep["last"]) is not int or not isinstance(rep["text"], str):
            raise ValueError("invalid replacement types")
        key = (rep["file"], rep["first"], rep["last"])
        if key not in allowed:
            raise ValueError(f"{rep['file']}:{rep['first']}: replacement outside slice")
        groups.setdefault(rep["file"], []).append(rep)
        if rep["text"] != edit_cache.slice_text(config["baseline"], allowed[key]):
            touched.append(allowed[key])
    for name, reps in groups.items():
        ordered = sorted(reps, key=lambda r: r["first"])
        if any(a["last"] >= b["first"] for a, b in zip(ordered, ordered[1:])):
            raise ValueError("overlapping replacements")
        path = work / name
        lines = path.read_bytes().decode("utf-8").splitlines(keepends=True)
        for rep in reversed(ordered):
            lines[rep["first"] - 1:rep["last"]] = [rep["text"]]
        path.write_bytes("".join(lines).encode("utf-8"))
    for name, text in patch["new_files"].items():
        if name not in config["new_files"] or not isinstance(text, str):
            raise ValueError(f"{name}:1: new file is not allowed")
        path = work / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        touched.append({"file": name, "symbol": "*"})
    violations = edit_slice.gate(config["baseline"], work, config["spans"], new_files=config["new_files"])
    if violations:
        raise ValueError("\n".join(violations))
    return touched


def build(config, output, run, rnd):
    work = run / f"edit-round-{rnd}-{uuid.uuid4().hex[:8]}"
    name = re.sub(r"[^A-Za-z0-9_-]+", "-", run.parent.name).strip("-") or "spec"
    branch = f"gan/{name}-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}"
    command(["git", "worktree", "add", "-b", branch, str(work), "HEAD"], config["baseline"])
    try:
        touched = apply(config, output, work)
    except (ValueError, TypeError, KeyError) as exc:
        return {"work": str(work), "branch": branch, "refusal": str(exc), "map": []}
    pub(work)
    try:
        mapped = edit_cache.seam_map(work, touched)
    except RuntimeError:
        # Analyzer refusal cannot be repaired by a tester. Do not forward its
        # diagnostic source excerpts through the tester's signature channel.
        return {"work": str(work), "branch": branch, "refusal": "Dart source cannot be resolved; retain edited symbol names and fix compilation", "map": []}
    return {"work": str(work), "branch": branch, "refusal": "",
            "map": mapped}


def changed_files(work):
    tracked = command(["git", "diff", "--name-only", "--no-renames", "-z", "HEAD"], work)
    new = command(["git", "ls-files", "--others", "--exclude-standard", "-z"], work)
    return sorted(set(filter(None, (tracked + new).split("\0"))))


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


def cleanup_commit(config, built, tests, spec, run, history):
    """Only tooling may turn an edit PASS into a cleaned, re-graded commit."""
    result = {"verdict": "HALT", "commit": None, "files": [], "failed": [], "steps": []}
    work = Path(built["work"]).resolve()
    try:
        # A branch name alone is not authority to commit in somebody's checkout.
        baseline = Path(config["baseline"]).resolve()
        if (work == Path(config["project"]).resolve() or not work.is_relative_to(run.resolve())
                or not (work / ".git").is_file()):
            raise ValueError("cleanup requires the run's isolated worktree")
        common = command(["git", "rev-parse", "--git-common-dir"], work).strip()
        if (work / common).resolve() != (baseline / ".git").resolve():
            raise ValueError("cleanup worktree does not belong to the run's baseline")
        branch = command(["git", "branch", "--show-current"], work).strip()
        if branch != built["branch"] or not branch.startswith("gan/"):
            raise ValueError("cleanup requires the run's gan/ branch")
        head = command(["git", "rev-parse", "HEAD"], work).strip()
        if head != command(["git", "rev-parse", "HEAD"], baseline).strip():
            raise ValueError("run branch already has a commit; refusing another")
        edit_slice._files(work)
        files = changed_files(work)
        result["files"] = files
        if any(not f.startswith("lib/") or not f.endswith(".dart") or not (work / f).is_file()
               for f in files):
            raise ValueError("cleanup found changes outside Dart source files")
        dart = dart_grade._dart()
        for name in files:
            result["steps"].append({"command": ["fix", "--apply", name],
                                    "output": command(dart + ["fix", "--apply", name], work)})
            # Dead code goes after the fixes; a second fix takes any import
            # the removed code was the last user of.
            removed = remove_dead_code(work, name)
            result["steps"].append({"command": ["remove dead_code", name], "output": f"{removed} range(s)"})
            for args in ((["fix", "--apply", name],) if removed else ()) + (["format", name], ["analyze", name]):
                output = command(dart + args, work)
                result["steps"].append({"command": args, "output": output})
        if set(changed_files(work)) - set(files):
            raise ValueError("cleanup changed an untouched file")
        # Tests must grade exactly the bytes that will enter the commit.
        cleaned = {f: (work / f).read_bytes() for f in files}
        graded = grade(config, built, tests, spec, run)
        result["regrade"] = graded
        result["failed"] = [o["test_id"] for o in graded["results"] if o["kind"] != "pass"]
        passed = {o["unit"] for o in graded["results"] if o["kind"] == "pass"}
        result["failed"] += sorted(set(ratchet.test_units(tests)) - passed)
        if graded["ifc_blocked"] or not graded["results"] or result["failed"] or graded["leftover"]:
            raise ValueError("cleanup re-grade failed: " + ", ".join(result["failed"] or ["no green test result"]))
        if set(changed_files(work)) - set(files) or any((work / f).read_bytes() != data for f, data in cleaned.items()):
            raise ValueError("grading changed the cleaned worktree")
        widenings = [r["widening"] for r in history if "widening" in r]
        message = ("GAN edit cleanup\n\nFiles: " + (", ".join(files) or "none")
                   + f"\nRounds: {len(history)}\nWidenings: {json.dumps(widenings)}"
                   + "\nRe-grade: PASS (frozen suite, behavior tests, seam tests)\n")
        if files:
            command(["git", "add", "--", *files], work)
        command(["git", "commit", "--allow-empty", "-m", message], work)
        result.update(verdict="PASS", commit=command(["git", "rev-parse", "HEAD"], work).strip())
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        result["reason"] = str(exc)
    (run / "edit-cleanup.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def seam_prompt(spec, rnd, entries):
    # Validate again at the boundary, including cache hits.
    chunks = edit_cache.chunks(entries)
    return ("Write Dart seam tests with package:test, from this spec and signature map only.\n"
            "Use one void main() with top-level test calls and unique literal names prefixed seam_.\n"
            "Print ONLY Dart code. Cover changed seams; no Flutter widget tests.\n"
            + spec + f"\n--- Round {rnd} ---\nSignature map chunks:\n" + json.dumps(chunks))


def check_tester(prompt, spec, house, rnd, factories):
    """Exact prompt reconstruction permits only spec, test identifiers and maps.

    Testing for source substrings would miss reformatted bodies. Instead reject
    anything that cannot be constructed from the allowed information channels.
    """
    if "\nSignature map chunks:\n" in prompt:
        raw = prompt.split("\nSignature map chunks:\n", 1)[1]
        chunks = json.loads(raw)
        if not isinstance(chunks, list) or not all(isinstance(c, str) for c in chunks):
            raise ValueError("invalid tester map chunks")
        entries = [json.loads(line) for line in "".join(chunks).splitlines()]
        edit_cache.validate_map(entries)
        if prompt == seam_prompt(spec, rnd, entries):
            return
    # Names are the only variable fields in repair prompts. No source text can
    # be appended after a permitted prompt or smuggled into an identifier.
    suffix = prompt.split(spec, 1)[-1]
    names = re.findall(r"`([^`]+)`", suffix)
    if any(not re.fullmatch(r"[\w .:$-]+", name) for name in names):
        raise ValueError("invalid tester identifier")
    candidates = factories(names)
    if prompt not in candidates:
        raise ValueError("tester prompt contains information outside spec/signature map")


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


def grade(config, built, tests, spec, run):
    import sealed
    out = {"ifc_blocked": bool(built["refusal"]), "ifc": built["refusal"], "ifc_exceptions": [],
           "results": [], "report": "", "classify": "", "leftover": [], "outside": []}
    if built["refusal"]:
        return out
    work = Path(built["work"])
    existing = events(work)
    now = inventory(existing)
    regressions = [name for name in config["passed_before"] if not now.get(name)]
    test = work / "test" / "gan_edit_test.dart"
    if test.exists():
        raise ValueError("reserved test/gan_edit_test.dart already exists")
    test.parent.mkdir(parents=True, exist_ok=True)
    test.write_text(tests, encoding="utf-8")
    report = run / ("edit-report-" + uuid.uuid4().hex + ".xml")
    try:
        generated = events(work, ["test/gan_edit_test.dart"])
        dart_grade.convert([json.dumps(r) for r in generated], report)
        results = ratchet.outcomes(str(report), spec)
        out["report"] = report.read_text(encoding="utf-8")
        # Existing tests are never regenerated or included in the generated-test
        # freeze. Their stable identities were recorded before the first agent.
        results += [ratchet.Outcome("frozen::" + name, "", "behaviour", "Regression", "")
                    for name in regressions]
        out["results"] = [o.__dict__ for o in results]
        out["classify"] = f"edit tests: {sum(o.kind == 'pass' for o in results)} passed; {len(regressions)} frozen regressions"
        # A stack location or compiler location supplies the failing source file,
        # never a model guess. Test-only assertion failures cannot widen source.
        allowed = {s["file"] for s in config["spans"]}
        failed_ids = {r["testID"] for r in generated if r.get("type") == "testDone" and r.get("result") != "success"}
        seam_ids = {r["test"]["id"] for r in generated if r.get("type") == "testStart" and r["test"].get("name", "").startswith("seam_")}
        errors = [r for r in generated if r.get("type") == "error" and r.get("testID") in failed_ids & seam_ids]
        if regressions:
            # A pre-existing failure was never frozen. It cannot widen the
            # builder's authority just because another test regressed.
            errors += frozen_errors(existing, regressions)
        locations = "\n".join(r.get("stackTrace", "") + "\n" + r.get("error", "") for r in errors).replace("\\", "/")
        files = re.findall(r"(?:package:[\w]+/|\b)(lib/[\w/.-]+\.dart):\d+", locations)
        package = re.search(r"^name:\s*(\w+)", (work / "pubspec.yaml").read_text(), re.M)
        if package:
            files += ["lib/" + f for f in re.findall(r"package:" + package[1] + r"/([\w/.-]+\.dart)[: ]\d+", locations)]
        out["outside"] = sorted({f for f in files if f not in allowed and (work / f).is_file()})
    finally:
        # Preserve files under the job's quarantine without leaving test source
        # readable to the next agent. The sealed payload is recoverable at finish.
        archive = Path(__file__).resolve().parents[1] / "_to_delete" / "gan-edit-mode" / uuid.uuid4().hex
        archive.mkdir(parents=True)
        for path in (test, report):
            if path.exists():
                path.write_text(json.dumps(sealed.seal({"text": path.read_text(encoding="utf-8")})), encoding="utf-8")
                shutil.move(str(path), str(archive / path.name))
        scratch = work / ".dart_tool" / "test"
        if scratch.exists():
            # Incremental kernels embed test source too; hiding only .dart files
            # leaves the builder able to read the frozen assertions as strings.
            for path in scratch.rglob("*"):
                if path.is_file():
                    path.write_text(sealed.seal({"bytes": base64.b64encode(path.read_bytes()).decode()}), encoding="utf-8")
            shutil.move(str(scratch), str(archive / "test-cache"))
    return out
