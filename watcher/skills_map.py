"""Read-only skills map for the Overseer (gan-memory). Text only: nothing here executes a skill.

Andrew 2026-12-01 12:17 AM: "open only the overseer access to the skills map and list".
The builder and tester never get gan-memory, so they never see this.
"""
import hashlib
import json
import os
from pathlib import Path
import re

WATCHER = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("GAN_SKILLS_ROOT", WATCHER.parent))
# Order matters: the first folder holding a name wins (fit-check is in both Overseer folders).
FOLDERS = ("watcher/herdr-overseer/.claude/skills", "watcher/herdr-overseer/.agents/skills",
           "skills", ".claude/skills")
ONLY = {".claude/skills": {"grill-me"}}  # of the repo's .claude/skills, only Grill-Me
LIST_LIMIT = 6000


def skill_files():
    """[(name, folder, path)] for every SKILL.md, first folder wins on a repeated name."""
    found, seen = [], set()
    for folder in FOLDERS:
        base = ROOT / folder
        if not base.is_dir():
            continue
        for child in sorted(base.iterdir()):
            path = child / "SKILL.md"
            if child.name in seen or not path.is_file():
                continue
            if folder in ONLY and child.name not in ONLY[folder]:
                continue
            seen.add(child.name)
            found.append((child.name, folder, path))
    return found


def fingerprint():
    """sha256 over every listed SKILL.md path and its bytes: the L3 source sha."""
    h = hashlib.sha256()
    for name, folder, path in skill_files():
        h.update(f"{folder}/{name}\0".encode("utf-8") + path.read_bytes() + b"\0")
    return h.hexdigest()


def description(text):
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return ""
    head = []
    for line in lines[1:]:
        if line.strip() == "---":
            break
        head.append(line)
    for i, line in enumerate(head):
        match = re.match(r"description:\s*(.*)$", line)
        if not match:
            continue
        value = match.group(1).strip()
        if value in ("", ">", "|", ">-", "|-"):
            rest = []
            for more in head[i + 1:]:
                if more and not more[0].isspace():
                    break
                rest.append(more.strip())
            value = " ".join(part for part in rest if part)
        return value.strip().strip('"')
    return ""


def rows():
    result = []
    for name, folder, path in skill_files():
        raw = path.read_bytes()
        text = raw.decode("utf-8")
        result.append({"name": name, "description": description(text), "source": folder,
                       "sha256": hashlib.sha256(raw).hexdigest(), "lines": len(text.splitlines())})
    return result


def listing():
    """The skills list, at most LIST_LIMIT chars as JSON; long descriptions are cut to fit."""
    entries = rows()
    columns = ["name", "description", "source", "sha256", "lines"]
    note = 'Full text: skill(name). Text only; nothing executes.'
    for cap in (400, 240, 160, 120, 90, 70, 50, 30, 0):
        table = [[e["name"], e["description"] if len(e["description"]) <= cap
                  else e["description"][:max(cap - 1, 0)] + "…", e["source"], e["sha256"], e["lines"]]
                 for e in entries]
        value = {"count": len(entries), "columns": columns, "skills": table, "note": note}
        if len(json.dumps(value, ensure_ascii=False)) <= LIST_LIMIT:
            return value
    raise ValueError("skills list cannot fit in 6,000 chars")


def text(name):
    for found, folder, path in skill_files():
        if found == name:
            return {"name": name, "source": f"{folder}/{name}/SKILL.md",
                    "content": path.read_bytes().decode("utf-8")}
    raise ValueError(f"Unknown skill: {name}; call skills() for the list")
