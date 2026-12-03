import json
import job_notifier as jn
import herdr_overseer as ov
import fsdag_drift_jobs as drift


def setup(tmp_path, monkeypatch, prompt="> "):
    h = tmp_path / "handoffs"; h.mkdir()
    st = tmp_path / "state"; st.mkdir()
    for mod in (jn,):
        monkeypatch.setattr(mod, "HANDOFFS", h); monkeypatch.setattr(mod, "STATE", st)
        monkeypatch.setattr(mod, "SEEN", st / "seen.json"); monkeypatch.setattr(mod, "EVENTS", st / "ev.jsonl")
        monkeypatch.setattr(mod, "INBOX", st / "inbox")   # never the real watcher/state inbox
        monkeypatch.setattr(mod, "LOG", st / "log.txt"); monkeypatch.setattr(mod, "PENDING", st / "pending.json")
    monkeypatch.setattr(ov, "STATE", st)
    sent = []
    screen = {"text": prompt}
    def fake(*a):
        if a[0] == "read":
            return screen["text"]
        if a[0] == "run":
            sent.append(a[2])
        return ""
    monkeypatch.setattr(ov, "herdr", fake)
    monkeypatch.setattr(ov, "empty_prompt", lambda out, p: out.strip() == ">")
    monkeypatch.setattr(jn.time, "sleep", lambda s: None)
    return h, st, sent, screen


def test_new_stop_is_delivered_once(tmp_path, monkeypatch):
    h, st, sent, _ = setup(tmp_path, monkeypatch)
    ov.write_state("overseer-active", {"provider": "claude", "pane": "w1:p1"})
    (h / "old").mkdir(); (h / "old" / "DONE").write_text("x")
    seen = {"old": jn.markers()["old"][0] + ":" + f"{jn.markers()['old'][1]:.0f}"}
    (h / "job1").mkdir(); (h / "job1" / "STOPPED").write_text("x")
    pending = []
    jn.step(seen, pending)
    jn.step(seen, pending)
    assert len(sent) == 1 and "job job1 finished: STOPPED" in sent[0]
    assert len((st / "ev.jsonl").read_text().splitlines()) == 1


def test_waits_while_typing_or_no_chat(tmp_path, monkeypatch):
    h, st, sent, screen = setup(tmp_path, monkeypatch, prompt="> half typed")
    ov.write_state("overseer-active", {"provider": "claude", "pane": "w1:p1"})
    (h / "job2").mkdir(); (h / "job2" / "DONE").write_text("x")
    pending, seen = [], {}
    jn.step(seen, pending)
    assert sent == [] and len(pending) == 1
    screen["text"] = "> "
    jn.step(seen, pending)
    assert len(sent) == 1 and pending == []
    ov.write_state("overseer-active", {"provider": None})
    (h / "job3").mkdir(); (h / "job3" / "DONE").write_text("x")
    jn.step(seen, pending)
    assert len(sent) == 1 and len(pending) == 1


def test_inbox_note_is_delivered_once(tmp_path, monkeypatch):
    h, st, sent, _ = setup(tmp_path, monkeypatch)
    monkeypatch.setattr(jn, "INBOX", st / "inbox")
    (st / "inbox").mkdir()
    (st / "inbox" / "a.txt").write_text("[claude] hello\nthere", encoding="utf-8")
    ov.write_state("overseer-active", {"provider": "claude", "pane": "w1:p1"})
    pending, seen = [], {}
    jn.step(seen, pending); jn.step(seen, pending)
    assert sent == ["[claude] hello there"]
    assert (st / "inbox" / "delivered" / "a.txt").exists()


def test_refusal_is_logged_and_pending_survives_restart(tmp_path, monkeypatch):
    h, st, sent, screen = setup(tmp_path, monkeypatch, prompt="> draft")
    ov.write_state("overseer-active", {"provider": "claude", "pane": "w1:p1"})
    (h / "job4").mkdir(); (h / "job4" / "STOPPED").write_text("x")
    pending, seen = [], {}
    jn.step(seen, pending)
    assert sent == [] and "not empty or not recognised" in (st / "log.txt").read_text()
    again = jn.load_pending()
    assert len(again) == 1 and "job4" in again[0]
    screen["text"] = "> "
    jn.step(seen, again)
    assert len(sent) == 1 and jn.load_pending() == []


def test_read_error_is_logged(tmp_path, monkeypatch):
    h, st, sent, _ = setup(tmp_path, monkeypatch)
    ov.write_state("overseer-active", {"provider": "claude", "pane": "w1:p9"})
    def boom(*a):
        raise RuntimeError("pane w1:p9 not found")
    monkeypatch.setattr(ov, "herdr", boom)
    (h / "job5").mkdir(); (h / "job5" / "DONE").write_text("x")
    pending = []
    jn.step({}, pending)
    assert "error: RuntimeError: pane w1:p9 not found" in (st / "log.txt").read_text()


def test_drift_summary_arrives_in_completion_message(tmp_path, monkeypatch):
    h, st, sent, _ = setup(tmp_path, monkeypatch)
    ov.write_state("overseer-active", {"provider": "claude", "pane": "w1:p1"})
    job = h / "drift_job"
    job.mkdir()
    drift.release(st, job.name)
    marker = job / "DONE"
    marker.touch()
    clock = lambda: marker.stat().st_mtime
    seen, pending = {}, []
    jn.step(seen, pending, now=clock)
    assert not sent and not seen
    (job / drift.REPORT).write_text("drift: 1 broken, 2 cycles, 0 orphans\nfixed: 0 broken\n", encoding="utf-8")
    jn.step(seen, pending, now=clock)
    jn.step(seen, pending, now=clock)
    assert len(sent) == 1
    assert sent[0].splitlines()[1] == (
        "drift: 1 broken, 2 cycles, 0 orphans (research/handoffs/drift_job/drift-report.md)"
    )
