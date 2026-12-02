#!/usr/bin/env python3
"""mutation.py — Quest step 4: grade the tester's tests by planting bugs (Quest-Checks box 3).

    python harness/mutation.py --spec specs/<name>/spec.md --run-dir specs/<name>/run

overhead/mutate.py plants up to 80 single bugs in the accepted run/impl/feature.py
(a comparison one step off, an operator swapped, a constant changed, a return
emptied). The tester's run/tests/test_feature.py runs against each; a bug is caught
when any test fails (or the code hangs). Tests that already fail against the accepted
code are wrong tests: they are left out, as mutate.py does. A spec with resources is
graded inside one `nitric start` (nitric_pytest.py --mutants), like its round.

The score is caught / planted. With one suite, a planted bug that changes nothing
cannot be told from a missed one, so every survivor counts as missed: the score is
strict, and the survivors are listed for a human to read. The bar is 0.60
(GAN_MUTATION_BAR to change it; docs/archive/README-plan-2026-09-03.md:264).

The score and the survivors go to --save (default <run-dir>/mutation.json), which a
fresh run wipes before any agent starts (rounds.py), so neither agent sees them.
Exit 0: at or above the bar. Exit 1: below it. Exit 2: it could not be measured.
No model is called.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "overhead")]
import anchors  # noqa: E402  (the loop's runner choice)
import mutate as M  # noqa: E402
import target  # noqa: E402
import dart_grade  # noqa: E402
import adapter_grade  # noqa: E402
import classify  # noqa: E402

BAR = 0.60
LIMIT = 80


def bar() -> float:
    try:
        return float(os.environ.get("GAN_MUTATION_BAR") or BAR)
    except ValueError:
        return BAR


@dataclass
class Result:
    planted: int = 0
    killed: int = 0
    tests: int = 0
    wrong_tests: int = 0
    survivors: list[str] = field(default_factory=list)
    problem: str = ""

    @property
    def score(self) -> float:
        return self.killed / self.planted if self.planted else 0.0

    def summary(self, threshold: float) -> str:
        return (f"mutation score {self.score:.2f}: {self.killed} of {self.planted} planted bugs caught "
                f"(bar {threshold:.2f})")


def kills_in_nitric(tests: str, original: str, sources: list[str], python: str | None = None) -> dict:
    with tempfile.TemporaryDirectory(prefix="gan-mutants-") as d:
        rd = Path(d)
        (rd / "impl").mkdir()
        (rd / "tests").mkdir()
        (rd / "impl" / "feature.py").write_text(original, encoding="utf-8")
        (rd / "tests" / "test_feature.py").write_text(tests, encoding="utf-8")
        for n, src in enumerate(sources):
            (rd / "mutants" / f"m{n:03d}").mkdir(parents=True)
            (rd / "mutants" / f"m{n:03d}" / "feature.py").write_text(src, encoding="utf-8")
        p = subprocess.run([sys.executable, str(HERE / "nitric_pytest.py"), "--run-dir", ".", "--mutants"]
                           + (["--python", python] if python else []), cwd=rd,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        out = rd / "mutants.json"
        if not out.is_file():
            raise RuntimeError("the planted bugs could not be graded inside nitric start: "
                               + " / ".join((p.stdout + p.stderr).strip().splitlines()[-3:])[:300])
        res = json.loads(out.read_text(encoding="utf-8"))
        if "error" in res or len(res.get("kills", [])) != len(sources):
            raise RuntimeError("the planted bugs could not be graded inside nitric start: "
                               + str(res.get("error", "a result is missing"))[-300:])
        return res


DART_LIMIT = 40          # each Dart bug is one `dart test` compile, so fewer are planted


def measure_dart(run_dir: Path, limit: int = DART_LIMIT, adapter=None) -> Result:
    """A `## Language` dart spec: dart_mutate.py plants the bugs and runs `dart test` on each.
    A bug that does not compile is neither caught nor missed, so it is not counted."""
    import dart_mutate as D
    impl, tests = run_dir / "impl" / "feature.dart", run_dir / "tests" / "feature_test.dart"
    for f, what in ((impl, "accepted code"), (tests, "tester's tests")):
        if not f.is_file():
            return Result(problem=f"no {what} at {f}")
    original, suite = impl.read_text(encoding="utf-8"), tests.read_text(encoding="utf-8")
    try:
        planted = (adapter.call("mutants", source=original, limit=limit)["mutants"]
                   if adapter is not None else D.mutants(original, limit))
    except ValueError as exc:
        return Result(problem=f"the accepted code cannot be read: {exc}")
    if not planted:
        return Result(problem="the accepted code has no place to plant a bug, so its tests cannot be graded")
    try:
        k = D.kills(suite, original, [m["source"] for m in planted])
    except (RuntimeError, SystemExit) as exc:
        return Result(problem=str(exc))
    if k["tests"] == 0:
        return Result(problem="no test ran against the accepted code")
    pairs = [(m, x) for m, x in zip(planted, k["kills"]) if x is not None]
    if not pairs:
        return Result(problem="none of the planted bugs compiled, so the tests cannot be graded")
    return Result(planted=len(pairs), killed=sum(1 for _, x in pairs if x), tests=k["tests"],
                  wrong_tests=k["wrong_tests"], survivors=[m["what"] for m, x in pairs if not x])


def measure_adapter(spec: Path, run_dir: Path, limit: int) -> Result:
    result = Result()
    try:
        feature = adapter_grade.open_feature(spec)
        evidence = json.loads((run_dir / "rounds.json").read_text(encoding="utf-8"))
        if not isinstance(evidence, dict) or any(evidence.get(k) != v for k, v in feature.evidence.items()):
            return Result(problem="adapter admission or hash differs from the graded run")
        impl = run_dir / "impl" / Path(feature.implementation).name
        tests = run_dir / "tests" / Path(feature.test).name
        with tempfile.TemporaryDirectory(prefix="gan-adapter-mutants-") as staging:
            run = Path(staging)
            project = run / "adapter-project"
            report, diagnostics = adapter_grade.grade(
                feature, run, tests.read_text(encoding="utf-8"), impl.read_text(encoding="utf-8"))
            baseline = classify.classify(report)
            if diagnostics or not baseline.passed or baseline.behaviour or baseline.contract:
                return Result(problem="adapter mutation grading requires a clean baseline")
            result.tests = len(baseline.passed)
            expected = sorted(baseline.passed)
            variants = feature.adapter.call(
                "mutants", project=project, file=feature.implementation, limit=limit)["mutants"]
            for index, variant in enumerate(variants):
                adapter_grade.put(project, feature.implementation, variant["source"])
                if feature.check(project):
                    continue
                report = run / f"mutant-{index}.xml"
                feature.test_report(project, report)
                scored = classify.classify(report)
                ran = sorted(scored.passed + [name for name, _ in scored.behaviour])
                if scored.contract or ran != expected:
                    raise ValueError("adapter mutant did not produce a comparable JUnit suite")
                result.planted += 1
                if scored.behaviour:
                    result.killed += 1
                else:
                    result.survivors.append(variant["what"])
    except adapter_grade.TOOL_ERRORS as exc:
        return Result(problem=str(exc))
    if not result.planted:
        result.problem = "none of the planted bugs compiled, so the tests cannot be graded"
    return result


def measure(spec: Path, run_dir: Path, limit: int = LIMIT) -> Result:
    if adapter_grade.language(spec) not in adapter_grade.CORE:
        return measure_adapter(spec, run_dir, limit)
    if dart_grade.language(spec) == "dart":
        if anchors.section_lines(spec.read_text(encoding="utf-8"), "Edit") is not None:
            import adapters
            return measure_dart(run_dir, adapter=adapters.load("dart"))
        return measure_dart(run_dir)
    impl, tests = run_dir / "impl" / "feature.py", run_dir / "tests" / "test_feature.py"
    for f, what in ((impl, "accepted code"), (tests, "tester's tests")):
        if not f.is_file():
            return Result(problem=f"no {what} at {f}")
    original, suite = impl.read_text(encoding="utf-8"), tests.read_text(encoding="utf-8")
    try:
        planted = M.mutants(original, limit)
    except SyntaxError as exc:
        return Result(problem=f"the accepted code does not parse: {exc}")
    if not planted:
        return Result(problem="the accepted code has no place to plant a bug, so its tests cannot be graded")
    sources = [m["source"] for m in planted]
    # the spec's own interpreter (target.grader): the target's venv for a ## Target spec
    in_nitric = anchors.runner(spec) == "nitric"
    g = target.grader(spec, nitric=in_nitric)
    if g["problem"]:
        return Result(planted=len(planted), problem=g["problem"])
    try:
        k = (kills_in_nitric(suite, original, sources, g["python"] if g["own"] else None) if in_nitric
             else M.kills(suite, original, sources, python=g["python"]))
    except RuntimeError as exc:
        return Result(planted=len(planted), problem=str(exc))
    if k["tests"] == 0:
        return Result(planted=len(planted), problem="no test ran against the accepted code")
    ks = k["kills"]
    return Result(planted=len(planted), killed=sum(1 for x in ks if x), tests=k["tests"],
                  wrong_tests=k["wrong_tests"], survivors=[m["what"] for m, x in zip(planted, ks) if not x])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--spec", type=Path, required=True)
    ap.add_argument("--run-dir", type=Path, required=True)
    ap.add_argument("--save", type=Path, default=None)
    a = ap.parse_args(argv)
    threshold = bar()
    r = measure(a.spec, a.run_dir)
    save = a.save or a.run_dir / "mutation.json"
    record = {"score": round(r.score, 4), "bar": threshold, "planted": r.planted, "caught": r.killed,
              "tests": r.tests, "wrong_tests": r.wrong_tests, "survivors": r.survivors, "problem": r.problem}
    try:
        save.parent.mkdir(parents=True, exist_ok=True)
        save.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass
    if r.problem:
        print(f"REFUSED: {r.problem}")
        return 2
    if r.wrong_tests:
        print(f"note: {r.wrong_tests} of {r.tests} test(s) fail against the accepted code and were left out")
    print(r.summary(threshold))
    return 0 if r.score >= threshold else 1


if __name__ == "__main__":
    raise SystemExit(main())
