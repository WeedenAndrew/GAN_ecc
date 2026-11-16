"""state_store's one retry (2026-10-25: a Docker Hub TLS timeout killed one `nitric start`)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import state_store  # noqa: E402


def test_a_start_that_gives_no_answer_is_tried_once_more(monkeypatch):
    calls = []

    def once(req, timeout=300):
        calls.append(req)
        if len(calls) == 1:
            raise state_store.StoreError("no answer from the state store after 13s (nitric start exit 1)\n--- end ---\nTLS")
        return {"ok": True}

    monkeypatch.setattr(state_store, "_call_once", once)
    assert state_store._call({"op": "put"}) == {"ok": True} and len(calls) == 2


def test_two_failures_report_both_and_the_log(monkeypatch):
    def once(req, timeout=300):
        raise state_store.StoreError("no answer from the state store after 13s (nitric start exit 1)\n--- end of that log ---\n"
                                     " error  Pull: ... TLS handshake timeout")

    monkeypatch.setattr(state_store, "_call_once", once)
    with pytest.raises(state_store.StoreError) as e:
        state_store._call({"op": "put"})
    assert "TLS handshake timeout" in str(e.value) and "first attempt" in str(e.value)


def test_a_store_error_that_is_not_a_missing_answer_is_not_retried(monkeypatch):
    calls = []

    def once(req, timeout=300):
        calls.append(1)
        raise state_store.StoreError("the state store failed:\nTraceback ...")

    monkeypatch.setattr(state_store, "_call_once", once)
    with pytest.raises(state_store.StoreError):
        state_store._call({"op": "get"})
    assert len(calls) == 1


def test_the_store_always_runs_on_the_kv_backend():
    """2026-11-16: custom_Database's default moved to PostgreSQL and took this store with it.
    The store's own environment pins kv, whatever the caller's environment says."""
    env = state_store.store_env({"CUSTOM_DATABASE_BACKEND": "postgres", "PYTHONPATH": "elsewhere"})
    assert env["CUSTOM_DATABASE_BACKEND"] == "kv"
    assert env["PYTHONPATH"].split(state_store.os.pathsep) == [str(state_store.CUSTOM_DATABASE), "elsewhere"]
    assert state_store.store_env({})["CUSTOM_DATABASE_BACKEND"] == "kv"

