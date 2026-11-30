"""Part 2 proofs: temporary source tree, real cache API, closed-port fallback.

Run with the harness Python. No model, approval ledger or real job is touched.
The real harness is synced again even if an assertion fails.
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
import sync_overseer_harness as writer


@contextlib.contextmanager
def sources(root):
    files = {name: root / "watcher/herdr-overseer" / name for name in reader.SOURCES}
    with patch.object(maps, "ROOT", root), patch.object(writer, "SOURCES", files), patch.object(reader, "SOURCES", files):
        yield


def run():
    real = maps.ROOT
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
                assert "R1 fixture new pickup text" in value["files"]["PICKUP.md"]["text"]
                assert value["files"]["PICKUP.md"]["sha256"] != first["files"]["PICKUP.md"]["sha256"]
                assert value["component_map"]["sha256"] != first["component_map"]["sha256"]
                assert value["version"] == second["version"] > first["version"]
                assert "R1 fixture source change" in json.dumps(value["component_map"])
                jobs = value["current_jobs"]["value"]
                entry = jobs["jobs"][0]
                assert entry["sha256"] == "saved-hash" and len(entry["current_sha256"]) == 64
                assert entry["lane"] == "handoff" and entry["release_state"] == "running"
                assert entry["run_at"].startswith("2099") and jobs["lane_state_at"] == "fixture-heartbeat"
                print(f'R1 PASS versions {first["version"]} -> {second["version"]}; pickup and component shas changed; reader returned new text and source')
                print('R1 PICKUP sha256 ' + first["files"]["PICKUP.md"]["sha256"] + ' -> ' + value["files"]["PICKUP.md"]["sha256"])
                print('R1 component sha256 ' + first["component_map"]["sha256"] + ' -> ' + value["component_map"]["sha256"])

                # Hold a bound, non-listening socket: connection refused, without
                # relying on an arbitrary port being unused on Andrew's PC.
                with socket.socket() as closed:
                    closed.bind(("127.0.0.1", 0))
                    url = f"http://127.0.0.1:{closed.getsockname()[1]}"
                    with patch.dict(os.environ, {"CACHE_URL": url, "CACHE_TIMEOUT": "0.2"}):
                        fallback = reader.harness()
                assert fallback["fallback"] and "unreachable" in fallback["reason"]
                for key in ("files", "component_map", "current_jobs"):
                    assert fallback[key]
                assert fallback["component_map"]["sha256"] == value["component_map"]["sha256"]
                assert "R1 fixture new pickup text" in fallback["files"]["PICKUP.md"]["text"]
                assert fallback["current_jobs"]["value"]["jobs"][0]["job"] == "fixture"
                print("R2 PASS all fields built from disk; fallback=true; " + fallback["reason"].split(";", 1)[0])

                # Independent source assertions, no hard-coded lane/check lists.
                tree = ast.parse((root / "watcher/universal.py").read_text(encoding="utf-8"))
                lanes = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
                             and any(isinstance(t, ast.Name) and t.id == "LANES" for t in n.targets))
                watch = (root / "checks/watch.sh").read_text(encoding="utf-8")
                allowed = re.search(r'^CHECKJOBS="([^"]+)"', watch, re.M).group(1).split()
                allowed += re.search(r'^JOBS="\$CHECKJOBS ([^"]+)"', watch, re.M).group(1).split()
                components = fallback["component_map"]["value"]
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
        restored = reader.harness()
        assert not restored["fallback"]
        assert "R1 fixture new pickup text" not in restored["files"]["PICKUP.md"]["text"]
        print("RESTORE PASS real sources synced and read back")


if __name__ == "__main__":
    run()
