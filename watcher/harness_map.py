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
