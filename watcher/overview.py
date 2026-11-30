"""Refresh a local GAN_ecc overview without starting a model."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess

from mcp_server import call

HERE = Path(__file__).resolve().parent
RESUME = HERE.parent.parent / "~~vaults~~" / "engineering_Journal" / "Projects" / "_Resume.md"
PROVIDERS = {"openai-codex": "ChatGPT / Codex", "anthropic": "Claude Code"}


def read_watcher(tool: str) -> dict:
    response = call(tool, {})
    try:
        return json.loads(response)
    except ValueError:
        raise SystemExit(response) from None


def journal_summary(path: Path) -> list[str]:
    try:
        source = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return ["Journal resume note unavailable."]
    if not source or source[0].strip() != "---":
        return ["Journal resume note has no frontmatter."]
    labels = {"wip": "Active project", "next_action": "Next journal action"}
    summary = []
    for line in source[1:]:
        if line.strip() == "---":
            break
        key, _, value = line.partition(":")
        if key in labels:
            cleaned = value.strip().strip('"').strip("'")
            summary.append(f"{labels[key]}: {cleaned}")
    return summary


def read_quota(cli: Path, provider: str) -> dict:
    result = {"provider": provider, "label": PROVIDERS[provider], "windows": []}
    try:
        reply = subprocess.run([str(cli), "-p", "default", "usage", "--provider", provider, "--json"],
                               capture_output=True, text=True, encoding="utf-8", timeout=20, check=True)
        data = json.loads(reply.stdout)
        result["windows"] = [{k: row.get(k) for k in ("label", "used_percent", "resets_at")}
                             for row in data.get("windows", []) if row.get("label")]
        result["fetched_at"] = data.get("fetched_at")
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return result


def get_quotas(previous: list[dict]) -> list[dict]:
    cli = Path(os.environ["LOCALAPPDATA"]) / "hermes/bin/hermes.exe" if "LOCALAPPDATA" in os.environ else None
    if not cli or not cli.is_file():
        found = shutil.which("hermes")
        cli = Path(found) if found else None
    if not cli:
        return previous
    old = {entry["provider"]: entry for entry in previous}
    with ThreadPoolExecutor(max_workers=len(PROVIDERS)) as workers:
        jobs = [workers.submit(read_quota, cli, provider) for provider in PROVIDERS]
        ratings = [job.result() for job in jobs]
    return [entry if entry["windows"] else {**old.get(entry["provider"], entry), "stale": True}
            for entry in ratings]


def replace_text(path: Path, content: str) -> None:
    draft = path.with_suffix(f"{path.suffix}.{os.getpid()}.part")
    draft.write_text(content, encoding="utf-8")
    os.replace(draft, path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resume", type=Path, default=RESUME, help="Engineering Journal resume note")
    parser.add_argument("--output", type=Path, default=HERE / "state" / "overview.md")
    args = parser.parse_args()
    status = read_watcher("watcher_status")
    schedules = read_watcher("list_schedules")["result"]
    journal = journal_summary(args.resume)
    data_path = args.output.with_name("overview-data.json")
    try:
        previous = json.loads(data_path.read_text(encoding="utf-8")).get("quotas", [])
    except (OSError, ValueError):
        previous = []
    quotas = get_quotas(previous)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    replace_text(data_path, json.dumps({"journal": journal, "quotas": quotas}, indent=2) + "\n")
    lines = ["# GAN_ecc overview", "", *journal, "", "## Provider usage"]
    for entry in quotas:
        age = " (last known)" if entry.get("stale") and entry["windows"] else ""
        windows = [f"{w['label']} {w['used_percent']}% used" for w in entry["windows"]
                   if w["used_percent"] is not None]
        lines.append(f"- {entry['label']}{age}: " + (", ".join(windows) or "unavailable"))
    if not quotas:
        lines.append("Hermes quota readings unavailable.")
    lines.extend(["", "## Watcher"])
    for name, lane in status["lanes"].items():
        last = lane["last"]
        state = lane["held"] or "idle"
        if lane["busy"]:
            state = f"running {lane['current_job']}" if lane.get("current_job") else "busy"
        elif lane["waiting_until"]:
            state = f"waiting until {lane['waiting_until']}"
        pending = ", ".join(status["pending"].get(name, []))
        lines.append(f"- {name}: {state}" + (f". Queued: {pending}" if pending else "") + (f". {last}" if last else ""))
    lines.extend(["", "## Upcoming schedules"])
    entries = [s for s in schedules if not s["released_at"]]
    for s in entries:
        detail = "paused" if s["paused"] else s["blocked"]
        lines.append(f"- {s['job']} ({s['lane']}): {s['run_at']}" + (f" ({detail})" if detail else ""))
    if not entries:
        lines.append("No schedules awaiting release.")
    snapshot = "\n".join(lines) + "\n"
    if args.output.is_file() and args.output.read_text(encoding="utf-8") == snapshot:
        return 0
    replace_text(args.output, snapshot)
    print(snapshot, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
