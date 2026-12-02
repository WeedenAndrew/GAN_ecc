"""Grade clean-room feature projects through version-1 language adapters."""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tomllib
import xml.etree.ElementTree as ET

import adapters
import classify
import dart_grade
import target

HERE = Path(__file__).resolve().parent
CORE = {"python", "dart"}
TOOL_ERRORS = (OSError, ValueError, KeyError, TypeError, RuntimeError, ET.ParseError,
               subprocess.TimeoutExpired)


def language(spec):
    text = Path(spec).read_text(encoding="utf-8")
    value = target.section(text, "Language")
    if value is None:
        return "python"
    header = value.strip()
    legacy = re.match(r"\x60?(dart|python)\b", header, re.I)
    if legacy:
        return legacy[1].lower()
    if not header:
        return "python"
    match = re.fullmatch(r"(\x60?)([A-Za-z][A-Za-z0-9_]*)\1", header)
    if not match:
        raise ValueError("## Language must name one adapter directory")
    return match[2].lower()


def trial_path(spec):
    spec = Path(spec).resolve()
    return (spec.name == "spec.md" and spec.parent.parent == HERE.resolve() / "specs"
            and spec.parent.name.startswith("trial-") and len(spec.parent.name) > len("trial-"))


def trial_requested(spec):
    requested = os.environ.get("GAN_ADAPTER_TRIAL") == "1"
    if requested and not trial_path(spec):
        raise ValueError("GAN_ADAPTER_TRIAL=1 requires a spec directly under harness/specs/trial-*")
    return requested


def project_path(name):
    if not isinstance(name, str) or not re.fullmatch(r"[\w.-]+(?:/[\w.-]+)*", name, re.ASCII):
        raise ValueError(f"invalid adapter project path: {name!r}")
    path = PurePosixPath(name)
    if path.as_posix() != name or any(p.endswith(".") for p in name.split("/")):
        raise ValueError(f"invalid adapter project path: {name!r}")
    return name


@dataclass(frozen=True)
class Feature:
    adapter: adapters.Adapter
    evidence: dict
    name: str
    implementation: str
    test: str
    test_instruction: str
    files: dict

    def prompt(self, role):
        if role == "tester":
            return (f"Write {self.name} tests for {self.test}. {self.test_instruction} "
                    f"The implementation file is {self.implementation} in the project.")
        return f"Implement the specification in {self.name} for {self.implementation} in the project."

    def prepare(self, project):
        project.mkdir(parents=True)
        for name, source in {**self.files, self.implementation: ""}.items():
            put(project, name, source)
        self.adapter.call("setup", project=project)

    def check(self, project):
        rows = []
        for job in ("compile", "check"):
            response = self.adapter.call(job, project=project, files=[self.implementation, self.test])
            errors = response["errors"]
            if not isinstance(errors, list) or (not errors and response.get("ok") is False):
                raise ValueError(f"{job} did not return attributable diagnostics")
            for row in errors:
                if row["kind"] != "CONTRACT" or row["blame"] not in {"tester", "builder"}:
                    raise ValueError(f"{job} returned a diagnostic without CONTRACT blame")
                if row not in rows:
                    rows.append(row)
        # Test errors caused by invalid builder code cannot justify a tester rewrite.
        builder_errors = [row for row in rows if row["blame"] == "builder"]
        return builder_errors or rows

    def test_report(self, project, report):
        response = self.adapter.call("test", project=project, report=report, ids=[self.test])
        report.write_text(response["junit"], encoding="utf-8")
        root = ET.parse(report).getroot()
        if root.tag not in {"testsuite", "testsuites"}:
            raise ValueError("adapter test did not return a JUnit suite")
        if any(not case.get("name") for case in root.iter("testcase")):
            raise ValueError("adapter JUnit contains an unnamed test")


def open_feature(spec):
    lang = language(spec)
    requested = trial_requested(spec)
    if lang in CORE:
        return None

    root = adapters.HERE / lang
    if root.resolve(strict=True) != adapters.HERE.resolve() / lang:
        raise ValueError("adapter directory must be inside harness/adapters")
    sha = adapters.digest(root) if requested else None
    trial = requested and not adapters.admission(lang, sha)
    if trial:
        adapter, manifest = adapters._read(root)
    else:
        adapter = adapters.load(lang)
        with (root / "adapter.toml").open("rb") as source:
            manifest = tomllib.load(source)
        sha = adapters.digest(root)
        if not adapters.admission(lang, sha):
            raise ValueError("adapter admission or hash changed after load")

    text = Path(spec).read_text(encoding="utf-8")
    if not dart_grade.resources_none(spec):
        raise ValueError(f"{lang} feature runs require ## Resources none")
    if target.section(text, "Target") is not None or target.section(text, "Edit") is not None:
        raise ValueError(f"{lang} feature runs require a standalone spec")
    layout = manifest.get("gan")
    if not isinstance(layout, dict):
        raise ValueError(f"adapter {lang} requires a [gan] feature layout")
    name, instruction = layout["name"], layout["test_instruction"]
    for field in (name, instruction):
        if not isinstance(field, str) or not field.strip() or any(ord(c) < 32 for c in field):
            raise ValueError(f"adapter {lang} needs single-line GAN prompt fields")
    implementation = project_path(layout["implementation"])
    test = project_path(layout["test"])
    files = layout.get("files", {})
    if not isinstance(files, dict) or not all(isinstance(value, str) for value in files.values()):
        raise ValueError("adapter [gan.files] must map project paths to text")
    paths = [project_path(p).lower() for p in (implementation, test, *files)]
    if len(set(paths)) != len(paths) or any(
            a.startswith(b + "/") for a in paths for b in paths if a != b):
        raise ValueError("adapter GAN layout has overlapping project paths")
    evidence = {"trial": trial, "adapter_language": lang, "adapter_sha256": sha,
                "adapter_status": manifest.get("status", "unspecified")}
    return Feature(adapter, evidence, name, implementation, test, instruction, files)


def header(feature):
    evidence = feature.evidence
    identity = f"{evidence['adapter_language']} {evidence['adapter_sha256']}"
    return f"TRIAL (unsigned adapter {identity})" if evidence["trial"] else f"Adapter ({identity})"


def suite_digest(tests):
    return hashlib.sha256(tests.encode("utf-8")).hexdigest()


def prior_tests(feature, spec_dir):
    test = Path(feature.test)
    evidence = HERE / "evidence"
    found = sorted(str(path) for path in evidence.glob(f"{spec_dir.name}-*/**/{test.name}"))
    stub = spec_dir / "stub" / ("test_stub" + test.suffix)
    return found + ([str(stub)] if stub.is_file() else [])


def put(project, name, source):
    path = project / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf-8")


def grade(feature, run, tests, implementation):
    sha = adapters.digest(feature.adapter.root)
    if (sha != feature.evidence["adapter_sha256"]
            or (not feature.evidence["trial"] and not adapters.admission(feature.adapter.root.name, sha))):
        raise ValueError("adapter admission or hash changed after preflight")
    project = run / "adapter-project"
    report = run / "report.xml"
    feature.prepare(project)
    put(project, feature.implementation, implementation)
    put(project, feature.test, tests)
    diagnostics = feature.check(project)
    if diagnostics:
        suite = ET.Element("testsuite", name="adapter compile/check")
        for index, row in enumerate(diagnostics, 1):
            who = row["blame"]
            case = ET.SubElement(suite, "testcase", name=f"{who}-compile-{index}")
            node = ET.SubElement(case, "error", {"gan-blame": who, "message": "CompileError"})
            node.text = f"{row['file']}:{row['line']} {row['message']}"
        ET.ElementTree(suite).write(report, encoding="utf-8")
    else:
        feature.test_report(project, report)
    return report, diagnostics


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def marked_trial(run):
    """Use run evidence even when this process has no trial environment."""
    for file in ("run.json", "preflight.json", "rounds.json"):
        path = run / file
        if path.is_file():
            record = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(record, dict):
                raise ValueError(f"invalid run evidence in {file}")
            if record.get("trial"):
                return True
    return False


def main(argv):
    command, spec, *args = argv
    spec = Path(spec)
    try:
        if command == "lang":
            trial_requested(spec)
            print(language(spec))
            return 0
        if command == "quest":
            if marked_trial(Path(args[0])) or (trial_path(spec) and language(spec) not in CORE):
                raise ValueError("trial runs cannot be published")
            if language(spec) not in CORE:
                raise ValueError("adapter runs require language-specific Quest anchor grading")
            return 0
        run = spec.parent / "run"
        feature = open_feature(spec)
        if feature is None:
            raise ValueError("adapter feature layout requested for a built-in language")
        impl, test = Path(feature.implementation).name, Path(feature.test).name
        if command == "preflight":
            if args != ["--stub"] and prior_tests(feature, spec.parent):
                raise ValueError("earlier tests are visible to the builder")
            run.mkdir()
            write_json(run / "preflight.json", feature.evidence)
            write_json(run / "rounds.json", {**feature.evidence, "verdict": "PENDING"})
            print("\n".join((header(feature), feature.name, impl, test,
                             feature.prompt("tester"), feature.prompt("builder"))))
            return 0
        if command == "grade":
            saved = json.loads((run / "preflight.json").read_text(encoding="utf-8"))
            if saved != feature.evidence:
                raise ValueError("adapter admission or hash changed after preflight")
            implementation = (run / "impl" / impl).read_text(encoding="utf-8")
            tests = (run / "tests" / test).read_text(encoding="utf-8")
            report, _ = grade(feature, run, tests, implementation)
            result = classify.classify(report)
            counts = {k: len(getattr(result, k)) for k in ("passed", "contract", "behaviour")}
            verdict = "PASS" if counts["passed"] and not (counts["contract"] or counts["behaviour"]) else "HALT"
            write_json(run / "rounds.json", {**feature.evidence, "verdict": verdict,
                                              "rounds": [{"round": 1, **counts}]})
            return 0 if counts["passed"] or counts["contract"] or counts["behaviour"] else 3
        raise ValueError(f"unknown adapter feature command: {command}")
    except TOOL_ERRORS as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
