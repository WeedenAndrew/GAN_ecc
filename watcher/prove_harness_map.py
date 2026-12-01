"""Part 2 proofs: temporary source tree, real cache API, closed-port fallback.

Run with the harness Python. No model, approval ledger or real job is touched.
The real harness is synced again even if an assertion fails.
harness() is the slim index; full values come from harness_section(). The reader's
lookup cache is in memory here, so no fixture reaches the gan-lookup namespace.
"""
import ast
import contextlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import tempfile
from unittest.mock import patch

import gan_memory_mcp as reader
import harness_map as maps
import lookup_cache
import sync_overseer_harness as writer
from test_lookup_cache import Clock, MemoryStore


def fresh_cache():
    clock = Clock()
    return patch.object(reader, "CACHE", lookup_cache.Cascade(MemoryStore(clock), clock))


def section(name):
    """One whole section, joined from its pages: (value, fallback)."""
    parts, offset = [], 0
    while offset is not None:
        page = reader.harness_section(name, offset)
        parts.append(page["content"])
        offset = page.get("next_offset")
    return json.loads("".join(parts)), page["fallback"]


@contextlib.contextmanager
def sources(root):
    files = {name: root / "watcher/herdr-overseer" / name for name in reader.SOURCES}
    with patch.object(maps, "ROOT", root), patch.object(writer, "SOURCES", files), \
            patch.object(reader, "SOURCES", files), patch.object(reader, "section_pages", {}), fresh_cache():
        yield


def run():
    real = maps.ROOT
    # A cache call has taken ~6 s, past cache_helper's 5 s read default.
    os.environ.setdefault("CACHE_TIMEOUT", str(writer.SYNC_TIMEOUT))
    paths = ["watcher/universal.py", "checks/watch.sh", "checks/README.md", "policy/scopes.json",
             "harness/rounds.py", "harness/spec_check.py", "harness/models.sh", "harness/rounds.sh",
             "harness/overhead/tickets.toml", "research/handoff-watch.sh", "watcher/README.md",
             "watcher/herdr-overseer/AGENTS.md", "watcher/herdr-overseer/PICKUP.md"]
    try:
        with tempfile.TemporaryDirectory(prefix="kv-architecture-") as tmp:
            root = Path(tmp)
            for name in paths:
                dest = root / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(real / name, dest)
            # Fully isolated schedule/lane/job fixture; no real state is changed.
            state, handoffs = root / "state", root / "handoffs"
            state.mkdir()
            handoffs.mkdir()
            job = handoffs / "fixture"
            job.mkdir()
            (job / "common.md").write_text("fixture common")
            (job / "part-01.md").write_text("fixture part")
            (state / "schedules.json").write_text(json.dumps({"fixture": {
                "job": "fixture", "lane": "handoff", "run_at": "2099-01-01T00:00:00+00:00",
                "sha256": "saved-hash", "released_at": None, "paused": True}}))
            (state / "_alive.json").write_text(json.dumps({"at": "fixture-heartbeat", "lanes": {
                "handoff": {"busy": True, "current_job": "fixture"}}}))
            with patch.dict(os.environ, {"UNIVERSAL_STATE": str(state), "HANDOFF_DIR": str(handoffs)}), sources(root):
                first = writer.sync()
                pickup = root / "watcher/herdr-overseer/PICKUP.md"
                pickup.write_text(pickup.read_text(encoding="utf-8") + "\nR1 fixture new pickup text\n", encoding="utf-8")
                check_doc = root / "checks/README.md"
                check_doc.write_text(check_doc.read_text(encoding="utf-8") + "\nR1 fixture source change\n", encoding="utf-8")
                second = writer.sync()
                value = reader.harness()
                assert not value["fallback"]
                files, files_fallback = section("files")
                assert not files_fallback and "R1 fixture new pickup text" in files["PICKUP.md"]["text"]
                assert value["files"]["PICKUP.md"]["sha256"] == files["PICKUP.md"]["sha256"]
                assert value["files"]["PICKUP.md"]["sha256"] != first["files"]["PICKUP.md"]["sha256"]
                old_map, new_map = first["index"]["component_map"], value["component_map"]
                assert set(new_map) == set(maps.COMPONENT_SUMMARIES)
                changed = sorted(name for name in new_map if new_map[name]["sha256"] != old_map[name]["sha256"])
                assert changed
                assert value["version"] == second["version"] > first["version"]
                assert "R1 fixture source change" in json.dumps(section("check_read_write_rules")[0])
                jobs, _ = section("jobs")
                entry = jobs["jobs"][0]
                assert entry["sha256"] == "saved-hash" and len(entry["current_sha256"]) == 64
                assert entry["lane"] == "handoff" and entry["release_state"] == "running"
                assert entry["run_at"].startswith("2099") and jobs["lane_state_at"] == "fixture-heartbeat"
                print(f'R1 PASS versions {first["version"]} -> {second["version"]}; pickup and component shas changed; reader returned new text and source')
                print('R1 PICKUP sha256 ' + first["files"]["PICKUP.md"]["sha256"] + ' -> ' + value["files"]["PICKUP.md"]["sha256"])
                for name in changed:
                    print(f'R1 component {name} sha256 ' + old_map[name]["sha256"] + ' -> ' + new_map[name]["sha256"])

                # Hold a bound, non-listening socket: connection refused, without
                # relying on an arbitrary port being unused on Andrew's PC.
                with socket.socket() as closed:
                    closed.bind(("127.0.0.1", 0))
                    url = f"http://127.0.0.1:{closed.getsockname()[1]}"
                    # A new cache and no held pages: nothing read above can answer for the disk.
                    with patch.dict(os.environ, {"CACHE_URL": url, "CACHE_TIMEOUT": "0.2"}), \
                            patch.object(reader, "section_pages", {}), fresh_cache():
                        fallback = reader.harness()
                        sections = {name: section(name) for name in reader.SECTION_NAMES}
                assert fallback["fallback"] and "unreachable" in fallback["reason"]
                for key in ("files", "component_map", "current_jobs"):
                    assert fallback[key]
                assert all(from_disk for _, from_disk in sections.values())
                assert {name: item["sha256"] for name, item in fallback["component_map"].items()} == \
                    {name: item["sha256"] for name, item in value["component_map"].items()}
                assert "R1 fixture new pickup text" in sections["files"][0]["PICKUP.md"]["text"]
                assert sections["jobs"][0]["jobs"][0]["job"] == "fixture"
                print("R2 PASS all fields built from disk; fallback=true; " + fallback["reason"].split(";", 1)[0])

                # Independent source assertions, no hard-coded lane/check lists.
                tree = ast.parse((root / "watcher/universal.py").read_text(encoding="utf-8"))
                lanes = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
                             and any(isinstance(t, ast.Name) and t.id == "LANES" for t in n.targets))
                watch = (root / "checks/watch.sh").read_text(encoding="utf-8")
                allowed = re.search(r'^CHECKJOBS="([^"]+)"', watch, re.M).group(1).split()
                allowed += re.search(r'^JOBS="\$CHECKJOBS ([^"]+)"', watch, re.M).group(1).split()
                components = {name: sections[name][0] for name in ("lanes", "checks")}
                assert set(components["lanes"]) == set(lanes)
                assert set(components["checks"]) == set(allowed)
                # A newly defined source lane/check must appear without editing the builder.
                universal = root / "watcher/universal.py"
                universal.write_text(universal.read_text(encoding="utf-8").replace(
                    'LANES = ("handoff",', 'LANES = ("fixture-lane", "handoff",'), encoding="utf-8")
                table = root / "checks/watch.sh"
                table.write_text(watch.replace('CHECKJOBS="', 'CHECKJOBS="fixture-check '), encoding="utf-8")
                extended = maps.component_map()
                assert set(extended["lanes"]) == set(lanes) | {"fixture-lane"}
                assert set(extended["checks"]) == set(allowed) | {"fixture-check"}
                print(f"R3 PASS exact source sets: {len(lanes)} lanes, {len(allowed)} checks; source additions propagated with no extras")
    finally:
        writer.sync()
        with patch.object(reader, "section_pages", {}), fresh_cache():
            restored = reader.harness()
            files, files_fallback = section("files")
        assert not restored["fallback"] and not files_fallback
        assert restored["files"]["PICKUP.md"]["sha256"] == reader.file_sha(reader.SOURCES["PICKUP.md"])
        assert "R1 fixture new pickup text" not in files["PICKUP.md"]["text"]
        print("RESTORE PASS real sources synced and read back")


if __name__ == "__main__":
    run()
