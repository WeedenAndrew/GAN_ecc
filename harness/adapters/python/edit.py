"""Python report handling for the shared edit round and cleanup transaction."""
from pathlib import Path
import json
import re
import shutil
import uuid

import adapters
import classify
import ratchet
from adapters.python.index import source_files


def inventory(project):
    return adapters.load("python").call("test", project=str(project))["inventory"]


def grade(config, built, tests, spec, run):
    import sealed
    out = {"ifc_blocked": bool(built["refusal"]), "ifc": built["refusal"], "ifc_exceptions": [],
           "results": [], "report": "", "classify": "", "leftover": [], "outside": []}
    if built["refusal"]:
        return out
    work = Path(built["work"])
    adapter = adapters.load("python")
    existing = adapter.call("test", project=str(work))
    regressions = [name for name in config["passed_before"] if not existing["inventory"].get(name)]
    test = work / "tests" / "test_gan_edit.py"
    if test.exists():
        raise ValueError("reserved tests/test_gan_edit.py already exists")
    test.parent.mkdir(parents=True, exist_ok=True)
    test.write_text(tests, encoding="utf-8")
    report = run / ("edit-report-" + uuid.uuid4().hex + ".xml")
    try:
        files = sorted({s["file"] for s in config["spans"]} |
                       {f for f in config["new_files"] if (work / f).is_file()})
        checked = adapter.call("check", project=str(work), files=files)
        if checked["errors"]:
            # Diagnostic source excerpts and import output are not feedback.
            results = [ratchet.Outcome(e["file"], "", "contract-" + e["blame"],
                                      e["code"], "", e["message"]) for e in checked["errors"]]
            generated = {"failures": []}
        else:
            generated = adapter.call("test", project=str(work),
                                     ids=["tests/test_gan_edit.py"], report=str(report))
            results = ratchet.outcomes(str(report), spec)
            declared = classify.declared_names(spec)
            definitions = classify.test_file_defs(test.parent)
            for outcome in results:
                if outcome.kind.startswith("contract-"):
                    who, why = classify.attribute_contract(outcome.raw, declared, definitions)
                    outcome.kind, outcome.why = "contract-" + who, why
            out["report"] = generated["junit"]
        results += [ratchet.Outcome("frozen::" + name, "", "behaviour", "Regression", "")
                    for name in regressions]
        out["results"] = [o.__dict__ for o in results]
        out["classify"] = (f"edit tests: {sum(o.kind == 'pass' for o in results)} passed; "
                           f"{len(regressions)} frozen regressions")
        failures = [f for f in generated["failures"] if f["name"].startswith("test_seam_")]
        # Only tests frozen as passing can expand the next round's authority.
        failures += [f for f in existing["failures"] if f["id"] in regressions]
        locations = "\n".join(f["detail"] for f in failures).replace("\\", "/")
        paths = re.findall(r"(?m)^\s*(.+?\.py):\d+:", locations)
        paths += re.findall(r'File "([^"]+\.py)", line \d+', locations)
        source = {p.relative_to(work.resolve()).as_posix() for p in source_files(work)}
        allowed = {s["file"] for s in config["spans"]}
        outside = set()
        for name in paths:
            path = Path(name)
            path = path.resolve() if path.is_absolute() else (work / path).resolve()
            if path.is_relative_to(work.resolve()):
                relative = path.relative_to(work.resolve()).as_posix()
                if relative in source and relative not in allowed:
                    outside.add(relative)
        out["outside"] = sorted(outside)
    finally:
        # No agent runs during grading. Seal both source and JUnit before a
        # later builder can inspect the run's worktree or report directory.
        archive = Path(__file__).resolve().parents[3] / "_to_delete" / "universal-edit-mode" / uuid.uuid4().hex
        archive.mkdir(parents=True)
        for path in (test, report):
            if path.exists():
                path.write_text(json.dumps(sealed.seal({"text": path.read_text(encoding="utf-8")})),
                                encoding="utf-8")
                shutil.move(str(path), str(archive / path.name))
    return out
