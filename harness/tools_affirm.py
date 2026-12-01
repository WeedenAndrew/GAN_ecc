"""The Overseer affirms each scanned tool for each role; only affirmed tools reach the roles.

Andrew 2026-12-01 12:51 AM: "ensure that gated tool usage is affirmed by passthrough from the
overseer to the builder and descriminator, based on what might help them based on their task".

  tools-scan          writes harness/specs/<spec>/tools.candidates.json (scanners.make_table)
  affirm(...)         the gan-staging tool affirm_tools: writes tools.json with the chosen subset,
                      affirmed_by "overseer", affirmed_at and the candidates file's sha256
  check(spec_dir)     rounds.py preflight: a non-empty tools.json must be affirmed against the
                      candidates file as it is now; an empty table needs no affirmation

A role's optional research note (a short result of a fail-<job>-<n> research question) rides in
the same table, so it is pinned and signed with it. No item may give the tester the builder's
code or the builder the tests: no filesystem, shell or git servers, and no config naming a run,
impl or tests path. Neither role's note may hold a test body or a run's test file content.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
REPO = Path(os.environ.get("GAN_AFFIRM_REPO", HERE.parent))
ROLES = ("builder", "tester")
WHY_MAX = 200
NOTE_MAX = 1500
SPEC_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}$")
# A server that can read or run anything on disk would hand one role the other's work.
CODE_ACCESS_NAME = re.compile(r"file-?system|\bfs\b|files?-?server|shell|bash|powershell|pwsh|terminal|"
                              r"\bcmd\b|\bexec\b|\bgit\b|github|gitlab", re.I)
CODE_ACCESS_PATH = re.compile(r"(^|[\\/\s\"'=:])(run|runs|impl|tests?)([\\/\s\"']|$)", re.I)
TOOL_FINDING = {"find-skills"}
TEST_TEXT = re.compile(r"def test_|assert ")
URL = re.compile(r"https?://\S+")
BODY_BUDGET = 2500


class Refused(ValueError):
    pass


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def spec_folder(spec: str) -> Path:
    if not isinstance(spec, str) or not SPEC_NAME.match(spec):
        raise Refused("spec must be a harness/specs folder name")
    folder = REPO / "harness" / "specs" / spec
    if not (folder / "spec.md").is_file():
        raise Refused(f"no harness/specs/{spec}/spec.md")
    return folder


# --- what a run's tests hold ---------------------------------------------------------------

def run_test_files(repo: Path | None = None):
    """Every file under a run's tests/ folder (harness/specs/*/run*/**/tests/**)."""
    root = (repo or REPO) / "harness" / "specs"
    for tests in sorted(root.glob("*/run*/**/tests")) if root.is_dir() else ():
        if tests.is_dir():
            yield from (p for p in sorted(tests.rglob("*")) if p.is_file())


def leaks_tests(text: str, repo: Path | None = None) -> str | None:
    """Why text may not reach a role (or a research question), or None. Refuses `def test_`,
    `assert `, a whole test file, or any line of 30+ characters from one that the spec does not
    itself say (import lines aside): those are test bodies and hidden expected values."""
    found = TEST_TEXT.search(text)
    if found:
        return f"it contains {found.group(0).strip()!r} (a test body)"
    flat = " ".join(text.split())
    for path in run_test_files(repo):
        try:
            content = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        spec_md = ""  # lines the spec itself states are not hidden
        for parent in path.parents:
            if (parent / "spec.md").is_file():
                spec_md = (parent / "spec.md").read_text(encoding="utf-8", errors="replace")
                break
        if content.strip() and " ".join(content.split()) in flat:
            return f"it holds the content of {path.relative_to(repo or REPO).as_posix()}"
        for line in content.splitlines():
            line = line.strip()
            for probe in (line, line[len("assert "):] if line.startswith("assert ") else ""):
                if len(probe) < 30 or probe.startswith(("import ", "from ", "#", "//")):
                    continue
                if probe in text and probe not in spec_md:  # a test line, or an assert's expected value
                    return f"it holds a line of {path.relative_to(repo or REPO).as_posix()}"
    return None


# --- candidates -> affirmed table ------------------------------------------------------------

def empty(table: dict) -> bool:
    roles = table.get("roles") or {}
    return not any((roles.get(r) or {}).get(k) for r in ROLES for k in ("skills", "mcp_servers", "note"))


def code_access(item: dict, kind: str) -> str | None:
    if CODE_ACCESS_NAME.search(item.get("name", "")):
        return f"{kind} `{item['name']}` reads or runs code (filesystem, shell or git)"
    if kind == "MCP server":
        config = item.get("config") or {}
        # the values that say what runs and where (command, args, url, env, cwd), not the key names
        values = [config.get("command"), config.get("url"), config.get("cwd"),
                  *(config.get("args") or []), *((config.get("env") or {}).values())]
        cfg = " ".join(str(v) for v in values if v)
        if CODE_ACCESS_NAME.search(cfg):
            return f"MCP server `{item['name']}`'s config runs a filesystem, shell or git tool"
        if CODE_ACCESS_PATH.search(cfg):
            return f"MCP server `{item['name']}`'s config names a run, impl or tests path"
    return None


def spec_words(spec_text: str) -> set:
    return {w.lower() for w in re.findall(r"[A-Za-z][A-Za-z0-9_]{3,}", spec_text)}


def check_note(role: str, note) -> dict | None:
    if note in (None, "", {}):
        return None
    if not isinstance(note, dict) or not isinstance(note.get("text"), str) or not note["text"].strip():
        raise Refused(f"{role} note must be {{text, research_run}}")
    text = note["text"].strip()
    if len(text) > NOTE_MAX:
        raise Refused(f"{role} note is {len(text)} chars; at most {NOTE_MAX}")
    if not URL.search(text):
        raise Refused(f"{role} note must cite its sources (at least one URL)")
    run = note.get("research_run")
    if not isinstance(run, str) or not re.fullmatch(r"research/runs/[A-Za-z0-9._-]{1,120}", run) \
            or not (REPO / run / "map.md").is_file():
        raise Refused(f"{role} note needs research_run: research/runs/<folder> holding the map.md it came from")
    leak = leaks_tests(text)
    if leak:
        raise Refused(f"{role} note refused: {leak}")
    if role == "tester" and ("```" in text or re.search(r"^\s*(def |class |import |from \S+ import )", text, re.M)):
        raise Refused("tester note may carry spec-level facts only: no code")
    return {"text": text, "research_run": run}


def build_note(role: str, skills: list, servers: list, research: dict | None) -> str:
    """The role's prompt note: the affirmed items with the Overseer's why, the first two skill
    bodies within the scanner's budget, then the research note."""
    lines = []
    if skills or servers:
        lines.append(f"Tools affirmed by the Overseer for the {role} (use them only if they help; "
                     "the house rules still win):")
        lines += [f"- skill `{s['name']}`: {s['why']}" for s in skills]
        lines += [f"- MCP server `{m['name']}`: {m['why']}" for m in servers]
        used = 0
        for s in skills[:2]:
            body = (s.get("body") or "")[: max(0, BODY_BUDGET - used)]
            if not body:
                break
            lines += ["", f"--- skill `{s['name']}` ---", body]
            used += len(body)
    if research:
        lines += (["", ""] if lines else []) + [f"Research note (from {research['research_run']}):", research["text"]]
    return "\n".join(lines)


def affirm(spec: str, builder: list, tester: list, builder_note=None, tester_note=None, now=None) -> dict:
    folder = spec_folder(spec)
    cand_path = folder / "tools.candidates.json"
    if not cand_path.is_file():
        raise Refused(f"no harness/specs/{spec}/tools.candidates.json; run the tools-scan check first")
    candidates = json.loads(cand_path.read_text(encoding="utf-8"))
    spec_text = (folder / "spec.md").read_text(encoding="utf-8")
    words = spec_words(spec_text)
    excluded = TOOL_FINDING | {x.get("name") for x in (candidates.get("generated_by") or {}).get("excluded_skills") or []}
    chosen = {"builder": builder, "tester": tester}
    notes = {"builder": check_note("builder", builder_note),
             "tester": check_note("tester", tester_note)}
    roles = {}
    for role in ROLES:
        items = chosen[role]
        if items is None:
            items = []
        if not isinstance(items, list):
            raise Refused(f"{role} must be a list of {{name, why}}")
        offered = candidates["roles"][role]
        by_skill = {s["name"]: s for s in offered.get("skills", [])}
        by_server = {m["name"]: m for m in offered.get("mcp_servers", [])}
        skills, servers, seen = [], [], set()
        for item in items:
            if not isinstance(item, dict):
                raise Refused(f"{role} items must be {{name, why}}")
            name, why = item.get("name"), item.get("why")
            if not isinstance(name, str) or not name:
                raise Refused(f"{role}: every item needs a name")
            if name in excluded:
                raise Refused(f"{name} is a tool-finding skill and can never be affirmed")
            if not isinstance(why, str) or not why.strip():
                raise Refused(f"{role} {name}: why is empty; name the part of the spec or task it helps with")
            why = why.strip()
            if len(why) > WHY_MAX:
                raise Refused(f"{role} {name}: why is {len(why)} chars; at most {WHY_MAX}")
            if not spec_words(why) & words:
                raise Refused(f"{role} {name}: why must name the part of the spec or task it helps with "
                              "(it shares no word with spec.md)")
            if name in seen:
                raise Refused(f"{role} {name}: listed twice")
            seen.add(name)
            if name in by_skill:
                base, kind, out = by_skill[name], "skill", skills
            elif name in by_server:
                base, kind, out = by_server[name], "MCP server", servers
            else:
                raise Refused(f"{name} is not a {role} candidate in tools.candidates.json")
            leak = code_access(base, kind)
            if leak:
                raise Refused(f"{role}: {leak}; it would give one role the other's code or tests")
            out.append({**{k: v for k, v in base.items() if k not in ("why", "reason", "body")},
                        "why": why, "scanner_why": base.get("why", ""), "scanner_reason": base.get("reason", ""),
                        **({"body": base["body"]} if base.get("body") else {})})
        note = build_note(role, skills, servers, notes[role])
        roles[role] = {"skills": [{k: v for k, v in s.items() if k != "body"} for s in skills],
                       "mcp_servers": servers, "note": note}
        if notes[role]:
            roles[role]["research"] = notes[role]
    when = (now or datetime.now(timezone.utc)).isoformat(timespec="seconds")
    table = {"version": 1, "generated_by": candidates.get("generated_by", {}),
             "affirmed_by": "overseer", "affirmed_at": when, "candidates_sha256": sha256_file(cand_path),
             "roles": roles}
    (folder / "tools.json").write_text(json.dumps(table, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"spec": spec, "tools_json_sha256": sha256_file(folder / "tools.json"),
            "builder": [x["name"] for x in roles["builder"]["skills"] + roles["builder"]["mcp_servers"]],
            "tester": [x["name"] for x in roles["tester"]["skills"] + roles["tester"]["mcp_servers"]],
            "notes": {r: bool(notes[r]) for r in ROLES}, "affirmed_at": when,
            "next": "run the spec-hashes check, then pin tools.json's sha256 in the job"}


def check(spec_dir: Path) -> dict:
    """rounds.py preflight gate. Returns {affirmed_by, affirmed_at}; raises Refused."""
    path = Path(spec_dir) / "tools.json"
    table = json.loads(path.read_text(encoding="utf-8"))
    if empty(table):
        return {"affirmed_by": table.get("affirmed_by"), "affirmed_at": table.get("affirmed_at")}
    if table.get("affirmed_by") != "overseer":
        raise Refused("tools.json is not affirmed by the Overseer; run affirm_tools (gan-staging) on "
                      "tools.candidates.json first")
    cand = Path(spec_dir) / "tools.candidates.json"
    if not cand.is_file() or sha256_file(cand) != table.get("candidates_sha256"):
        raise Refused("tools.json was affirmed against a different tools.candidates.json; run affirm_tools again")
    return {"affirmed_by": table["affirmed_by"], "affirmed_at": table.get("affirmed_at")}
