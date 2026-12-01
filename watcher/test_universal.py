"""The universal watcher with stand-in scripts and a stand-in Claude: no model, no real queue."""
import datetime as dt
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
        if mode == "silent":
            sys.exit(0)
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
    out = subprocess.run([U.bash(), "-c", fn + f'\njob_sha "{d.as_posix()}"'], capture_output=True, text=True)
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


@pytest.mark.parametrize("report, marker", [
    ("# report\n\nall done\nPART RESULT: DONE\n\n", "DONE"),          # cache-snapshot: only report.md said it
    ("# report\nPART RESULT: STOPPED — cache down\n", "STOPPED"),
    ("# report\nPART RESULT: DONE\nan afterthought\n", "STOPPED"),    # not the last non-empty line
    (None, "STOPPED"),                                               # no report.md
])
def test_claude_report_md_result_line(env, monkeypatch, report, marker):
    d = job(U.H, "c1", claude=True)
    sign(U.APPROVED, U.claude_sha(d), "c1")
    if report is not None:
        (d / "report.md").write_text(report, encoding="utf-8")
    monkeypatch.setenv("STUB_CLAUDE", "silent")       # the final message repeats no result line
    u = U.Universal()
    assert u.pass_once("claude")
    assert (d / marker).exists() and not (d / ({"DONE": "STOPPED", "STOPPED": "DONE"}[marker])).exists()


def test_claude_stdout_stopped_beats_report_md(env, monkeypatch):
    d = job(U.H, "c1", claude=True)
    sign(U.APPROVED, U.claude_sha(d), "c1")
    (d / "report.md").write_text("PART RESULT: DONE\n", encoding="utf-8")
    monkeypatch.setenv("STUB_CLAUDE", "stopped")      # prints RESULT: STOPPED - no
    u = U.Universal()
    u.pass_once("claude")
    assert (d / "STOPPED").exists() and not (d / "DONE").exists()


def test_claude_usage_limit_waits(env, monkeypatch):
    d = job(U.H, "c1", claude=True)
    sign(U.APPROVED, U.claude_sha(d), "c1")
    monkeypatch.setenv("STUB_CLAUDE", "limit")
    u = U.Universal()
    u.pass_once("claude")
    assert u.lanes["claude"].waiting() and not (d / "DONE").exists() and not (d / "STOPPED").exists()


FIVE_HOUR = "You've hit your 5-hour limit · resets 1:50am (America/Denver)"
AT_0115 = dt.datetime(2026, 12, 1, 1, 15, tzinfo=dt.timezone(dt.timedelta(hours=-7)))


@pytest.mark.parametrize("text, expected", [
    (FIVE_HOUR, (1, 1, 50)),                                        # the exact message that parked the job
    ("You've hit your 5-hour limit · resets 2am", (1, 2, 0)),       # no minutes, later today
    ("You’ve hit your weekly limit · resets 1am", (2, 1, 0)),       # earlier than now: tomorrow
    ("You've hit your 5-hour limit · resets 12:30pm (America/Denver)", (1, 12, 30)),
])
def test_claude_clock_reset_waits_until_that_local_time(env, monkeypatch, text, expected):
    monkeypatch.setattr(U, "now", lambda: AT_0115)
    u = U.Universal()
    assert u.claude_limit(u.lanes["claude"], text)
    until = u.lanes["claude"].wait_until.astimezone(AT_0115.tzinfo)
    assert (until.day, until.hour, until.minute) == expected
    assert u.status()["usage"]["claude"]["last_limit"]["source"] == "claude-limit"


def test_five_hour_limit_waits_then_retries_the_same_job(env, monkeypatch):
    stub = env / "claude_stub.py"
    stub.write_text(stub.read_text().replace('mode == "limit":', 'mode == "five":\n    print('
                                             + repr(FIVE_HOUR) + '); sys.exit(1)\nif mode == "limit":'))
    d = job(U.H, "c1", claude=True)
    sign(U.APPROVED, U.claude_sha(d), "c1")
    monkeypatch.setenv("STUB_CLAUDE", "five")
    u = U.Universal()
    u.pass_once("claude")
    assert u.lanes["claude"].waiting() and not (d / "STOPPED").exists() and not (d / "DONE").exists()
    assert "retrying the same job" in u.lanes["claude"].last
    monkeypatch.setenv("STUB_CLAUDE", "done")
    u.set_wait("claude", minutes=0)  # the reset time has passed
    assert u.pass_once("claude") and (d / "DONE").exists()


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


def test_shared_schedule_edits_survive_restart_and_release_both_lanes(env, monkeypatch):
    from fastapi.testclient import TestClient

    codex = job(U.H, "scheduled-codex")
    claude = job(U.H, "scheduled-claude", claude=True)
    for folder, sha in ((codex, U.job_sha), (claude, U.claude_sha)):
        (folder / "READY").unlink()
        sign(U.APPROVED, sha(folder), folder.name)
    codex_stub = Path(script(env, "codex-stub", """while [ "$#" -gt 0 ]; do
  if [ "$1" = "-o" ]; then printf 'PART RESULT: DONE\n' > "$2"; exit; fi
  shift
done
exit 1"""))
    codex_stub.chmod(0o755)
    monkeypatch.setenv("CODEX_BIN", codex_stub.as_posix())
    monkeypatch.setenv("HANDOFF_DIR", U.H.as_posix())
    monkeypatch.setenv("HANDOFF_APPROVED", U.APPROVED.as_posix())

    clock = dt.datetime(2026, 11, 30, 4, 59, tzinfo=dt.timezone.utc)
    monkeypatch.setattr(U, "now", lambda: clock)
    u = U.Universal()
    with TestClient(U.make_app(u)) as c:
        later = {"job": claude.name, "run_at": "2026-11-30T10:00:00-07:00", "description": "Later"}
        assert c.post("/schedule", json=later).json()["result"]["lane"] == "claude"
        earlier = {"run_at": "2026-11-29T22:00:00-07:00", "description": "At reset"}
        assert c.post("/schedule", json={**later, **earlier, "paused": True}).status_code == 200
        assert c.post("/schedule", json={"job": codex.name, **earlier}).json()["result"]["lane"] == "handoff"
        assert c.post(f"/handoff/{claude.name}/ready").status_code == 400
        assert c.post("/schedule", json={**later, "run_at": "2026-11-29T22:00"}).status_code == 400
    assert not u.pass_once("handoff") and not u.pass_once("claude")

    u = U.Universal()
    clock += dt.timedelta(minutes=1)
    assert u.pass_once("handoff") and (codex / "DONE").is_file()
    assert not u.pass_once("claude") and not (claude / "READY").exists()

    with TestClient(U.make_app(u)) as c:
        assert c.post("/schedule", json={"job": claude.name, **earlier, "paused": False}).status_code == 200
        assert u.pass_once("claude") and (claude / "DONE").is_file()
        schedules = c.get("/schedule").json()["result"]
        assert all(row["released_at"] and row["description"] == "At reset" for row in schedules)
    assert not u.pass_once("handoff") and not u.pass_once("claude")


def test_due_schedule_requires_current_content_and_approval(env):
    d = job(U.H, "edited-claude", claude=True)
    (d / "READY").unlink()
    u = U.Universal()
    args = d.name, "2026-01-01T00:00:00+00:00", "Updated handoff"
    u.save_schedule(*args)
    assert not u.pass_once("claude")
    assert u.list_schedules()[0]["blocked"] == "waiting for signed approval"

    (d / "CLAUDE-PROMPT.md").write_text("Revised prompt. End with RESULT: DONE.")
    sign(U.APPROVED, U.claude_sha(d), d.name)
    assert not u.pass_once("claude") and not (d / "READY").exists()
    assert "content changed" in u.list_schedules()[0]["blocked"]
    u.save_schedule(*args)
    assert u.pass_once("claude") and (d / "DONE").is_file()


def test_codex_shell_leaves_ready_claude_job_alone(env, monkeypatch):
    d = job(U.H, "ready-claude", claude=True)
    monkeypatch.setenv("HANDOFF_DIR", U.H.as_posix())
    monkeypatch.setenv("HANDOFF_APPROVED", U.APPROVED.as_posix())
    monkeypatch.setenv("CODEX_BIN", "unused-codex")
    completed = subprocess.run([U.bash(), "research/handoff-watch.sh", "--once"], cwd=REPO,
                               capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr
    assert not (d / "STOPPED").exists()


def test_usage_hold_survives_restart_and_retains_last_observation(env):
    first = U.Universal()
    assert first.claude_limit(first.lanes["claude"], "Claude AI usage limit reached|4102444800")
    restarted = U.Universal()
    assert restarted.lanes["claude"].waiting()
    assert restarted.status()["usage"]["claude"]["last_limit"]["source"] == "claude-limit"
    restarted.set_wait("claude", minutes=0)
    again = U.Universal()
    assert not again.lanes["claude"].waiting()
    assert again.status()["usage"]["claude"]["last_limit"]["source"] == "claude-limit"


def test_due_overseer_waits_for_approval_and_quota_then_dispatches_card(env, monkeypatch):
    d = U.H / "overseer-one"
    d.mkdir()
    fingerprint = "7" * 64
    (d / "OVERSEER-CARD").write_text(fingerprint + "\n")
    u = U.Universal()
    schedule = u.save_schedule(d.name, "2026-01-01T00:00:00Z", "One card")
    u.set_wait("claude", minutes=30)
    assert not u.pass_once("overseer")
    u.set_wait("claude", minutes=0)
    assert not u.pass_once("overseer") and not (d / "READY").exists()
    sign(U.APPROVED, schedule["sha256"], d.name)
    calls = []

    def stub(argv, **kwargs):
        calls.append(argv)
        if len(calls) == 1:
            return subprocess.CompletedProcess(argv, 75, "OVERSEER_WRITER_LIMIT 4102444800\n", "")
        return subprocess.CompletedProcess(argv, 3, "Needs you\n", "")

    monkeypatch.setattr(U.subprocess, "run", stub)
    assert u.pass_once("overseer")
    assert calls[0][1:] == ["overseer/run.sh", "--card", fingerprint]
    assert not (d / "STOPPED").exists() and not (d / "DONE").exists()
    assert not U.Universal().pass_once("overseer")
    u.set_wait("overseer", minutes=0)
    assert u.pass_once("overseer") and "needs your answer" in (d / "DONE").read_text()
    assert not u.pass_once("overseer") and len(calls) == 2


def test_overseer_model_is_bound_to_schedule_signature(env, monkeypatch):
    folder = U.H / "model-choice"
    folder.mkdir()
    fingerprint = "5" * 64
    card = folder / "OVERSEER-CARD"
    card.write_text(f"{fingerprint}\nopus\n")
    u = U.Universal()
    args = (folder.name, "2026-01-01T00:00:00Z", "Pinned lead")
    first_hash = u.save_schedule(*args)["sha256"]
    sign(U.APPROVED, first_hash, folder.name)
    card.write_text(f"{fingerprint}\ngpt-6.2-sol\n")
    assert not u.pass_once("overseer")
    second_hash = u.save_schedule(*args)["sha256"]
    assert second_hash != first_hash
    assert not u.pass_once("overseer")
    sign(U.APPROVED, second_hash, folder.name)

    def completed(argv, **kwargs):
        assert kwargs["env"]["OVERSEER_MODEL"] == "gpt-6.2-sol"
        assert argv[-1] == fingerprint
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(U.subprocess, "run", completed)
    assert u.pass_once("overseer") and (folder / "DONE").exists()
