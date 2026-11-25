"""The opt-in edit contract, shared by the preflight and round driver.

## Edit
- project `../project`                 (relative to spec.md)
- symbol `lib/price.dart` `price`       (repeatable)
- new `lib/extra.dart`                 (optional, repeatable)
"""
from pathlib import Path
import re

import edit_slice
import dart_grade
import target


def read(spec):
    spec = Path(spec)
    text = spec.read_text(encoding="utf-8")
    body = target.section(text, "Edit")
    if body is None:
        if not re.search(r"^## Edit[ \t]*$", text, re.M):
            return None
        body = ""
    if len(re.findall(r"^## Edit\s*$", text, re.M)) != 1:
        raise ValueError("## Edit must occur once")
    language = target.section(text, "Language") or ""
    if not re.match(r"\s*`?dart\b", language, re.I):
        raise ValueError("## Edit requires ## Language dart; Python edits are not supported")
    project, edits, new = None, [], []
    for line in body.splitlines():
        if not line.strip():
            continue
        match = re.fullmatch(r"\s*- (project|symbol|new) `([^`]+)`(?: `([^`]+)`)?\s*", line)
        if not match:
            raise ValueError("## Edit expects - project `folder`, - symbol `file` `name`, or - new `file`")
        kind, value, symbol = match.groups()
        if kind == "project":
            if project is not None or symbol:
                raise ValueError("## Edit needs exactly one project")
            project = (spec.parent / value).resolve()
        else:
            file = edit_slice._relative(value)
            if not file.startswith("lib/") or not file.endswith(".dart"):
                raise ValueError("## Edit files must be Dart source under lib/")
            if kind == "symbol":
                if not symbol or not re.fullmatch(r"[\w$.]+", symbol):
                    raise ValueError("## Edit symbol needs a declaration name")
                edits.append({"file": file, "symbol": symbol})
            else:
                if symbol:
                    raise ValueError("## Edit new takes only a file")
                new.append(file)
    if project is None or not edits:
        raise ValueError("## Edit needs a project and at least one symbol")
    if not (project / "pubspec.yaml").is_file():
        raise ValueError("## Edit project needs pubspec.yaml")
    for item in edits:
        file = project / item["file"]
        if not file.is_file() or not file.resolve().is_relative_to(project):
            raise ValueError("## Edit symbol file is missing or outside project")
    if len({(e['file'], e['symbol']) for e in edits}) != len(edits) or len(set(new)) != len(new):
        raise ValueError("## Edit contains duplicate entries")
    if any((project / file).exists() for file in new):
        raise ValueError("## Edit new file already exists")
    if not dart_grade.resources_none(spec):
        raise ValueError("Dart edit specs must declare ## Resources as none")
    return {"project": str(project), "edits": edits, "new_files": new}
