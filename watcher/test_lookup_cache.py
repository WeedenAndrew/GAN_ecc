"""Skills map and cascading lookup cache cases, isolated from the real gan-lookup namespace."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gan_memory_mcp as reader
import lookup_cache
import skills_map

DAY = lookup_cache.DAY


class Clock:
    def __init__(self):
        self.now = 1_800_000_000.0

    def __call__(self):
        return self.now


class MemoryStore:
    """custom_Database's value/TTL behaviour in memory: expired entries read as missing."""

    def __init__(self, clock):
        self.clock, self.values, self.expiry, self.down, self.calls = clock, {}, {}, False, []

    def check(self, op):
        self.calls.append(op)
        if self.down:
            raise ConnectionRefusedError("cache down")

    def live(self, key):
        return key in self.values and self.expiry.get(key, float("inf")) > self.clock()

    def get(self, key):
        self.check("get")
        return self.values[key] if self.live(key) else None

    def put(self, key, value, ttl):
        self.check("put")
        self.values[key] = json.loads(json.dumps(value))
        if ttl is None:  # gan-lookup-cold: no TTL
            self.expiry.pop(key, None)
        else:
            self.expiry[key] = self.clock() + ttl

    def delete(self, key):
        self.check("delete")
        self.values.pop(key, None)
        self.expiry.pop(key, None)

    def keys(self, prefix=""):
        self.check("keys")
        return sorted(k for k in self.values if k.startswith(prefix))

    def hset(self, key, field, value):
        self.check("hset")
        self.values.setdefault(key, {})[field] = json.loads(json.dumps(value))

    def hgetall(self, key):
        self.check("hgetall")
        return dict(self.values.get(key, {}))

    def native_sweep(self):
        self.check("sweep")
        gone = [k for k in self.values if not self.live(k)]
        for key in gone:
            self.delete(key)
        return len(gone)


def test_http_store_round_trips_null_in_spec_index_and_reads_plain_entries():
    class CacheApi:
        def __init__(self):
            self.values = {}

        def b64(self, key):
            return key

        def put(self, namespace, key, value, ttl):
            def validate(node):
                assert type(node) in (str, bool, int, float, list, dict)
                if isinstance(node, dict):
                    assert all(isinstance(k, str) for k in node)
                    for child in node.values():
                        validate(child)
                elif isinstance(node, list):
                    for child in node:
                        validate(child)

            wire = json.loads(json.dumps({"v": value, "cost": {}}, allow_nan=False))
            validate(wire)
            self.values[namespace, key] = {"value": wire, "ttl": ttl}

        def request(self, method, namespace, suffix):
            assert method == "GET"
            return self.values.get((namespace, suffix.removeprefix("values/")))

    api = CacheApi()
    store = lookup_cache.HttpStore(api)
    entry = {"source_sha": "v1", "payload": {"specs": [["demo", "Demo", "python", None, "abcd"]]}}
    store.put("spec_index:{}", entry, 60)
    wire = api.values[lookup_cache.NAMESPACE, "spec_index:{}"]
    assert isinstance(wire["value"]["v"][lookup_cache.JSON_VALUE], str)
    assert wire["ttl"] == 60 and store.get("spec_index:{}") == entry

    plain = {"payload": {"text": "null"}}
    store.put("skills:{}", plain, 60)
    assert api.values[lookup_cache.NAMESPACE, "skills:{}"]["value"]["v"] == plain
    assert store.get("skills:{}") == plain

    reserved = {lookup_cache.JSON_VALUE: "literal"}
    store.put("reserved", reserved, None)
    assert store.get("reserved") == reserved


@pytest.fixture
def cache(monkeypatch):
    clock = Clock()
    store = MemoryStore(clock)
    cascade = lookup_cache.Cascade(store, clock)
    monkeypatch.setattr(reader, "CACHE", cascade)
    monkeypatch.delenv("GAN_LOOKUP_WINDOW_DAYS", raising=False)
    return cascade


def source(tmp_path, text="v1"):
    path = tmp_path / "source.txt"
    path.write_text(text)
    builds = []

    def build():
        builds.append(1)
        return {"text": path.read_text(), "fallback": False}
    return path, (lambda: lookup_cache.digest(path.read_text())), build, builds


def test_skills_list_fits_and_lists_fit_check(cache):
    result = reader.skills()
    text = json.dumps({k: v for k, v in result.items() if k not in ("sha", "tier")}, ensure_ascii=False)
    assert len(text) <= 6000
    names = [row[0] for row in result["skills"]]
    assert "fit-check" in names and "grill-me" in names and len(names) == len(set(names))
    assert result["columns"] == ["name", "description", "source", "sha256", "lines"]
    fit = next(row for row in result["skills"] if row[0] == "fit-check")
    assert fit[2] == "watcher/herdr-overseer/.claude/skills"


def test_skill_pages_reassemble_exactly(cache):
    expected = (skills_map.ROOT / "watcher/herdr-overseer/.claude/skills/fit-check/SKILL.md").read_bytes().decode()
    parts, offset = [], 0
    while offset is not None:
        page = reader.skill("fit-check", offset, max_chars=333)
        assert page["total_chars"] == len(expected) and len(page["content"]) <= 333
        parts.append(page["content"])
        offset = page.get("next_offset")
    assert "".join(parts) == expected
    with pytest.raises(ValueError):
        reader.skill("no-such-skill")


def test_cascade_order_l1_then_l2_then_l3(cache, tmp_path):
    _, fingerprint, build, builds = source(tmp_path)
    assert cache.read("t", {}, fingerprint, build)["tier"] == "L3"
    assert cache.read("t", {}, fingerprint, build)["tier"] == "L1"
    cache.l1.clear()  # a new Overseer chat: new process, same L2
    assert cache.read("t", {}, fingerprint, build)["tier"] == "L2"
    assert cache.read("t", {}, fingerprint, build)["tier"] == "L1"
    assert len(builds) == 1


def test_source_edit_invalidates_l1_and_l2(cache, tmp_path):
    path, fingerprint, build, builds = source(tmp_path)
    first = cache.read("t", {}, fingerprint, build)
    path.write_text("v2")
    second = cache.read("t", {}, fingerprint, build)
    assert second["tier"] == "L3" and second["text"] == "v2" and second["sha"] != first["sha"]
    cache.l1.clear()
    assert cache.read("t", {}, fingerprint, build)["text"] == "v2"
    assert len(builds) == 2 and cache.pending["evicted_stale"] + cache.stats()["evicted_stale"] >= 1


def test_if_sha_hit_returns_unchanged(cache):
    first = reader.skills()
    again = reader.skills(if_sha=first["sha"])
    assert again == {"unchanged": True, "sha": first["sha"], "tier": "L1"}
    assert reader.skills(if_sha="0" * 64)["skills"] == first["skills"]
    stats = reader.lookup_stats()
    assert stats["unchanged"] == 1 and stats["bytes_avoided"] > 1000


def test_window_slides_unused_8_days_evicted_used_day_6_survives(cache, tmp_path):
    _, fingerprint, build, builds = source(tmp_path)
    cache.read("idle", {}, fingerprint, build)
    cache.read("used", {}, fingerprint, build)
    cache.l1.clear()
    cache.clock.now += 6 * DAY
    assert cache.read("used", {}, fingerprint, build)["tier"] == "L2"  # day 6: slides the window
    cache.l1.clear()
    cache.clock.now += 2 * DAY  # day 8: idle unused for 8 days, used for 2
    assert cache.read("idle", {}, fingerprint, build)["tier"] == "L3"
    assert cache.read("used", {}, fingerprint, build)["tier"] == "L2"


def test_sweep_evicts_by_last_used_even_without_native_ttl(cache, tmp_path):
    _, fingerprint, build, _ = source(tmp_path)
    cache.read("idle", {}, fingerprint, build)
    cache.read("used", {}, fingerprint, build)
    cache.store.expiry.clear()  # a backend with no native TTL
    cache.clock.now += 6 * DAY
    cache.l1.clear()
    cache.read("used", {}, fingerprint, build)
    cache.store.expiry.clear()
    cache.clock.now += 2 * DAY
    result = cache.sweep()
    keys = [k for k in cache.store.keys("") if not k.startswith(lookup_cache.STATS_PREFIX)]
    assert result["evicted"] >= 1 and keys == ["used:{}"]


def test_cache_down_falls_back_to_disk(cache, tmp_path):
    _, fingerprint, build, _ = source(tmp_path)
    cache.store.down = True
    result = cache.read("t", {}, fingerprint, build)
    assert result["fallback"] is True and result["text"] == "v1" and "unreachable" in result["lookup_reason"]
    stats = cache.stats()
    assert stats["fallback"] is True and stats["fallbacks"] == 1


def test_fallback_payloads_are_not_stored(cache, tmp_path):
    _, fingerprint, _, _ = source(tmp_path)
    cache.read("t", {}, fingerprint, lambda: {"fallback": True, "reason": "disk"})
    assert "t:{}" not in cache.l1 and cache.store.keys("t:") == []


def test_every_read_takes_if_sha_and_stats_exists():
    tools = {tool["name"]: tool for tool in reader.TOOLS}
    for name in ("harness", "harness_section", "pins", "symbols", "skills", "skill"):
        assert "if_sha" in tools[name]["inputSchema"]["properties"]
    assert "lookup_stats" in tools


def test_builder_and_tester_tools_table_unchanged():
    path = reader.ROOT / "harness/specs/blackjack-split/tools.json"
    import hashlib
    assert hashlib.sha256(path.read_bytes()).hexdigest() == \
        "7904a84478026df4d8cac1c813e44a4a905d20ec65fc91fe4233e48a0480faf4"


# --- cold save on offload (overseer-cold-save-restart, Part 1) -------------------------------

@pytest.fixture
def cold_cache(monkeypatch, tmp_path):
    clock = Clock()
    cold = lookup_cache.ColdStore(MemoryStore(clock), spool=tmp_path / "cold", clock=clock, head=lambda: "HEAD0")
    cascade = lookup_cache.Cascade(MemoryStore(clock), clock, cold=cold)
    monkeypatch.setattr(reader, "CACHE", cascade)
    monkeypatch.delenv("GAN_LOOKUP_WINDOW_DAYS", raising=False)
    monkeypatch.delenv("GAN_COLD_MAX_MB", raising=False)
    return cascade


def payload_source(value):
    return (lambda: lookup_cache.digest(value)), (lambda: dict(value))


def test_important_entry_unused_8_days_is_evicted_and_cold_saved(cold_cache):
    fingerprint, build = payload_source({"skills": [["fit-check", "Judge fit", "x", "abc", 57]], "fallback": False})
    cold_cache.read("skills", {}, fingerprint, build)
    cold_cache.clock.now += 8 * DAY
    result = cold_cache.sweep()
    assert result["evicted"] >= 1 and result["cold_saved"] >= 1
    assert "skills:{}" not in cold_cache.store.keys("")
    index = reader.cold_index()
    row = next(r for r in index["records"] if r[1] == "skills")
    assert isinstance(row[4], int) and row[4] > 0      # kept by value
    record = reader.cold_get(row[0])
    assert json.loads(record["content"])["skills"][0][0] == "fit-check"
    assert record["evicted_at"] == cold_cache.clock.now and record["first_seen"] == record["last_used"]


def test_entry_used_on_day_6_is_not_cold_saved(cold_cache):
    fingerprint, build = payload_source({"v": 1, "fallback": False})
    cold_cache.read("skills", {}, fingerprint, build)
    cold_cache.l1.clear()
    cold_cache.clock.now += 6 * DAY
    assert cold_cache.read("skills", {}, fingerprint, build)["tier"] == "L2"
    cold_cache.clock.now += 2 * DAY
    cold_cache.sweep()
    assert [r[1] for r in reader.cold_index()["records"]] == ["lookup_stats"]  # day 0's counters, not skills


def test_same_content_twice_gives_one_record(cold_cache):
    value = {"files": {"spec.md": {"sha256": "a" * 64}}, "fallback": False}
    fingerprint, build = payload_source(value)
    cold_cache.read("pins", {"spec": "one"}, fingerprint, build)
    cold_cache.read("pins", {"spec": "two"}, fingerprint, build)
    cold_cache.clock.now += 8 * DAY
    assert cold_cache.sweep()["cold_saved"] == 3  # two pins entries and day 0's counters
    pins_rows = [r for r in reader.cold_index()["records"] if r[1] == "pins"]
    assert len(pins_rows) == 1 and len(cold_cache.cold.store.keys(lookup_cache.COLD_PREFIX)) == 2


def test_non_important_entry_leaves_only_a_pointer(cold_cache):
    value = {"name": "fit-check", "source": "watcher/herdr-overseer/.claude/skills/fit-check/SKILL.md",
             "content": "x" * 5000, "fallback": False}
    fingerprint, build = payload_source(value)
    cold_cache.read("skill", {"name": "fit-check"}, fingerprint, build)
    cold_cache.clock.now += 8 * DAY
    cold_cache.sweep()
    row = reader.cold_index()["records"][0]
    assert row[1] == "skill" and row[4] == "pointer"
    record = reader.cold_get(row[0])
    assert record["content"] == "" and "value" not in record
    assert record["pointer"] == {"path": value["source"], "sha256": row[0], "git_head": "HEAD0"}
    stored = cold_cache.cold.store.get(lookup_cache.COLD_PREFIX + row[0])
    assert "value" not in stored and stored["kind"] == "pointer"


def test_cold_down_writes_spool_and_next_sweep_uploads(cold_cache, tmp_path):
    import gzip
    fingerprint, build = payload_source({"index": {"a": 1}, "fallback": False})
    cold_cache.read("harness", {}, fingerprint, build)
    cold_cache.clock.now += 8 * DAY
    cold_cache.cold.store.down = True
    cold_cache.sweep()
    spool = list((tmp_path / "cold").glob("cold-*.jsonl.gz"))
    assert [p.name for p in spool] == ["cold-2027-01.jsonl.gz"]
    rows = [json.loads(line) for line in gzip.open(spool[0]).read().decode().splitlines()]
    assert {r["tool"] for r in rows} == {"harness", "lookup_stats"} and rows[0]["kind"] == "value"
    down = reader.cold_index()
    assert down["fallback"] is True and down["count"] == 2           # readable from the spool meanwhile
    cold_cache.cold.store.down = False
    assert cold_cache.sweep()["spool_uploaded"] == 2
    assert spool[0].with_name(spool[0].name + ".uploaded").read_text().split() == [r["sha"] for r in rows]
    assert cold_cache.cold.store.get(lookup_cache.COLD_PREFIX + rows[0]["sha"])["tool"] == "harness"
    assert cold_cache.sweep()["spool_uploaded"] == 0                   # marked, not sent twice
    assert spool[0].exists()                                             # nothing deleted


def test_cold_get_pages_reassemble_exactly(cold_cache):
    value = {"index": {"text": "é∑ line\n" * 900}, "fallback": False}
    fingerprint, build = payload_source(value)
    cold_cache.read("harness", {}, fingerprint, build)
    cold_cache.clock.now += 8 * DAY
    cold_cache.sweep()
    sha = reader.cold_index()["records"][0][0]
    parts, offset = [], 0
    while offset is not None:
        page = reader.cold_get(sha, offset, max_chars=1000)
        parts.append(page["content"])
        offset = page.get("next_offset")
    assert "".join(parts) == lookup_cache.canonical(value) and len(parts) > 3
    with pytest.raises(ValueError):
        reader.cold_get("0" * 64)


def test_cold_readers_never_refill_l1_or_l2(cold_cache):
    fingerprint, build = payload_source({"index": {}, "fallback": False})
    cold_cache.read("harness", {}, fingerprint, build)
    cold_cache.clock.now += 8 * DAY
    cold_cache.sweep()
    cold_cache.l1.clear()
    before = list(cold_cache.store.keys(""))
    sha = reader.cold_index()["records"][0][0]
    reader.cold_get(sha)
    assert cold_cache.l1 == {} and list(cold_cache.store.keys("")) == before
    assert len(json.dumps(reader.cold_index(limit=500))) <= 4000


def test_day_counters_are_cold_saved_when_they_leave_the_window(cold_cache):
    fingerprint, build = payload_source({"v": 2, "fallback": False})
    cold_cache.read("t", {}, fingerprint, build)
    cold_cache.flush()
    cold_cache.clock.now += 9 * DAY
    cold_cache.sweep()
    row = next(r for r in reader.cold_index()["records"] if r[1] == "lookup_stats")
    counters = json.loads(reader.cold_get(row[0])["content"])
    assert next(iter(counters.values()))["l3_builds"] == 1


def test_size_guard_drops_oldest_values_and_says_so(cold_cache, monkeypatch):
    for i in range(3):
        fingerprint, build = payload_source({"n": i, "blob": str(i) * 4000, "fallback": False})
        cold_cache.read("pins", {"spec": f"s{i}"}, fingerprint, build)
        cold_cache.clock.now += DAY
    cold_cache.clock.now += 8 * DAY
    cold_cache.sweep()
    every = cold_cache.cold.rows()[0]
    rows = {sha: r for sha, r in every.items() if r["tool"] == "pins"}
    assert len(rows) == 3
    total = sum(r["size"] for r in every.values())
    monkeypatch.setenv("GAN_COLD_MAX_MB", repr((total - 1) / 1024 / 1024))  # one byte under: the oldest goes
    assert cold_cache.cold.guard() == 1
    stats = reader.lookup_stats()["cold"]
    assert stats["values_dropped"] == 1 and stats["records"] == 4 and "dropped" in stats["note"]
    oldest = min(rows, key=lambda sha: rows[sha]["evicted_at"])
    dropped = reader.cold_get(oldest)
    assert dropped["content"] == "" and dropped["pointer"]["sha256"] == oldest


def test_rotated_pickup_sections_are_cold_saved_by_sha(tmp_path):
    import pickup_rotate
    clock = Clock()
    cold = lookup_cache.ColdStore(MemoryStore(clock), spool=tmp_path / "cold", clock=clock, head=lambda: "H")
    pickup = tmp_path / "PICKUP.md"
    pickup.write_bytes(b"# P\n\n## Old job\nStatus: done\nnotes\n\n## Live\nStatus: open\n")
    sections = []
    assert pickup_rotate.rotate(pickup, dry_run=False, sections=sections) == ["## Old job"]
    saved = pickup_rotate.cold_save(sections, cold) + pickup_rotate.cold_save(sections, cold)
    assert saved[0]["sha"] == saved[1]["sha"] and cold.index()["count"] == 1
    assert json.loads(cold.get(saved[0]["sha"])["content"]) == "## Old job\nStatus: done\nnotes\n\n"


def test_cold_tools_are_on_gan_memory():
    names = {tool["name"] for tool in reader.TOOLS}
    assert {"cold_index", "cold_get"} <= names and set(reader.READS) == names
