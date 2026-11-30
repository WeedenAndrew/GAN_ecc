import approvals_mcp as am
import universal as u


def job(h, name, sandbox="workspace-write", model="gpt-6.1-sol", body="do it", stopped=False):
    d = h / name; d.mkdir()
    (d / "sandbox").write_text(sandbox); (d / "model").write_text(model)
    (d / "common.md").write_text("common"); (d / "part-01.md").write_text(body)
    if stopped:
        (d / "STOPPED").write_text("x")
    return d


def setup(tmp_path, monkeypatch):
    h = tmp_path / "handoffs"; h.mkdir()
    monkeypatch.setattr(u, "H", h); monkeypatch.setattr(u, "APPROVED", h / "approved-jobs.txt")
    p = job(h, "build", stopped=True)
    (h / "approved-jobs.txt").write_text(f'{u.job_sha(p)}  build  x (Andrew in the Overseer chat: "approved")\n')
    return h


def test_fix_1_and_2_sign_without_asking_then_stop(tmp_path, monkeypatch):
    h = setup(tmp_path, monkeypatch)
    f1 = job(h, "build-fix-1", body="fixed wording")
    out = am.sign_fix("build-fix-1", u.job_sha(f1))
    assert out.startswith("signed:") and "auto: fix-1 of build" in out and (f1 / "READY").exists()
    f2 = job(h, "build-fix-2", body="fixed again")
    assert am.sign_fix("build-fix-2", u.job_sha(f2)).startswith("REFUSED: fix-2 needs")   # fix-1 not STOPPED yet
    (f1 / "STOPPED").write_text("x")
    assert am.sign_fix("build-fix-2", u.job_sha(f2)).startswith("signed:")
    f3 = job(h, "build-fix-3")
    assert am.sign_fix("build-fix-3", u.job_sha(f3)).startswith("REFUSED")
    assert am.sign_fix("build-fix-1-fix-1", "0" * 64).startswith("REFUSED")


def test_fix_cannot_widen_or_skip_andrew(tmp_path, monkeypatch):
    h = setup(tmp_path, monkeypatch)
    f = job(h, "build-fix-1", sandbox="danger-full-access")
    assert "sandbox differs" in am.sign_fix("build-fix-1", u.job_sha(f))
    g = job(h, "other", body="other work", stopped=True)                      # STOPPED but never signed by Andrew
    gf = job(h, "other-fix-1", body="other fix")
    assert "not signed by Andrew" in am.sign_fix("other-fix-1", u.job_sha(gf))
    ok = job(h, "plain")
    assert am.sign_fix("plain", u.job_sha(ok)).startswith("REFUSED")


def test_parent_must_have_stopped_and_hash_must_match(tmp_path, monkeypatch):
    h = setup(tmp_path, monkeypatch)
    (h / "build" / "STOPPED").rename(h / "build" / "DONE")
    f = job(h, "build-fix-1")
    assert "has not STOPPED" in am.sign_fix("build-fix-1", u.job_sha(f))
    (h / "build" / "DONE").rename(h / "build" / "STOPPED")
    assert "hash is now" in am.sign_fix("build-fix-1", "f" * 64)
