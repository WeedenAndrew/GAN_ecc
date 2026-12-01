"""restart_overseer.py: the Overseer-only restart. Herdr is stubbed as in test_herdr_switch.py."""
import pytest

import herdr_overseer as ov
import herdr_switch as sw
import restart_overseer as ro


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(ov, "STATE", tmp_path)
    calls, screen, pane = [], {"text": "> "}, {"agent": "claude", "agent_status": "idle"}

    def fake(*args):
        calls.append(args)
        if args[0] == "read":
            return screen["text"]
        if args[:2] == ("run", "w1:p1") and args[2] == "/exit":
            ov.write_state("overseer-active", {"provider": None, "last": "claude", "since": 2.0})
        if args[:3] == ("send-keys", "w1:p1", "enter"):
            ov.write_state("overseer-active", {"provider": "claude", "pane": "w1:p1", "since": 3.0})
        return ""
    monkeypatch.setattr(ov, "herdr", fake)
    monkeypatch.setattr(ov, "pane_info", lambda p: dict(pane))
    monkeypatch.setattr(ov, "empty_prompt", lambda out, p: out.strip() == ">")
    monkeypatch.setattr(sw, "notify", lambda *a: calls.append(("notify",) + a))
    ov.write_state("overseer-panes", {"auto": "w1:p1"})
    ov.write_state("overseer-next", {"provider": "codex"})
    ov.write_state("overseer-active", {"provider": "claude", "pane": "w1:p1", "since": 1.0})
    return calls, screen, pane, tmp_path


def changed(calls):
    return [c for c in calls if c[0] in ("run", "send-keys")]


def test_half_typed_prompt_is_refused(env):
    calls, screen, _, state = env
    screen["text"] = "> plan the next job"
    assert ro.restart(sleep=lambda s: None) == 2
    assert changed(calls) == [] and not (state / "overseer-switch.md").exists()
    assert calls[-1][:2] == ("notify", "Overseer restart refused")


def test_busy_agent_is_refused(env):
    calls, _, pane, _ = env
    pane["agent_status"] = "working"
    assert ro.restart(sleep=lambda s: None) == 2
    assert changed(calls) == [] and "working" in calls[-1][2]


def test_no_chat_open_is_refused(env):
    calls, _, _, _ = env
    ov.write_state("overseer-active", {"provider": None, "last": "claude", "since": 1.0})
    assert ro.restart(sleep=lambda s: None) == 2
    assert changed(calls) == [] and "No Overseer chat" in calls[-1][2]


def test_dry_run_changes_nothing(env, capsys):
    calls, _, _, state = env
    assert ro.restart(dry_run=True) == 0
    assert changed(calls) == [] and not (state / "overseer-switch.md").exists()
    assert "Would restart the Overseer chat only" in capsys.readouterr().out


def test_restart_same_provider_with_new_since(env):
    calls, _, _, state = env
    assert ro.restart(sleep=lambda s: None) == 0
    assert changed(calls) == [("run", "w1:p1", "/exit"), ("send-keys", "w1:p1", "enter")]
    assert ov.read_state("overseer-active") == {"provider": "claude", "pane": "w1:p1", "since": 3.0}
    assert ov.read_state("overseer-next") == {"provider": "claude"}
    assert "Claude Code Overseer -> Claude Code Overseer" in (state / "overseer-switch.md").read_text()


def test_chat_that_never_closes_stops_without_relaunch(env, monkeypatch):
    calls, _, _, _ = env
    monkeypatch.setattr(ov, "herdr", lambda *a: calls.append(a) or ("> " if a[0] == "read" else ""))
    t = iter(range(0, 1000, 5))
    assert ro.restart(now=lambda: next(t), sleep=lambda s: None) == 1
    assert ("send-keys", "w1:p1", "enter") not in calls
