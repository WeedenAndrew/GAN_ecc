"""The universal watcher with stand-in scripts and a stand-in Claude: no model, no real queue."""
import json
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
import universal as U  # noqa: E402


@pytest.fixture
def env(tmp_path, monkeypatch):
    h = tmp_path / "handoffs"
    h.mkdir()
    monkeypatch.setattr(U, "H", h)
    monkeypatch.setattr(U, "APPROVED", h / "approved-jobs.txt")
    monkeypatch.setattr(U, "STATE", tmp_path / "state")
    monkeypatch.setattr(U, "RESEARCH_INBOX", tmp_path / "rinbox")
    monkeypatch.setattr(U, "CHECKS_INBOX", tmp_path / "cinbox")
    monkeypatch.setattr(U, "PROJECTS", tmp_path)
    stub = tmp_path / "claude_stub.py"
    stub.write_text(textwrap.dedent('''
        import os, sys
        mode = os.environ.get("STUB_CLAUDE", "done")
        if mode == "limit":
            print("Claude AI usage limit reached|4102444800"); sys.exit(1)
        print("worked")
        print("PART RESULT: DONE" if mode == "part" else "RESULT: DONE" if mode == "done" else "RESULT: STOPPED - no")
    '''))
    monkeypatch.setenv("UNIVERSAL_CLAUDE_BIN", json.dumps([sys.executable, str(stub)]))
    return tmp_path


def job(h, name, parts=1, claude=False):
    d = h / name
    d.mkdir()
    if claude:
        (d / "CLAUDE-PROMPT.md").write_text("Do the thing. End with RESULT: DONE.\n")
    else:
        (d / "model").write_text("gpt-6-astra\n")
        (d / "sandbox").write_text("danger-full-access\n")
        (d / "common.md").write_text("# common\n")
        for i in range(1, parts + 1):
            (d / f"part-{i:02d}.md").write_text(f"## part {i}\n")
    (d / "READY").touch()
    return d


def sign(path_txt, sha, name, extra=""):
    with open(path_txt, "a") as f:
        f.write(f"{sha}  {name}  2026-11-25 19:00 (test){extra}\n")


def test_job_sha_matches_the_handoff_watcher(env):
    d = job(U.H, "j1", parts=2)
    fn = next(l for l in (REPO / "research" / "handoff-watch.sh").read_text().splitlines() if l.startswith("job_sha()"))
    out = subprocess.run(["bash", "-c", fn + f'\njob_sha "{d.as_posix()}"'], capture_output=True, text=True)
    assert out.stdout.strip() == U.job_sha(d)


def script(tmp, name, body):
    p = tmp / name
    p.write_text("#!/usr/bin/env bash\n" + body + "\n")
    return str(p)


def test_handoff_usage_limit_sets_the_wait(env, monkeypatch):
    job(U.H, "j1")
    s = script(env, "hw.sh", f'echo "$(date \'+%Y-%m-%d %H:%M:%S\') j1: part-01 hit the usage limit; waiting until '
                             f'about 9:00 PM (7200s), then retrying" >> "{U.H.as_posix()}/_handoff-watch.log"')
    monkeypatch.setenv("UNIVERSAL_HANDOFF_SCRIPT", s)
    u = U.Universal()
    assert u.pass_once("handoff")
    lane = u.lanes["handoff"]
    assert lane.wait_until is not None and "usage limit" in lane.last
    assert not u.pass_once("handoff")                                   # waiting: nothing runs


def test_an_open_old_watcher_holds_the_lane(env, monkeypatch):
    job(U.H, "j1")
    monkeypatch.setenv("UNIVERSAL_HANDOFF_SCRIPT", script(env, "hw.sh", 'echo "another handoff watcher is running (pid 9)" >&2; exit 2'))
    u = U.Universal()
    u.pass_once("handoff")
    assert "old watcher" in u.lanes["handoff"].last


def test_claude_job_needs_its_own_signature(env):
    d = job(U.H, "c1", claude=True)
    u = U.Universal()
    u.pass_once("claude")
    assert (d / "STOPPED").exists() and not (d / "DONE").exists()


def test_signed_claude_job_runs_and_finishes(env):
    d = job(U.H, "c1", claude=True)
    sign(U.APPROVED, U.claude_sha(d), "c1")
    u = U.Universal()
    assert u.pass_once("claude")
    assert (d / "DONE").exists() and "RESULT: DONE" in (d / "claude-output.log").read_text()


def test_claude_usage_limit_waits(env, monkeypatch):
    d = job(U.H, "c1", claude=True)
    sign(U.APPROVED, U.claude_sha(d), "c1")
    monkeypatch.setenv("STUB_CLAUDE", "limit")
    u = U.Universal()
    u.pass_once("claude")
    assert u.lanes["claude"].waiting() and not (d / "DONE").exists() and not (d / "STOPPED").exists()


def test_routing_to_claude_needs_route_on_the_signed_line(env, monkeypatch):
    d = job(U.H, "j1", parts=2)
    sign(U.APPROVED, U.job_sha(d), "j1")                                  # signed, but not for Claude
    monkeypatch.setenv("STUB_CLAUDE", "part")
    u = U.Universal()
    u.set_wait("handoff", minutes=60)
    assert not u.pass_once("claude") and not (d / "part-01.done").exists()
    U.APPROVED.write_text("")
    sign(U.APPROVED, U.job_sha(d), "j1", " route:claude")
    assert u.pass_once("claude")
    assert (d / "part-01.done").exists() and not (d / "part-02.done").exists()   # one part per pass
    u.set_wait("handoff", minutes=0)
    assert not u.pass_once("claude")                                    # Codex back: no more routing


def test_api_submits_but_never_approves(env):
    from fastapi.testclient import TestClient
    u = U.Universal()
    c = TestClient(U.make_app(u))
    assert c.post("/research", json={"name": "q1", "text": "# Q\n"}).status_code == 200
    assert (U.RESEARCH_INBOX / "q1.md").read_text() == "# Q\n"
    assert c.post("/research", json={"name": "../x", "text": "y"}).status_code == 400
    assert c.post("/check", json={"name": "c1", "job": "drill-rounds", "filter": "fix"}).status_code == 200
    assert (U.CHECKS_INBOX / "c1.req").read_text() == "job: drill-rounds\nfilter: fix\n"
    assert c.post("/check", json={"name": "c2", "job": "drill; rm", "filter": ""}).status_code == 400
    job(U.H, "j1")
    (U.H / "j1" / "READY").unlink()
    assert c.post("/handoff/j1/ready").status_code == 200 and (U.H / "j1" / "READY").exists()
    assert c.post("/wait", json={"lane": "handoff", "minutes": 30}).json()["ok"]
    s = c.get("/status").json()
    assert s["lanes"]["handoff"]["waiting_until"] and s["pending"]["research"] == ["q1.md"]
    paths = {r.path for r in c.app.routes}
    assert not any("approve" in p or "sign" in p for p in paths)


def test_a_second_copy_is_refused(env):
    u = U.Universal()
    u.write_alive()
    data = json.loads((U.STATE / "_alive.json").read_text())
    data["pid"] = -1
    (U.STATE / "_alive.json").write_text(json.dumps(data))
    with pytest.raises(SystemExit):
        U.single_instance()


def test_four_lanes_write_the_heartbeat_at_once(env):
    import threading
    u = U.Universal()
    errors = []
    def hammer():
        try:
            for _ in range(50):
                u.write_alive()
        except Exception as exc:          # the bug this guards: a lane thread dying here
            errors.append(exc)
    ts = [threading.Thread(target=hammer) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not errors and json.loads((U.STATE / "_alive.json").read_text())["pid"]
