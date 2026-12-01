"""skills-scanner and mcp-scanner: what installed skills and MCP servers fit this spec (gan-spec-pipeline).

Tools table format (harness/specs/<name>/tools.json):
{
  "version": 1,
  "generated_by": {"scanner": "scanners.py", "version": "2", "inputs": {...},
                    "excluded_skills": [{"name": "find-skills", "reason": "Discovers or installs agent tools."}]},
  "roles": {"builder": {"skills": [{"name": "...", "why": "..."}],
             "mcp_servers": [{"name": "...", "config": {...}, "why": "..."}], "note": "..."},
             "tester": {"skills": [], "mcp_servers": [], "note": "..."}}
}
Worked example:
{
  "version": 1,
  "generated_by": {"scanner": "scanners.py", "version": "2", "inputs": {"spec": "spec.md", "spec_sha256": "<sha256>", "online": false, "project": null}, "excluded_skills": []},
  "roles": {
    "builder": {"skills": [{"name": "python-build", "why": "Python implementation guidance."}],
      "mcp_servers": [{"name": "docs", "config": {"command": "docs-mcp", "args": ["serve"]}, "why": "Finds the package documentation named by the spec."}],
      "note": "Use python-build and docs when useful."},
    "tester": {"skills": [{"name": "pytest", "why": "pytest test authoring guidance."}], "mcp_servers": [], "note": "Use pytest for test authoring."}
  }
}
The note is copied verbatim into that role's prompt. Run `checks/watch.sh` with `job: tools-scan`
and `filter: <spec-folder>` to write the candidates, harness/specs/<name>/tools.candidates.json:
the same shape, plus "candidates": true and each item's score and reason (skills also carry their
body). tools.json itself is written only by the Overseer's affirm_tools (harness/tools_affirm.py),
which keeps the affirmed subset; rounds.py refuses a non-empty tools.json it did not affirm.

    python harness/scanners.py SPEC [--project DIR] [--online] [--json]

Run once before a spec's first round when GAN_SCANNERS=1 (rounds.py). For each
role it builds a short tools note that goes into that role's prompt beside the
house rules, so each agent starts with what could help it in front of it.

  - skills-scanner: every SKILL.md under ~/.claude/skills, ~/.codex/skills,
    ~/.agents/skills, the project's .agents/skills and .claude/skills, and
    GAN_ecc's .claude/skills, ranked against the spec (BM25 over name and
    description). Testing skills go to the tester, the rest to the builder,
    so neither side is told about the other's work (skills/preflight's lesson).
    The top two per role carry their body, within a character budget.
  - mcp-scanner: MCP servers configured for Claude Code (~/.claude.json, the
    project's .mcp.json) and Codex (~/.codex/config.toml). Builder only: the
    tester runs with MCP off (--strict-mcp-config).
  - --online (GAN_SCANNERS_ONLINE=1): asks mcpmarket.com for skills and servers
    not installed. They are listed as candidates only: nothing is installed
    without Andrew. A failed lookup is recorded, never fatal.

No model is called. The notes hold names, descriptions and skill bodies only,
never a test or code from the run.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tomllib
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
SCANNER_VERSION = "2"
sys.path[:0] = [str(HERE), str(REPO / "research")]
from chunk_search import bm25  # noqa: E402

TEST_WORDS = re.compile(r"\b(test|tests|testing|tester|mock|mocks|mocking|coverage|assert\w*|fixture\w*|"
                        r"conformance|golden)\b", re.I)
KNOWN_MCP = {
    "dart": "Dart and Flutter tooling: analyzer errors, symbol lookup, dart/flutter test, runtime inspection",
}
# GAN_ecc's own process skills (the interview) are for Andrew, not for a builder or tester.
EXCLUDE = {"grill-me", "preflight-moved"}
# Words every spec or every skill shares: they rank nothing. The spec's language is added per scan.
STOP_TERMS = {"spec", "specs", "feature", "must", "return", "returns", "list", "int", "string", "value",
              "values", "pure", "function", "functions", "name", "names", "use", "using", "when", "only",
              "every", "each", "contract", "module", "public", "signature", "language", "none", "frozen",
              "side", "effects", "raises", "errors", "error", "argumenterror", "valueerror", "package",
              "packages", "lib", "test", "tests", "dart", "python", "flutter", "code", "file", "files",
              "implement", "implements", "source", "non", "if", "else", "then", "than", "with", "without",
              "from", "into", "that", "this", "these", "those", "not", "any", "all", "one", "two", "new",
              "add", "adds", "make", "makes", "get", "set", "app", "apps", "rules", "rule", "data", "type",
              "types", "case", "cases", "edge", "only", "same", "more", "less", "other", "about"}
TESTER_HINT = "unit test tests testing assertions edge cases matcher expect pytest"
BODY_BUDGET = 2500            # characters of skill bodies per role
NOTE_ITEMS = 5
TOOL_DISCOVERY_REASON = "Discovers or installs agent tools."
TOOL_DISCOVERY_TERMS = re.compile(
    r"\b(discover(?:y|ing)?|search(?:es|ed|ing)?|find(?:s|ing)?|install(?:s|ed|ing)?|add(?:s|ed|ing)?)\b.{0,80}\b(skills?|mcp servers?|plugins?|agent tools?|tools?)\b"
    r"|\b(skills?|mcp servers?|plugins?|agent tools?|tools?)\b.{0,80}\b(discover(?:y|ing)?|search(?:es|ed|ing)?|find(?:s|ing)?|install(?:s|ed|ing)?|add(?:s|ed|ing)?)\b",
    re.I,
)


def _frontmatter(text: str) -> dict:
    m = re.match(r"^---\s*\n(.*?)\n---", text, re.S)
    out = {}
    if m:
        for line in m.group(1).splitlines():
            k, _, v = line.partition(":")
            if v.strip():
                out[k.strip()] = v.strip().strip("'\"")
        # folded descriptions (description: >-) continue on indented lines
        fold = re.search(r"^description:\s*[>|]-?\s*\n((?:[ \t]+.*\n?)+)", m.group(1) + "\n", re.M)
        if fold:
            out["description"] = " ".join(l.strip() for l in fold.group(1).splitlines())
    return out


def skill_roots(project: Path | None) -> list[tuple[str, Path]]:
    home = Path(os.environ.get("GAN_SCAN_HOME") or Path.home())
    roots = [("claude", home / ".claude" / "skills"), ("codex", home / ".codex" / "skills"),
             ("agents", home / ".agents" / "skills"), ("gan_ecc", REPO / ".claude" / "skills")]
    if project:
        roots += [("project", project / ".agents" / "skills"), ("project", project / ".claude" / "skills")]
    return roots


def inventory_skills(project: Path | None) -> list[dict]:
    seen, out = set(), []
    for where, root in skill_roots(project):
        if not root.is_dir():
            continue
        for md in sorted(root.glob("*/SKILL.md")):
            text = md.read_text(encoding="utf-8", errors="replace")
            fm = _frontmatter(text)
            name = fm.get("name") or md.parent.name
            if name in seen or name in EXCLUDE or "tombstone" in text[:400]:
                continue
            seen.add(name)
            body = re.sub(r"^---\s*\n.*?\n---\s*\n", "", text, count=1, flags=re.S).strip()
            out.append({"kind": "skill", "name": name, "where": where, "description": fm.get("description", ""),
                        "body": body, "path": str(md)})
    return out


def inventory_mcp(project: Path | None) -> list[dict]:
    home = Path(os.environ.get("GAN_SCAN_HOME") or Path.home())
    found: dict[str, dict] = {}
    def add(name, config, where):
        cmd = " ".join([config.get("command", "")] + list(config.get("args", []))).strip()
        found.setdefault(name, {"kind": "mcp", "name": name, "where": where, "command": cmd,
                                "config": config, "description": KNOWN_MCP.get(name.lower(), f"MCP server ({cmd})")})
    for path, where in ((home / ".claude.json", "claude"), ((project / ".mcp.json") if project else None, "project")):
        if path and path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                continue
            servers = dict(data.get("mcpServers") or {})
            if project and where == "claude":
                servers.update(((data.get("projects") or {}).get(str(project)) or {}).get("mcpServers") or {})
            for name, cfg in servers.items():
                add(name, cfg, where)
    toml = home / ".codex" / "config.toml"
    if toml.is_file():
        try:
            codex_cfg = tomllib.loads(toml.read_text(encoding="utf-8", errors="replace"))
        except (tomllib.TOMLDecodeError, OSError):
            codex_cfg = {}
        for name, cfg in (codex_cfg.get("mcp_servers") or {}).items():
            add(name, cfg, "codex")
    return list(found.values())


def spec_query(spec_text: str) -> str:
    """The words that say what the spec is about: its title, what it must do, its contract and language."""
    keep = []
    for head in ("# ", "## What it must do", "## Contract", "## Language", "## Edit", "## Non-functional"):
        i = spec_text.find(head)
        if i == -1:
            continue
        j = spec_text.find("\n## ", i + 1)
        keep.append(spec_text[i: j if j != -1 else len(spec_text)][:1500])
    return "\n".join(keep) or spec_text[:3000]


def clean_query(query: str) -> str:
    words = re.findall(r"[A-Za-z][A-Za-z0-9]+", query)
    return " ".join(w for w in words if w.lower() not in STOP_TERMS)


def rank(items: list[dict], query: str, k: int = 3, floor: float = 0.0, share: float = 0.35,
         min_terms: int = 2) -> list[dict]:
    """BM25 over name + description. Keeps a hit only above an absolute floor and a share of the
    best, and only when it shares at least `min_terms` distinct meaningful words with the query:
    one shared word is usually a coincidence ("split" a path vs "split" a roll)."""
    from chunk_search import tokens
    text = lambda it: f"{it['name'].replace('-', ' ')} {it['description']}"
    docs = [(i, text(it)) for i, it in enumerate(items)]
    hits = bm25(docs, query, k=k)
    if not hits:
        return []
    qt = set(tokens(query)) - STOP_TERMS
    best = hits[0][0]
    return [items[i] | {"score": round(sc, 3)} for sc, i in hits
            if sc >= floor and sc >= share * best and len(qt & (set(tokens(text(items[i]))) - STOP_TERMS)) >= min_terms]


def online(query: str, fetch=None, timeout: float = 8.0) -> dict:
    """mcpmarket.com search: slugs of skills and servers. Candidates only; failures are recorded."""
    terms = " ".join(list(dict.fromkeys(re.findall(r"[A-Za-z]{4,}", query)))[:6])
    url = "https://mcpmarket.com/search?q=" + urllib.parse.quote(terms)
    try:
        if fetch is None:
            req = urllib.request.Request(url, headers={"User-Agent": "GAN_ecc-scanner/1"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                html = r.read(400_000).decode("utf-8", "replace")
        else:
            html = fetch(url)
    except Exception as exc:          # a lookup that fails is recorded, never fatal
        return {"url": url, "error": f"{type(exc).__name__}: {exc}"[:200], "skills": [], "servers": []}
    skills = list(dict.fromkeys(re.findall(r"/tools/skills/([a-z0-9][a-z0-9-]{2,80})", html)))[:5]
    servers = list(dict.fromkeys(re.findall(r"/server/([a-z0-9][a-z0-9-]{2,80})", html)))[:5]
    return {"url": url, "error": "", "skills": skills, "servers": servers}


def _note(role: str, skills: list[dict], mcp: list[dict]) -> str:
    if not skills and not mcp:
        return ""
    lines = [f"Tools that may help with this spec (found by GAN_ecc's scanners, for the {role}; use them only "
             f"if they help, and the house rules still win):"]
    lines += [f"- skill `{s['name']}`: {s['description'][:220]}" for s in skills]
    lines += [f"- MCP server `{m['name']}`: {m['description'][:220]}" for m in mcp]
    used = 0
    for s in skills[:2]:
        body = s["body"][: max(0, BODY_BUDGET - used)]
        if not body:
            break
        lines += ["", f"--- skill `{s['name']}` ---", body]
        used += len(body)
    return "\n".join(lines)


def fits_language(skill: dict, lang: str, spec_text: str) -> bool:
    """A Dart spec gets no Python skills, and Flutter skills only when it mentions widgets or Flutter
    outside its ## Language line. A Python spec gets no Dart or Flutter skills."""
    name = skill["name"].lower()
    if lang == "dart":
        if re.search(r"python|pytest|django|fastapi", name):
            return False
        if name.startswith("flutter"):
            body = re.sub(r"^## Language\s*\n+\s*\S+", "", spec_text, flags=re.M)
            return bool(re.search(r"\b(widget|widgets|flutter)\b", body, re.I))
        return True
    return not re.match(r"(dart|flutter)[-_]", name)


def is_tool_discovery_skill(skill: dict) -> bool:
    """Match skills whose name or description says they discover, search for, or install tools."""
    return bool(TOOL_DISCOVERY_TERMS.search(f"{skill.get('name', '')} {skill.get('description', '')}"))


def scan(spec_text: str, project: Path | None = None, use_online: bool = False, fetch=None) -> dict:
    query = clean_query(spec_query(spec_text))
    lang = "dart" if re.search(r"^## Language\s*\n+\s*`?dart", spec_text, re.M | re.I) else "python"
    pool = [s for s in inventory_skills(project) if fits_language(s, lang, spec_text)]
    tester_pool = [s for s in pool if TEST_WORDS.search(f"{s['name']} {s['description']}")]
    builder_pool = [s for s in pool if s not in tester_pool]
    # Each role's pool is ranked on its own, so testing skills compete only for the tester's slots.
    tester_skills = rank(tester_pool, f"{query} {TESTER_HINT}", min_terms=1)
    builder_skills = rank(builder_pool, query)
    skills = builder_skills + tester_skills
    servers = inventory_mcp(project)
    mcp = rank(servers, query, min_terms=1)
    # A language's own tooling server fits every spec in that language ("dart" is a stop word above).
    for m in servers:
        if m["name"].lower() == lang and m["name"] not in {x["name"] for x in mcp}:
            mcp.append(m | {"score": 0.0})
    notes = {"builder": _note("builder", builder_skills, mcp), "tester": _note("tester", tester_skills, [])}
    result = {
        "skills": [{k: s[k] for k in ("name", "where", "score")} for s in skills],
        "mcp": [{k: m[k] for k in ("name", "where", "score")} for m in mcp],
        "roles": {"builder": [s["name"] for s in builder_skills] + [m["name"] for m in mcp],
                  "tester": [s["name"] for s in tester_skills]},
        "note_chars": {r: len(n) for r, n in notes.items()},
        "online": online(query, fetch) if use_online else None,
    }
    return {"record": result, "notes": notes}


def make_table(spec_path: Path, out: Path, project: Path | None = None, use_online: bool = False) -> dict:
    """Write one portable, role-separated tools table from this exact spec and scanner inventory."""
    import hashlib
    spec_text = spec_path.read_text(encoding="utf-8")
    scanned = scan(spec_text, project, use_online=use_online)
    record, notes = scanned["record"], scanned["notes"]
    inventory = inventory_skills(project)
    excluded_skills = sorted(s["name"] for s in inventory if is_tool_discovery_skill(s))
    skills = {s["name"]: s for s in inventory if not is_tool_discovery_skill(s)}
    servers = {m["name"]: m for m in inventory_mcp(project)}
    scores = {s["name"]: s["score"] for s in record["skills"]} | {m["name"]: m["score"] for m in record["mcp"]}
    roles = {}
    for role in ("builder", "tester"):
        names = [n for n in record["roles"][role] if n not in excluded_skills]
        skill_names = [n for n in names if n in skills]
        if role == "builder":
            mcp_names = [n for n in names if n in servers]
        else:
            ranked = rank(list(servers.values()), clean_query(spec_query(spec_text) + " testing validation"), min_terms=1)
            mcp_names = [m["name"] for m in ranked]
            scores |= {m["name"]: m["score"] for m in ranked}
        role_skills = [skills[n] for n in skill_names]
        role_servers = [servers[n] for n in mcp_names]
        role_note = _note(role, role_skills, role_servers)
        # Candidates (2026-12-01): score and reason per item, and each skill's body within the budget,
        # so the Overseer's affirm_tools can rebuild the note for the subset it affirms.
        roles[role] = {
            "skills": [{"name": n, "why": skills[n]["description"] or f"Ranked as relevant to {spec_path.parent.name}.",
                        "score": scores.get(n, 0.0), "reason": f"BM25 over name and description against the spec ({role} pool)",
                        "body": skills[n]["body"][:BODY_BUDGET]}
                       for n in skill_names],
            "mcp_servers": [{"name": n, "config": servers[n]["config"],
                             "why": servers[n]["description"], "score": scores.get(n, 0.0),
                             "reason": ("ranked against the spec" if scores.get(n) else
                                        "the spec language's own tooling server")} for n in mcp_names],
            "note": role_note,
        }
    table = {"version": 1, "candidates": True, "generated_by": {"scanner": "scanners.py", "version": SCANNER_VERSION,
             "inputs": {"spec": spec_path.name, "spec_sha256": hashlib.sha256(spec_path.read_bytes()).hexdigest(),
                        "online": bool(use_online), "project": str(project) if project else None},
             "excluded_skills": [{"name": n, "reason": TOOL_DISCOVERY_REASON} for n in excluded_skills]},
             "roles": roles}
    out.write_text(json.dumps(table, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return table


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", type=Path)
    ap.add_argument("--project", type=Path)
    ap.add_argument("--online", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--write-candidates", type=Path,
                    help="write the role-separated candidates (tools.candidates.json) to this path; "
                         "tools.json is written only by the Overseer's affirm_tools")
    a = ap.parse_args(argv)
    if a.write_candidates:
        if a.write_candidates.name == "tools.json":
            ap.error("tools.json is written only by affirm_tools; write tools.candidates.json")
        make_table(a.spec, a.write_candidates, a.project, a.online or os.environ.get("GAN_SCANNERS_ONLINE") == "1")
        return 0
    r = scan(a.spec.read_text(encoding="utf-8"), a.project, a.online or os.environ.get("GAN_SCANNERS_ONLINE") == "1")
    if a.json:
        print(json.dumps(r, indent=2))
    else:
        print(json.dumps(r["record"], indent=2))
        for role, note in r["notes"].items():
            print(f"\n=== {role} note ({len(note)} chars) ===\n{note[:800]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
