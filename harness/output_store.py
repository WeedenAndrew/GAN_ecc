#!/usr/bin/env python3
"""Full command evidence on disk, bounded summaries in callers that opt in.

    python harness/output_store.py show RUN_DIR SHA
    python harness/output_store.py search RUN_DIR SHA QUERY [-k 4]

This module does not decide what a role may read. Callers must enforce their
existing information boundaries before storing or forwarding any evidence.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

BUDGET = 3000
CHUNK = 4000
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def chunks(text: str) -> list[tuple[int, str]]:
    """Keep line and heading boundaries where possible; split oversized lines."""
    out, pending, first, line = [], "", 1, 1
    for raw in text.splitlines(keepends=True):
        if pending and (len(pending) + len(raw) > CHUNK or re.match(r"^#{1,6} ", raw)):
            out.append((first, pending))
            pending = ""
        while len(raw) > CHUNK:
            out.append((line, raw[:CHUNK]))
            raw = raw[CHUNK:]
        if not pending:
            first = line
        pending += raw
        line += 1
    if pending:
        out.append((first, pending))
    return out


def _connect(run_dir: Path) -> sqlite3.Connection:
    db = sqlite3.connect(run_dir / "evidence" / "evidence.sqlite")
    db.execute("CREATE TABLE IF NOT EXISTS logs (sha TEXT PRIMARY KEY)")
    db.execute("CREATE TABLE IF NOT EXISTS calls (sha TEXT, role TEXT, name TEXT, exit_code INTEGER)")
    db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS chunks USING fts5(sha UNINDEXED, line UNINDEXED, text)")
    return db


def _resolve(run_dir: Path, sha: str) -> Path:
    sha = sha.removeprefix("evidence:")
    if not re.fullmatch(r"[0-9a-f]{12,64}", sha):
        raise ValueError("evidence SHA must be 12 to 64 lowercase hexadecimal characters")
    paths = list((run_dir / "evidence" / "logs").glob(sha + "*.log"))
    if len(paths) != 1:
        raise ValueError("evidence SHA is missing or ambiguous")
    path = paths[0]
    if hashlib.sha256(path.read_bytes()).hexdigest() != path.stem:
        raise ValueError("evidence log does not match its SHA")
    return path


def show(run_dir: Path | str, sha: str) -> str:
    return _resolve(Path(run_dir), sha).read_bytes().decode("utf-8")


def search(run_dir: Path | str, sha: str, query: str, k: int = 4) -> list[dict]:
    run_dir = Path(run_dir).resolve()
    digest = _resolve(run_dir, sha).stem
    # Quote words as literals: a diagnostic is not an FTS expression or SQL.
    words = re.findall(r"\w+", query, re.UNICODE)[:32]
    if not words or k <= 0:
        return []
    match = " OR ".join('"' + word + '"' for word in words)
    with sqlite3.connect(f"{(run_dir / 'evidence' / 'evidence.sqlite').as_uri()}?mode=ro", uri=True) as db:
        rows = db.execute("SELECT line, text FROM chunks WHERE chunks MATCH ? AND sha = ? "
                          "ORDER BY bm25(chunks), rowid LIMIT ?", (match, digest, k)).fetchall()
    return [{"sha": digest, "line": int(line), "text": text} for line, text in rows]


def _junit(text: str) -> tuple[str, list[str]] | None:
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return None
    if root.tag not in ("testsuite", "testsuites"):
        return None
    cases = list(root.iter("testcase"))
    failures, failed, skipped = [], 0, 0
    for case in cases:
        node = case.find("failure")
        if node is None:
            node = case.find("error")
        if node is not None:
            failed += 1
            name = "::".join(filter(None, [case.get("classname"), case.get("name")]))
            location = ":".join(filter(None, [case.get("file"), case.get("line")]))
            failures.append(f"{name} {location}\n{node.get('message', '')}\n{node.text or ''}")
        elif case.find("skipped") is not None:
            skipped += 1
    return f"tests: {len(cases)}, passed: {len(cases) - failed - skipped}, failed: {failed}, skipped: {skipped}", failures


def _dart(text: str) -> tuple[str, list[str]] | None:
    tests, suites, errors, done = {}, {}, {}, {}
    for line in text.splitlines():
        if not line.lstrip().startswith("{"):
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if not isinstance(row, dict):
            continue
        kind = row.get("type")
        if kind == "suite":
            suite = row.get("suite", {})
            suites[suite.get("id")] = suite.get("path", "")
        elif kind == "testStart":
            test = row.get("test", {})
            tests[test.get("id")] = test
        elif kind == "error":
            errors.setdefault(row.get("testID"), []).append(str(row.get("error", "")) + "\n" + str(row.get("stackTrace", "")))
        elif kind == "testDone" and not row.get("hidden"):
            done[row.get("testID")] = row
    if not tests and not done:
        return None
    failures, passed, skipped = [], 0, 0
    for tid in dict.fromkeys([*done, *errors]):
        row, test = done.get(tid, {}), tests.get(tid, {})
        if row.get("skipped"):
            skipped += 1
        elif row.get("result") == "success" and tid not in errors:
            passed += 1
        else:
            location = str(test.get("url") or suites.get(test.get("suiteID"), ""))
            if test.get("line") is not None:
                location += ":" + str(test["line"])
            failures.append(f"{test.get('name', tid)} {location}\n" + "\n".join(errors.get(tid, [])))
    return f"tests: {passed + skipped + len(failures)}, passed: {passed}, failed: {len(failures)}, skipped: {skipped}", failures


def _pytest_json(text: str) -> tuple[str, list[str]] | None:
    try:
        report = json.loads(text)
    except ValueError:
        return None
    if not isinstance(report, dict) or not isinstance(report.get("tests"), list):
        return None
    counts, failures = {}, []
    for test in report["tests"]:
        if not isinstance(test, dict):
            continue
        outcome = test.get("outcome", "unknown")
        counts[outcome] = counts.get(outcome, 0) + 1
        if outcome not in ("passed", "skipped", "xfailed"):
            detail = test.get("call") or test.get("setup") or {}
            failures.append(f"{test.get('nodeid', '?')} line {test.get('lineno', '?')}\n"
                            + str(detail.get("longrepr", detail.get("crash", ""))))
    return "tests: " + ", ".join(f"{count} {kind}" for kind, count in counts.items()), failures


def _pytest(text: str) -> tuple[str, list[str]] | None:
    counts = re.findall(r"\b\d+ (?:passed|failed|skipped|errors?|xfailed|xpassed|deselected)\b", text)
    failures = re.findall(r"^FAILED (.+)$", text, re.M)
    # Failure sections precede pytest's short summary; retain their error and
    # location lines even when a long capture buries them in the middle.
    sections = re.split(r"^_{3,}\s+(.+?)\s+_{3,}\s*$", text, flags=re.M)
    details = []
    for i in range(1, len(sections), 2):
        relevant = [line for line in sections[i + 1].splitlines()
                    if re.match(r"^E\s", line) or re.search(r"\.py:\d+:", line)]
        if relevant:
            details.append(sections[i] + "\n" + "\n".join(relevant))
    if not counts and not failures and not details:
        return None
    return "tests: " + (", ".join(counts[-10:]) or "counts unavailable"), details + failures


def _summary(text: str) -> tuple[str, list[str]]:
    clean = ANSI.sub("", text)
    parsed = (_junit(clean) or (_pytest_json(clean) if clean.lstrip().startswith("{") else None)
              or _dart(clean) or _pytest(clean))
    if parsed:
        return parsed
    return "tests: counts unavailable", []


def store(run_dir: Path | str, role: str, name: str, text: str, exit_code: int,
          budget: int = BUDGET) -> str:
    if budget < 128:
        raise ValueError("evidence budget must be at least 128 characters")
    run_dir = Path(run_dir).resolve()
    data = text.encode("utf-8")
    sha = hashlib.sha256(data).hexdigest()
    folder = run_dir / "evidence" / "logs"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{sha}.log"
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError("evidence log does not match its SHA")
    else:
        path.write_bytes(data)
    db = _connect(run_dir)
    try:
        with db:
            fresh = db.execute("INSERT OR IGNORE INTO logs VALUES (?)", (sha,)).rowcount
            if fresh:
                db.executemany("INSERT INTO chunks (sha, line, text) VALUES (?, ?, ?)",
                               [(sha, line, part) for line, part in chunks(text)])
            db.execute("INSERT INTO calls VALUES (?, ?, ?, ?)", (sha, role, name, exit_code))
    finally:
        db.close()
    counts, failures = _summary(text)
    header = f"exit code: {exit_code}\nevidence:{sha[:12]}\n"
    pieces = [counts[:400]]
    for failure in failures[:8]:
        pieces.append("failure: " + failure[:900])
    if not failures:
        lines = ANSI.sub("", text).splitlines()
        errors = [line[:240] for line in lines if re.search(r"error|fail|exception|assert", line, re.I)][:5]
        pieces += ["error lines:\n" + "\n".join(errors), "head:\n" + text[:600], "tail:\n" + text[-600:]]
    return (header + "\n".join(pieces))[:budget - 1]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("show", "search"))
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("sha")
    parser.add_argument("query", nargs="?")
    parser.add_argument("-k", type=int, default=4)
    args = parser.parse_args(argv)
    try:
        if args.command == "show":
            sys.stdout.buffer.write(show(args.run_dir, args.sha).encode("utf-8"))
        else:
            if args.query is None:
                parser.error("search requires QUERY")
            print(json.dumps(search(args.run_dir.resolve(), args.sha, args.query, args.k), ensure_ascii=False))
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
