"""Read-only architecture snapshot, derived from executable definitions and rules.

No approval records are consulted. Source excerpts deliberately retain the actual
rules rather than a second, manually maintained description of them.
"""
import ast
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import tomllib

ROOT = Path(os.environ.get("GAN_ARCHITECTURE_ROOT", Path(__file__).resolve().parent.parent))


def now():
    return datetime.now(timezone.utc).isoformat()


def sha(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def source(path, text=None, line=1):
    raw = (ROOT / path).read_bytes()
    return {"source": path, "source_sha256": hashlib.sha256(raw).hexdigest(),
            "line": line, "definition": raw.decode("utf-8") if text is None else text}


def functions(path, names):
    text = (ROOT / path).read_text(encoding="utf-8")
    tree = ast.parse(text)
    return {node.name: source(path, ast.get_source_segment(text, node), node.lineno)
            for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name in names}


def constants(path, names):
    text = (ROOT / path).read_text(encoding="utf-8")
    result = {}
    for node in ast.parse(text).body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in names:
                    result[target.id] = ast.literal_eval(node.value)
    return result


def matching_lines(path, pattern):
    return [source(path, line, n) for n, line in enumerate(
        (ROOT / path).read_text(encoding="utf-8").splitlines(), 1) if re.search(pattern, line)]


def component_map():
    watcher = "watcher/universal.py"
    lanes = constants(watcher, {"LANES"})["LANES"]
    text = (ROOT / "checks/watch.sh").read_text(encoding="utf-8")
    # The executable allowlist includes the three gated git operations too.
    check_names = re.search(r'^CHECKJOBS="([^"]+)"', text, re.M).group(1).split()
    suffix = re.search(r'^JOBS="\$CHECKJOBS ([^"]+)"', text, re.M).group(1).split()
    table = text.split("job_cmd() {", 1)[1].split('\nCHECKJOBS=', 1)[0]
    docs = (ROOT / "checks/README.md").read_text(encoding="utf-8")
    checks = {}
    for name in check_names + suffix:
        command = next((line.strip() for line in table.splitlines()
                        if re.match(r'\s*' + re.escape(name) + r'\)', line)), None)
        checks[name] = {"command": command or "git_job() gated operation",
                        "sources": [source("checks/watch.sh", command or name),
                                    *matching_lines("checks/README.md", re.escape(name))]}
    # These exact blocks define read/write authority, filter handling and cache
    # additions. Keep them alongside every command instead of guessing from names.
    permissions = source("checks/README.md", docs.split("## Cache writes and pin format", 1)[1]
                         .split("## Gated commits", 1)[0])
    for check in checks.values():
        check["read_write_authority"] = {
            "reads_and_writes": "check_read_write_rules.execution (fixed command and filter handling)",
            "cache_permissions": "check_read_write_rules.cache_permissions",
            "sources": ["checks/watch.sh", "checks/README.md"],
        }
    roles = json.loads((ROOT / "policy/scopes.json").read_text(encoding="utf-8"))["roles"]
    return {
        "lanes": {name: {"sources": matching_lines(watcher, r'\b' + name + r'\b')}
                  for name in lanes},
        "job_types_and_hash_rules": functions(watcher, {"job_sha", "claude_sha", "schedule_target", "save_schedule", "release_schedules"}),
        "gates_and_roles": {
            "role_scopes": {name: {"rules": rules, "source": "policy/scopes.json"}
                            for name, rules in roles.items()},
            "round_gates": functions("harness/rounds.py", {"preflight", "grade", "loop", "run_spec"}),
            "job_gates": functions(watcher, {"open_job", "overseer_run"}),
            "spec_gate": source("harness/spec_check.py"),
        },
        "checks": checks,
        # Andrew 2026-12-03: "yes stage a3 with the commit". Keep the synced list tied to MCP registration.
        "memory_tools": matching_lines("watcher/gan_memory_mcp.py", r'^\s+\{"name":'),
        "check_read_write_rules": {"cache_permissions": permissions,
                                  "execution": source("checks/watch.sh"),
                                  "documentation": source("checks/README.md")},
        "models_per_role": {"assignments": source("harness/models.sh"),
                            "runtime_commands": matching_lines("harness/rounds.sh", r'MODEL|EFFORT|READER'),
                            "tickets": {"source": "harness/overhead/tickets.toml", "roles": tomllib.loads(
                                (ROOT / "harness/overhead/tickets.toml").read_text(encoding="utf-8"))},
                            "watcher": {"source": watcher, **constants(watcher, {"OVERSEER_MODELS"})}},
        "reports": {"rules": matching_lines("watcher/herdr-overseer/AGENTS.md", r'results\.md|report'),
                    "pickup": matching_lines("watcher/herdr-overseer/PICKUP.md", r'results\.md|report'),
                    "watcher_owned": matching_lines("research/handoff-watch.sh", r'report\.md'),
                    "job_instructions": matching_lines("watcher/README.md", r'results\.md|named reports|part-NN-report')},
    }


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def current_jobs():
    # Import only the existing pure hash/type implementation. Never call any
    # approval, dispatch, schedule mutation or status method.
    import universal
    state = Path(os.environ.get("UNIVERSAL_STATE", ROOT / "watcher/state"))
    handoffs = Path(os.environ.get("HANDOFF_DIR", ROOT / "research/handoffs"))
    schedules = read_json(state / "schedules.json")
    alive = read_json(state / "_alive.json")
    jobs = {}
    for entry in schedules.values():
        jobs[entry["job"]] = {**entry, "release_state": "released" if entry.get("released_at") else "scheduled",
                              "sources": [str(state / "schedules.json")]}
    classifier = object.__new__(universal.Universal)
    for folder in sorted(handoffs.iterdir()) if handoffs.exists() else []:
        if not folder.is_dir():
            continue
        terminal = next((marker.lower() for marker in ("DONE", "STOPPED") if (folder / marker).exists()), None)
        if terminal:
            if folder.name in jobs:
                jobs[folder.name]["release_state"] = terminal
            continue
        try:
            lane, digest = classifier.schedule_target(folder)
        except (ValueError, OSError):
            continue
        entry = jobs.setdefault(folder.name, {"job": folder.name, "run_at": "unscheduled",
                                             "released_at": "not released"})
        entry.setdefault("sha256", digest)
        entry.update(lane=lane, current_sha256=digest,
                     release_state="running" if (folder / ".running").exists() else
                     "ready" if (folder / "READY").exists() else entry.get("release_state", "staged"),
                     sources=entry.get("sources", []) + [str(folder)])
    for lane, entry in alive.get("lanes", {}).items():
        name = entry.get("current_job")
        if name:
            job = jobs.setdefault(name, {"job": name, "sha256": "not available for this lane",
                                         "run_at": "unscheduled", "released_at": "not scheduled"})
            job.update(lane=lane, release_state="running", lane_state=entry,
                       sources=job.get("sources", []) + [str(state / "_alive.json")])
    return {"taken_at": now(), "lane_state_at": alive.get("at", "not available"),
            "jobs": list(jobs.values()), "lanes": alive.get("lanes", {}),
            "freshness": "Snapshot only; call sync_overseer_harness.py after schedule changes or job completion."}


def snapshot(sources):
    files = {}
    for name, path in sources.items():
        raw = path.read_bytes()
        files[name] = {"text": raw.decode("utf-8"), "sha256": hashlib.sha256(raw).hexdigest()}
    # The existing HTTP value format does not accept JSON nulls. Preserve their
    # meaning explicitly without changing the watcher's state on disk.
    def cache_value(value):
        if value is None:
            return "not set"
        if isinstance(value, dict):
            return {k: cache_value(v) for k, v in value.items()}
        if isinstance(value, (tuple, list)):
            return [cache_value(v) for v in value]
        return value
    components, jobs = cache_value(component_map()), cache_value(current_jobs())
    return {"namespace": "overseer-harness", "files": files,
            "component_map": {"value": components, "sha256": sha(components)},
            "current_jobs": {"value": jobs, "sha256": sha(jobs)}}


COMPONENT_SUMMARIES = {
    "lanes": "Watcher lanes and the code that routes work through them.",
    "job_types_and_hash_rules": "Job classification, hashes, scheduling and release rules.",
    "gates_and_roles": "Role scopes, spec validation, round gates and watcher job gates.",
    "checks": "Available checks, their fixed commands and where permissions are defined.",
    "memory_tools": "Read-only gan-memory tools and their descriptions.",
    "check_read_write_rules": "Check execution, filter handling and permitted cache writes.",
    "models_per_role": "Model assignments, runtime commands and overhead tickets.",
    "reports": "Overseer, watcher and handoff reporting rules.",
}

INDEX_MAX_CHARS = 8000
JOB_PREVIEW_PRIORITY = {state: rank for rank, state in enumerate(
    ("running", "released", "scheduled", "stopped", "done"))}


def section_text(value):
    return json.dumps(value, ensure_ascii=False)


def source_references(name, value):
    lines_by_path = {}

    def collect(item):
        if isinstance(item, dict):
            if "source" in item:
                lines_by_path.setdefault(item["source"], set()).add(item.get("line", 1))
            for child in item.values():
                collect(child)
        elif isinstance(item, list):
            for child in item:
                collect(child)

    collect(value)
    # The legacy full map uses line 1 for these excerpts. Locate their actual
    # lines for the index while preserving the full values and their hashes.
    if name == "checks":
        path = "checks/watch.sh"
        commands = {check["command"] for check in value.values()}
        lines_by_path[path] = {
            line for line, text in enumerate((ROOT / path).read_text(encoding="utf-8").splitlines(), 1)
            if text.strip() in commands or text.startswith("git_job() {")
        } or {1}
    elif name == "models_per_role":
        path = value["watcher"]["source"]
        lines_by_path[path] = {entry["line"] for entry in matching_lines(path, r"^OVERSEER_MODELS\s*=")} or {1}
    return [f"{path}:" + ",".join(map(str, sorted(lines)))
            for path, lines in sorted(lines_by_path.items())]


def indexed_jobs(snapshot_jobs):
    import universal

    handoffs = Path(os.environ.get("HANDOFF_DIR", ROOT / "research/handoffs"))
    classifier = object.__new__(universal.Universal)
    jobs = {entry["job"]: dict(entry) for entry in snapshot_jobs["jobs"]}
    finished = {}

    def marker_time(path):
        try:
            return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
        except FileNotFoundError:
            return ""

    # The full snapshot historically omitted terminal jobs without schedules.
    # Use their markers for the index without rewriting that snapshot.
    for folder in handoffs.iterdir() if handoffs.exists() else ():
        if not folder.is_dir():
            continue
        for marker in ("DONE", "STOPPED"):
            when = marker_time(folder / marker)
            if not when:
                continue
            entry = jobs.get(folder.name)
            if entry is None:
                try:
                    lane, digest = classifier.schedule_target(folder)
                except (OSError, ValueError):
                    break
                entry = jobs[folder.name] = {"job": folder.name, "lane": lane, "sha256": digest}
            entry["release_state"] = marker.lower()
            finished[folder.name] = when
            break

    superseded = set()
    for name in jobs:
        fix = re.fullmatch(r"(.+)-fix-([1-9][0-9]*)", name)
        if fix:
            parent, number = fix.group(1), int(fix.group(2))
            superseded.add(parent)
            if number > 1:
                superseded.add(f"{parent}-fix-{number - 1}")

    active, done = [], []
    for name, entry in jobs.items():
        state = entry["release_state"]
        released = entry.get("released_at")
        if released in (None, "not set", "not released", "not scheduled"):
            released = ""
        if state == "ready":
            state = "released"
            released = released or marker_time(handoffs / name / "READY")
        if state == "stopped" and name in superseded:
            continue
        if state not in ("scheduled", "released", "running", "stopped", "done"):
            continue
        when = finished.get(name) or released or entry.get("run_at", "")
        if state == "running":
            when = (marker_time(handoffs / name / ".running") or released
                    or snapshot_jobs["lane_state_at"])
        digest = entry.get("sha256", "")
        job = {"name": name, "lane": entry["lane"], "state": state,
               "sha": digest[:12] if re.fullmatch(r"[0-9a-fA-F]{64}", digest) else "unavailable",
               "time": when}
        (done if state == "done" else active).append(job)

    return sorted(active, key=lambda job: job["name"]) + sorted(
        done, key=lambda job: (job["time"], job["name"]), reverse=True)[:5]


def harness_index(value):
    return {
        "namespace": value["namespace"],
        "component_map": {
            name: {"summary": COMPONENT_SUMMARIES[name], "chars": len(section_text(component)),
                   "sha256": sha(component), "sources": source_references(name, component)}
            for name, component in value["component_map"]["value"].items()
        },
        "files": {name: {"sha256": entry["sha256"], "version": entry["version"]}
                  for name, entry in value["files"].items()},
        "files_note": "If a hash differs from what the chat holds, re-read AGENTS.md / PICKUP.md.",
        "current_jobs": indexed_jobs(value["current_jobs"]["value"]),
        "version": value["version"],
        "sync_time": value["sync_time"],
    }


def bound_harness_index(index, metadata):
    """Fit the serialized tool response while keeping complete jobs in their section."""
    jobs = index["current_jobs"]
    result = {**index, "current_jobs": []}
    remaining = INDEX_MAX_CHARS - len(section_text({**result, **metadata}))
    if len(section_text(jobs)) - 2 <= remaining:
        return index

    # Keep the actual lookup diagnostic unless it alone crowds out the index.
    if remaining < 0 and "lookup_reason" in metadata:
        metadata["lookup_reason"] = "gan-lookup cache unreachable; served from disk"
        remaining = INDEX_MAX_CHARS - len(section_text({**result, **metadata}))
    if remaining < 0:
        # Source sections still carry every reference. Keep one line per path
        # in the index if the reference lists alone exhaust the response budget.
        result["component_map"] = {
            name: {**component, "sources": [ref.split(",", 1)[0] for ref in component["sources"]]}
            for name, component in index["component_map"].items()
        }
        remaining = INDEX_MAX_CHARS - len(section_text({**result, **metadata}))
    if remaining < 0:
        # Paths alone can overflow. Keep the component metadata and as many
        # whole citations as fit, independent of the cache's object key order.
        components = result["component_map"]
        result["component_map"] = {
            name: {**component, "sources": []} for name, component in components.items()
        }
        remaining = INDEX_MAX_CHARS - len(section_text({**result, **metadata}))
        for name in sorted(components):
            sources = result["component_map"][name]["sources"]
            for ref in components[name]["sources"]:
                chars = len(section_text(ref)) + (2 if sources else 0)
                if chars <= remaining:
                    sources.append(ref)
                    remaining -= chars

    # Stable sorting keeps the existing name and recent-finish order within each state.
    preview = result["current_jobs"]
    for job in sorted(jobs, key=lambda entry: JOB_PREVIEW_PRIORITY[entry["state"]]):
        chars = len(section_text(job)) + (2 if preview else 0)
        if chars <= remaining:
            preview.append(job)
            remaining -= chars
    return result
