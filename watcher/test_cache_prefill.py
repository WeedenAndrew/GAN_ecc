"""cache_prefill.py with a fake clock, an in-memory cache and stand-in builders (no service, no disk sources)."""
import json
import os
from pathlib import Path
import sys
from urllib.error import HTTPError

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cache_prefill as cp
import lookup_cache
from test_lookup_cache import Clock, MemoryStore

DAY = lookup_cache.DAY


class Sources:
    """Stand-in builders: each key's source sha is held here; build() returns a payload of `size` chars."""

    def __init__(self):
        self.sha, self.size, self.built = {}, {}, []

    def builder(self, tool):
        def make(args):
            key = cp.key_of(tool, args)

            def build():
                self.built.append(key)
                return {"tool": tool, "args": args, "text": "x" * self.size.get(key, 100),
                        "version": self.sha.get(key, "v1")}
            return (lambda: self.sha.get(key, "v1")), build, (lambda payload: True)
        return make

    def all(self):
        return {t: self.builder(t) for t in ("harness", "harness_section", "skills", "skill", "pins", "symbols")}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.delenv("GAN_PREFILL_DAYS", raising=False)
    monkeypatch.delenv("GAN_PREFILL_MAX_KB", raising=False)
    clock = Clock()
    store, cold_store, sol_store = MemoryStore(clock), MemoryStore(clock), MemoryStore(clock)
    cold = lookup_cache.ColdStore(cold_store, spool=tmp_path / "spool", clock=clock, head=lambda: "abc")
    src = Sources()
    handoffs = tmp_path / "handoffs"
    handoffs.mkdir()
    pf = cp.Prefill(store, cold, sol_store, src.all(), clock=clock, handoffs=handoffs,
                    ledger=handoffs / "approved-jobs.txt")
    return pf, store, cold, sol_store, src, clock, handoffs


def put(store, src, tool, args, last_used, size=100):
    key = cp.key_of(tool, args)
    payload = {"tool": tool, "args": args, "text": "x" * size, "version": src.sha.get(key, "v1")}
    store.put(key, {"source_sha": src.sha.get(key, "v1"), "sha": lookup_cache.digest(payload), "payload": payload,
                    "last_used": last_used, "first_seen": last_used - DAY,
                    "bytes": len(lookup_cache.canonical(payload))}, 14 * DAY)
    return key


def test_days_one_to_three_are_prefilled_and_day_five_is_not(env):
    pf, store, _, _, src, clock, _ = env
    now = clock.now
    d1 = put(store, src, "harness_section", {"name": "lanes"}, now - 0.5 * DAY)
    d2 = put(store, src, "skill", {"name": "fit-check"}, now - 1.5 * DAY)
    d3 = put(store, src, "harness_section", {"name": "gates"}, now - 2.9 * DAY)
    d5 = put(store, src, "harness_section", {"name": "models"}, now - 4.5 * DAY)
    meta = pf.run()
    assert {d1, d2, d3} <= set(meta["keys"]) and d5 not in meta["keys"]
    assert {"harness:{}", "skills:{}"} <= set(meta["keys"])            # always included, built if missing
    assert store.get(cp.META) == meta


def test_a_changed_source_rebuilds_and_an_unchanged_one_does_not(env):
    pf, store, _, _, src, clock, _ = env
    same = put(store, src, "harness_section", {"name": "lanes"}, clock.now - DAY)
    changed = put(store, src, "skill", {"name": "fit-check"}, clock.now - DAY)
    src.sha[changed] = "v2"                                            # the file changed on disk
    meta = pf.run()
    assert changed in src.built and same not in src.built
    assert store.get(changed)["source_sha"] == "v2" and store.get(changed)["payload"]["version"] == "v2"
    assert meta["actions"][same] == "used: current" and meta["actions"][changed] == "used: rebuilt"
    first = meta["source_sha"]
    src.built.clear()
    assert pf.run()["source_sha"] == first and src.built == []          # nothing changed: nothing rebuilt
    src.sha[same] = "v3"
    assert pf.run()["source_sha"] != first and src.built == [same]


def test_a_rejected_entry_is_named_and_remaining_entries_are_written(env, monkeypatch, capsys):
    pf, store, _, _, _, _, _ = env
    put_entry = store.put

    def reject_harness(key, entry, ttl):
        if key == "harness:{}":
            raise HTTPError("http://localhost", 400, "Unsupported value type", None, None)
        put_entry(key, entry, ttl)

    monkeypatch.setattr(store, "put", reject_harness)
    monkeypatch.setattr(cp, "run_live", pf.run)
    assert cp.main([]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["skipped"] == {"harness:{}": "skipped (HTTP 400)"}
    assert result["keys"] == result["written"] == ["skills:{}"]
    assert store.get("harness:{}") is None
    assert store.get("skills:{}")["payload"]["tool"] == "skills"
    assert store.get(cp.META)["skipped"] == result["skipped"]


def test_an_oversized_new_payload_is_never_written(env, monkeypatch):
    pf, store, _, _, src, _, _ = env
    monkeypatch.setenv("GAN_PREFILL_MAX_KB", "1")
    src.size["harness:{}"] = 2048
    meta = pf.run()
    assert meta["over_cap"] == ["harness:{}"]
    assert store.get("harness:{}") is None
    assert meta["keys"] == meta["written"] == ["skills:{}"]


def test_the_cap_keeps_the_most_relevant(env, monkeypatch):
    pf, store, _, _, src, clock, _ = env
    monkeypatch.setenv("GAN_PREFILL_MAX_KB", "1")                       # 1024 bytes
    store.hset(lookup_cache.STATS_PREFIX + cp.Prefill.day(pf, clock.now - 0.2 * DAY), "p1", {"l2_hits": 50})
    recent = put(store, src, "skill", {"name": "a"}, clock.now - 0.2 * DAY, size=300)
    middle = put(store, src, "skill", {"name": "b"}, clock.now - 1.2 * DAY, size=300)
    old = put(store, src, "skill", {"name": "c"}, clock.now - 2.5 * DAY, size=300)
    for key in ("harness:{}", "skills:{}"):
        src.size[key] = 50
    meta = pf.run()
    assert meta["keys"][:2] == ["harness:{}", "skills:{}"]               # always first
    assert meta["keys"][2:] == [recent, middle] and meta["over_cap"] == [old]
    assert meta["bytes"] <= 1024


def test_prefill_moves_no_hit_counter_and_keeps_last_used(env):
    pf, store, _, _, src, clock, _ = env
    stats = lookup_cache.Cascade(store, clock)
    stats.count("l2_hits", 4)
    before = {k: v for k, v in stats.stats().items() if k in ("l1_hits", "l2_hits", "unchanged")}
    used = clock.now - 2 * DAY
    key = put(store, src, "skill", {"name": "fit-check"}, used)
    src.sha[key] = "v2"
    clock.now += 60
    pf.run()
    assert store.get(key)["last_used"] == used                          # not refreshed by the rebuild
    after = lookup_cache.Cascade(store, clock).stats()
    assert {k: after[k] for k in before} == before
    assert after["l3_builds"] >= 1                                      # a prefill write is a build
    assert after["prefill"]["keys"] and after["prefill"]["bytes"] > 0


def test_a_cold_record_used_in_the_window_comes_back(env, monkeypatch):
    pf, store, cold, _, src, clock, _ = env
    monkeypatch.setenv("GAN_LOOKUP_WINDOW_DAYS", "1")                   # so a 2-day-old use was evicted
    key = put(store, src, "harness_section", {"name": "lanes"}, clock.now - 2 * DAY)
    gone = put(store, src, "harness_section", {"name": "models"}, clock.now - 5 * DAY)
    sweep = lookup_cache.Cascade(store, clock, cold=cold).sweep()
    assert sweep["cold_saved"] == 2 and store.get(key) is None
    monkeypatch.setenv("GAN_LOOKUP_WINDOW_DAYS", "7")
    meta = pf.run()
    assert key in meta["keys"] and meta["actions"][key] == "cold: restored from cold"
    assert store.get(key)["last_used"] == clock.now - 2 * DAY           # its real last use
    assert gone not in meta["keys"] and store.get(gone) is None         # used on day 5: stays cold


def test_a_solution_found_in_the_window_comes_back_from_cold(env):
    pf, _, cold, sol, _, clock, _ = env
    payload = {"job": "j", "problem": "p", "sources": [], "n": 0, "of": 1, "text": "fix", "sha256": "s",
               "solution_sha256": "abc", "index": {}}
    cold.save("save_solution", {"job": "j", "solution": "abc", "n": 0}, payload, clock.now - 2 * DAY,
              clock.now - DAY, clock.now - 0.5 * DAY)
    meta = pf.run()
    assert meta["solutions"] == {"keys": 1, "bytes": meta["solutions"]["bytes"], "restored_from_cold": 1}
    entry = sol.get(cp.key_of("save_solution", {"job": "j", "solution": "abc", "n": 0}))
    assert entry["payload"] == payload and entry["last_used"] == clock.now - DAY


def test_specs_named_by_window_jobs_are_pinned(env):
    pf, store, _, _, src, clock, handoffs = env
    new, old = handoffs / "fresh-job", handoffs / "old-job"
    for d, spec in ((new, "blackjack-split"), (old, "blackjack-double-down")):
        d.mkdir()
        (d / "CLAUDE-PROMPT.md").write_text(f"pin harness\\specs\\{spec}\\tools.json\n")
    os.utime(new / "CLAUDE-PROMPT.md", (clock.now - DAY, clock.now - DAY))
    os.utime(old / "CLAUDE-PROMPT.md", (clock.now - 6 * DAY, clock.now - 6 * DAY))
    meta = pf.run()
    assert 'pins:{"spec":"blackjack-split"}' in meta["keys"]
    assert 'pins:{"spec":"blackjack-double-down"}' not in meta["keys"]
    assert store.get('pins:{"spec":"blackjack-split"}')["last_used"] == clock.now - DAY   # the job's time
    assert "fresh-job" in meta["jobs"] and "old-job" not in meta["jobs"]


def test_gan_memory_fills_l1_from_the_prefill_without_counting(env):
    pf, store, _, _, src, clock, _ = env
    key = put(store, src, "skill", {"name": "fit-check"}, clock.now - DAY)
    pf.run()
    cascade = lookup_cache.Cascade(store, clock)
    assert cp.fill_l1(cascade, src.all()) >= 3 and key in cascade.l1
    assert all(v == 0 for v in cascade.pending.values())
    src.sha[key] = "v9"                                                 # stale on disk: not loaded
    assert key not in (lambda c: (cp.fill_l1(c, src.all()), c.l1)[1])(lookup_cache.Cascade(store, clock))
