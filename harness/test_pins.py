"""Pin-map regression tests and opt-in live HTTP/check-lane proofs (no models)."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid
from unittest.mock import patch

import pytest

import pins

sys.path.insert(0, str(pins.ROOT / "watcher"))
import gan_memory_mcp as memory
import mcp_server

BASH = r"C:\Program Files\Git\bin\bash.exe"


@pytest.fixture
def spec():
    folder = pins.SPECS / ("kv-pins-proof-" + uuid.uuid4().hex)
    folder.mkdir()
    for name, raw in zip(pins.FILES, (b"# temporary proof\n\n## Resources\n\nnone\n", b"abc", b"{}\n")):
        (folder / name).write_bytes(raw)
    try:
        yield folder
    finally:
        shutil.rmtree(folder)


def test_entry_missing_and_untracked(spec):
    (spec / "tools.json").unlink()
    name, value = pins.entry(spec.name)
    assert name == spec.name
    assert len(value["head"]) == 40
    assert value["at"].endswith("+00:00")
    assert value["files"]["tools.json"] == {"status": "absent"}
    assert value["files"]["intake.md"] == {
        "sha256": hashlib.sha256(b"abc").hexdigest(), "status": "untracked"}


@pytest.mark.parametrize("tracked,at_head,diff,status", [
    (True, True, 0, "committed at HEAD unchanged"),
    (True, True, 1, "changed since HEAD"),
    (True, False, 1, "changed since HEAD"),
    (False, True, 1, "changed since HEAD"),
])
def test_git_status(spec, tracked, at_head, diff, status):
    real_run = subprocess.run

    def git(args, **kwargs):
        if "ls-files" in args:
            return subprocess.CompletedProcess(args, 0 if tracked else 1)
        if "cat-file" in args:
            return subprocess.CompletedProcess(args, 0 if at_head else 1)
        if "diff" in args:
            return subprocess.CompletedProcess(args, diff)
        return real_run(args, **kwargs)

    with patch.object(pins.subprocess, "run", side_effect=git):
        assert {v["status"] for v in pins.entry(spec.name)[1]["files"].values()} == {status}


def test_read_fallbacks_never_write(spec):
    with patch.object(memory.cache_helper, "put", side_effect=AssertionError("reader wrote")), \
            patch.object(memory.cache_helper, "request", return_value=None):
        result = memory.pins(spec.name)
        assert result["fallback"] and "missing" in result["reason"]
    with patch.object(memory.cache_helper, "request", side_effect=OSError("offline")):
        result = memory.pins(spec.name)
        assert result["fallback"] and "offline" in result["reason"]


@pytest.mark.parametrize("name", ["../watcher", "", "/tmp", "no-such-pin-spec"])
def test_invalid_spec_does_not_read_cache(name):
    with patch.object(memory.cache_helper, "request", side_effect=AssertionError("cache read")):
        with pytest.raises(ValueError):
            memory.pins(name)


def test_refresh_all_continues_and_cli_warns_once(spec, capsys):
    with patch.object(pins, "SPECS", spec.parent), \
            patch.object(Path, "iterdir", return_value=iter([spec, spec])), \
            patch.object(pins, "refresh", side_effect=OSError("down\nextra")) as refresh, \
            patch.object(sys, "argv", ["pins.py", "--all"]):
        assert pins.main() == 0
        assert refresh.call_count == 2
        assert capsys.readouterr().err.count("\n") == 1


def test_planner_and_memory_tools():
    assert {"pins-refresh", "spec-hashes"} <= mcp_server.PLANNER_CHECKS
    assert {t["name"] for t in memory.TOOLS} == {"harness", "pins", "symbols"}


def test_refresh_all_writes_only_each_pin_entry(spec):
    with tempfile.TemporaryDirectory() as tmp:
        for name in ("one", "two"):
            (Path(tmp) / name).mkdir()
        with patch.object(pins, "SPECS", Path(tmp)), \
                patch.object(pins, "entry", side_effect=lambda name: (name, {"files": {}})), \
                patch.object(memory.cache_helper, "put") as put, \
                patch.object(sys, "argv", ["pins.py", "--all"]):
            assert pins.main() == 0
            assert [c.args for c in put.call_args_list] == [
                ("gan-pins", "one", {"files": {}}), ("gan-pins", "two", {"files": {}})]


def check(job, folder, env):
    """Run the real fixed check table, but use a private request/result directory."""
    with tempfile.TemporaryDirectory(prefix="kv-pins-check-") as tmp:
        runs = Path(tmp)
        (runs / "_inbox").mkdir()
        (runs / "_inbox" / "proof.req").write_text(
            f"job: {job}\n" + (f"filter: {folder.name}\n" if folder else ""), encoding="utf-8")
        proc = subprocess.run([BASH, "checks/watch.sh", "--once"], cwd=pins.ROOT,
                              env={**env, "CHECKS_RUNS": runs.as_posix()}, capture_output=True, text=True)
        assert proc.returncode == 0, proc.stdout + proc.stderr
        results = list(runs.glob("proof-*/exit"))
        if not results:
            return None, "\n".join(p.read_text() for p in (runs / "_refused").glob("*.why"))
        return int(results[0].read_text()), results[0].with_name("output.log").read_text()


@pytest.mark.skipif(os.environ.get("GAN_PINS_PROOF") != "1", reason="opt-in live cache proof")
def test_live_proofs(spec, monkeypatch):
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    code, output = check("spec-hashes", spec, env)
    assert code == 0 and "WARNING:" not in output, output
    printed = {line.split()[1].lstrip("*"): line.split()[0] for line in output.splitlines()}
    value = memory.pins(spec.name)
    assert not value["fallback"], value
    assert printed == {n: v["sha256"] for n, v in value["files"].items()}
    request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
               "params": {"name": "pins", "arguments": {"spec": spec.name}}}
    rpc = subprocess.run([sys.executable, "-B", "watcher/gan_memory_mcp.py"],
                         input=json.dumps(request) + "\n", cwd=pins.ROOT,
                         capture_output=True, text=True)
    assert rpc.returncode == 0
    assert json.loads(json.loads(rpc.stdout)["result"]["content"][0]["text"])["files"] == value["files"]
    print("Q1 spec-hashes exit=0; pins cache hit (function and MCP stdio); all three printed hashes match\n" + output.strip())
    old = value["files"]["intake.md"]["sha256"]
    (spec / "intake.md").write_bytes(b"abd")  # exactly one byte changed
    code, output = check("spec-hashes", spec, env)
    new = memory.pins(spec.name)
    assert code == 0 and not new["fallback"] and new["files"]["intake.md"]["sha256"] != old
    # Same staged-job-style disk recomputation, deliberately with a stale cache response.
    with patch.object(memory.cache_helper, "request", return_value={"value": {"v": value}}):
        assert memory.pins(spec.name)["files"]["intake.md"]["sha256"] == old
        gate = subprocess.run([BASH, "-c", 'actual=$(sha256sum "$1" | cut -d" " -f1); '
                               'if [ "$actual" != "$2" ]; then echo "STOP: intake hash changed (disk recomputation)"; exit 2; fi',
                               "_", (spec / "intake.md").as_posix(), old], capture_output=True, text=True)
    assert gate.returncode == 2
    print(f"Q2 spec-hashes exit={code}; intake {old} -> {new['files']['intake.md']['sha256']}; "
          f"staged-style gate exit={gate.returncode}: {gate.stdout.strip()}; cache never consulted")
    # Existing refusal output/status are identical and refresh still happens afterward.
    direct = subprocess.run([sys.executable, "harness/spec_check.py", "--spec", str(spec / "spec.md")],
                            cwd=pins.ROOT, capture_output=True, text=True)
    code, output = check("spec-check", spec, env)
    assert code == direct.returncode == 2 and output == direct.stdout
    print("spec-check refusal output preserved byte-for-byte (text mode), exit=2; cache refresh succeeded")
    code, output = check("tools-scan", spec, env)
    assert code == 0 and not output, output
    assert memory.pins(spec.name)["files"]["tools.json"]["sha256"] == hashlib.sha256((spec / "tools.json").read_bytes()).hexdigest()
    print("tools-scan exit=0, existing silent output preserved; cache has generated tools.json hash")
    monkeypatch.setenv("CACHE_URL", "http://127.0.0.1:1")
    monkeypatch.setenv("CACHE_TIMEOUT", "0.2")
    value = memory.pins(spec.name)
    assert value["fallback"] and value["reason"]
    assert all(v["sha256"] == hashlib.sha256((spec / n).read_bytes()).hexdigest() for n, v in value["files"].items())
    code, output = check("spec-hashes", spec, {**env, "CACHE_URL": "http://127.0.0.1:1", "CACHE_TIMEOUT": "0.2"})
    assert code == 0 and len([s for s in output.splitlines() if s.startswith("WARNING:")]) == 1
    assert len(output.splitlines()) == 4
    print(f"Q3 fallback={value['fallback']}; reason={value['reason']}; spec-hashes exit={code}\n{output.strip()}")
    code, reason = check("pins-refresh", spec, env)
    assert code is None and "filter" in reason
    print("pins-refresh with filter refused before execution")
    monkeypatch.undo()
    # Exercise the no-filter fixed job against an entirely temporary source tree.
    with tempfile.TemporaryDirectory(prefix="kv-pins-root-") as tmp:
        root = Path(tmp)
        harness = root / "harness"
        interpreter = harness / ".venv-rounds" / "bin" / "python"
        interpreter.parent.mkdir(parents=True)
        interpreter.write_text(f'#!/usr/bin/env bash\nexec "{Path(sys.executable).as_posix()}" "$@"\n')
        shutil.copyfile(pins.ROOT / "harness" / "pins.py", harness / "pins.py")
        names = [spec.name + "-a", spec.name + "-b"]
        for name in names:
            folder = harness / "specs" / name
            folder.mkdir(parents=True)
            (folder / "spec.md").write_bytes(b"abc")
        git_dir = subprocess.check_output(["git", "-C", str(pins.ROOT), "rev-parse", "--absolute-git-dir"], text=True).strip()
        code, output = check("pins-refresh", None, {**env, "CHECKS_ROOT": root.as_posix(),
                             "PYTHONPATH": str(pins.ROOT.parent / "custom_Database" / "tools"),
                             "GIT_DIR": git_dir, "GIT_WORK_TREE": root.as_posix()})
        assert code == 0 and not output, output
        for name in names:
            response = memory.cache_helper.request("GET", "gan-pins", "values/" + memory.cache_helper.b64(name))
            assert response["value"]["v"]["files"]["spec.md"]["sha256"] == hashlib.sha256(b"abc").hexdigest()
        print("pins-refresh without filter exit=0; both temporary spec folders cached; no real specs used")
