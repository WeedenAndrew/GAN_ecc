"""Tool-only adapter acceptance gate; fixture files belong to the adapter."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path, PurePosixPath
import sys
import subprocess
import uuid
import xml.etree.ElementTree as ET

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import adapters
import classify
import edit_cache

MIN_MUTANTS = 2
JOBS = ("detect", "setup", "test", "compile", "check", "slice", "seams",
        "literals", "dead", "mutants")


def relative(name):
    if (not isinstance(name, str) or not name or "\\" in name or ":" in name
            or PurePosixPath(name).is_absolute()
            or any(p in {"", ".", ".."} for p in name.split("/"))):
        raise ValueError("expected a relative file path: " + repr(name))
    return name


def need(condition, message):
    if not condition:
        raise ValueError(message)


def fixture(root):
    value = json.loads((root / "probe.json").read_text(encoding="utf-8"))
    need(isinstance(value, dict), "probe.json must be an object")
    files = value.get("files")
    need(isinstance(files, dict) and files, "probe.json needs file templates")
    for name, source in files.items():
        relative(name)
        need(isinstance(source, str), "fixture sources must be strings")
    for field in ("seed", "caller"):
        span = value.get(field, {})
        need(isinstance(span, dict) and set(span) == {"file", "symbol", "first", "last"},
             field + " needs file, symbol, first, last")
        relative(span["file"])
        need(span["file"] in files and isinstance(span["symbol"], str) and span["symbol"],
             field + " must name a fixture declaration")
        need(type(span["first"]) is int and type(span["last"]) is int
             and 1 <= span["first"] <= span["last"] <= len(files[span["file"]].splitlines()),
             field + " span outside fixture")
    need(value["seed"] != value["caller"], "fixture needs a distinct caller")
    for field in ("pass_test", "fail_test"):
        need(value.get(field) in files, field + " must name a fixture test file")
    for field in ("compile_error", "dead_source"):
        need(isinstance(value.get(field), str) and value[field].strip(),
             "fixture needs " + field)
    need(isinstance(value.get("literal_words"), dict) and value["literal_words"],
         "fixture needs literal_words")
    return value


def _run(adapter_dir, *, work=None):
    """Return exactly one line per contract job, retaining all probe evidence."""
    root = Path(adapter_dir).resolve(strict=True)
    try:
        adapter, _ = adapters._read(root)  # Unsigned code is admitted only by this gate.
        spec = fixture(root)
        work = Path(work).resolve() if work else root / "probe-runs" / uuid.uuid4().hex
        need(not work.exists(), "probe work directory already exists: " + str(work))
        work.mkdir(parents=True)
        project = work / "project"
        project.mkdir()
        for name, source in spec["files"].items():
            path = project / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(source.encode("utf-8"))
    except (ValueError, OSError, KeyError, TypeError) as exc:
        return ["FAIL " + job + ": fixture/manifest: " + str(exc).replace("\n", " ")
                for job in JOBS]

    def call(job, **request):
        return adapter.call(job, project=str(project), **request)

    seed, caller = spec["seed"], spec["caller"]
    source_path = project / seed["file"]

    def replace_check(job, name, source, inspect):
        path = project / name
        original = path.read_bytes()
        try:
            path.write_bytes(source.encode("utf-8"))
            inspect(call(job, files=[name]))
        finally:
            path.write_bytes(original)

    def detect():
        need(call("detect").get("detected") is True, "fixture was not detected")
        empty = work / "empty"
        empty.mkdir()
        need(adapter.call("detect", project=str(empty)).get("detected") is False,
             "empty project was detected")

    def setup():
        result = call("setup")
        need(isinstance(result.get("argv"), list) and result["argv"]
             and isinstance(result.get("output"), str), "setup needs argv and output")

    def tests():
        for field, failing in (("pass_test", False), ("fail_test", True)):
            report = work / (field + ".xml")
            result = call("test", ids=[spec[field]], report=str(report))
            need(report.is_file(), field + ": no JUnit report")
            need(result.get("junit") == report.read_text(encoding="utf-8"),
                 field + ": returned JUnit differs from report")
            tree = ET.parse(report)
            cases = list(tree.iter("testcase"))
            need(cases and not any(c.find("skipped") is not None for c in cases),
                 field + ": empty or skipped tests")
            graded = classify.classify(str(report))
            if failing:
                need(len(graded.behaviour) == 1 and not graded.contract and not graded.passed,
                     "failing test must yield one BEHAVIOUR assertion failure")
            else:
                need(len(graded.passed) == 1 and not graded.contract and not graded.behaviour,
                     "passing test must yield one PASS")

    def compile_check(job):
        need(call(job, files=[seed["file"]]).get("errors") == [],
             "valid fixture must compile")
        def inspect(response):
            errors = response.get("errors")
            need(isinstance(errors, list) and errors, "compile error was not reported")
            need(any(e.get("kind") == "CONTRACT" and e.get("blame") == "builder"
                     and e.get("file") == seed["file"] and type(e.get("line")) is int
                     and e["line"] >= 1 and e.get("message") for e in errors),
                 "compile error needs CONTRACT builder blame and file/line")
        replace_check(job, seed["file"], spec["compile_error"], inspect)
        need(call(job, files=[seed["file"]]).get("errors") == [],
             "restored fixture must compile")

    def slice_check():
        target = {k: seed[k] for k in ("file", "symbol")}
        direct = call("slice", **target, rings=0).get("spans")
        need(isinstance(direct, list) and seed in direct and caller not in direct,
             "rings=0 must include the exact seed span without its caller")
        spans = call("slice", **target, rings=1).get("spans")
        need(isinstance(spans, list) and seed in spans and caller in spans,
             "rings=1 must include exact known seed and caller spans")
        for span in spans:
            name = relative(span["file"])
            path = project / name
            need(path.resolve().is_relative_to(project) and path.is_file(),
                 "slice file outside fixture")
            need(type(span["first"]) is int and type(span["last"]) is int
                 and 1 <= span["first"] <= span["last"] <= len(path.read_text(encoding="utf-8").splitlines()),
                 "slice span outside file")

    def seams():
        entries = edit_cache.validate_map(call("seams", spans=[seed]).get("entries"))
        need(any(e["file"] == seed["file"] and e["symbol"] == seed["symbol"]
                 and e["changed"] for e in entries), "seams missing changed seed signature")
        need(any(e["file"] == caller["file"] and e["symbol"] == caller["symbol"]
                 and not e["changed"] for e in entries), "seams missing caller signature")
        need(any(c["file"] == caller["file"] and c["caller"] == caller["symbol"]
                 and c["callee"] == seed["symbol"] and caller["first"] <= c["line"] <= caller["last"]
                 for e in entries for c in e["calls"]), "seams missing known caller edge")

    def literals():
        result = call("literals")
        need(isinstance(result.get("words"), dict)
             and all(result["words"].get(k) == v for k, v in spec["literal_words"].items()),
             "literal dialect translations missing")
        need(isinstance(result.get("errors"), list) and result["errors"]
             and all(isinstance(e, str) and e for e in result["errors"]), "core error names missing")

    def dead():
        original = source_path.read_bytes()
        try:
            source_path.write_bytes(spec["dead_source"].encode("utf-8"))
            need(call("compile", files=[seed["file"]]).get("errors") == [],
                 "dead-code fixture must compile")
            result = call("dead", file=seed["file"], apply=False)
            rows = result.get("diagnostics")
            need(isinstance(rows, list) and any(
                str(row.get("code", "")).upper() in {"DEAD_CODE", "UNREACHABLE"}
                or str(row.get("code", "")).upper().startswith("UNUSED") for row in rows),
                "dead code was not diagnosed")
            need(source_path.read_text(encoding="utf-8") == spec["dead_source"],
                 "dead apply=false modified source")
        finally:
            source_path.write_bytes(original)

    def mutants():
        original = source_path.read_bytes()
        text = original.decode("utf-8")
        variants = call("mutants", file=seed["file"], limit=12).get("mutants")
        need(isinstance(variants, list), "mutants must be a list")
        compiling, seen = 0, {text}
        try:
            for variant in variants:
                source = variant.get("source")
                need(isinstance(source, str) and source not in seen
                     and isinstance(variant.get("what"), str) and variant["what"],
                     "mutants need distinct changed sources and rule descriptions")
                seen.add(source)
                source_path.write_bytes(source.encode("utf-8"))
                errors = call("compile", files=[seed["file"]]).get("errors")
                need(isinstance(errors, list), "mutant compile needs errors list")
                if not errors:
                    compiling += 1
                if compiling >= MIN_MUTANTS:
                    return str(compiling) + " distinct mutants compile"
            need(False, f"need {MIN_MUTANTS} compiling mutants; got {compiling}")
        finally:
            source_path.write_bytes(original)

    checks = dict(detect=detect, setup=setup, test=tests,
                  compile=lambda: compile_check("compile"), check=lambda: compile_check("check"),
                  slice=slice_check, seams=seams, literals=literals, dead=dead, mutants=mutants)
    lines = []
    for job in JOBS:
        try:
            detail = checks[job]()
            lines.append("PASS " + job + (": " + detail if detail else ""))
        except (ValueError, OSError, RuntimeError, KeyError, TypeError, AttributeError, ET.ParseError,
                subprocess.TimeoutExpired) as exc:
            lines.append("FAIL " + job + ": " + str(exc).replace("\n", " "))
    (work / "probe.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return lines


def run(adapter_dir, *, work=None):
    # A generated adapter must not create bytecode beside shared harness code.
    before = os.environ.get("PYTHONDONTWRITEBYTECODE")
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        return _run(adapter_dir, work=work)
    finally:
        if before is None:
            os.environ.pop("PYTHONDONTWRITEBYTECODE", None)
        else:
            os.environ["PYTHONDONTWRITEBYTECODE"] = before


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("adapter_dir", type=Path)
    parser.add_argument("--work", type=Path, help="new directory; evidence is never deleted")
    args = parser.parse_args(argv)
    try:
        lines = run(args.adapter_dir, work=args.work)
    except (OSError, ValueError) as exc:
        print("FAIL adapter: " + str(exc))
        return 1
    print("\n".join(lines))
    return int(any(line.startswith("FAIL ") for line in lines))


if __name__ == "__main__":
    raise SystemExit(main())
