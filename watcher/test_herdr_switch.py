import json
import pytest
import herdr_overseer as ov
import herdr_switch as sw


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(ov, "STATE", tmp_path)
    calls = []
    screen = {"text": "> "}
    def fake(*args):
        calls.append(args)
        if args[0] == "read":
            return screen["text"]
        if args[:1] in (("run",), ("send-keys",)) and args[1] == "w1:p3":
            ov.write_state("overseer-active", {"provider": None, "last": "codex"})
        return ""
    monkeypatch.setattr(ov, "herdr", fake)
    monkeypatch.setattr(ov, "quota_reset", lambda *a: None)
    monkeypatch.setattr(ov, "empty_prompt", lambda out, p: out.strip() == ">")
    monkeypatch.setattr(sw, "notify", lambda *a: calls.append(("notify",) + a))
    ov.write_state("overseer-panes", {"codex": "w1:p3", "claude": "w1:p4"})
    return calls, screen, tmp_path


def test_switch_codex_to_claude(env):
    calls, _, state = env
    ov.write_state("overseer-active", {"provider": "codex", "pane": "w1:p3"})
    assert sw.switch(sleep=lambda s: None) == 0
    assert ("send-keys", "w1:p3", "ctrl+d") in calls
    assert ("send-keys", "w1:p4", "enter") in calls
    assert "Codex Overseer -> Claude Code Overseer" in (state / "overseer-switch.md").read_text()


def test_half_typed_message_is_kept(env):
    calls, screen, _ = env
    screen["text"] = "> fix the thing"
    ov.write_state("overseer-active", {"provider": "codex", "pane": "w1:p3"})
    assert sw.switch(sleep=lambda s: None) == 2
    assert not any(c[:2] == ("send-keys", "w1:p4") for c in calls)


def test_no_active_chat_starts_the_other_of_last(env):
    calls, _, _ = env
    ov.write_state("overseer-active", {"provider": None, "last": "claude"})
    assert sw.switch(sleep=lambda s: None) == 0
    assert ("send-keys", "w1:p3", "enter") in calls


def test_target_out_of_usage_refused(env, monkeypatch):
    calls, _, _ = env
    monkeypatch.setattr(ov, "quota_reset", lambda *a: ov.datetime(2026, 11, 30, 10, 0))
    ov.write_state("overseer-active", {"provider": "codex", "pane": "w1:p3"})
    assert sw.switch(sleep=lambda s: None) == 2
    assert not any(c[0] == "send-keys" for c in calls)


def test_old_chat_that_never_closes_stops(env, monkeypatch):
    calls, _, _ = env
    ov.write_state("overseer-active", {"provider": "claude", "pane": "w1:p4"})
    t = iter(range(0, 100, 5))
    assert sw.switch(now=lambda: next(t), sleep=lambda s: None) == 1
    assert not any(c[:2] == ("send-keys", "w1:p3") for c in calls)


def test_single_pane_flips_next_and_restarts(env):
    calls, _, state = env
    ov.write_state("overseer-panes", {"auto": "w1:p1"})
    ov.write_state("overseer-next", {"provider": "codex"})
    ov.write_state("overseer-active", {"provider": "codex", "pane": "w1:p1"})
    import herdr_overseer
    real = herdr_overseer.herdr
    def fake(*args):
        calls.append(args)
        if args[0] == "read":
            return "> "
        if args[:2] == ("send-keys", "w1:p1") and args[2] == "ctrl+d":
            ov.write_state("overseer-active", {"provider": None, "last": "codex"})
        return ""
    herdr_overseer.herdr = fake
    try:
        assert sw.switch(sleep=lambda s: None) == 0
    finally:
        herdr_overseer.herdr = real
    assert ov.read_state("overseer-next")["provider"] == "claude"
    assert calls[-1][:3] in [("send-keys", "w1:p1", "enter")] or ("send-keys", "w1:p1", "enter") in calls
