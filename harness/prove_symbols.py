"""Part 3 proofs through the real cache HTTP API; all source/check trees temporary."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid

import symbol_map as maps

REAL = Path(__file__).resolve().parents[1]
BASH = r"C:\Program Files\Git\bin\bash.exe"


def run():
    repo = "kv-symbols-proof-" + uuid.uuid4().hex
    with tempfile.TemporaryDirectory(prefix="kv-symbols-") as tmp:
        base = Path(tmp)
        root = base / "GAN_ecc"
        harness = root / "harness"
        harness.mkdir(parents=True)
        for name in ("symbol_map.py", "edit_slice.py", "pins.py"):
            shutil.copyfile(REAL / "harness" / name, harness / name)
        shutil.copytree(REAL / "harness/adapters", harness / "adapters",
                        ignore=shutil.ignore_patterns("__pycache__", "attempt-*"))
        watcher = root / "watcher"
        watcher.mkdir()
        for name in ("gan_memory_mcp.py", "harness_map.py"):
            shutil.copyfile(REAL / "watcher" / name, watcher / name)
        (root / "steward").mkdir()
        (root / "steward/coverage.toml").write_text(
            f'[[codebase]]\nname = "{repo}"\nroot = "../{repo}"\n', encoding="utf-8")
        project = base / repo
        shutil.copytree(REAL / "harness/drills/edit-python/fixture", project,
                        ignore=shutil.ignore_patterns("__pycache__", ".venv", ".pytest_cache"))
        interpreter = harness / ".venv-rounds/bin/python"
        interpreter.parent.mkdir(parents=True)
        interpreter.write_text(f'#!/usr/bin/env bash\nexec "{Path(sys.executable).as_posix()}" "$@"\n', encoding="utf-8")
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1",
               "PYTHONPATH": str(REAL.parent / "custom_Database/tools"), "CHECKS_ROOT": root.as_posix()}

        def check(filter, label):
            runs = base / ("checks-" + label)
            inbox = runs / "_inbox"
            inbox.mkdir(parents=True)
            (inbox / (label + ".req")).write_text(
                "job: symbols-index\n" + (f"filter: {filter}\n" if filter is not None else ""), encoding="utf-8")
            cmd = [BASH, str(REAL / "checks/watch.sh"), "--once"]
            process = subprocess.run(cmd, cwd=REAL, env={**env, "CHECKS_RUNS": runs.as_posix()},
                                     capture_output=True, text=True, timeout=180)
            print("COMMAND", json.dumps(cmd), "CHECKS_ROOT=" + str(root), "CHECKS_RUNS=" + str(runs), "filter=" + repr(filter))
            assert process.returncode == 0, process.stdout + process.stderr
            exits = list(runs.glob("*/exit"))
            if exits:
                code = int(exits[0].read_text())
                output = exits[0].with_name("output.log").read_text()
                print(f"watch exit=0; check exit={code}; output: {output.strip()}")
                assert code == 0, output
                return json.loads(output)
            reasons = "\n".join(p.read_text() for p in (runs / "_refused").glob("*.why"))
            print("watch exit=0; request REFUSED before execution: " + reasons.strip())
            assert reasons
            return None

        def read(query, overrides=None):
            cmd = [sys.executable, "-B", str(watcher / "gan_memory_mcp.py")]
            request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
                "name": "symbols", "arguments": {"repo": repo, "query": query}}}
            process = subprocess.run(cmd, input=json.dumps(request) + "\n", env={**env, **(overrides or {})},
                                     capture_output=True, text=True, timeout=30)
            assert process.returncode == 0, process.stderr
            result = json.loads(process.stdout)["result"]
            assert not result.get("isError"), result
            return json.loads(result["content"][0]["text"])

        try:
            missing = read("price")
            assert missing["fallback"] and "not indexed" in missing["reason"]
            print("MISS reader fallback=true; no indexing: " + missing["reason"])
            first = check(repo, "t1")
            value = read("price")
            caller = {"file": "src/pricing/cart.py", "name": "cart_total"}
            assert not value["fallback"] and caller in value["callers"]
            assert first["counts"] == {"reindexed": 4, "reused": 0, "deleted": 0}
            print("T1 PASS MCP symbols(price) caller=" + json.dumps(caller))
            callee = project / "src/pricing/price.py"
            callee.write_text(callee.read_text().replace("return value * 2", "return value * 3"), encoding="utf-8")
            second = check(repo, "t2")
            assert second["counts"] == {"reindexed": 1, "reused": 3, "deleted": 0}
            assert second["reindexed_files"] == ["src/pricing/price.py"]
            assert caller in read("price")["callers"]
            print("T2 PASS " + json.dumps(second) + "; caller edge retained")
            diff = read({"changes": [{"file": "src/pricing/price.py", "first": 9, "last": 9}]})
            assert caller in diff["affected_symbols"] and {"file": "src/pricing/price.py", "name": "price"} in diff["affected_symbols"]
            print("T3 PASS affected_symbols=" + json.dumps(diff["affected_symbols"]))
            before = maps.cached(repo)
            keys = maps.cache_helper.request("GET", maps.NAMESPACE, "keys")
            sources = {p.relative_to(project).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                       for p in project.rglob("*") if p.is_file()}
            assert check(None, "t4-missing") is None
            assert check("outside-fixture", "t4-outside") is None
            assert check("../" + repo, "t4-traversal") is None
            assert maps.cached(repo) == before and maps.cache_helper.request("GET", maps.NAMESPACE, "keys") == keys
            assert sources == {p.relative_to(project).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                               for p in project.rglob("*") if p.is_file()}
            print("T4 PASS missing/outside/traversal filters refused; cache keys/value and target bytes unchanged")
            down = read("price", {"CACHE_URL": "http://127.0.0.1:1", "CACHE_TIMEOUT": "0.2"})
            assert down["fallback"] and down["reason"] and not down["definitions"]
            print("DOWN PASS fallback=true; reader did not index: " + down["reason"])
            callee.unlink()
            deleted = check(repo, "deleted")
            assert deleted["counts"] == {"reindexed": 0, "reused": 3, "deleted": 1}
            assert not read("price")["definitions"]
            assert "unknown" in read("cart_total")["callees"]
            print("DELETE PASS " + json.dumps(deleted) + "; deleted callee becomes unknown")
        finally:
            maps.cache_helper.request("DELETE", maps.NAMESPACE, "keys/" + maps.cache_helper.b64(repo))
    print("ALL SYMBOL PROOFS PASS; temporary source/check trees and cache key cleaned")


if __name__ == "__main__":
    run()
