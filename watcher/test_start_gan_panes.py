"""start_gan_panes.py with a stand-in herdr: panes are found by label, not by a remembered id.

2026-12-01 (job prefill-and-reopen): after a herdr restart the Overview pane came back as w1:p6, and every
start since logged `pane w1:p2 not found` and left the Overview empty.
"""
import json
import subprocess

import pytest

import start_gan_panes as sgp


class FakeHerdr:
    def __init__(self, panes, screens=None):
        self.panes = [dict(p) for p in panes]
        self.screens = screens or {}
        self.calls = []

    def __call__(self, *args, timeout=15):
        self.calls.append(args)
        out, rc = "", 0
        if args[:2] == ("pane", "list"):
            out = json.dumps({"result": {"panes": self.panes}})
        elif args[:2] == ("pane", "read"):
            pane = args[-1]
            if pane not in {p["pane_id"] for p in self.panes}:
                return subprocess.CompletedProcess(args, 1, "", '{"error":{"code":"pane_not_found"}}')
            out = self.screens.get(pane, "PS C:\\Users\\andre\\Desktop\\projects\\GAN_ecc>")
        elif args[:2] == ("pane", "split"):
            self.panes.append({"pane_id": "w1:p9", "label": None})
        elif args[:2] == ("pane", "rename"):
            next(p for p in self.panes if p["pane_id"] == args[2])["label"] = args[3]
        return subprocess.CompletedProcess(args, rc, out, "")

    def runs(self):
        return [c[2:] for c in self.calls if c[:2] == ("pane", "run")]


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("GAN_WATCHER_PANE", "shell")
    monkeypatch.setattr(sgp, "LOG", tmp_path / "start-gan.log")
    monkeypatch.setattr(sgp, "wait_for_session", lambda: True)
    monkeypatch.setattr(sgp, "start_cache", lambda: "already up")
    monkeypatch.setattr(sgp, "chat_open", lambda: False)
    monkeypatch.setattr(sgp.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, "{}", ""))
    monkeypatch.setattr(sgp.subprocess, "Popen", lambda *a, **k: None)
    return tmp_path


def run(monkeypatch, fake):
    monkeypatch.setattr(sgp, "herdr", fake)
    return sgp.main()


def test_renumbered_overview_is_found_by_label(env, monkeypatch):
    fake = FakeHerdr([{"pane_id": "w1:p1", "label": "Overseer"}, {"pane_id": "w1:p6", "label": "Overview"},
                      {"pane_id": "w1:p3", "label": "Watcher"}])
    assert run(monkeypatch, fake) == 0
    started = {pane for pane, _ in fake.runs()}
    assert started == {"w1:p1", "w1:p3", "w1:p6"}
    assert not any("w1:p2" in c for c in fake.calls)
    assert "pane_not_found" not in (env / "start-gan.log").read_text()


def test_missing_overview_is_created_and_labelled(env, monkeypatch):
    fake = FakeHerdr([{"pane_id": "w1:p1", "label": "Overseer"}, {"pane_id": "w1:p3", "label": "Watcher"}])
    assert run(monkeypatch, fake) == 0
    assert ("pane", "split", "w1:p3", "--direction", "down", "--cwd", str(sgp.REPO)) in fake.calls
    assert {"pane_id": "w1:p9", "label": "Overview"} in fake.panes
    assert any(pane == "w1:p9" and "show-herdr-overview" in cmd for pane, cmd in fake.runs())


def test_overseer_command_names_its_real_pane(env, monkeypatch):
    fake = FakeHerdr([{"pane_id": "w1:p4", "label": "Overseer"}, {"pane_id": "w1:p6", "label": "Overview"},
                      {"pane_id": "w1:p3", "label": "Watcher"}])
    assert run(monkeypatch, fake) == 0
    cmd = dict(fake.runs())["w1:p4"]
    assert cmd.endswith("herdr_overseer.py' auto w1:p4")


def test_open_overseer_chat_is_left_alone(env, monkeypatch):
    monkeypatch.setattr(sgp, "chat_open", lambda: True)
    fake = FakeHerdr([{"pane_id": "w1:p1", "label": "Overseer"}, {"pane_id": "w1:p6", "label": "Overview"},
                      {"pane_id": "w1:p3", "label": "Watcher"}])
    assert run(monkeypatch, fake) == 0
    assert "w1:p1" not in {pane for pane, _ in fake.runs()}


def test_a_pane_without_its_label_is_reported_not_guessed(env, monkeypatch):
    fake = FakeHerdr([{"pane_id": "w1:p1", "label": "Overseer"}, {"pane_id": "w1:p6", "label": "Overview"}])
    assert run(monkeypatch, fake) == 1
    assert "w1:p3" not in {pane for pane, _ in fake.runs()}
    assert "no pane is labelled Watcher" in (env / "start-gan.log").read_text()
