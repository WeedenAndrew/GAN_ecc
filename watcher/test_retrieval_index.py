"""retrieval_index (chunks, hash-v1, hybrid ranking, gan-retrieval cascade) and the Overseer's spec and note
tools, on in-memory stores and temporary folders: never the real cache, never the network."""
import json
import math
import os
from pathlib import Path
import sys

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "research"))
sys.path.insert(0, str(HERE.parent / "harness"))
import chunk_search
import gan_memory_mcp as reader
import lookup_cache
import retrieval_index as ri
import spec_map
from test_lookup_cache import Clock, MemoryStore

SPEC = """# Feature: word counter

## Language

python

## Contract

`count_words(text: str) -> dict[str, int]` in module `feature`: split on whitespace, lowercase each word.

## Behaviour

Empty text gives an empty dict. Punctuation stays attached to its word.
"""
BLACKJACK = "# Feature: blackjack split\n\n## Rules\n\nA pair may be split once into two hands; aces get one card.\n"


@pytest.fixture(autouse=True)
def embed_env(monkeypatch):
    for name in ("GAN_EMBED", "GAN_EMBED_URL", "GAN_EMBED_MODEL"):
        monkeypatch.delenv(name, raising=False)
    ri._local_state.clear()
    ri._local_state["note"] = None


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A repo with two specs, a run folder full of things never to serve, and in-memory caches."""
    specs = tmp_path / "repo" / "harness" / "specs"
    (specs / "wordcount").mkdir(parents=True)
    (specs / "wordcount" / "spec.md").write_text(SPEC, encoding="utf-8")
    (specs / "blackjack-split").mkdir()
    (specs / "blackjack-split" / "spec.md").write_text(BLACKJACK, encoding="utf-8")
    (specs / "blackjack-split" / "intake.md").write_text("# Intake\n\nDecided: split once only.\n", encoding="utf-8")
    run = specs / "wordcount" / "run"
    (run / "tests").mkdir(parents=True)
    (run / "tests" / "test_feature.py").write_text(
        "from feature import count_words\n\ndef test_hidden_zebra():\n    assert count_words('zebra zebra') == {'zebra': 2}\n")
    (run / "rounds.json").write_text(json.dumps({"verdict": "PASS", "rounds": [{"secret": "quokkaroundnote"}]}))
    (specs / "wordcount" / "notes.log").write_text("quokkalog marmoset\n")
    monkeypatch.setenv("GAN_SPEC_REPO", str(tmp_path / "repo"))
    spec_map._leaks.clear()
    clock = Clock()
    lookup = lookup_cache.Cascade(MemoryStore(clock), clock)
    store, cold_store = MemoryStore(clock), MemoryStore(clock)
    cold = lookup_cache.ColdStore(cold_store, spool=tmp_path / "cold", clock=clock, head=lambda: "HEAD")
    index = ri.Index(store, cold, clock)
    monkeypatch.setattr(reader, "CACHE", lookup)
    monkeypatch.setattr(reader, "RETRIEVAL", index)
    reader.spec_pages.clear()
    return specs, index, store, cold_store, clock


def all_text(out):
    return json.dumps(out, ensure_ascii=False)


# ---- hash-v1, chunks, ranking -----------------------------------------------------------------------

def test_hash_v1_is_deterministic_and_unit_norm():
    a, b = ri.hash_vector("count_words splits on whitespace"), ri.hash_vector("count_words splits on whitespace")
    assert a == b and len(a) == ri.DIM == 384
    assert math.isclose(math.sqrt(sum(x * x for x in a)), 1.0, rel_tol=1e-9)
    packed = ri.pack(a)
    assert packed == ri.pack(b) and len(ri.unpack(packed)) == 384
    assert math.isclose(math.sqrt(sum(x * x for x in ri.unpack(packed))), 1.0, rel_tol=1e-9)
    assert ri.cosine(ri.unpack(packed), a) > 0.99
    eid, vecs = ri.embed(["x y z"])
    assert eid == "hash-v1" and vecs[0] == ri.hash_vector("x y z")


def test_chunks_reassemble_exactly_with_their_metadata():
    text = (SPEC + "\n" + "Detail sentence about counting words. " * 120) * 2
    chunks = ri.chunk(text, "wordcount/spec.md")
    assert "".join(c["text"] for c in chunks) == text and len(chunks) > 3
    assert all(c["of"] == len(chunks) and text[c["offset"]:].startswith(c["text"]) for c in chunks)
    assert {"sha256", "source", "section", "n", "of"} <= set(chunks[0])
    assert any(c["section"].endswith("Contract") for c in chunks)


def test_camel_query_finds_a_snake_case_chunk():
    docs = [("a", "def count_words(text): split text on whitespace", None, None),
            ("b", "blackjack split rules for pairs and aces", None, None),
            ("c", "postgres backend selection by environment", None, None)]
    assert chunk_search.bm25([(k, t) for k, t, _, _ in docs], "countWords", 3) == [], "BM25 alone misses it"
    ranker, hits = ri.rank(docs, "countWords", 3)
    assert ranker == "hybrid" and hits[0]["key"] == "a" and hits[0]["cosine"] > 0


def test_camel_query_finds_count_words_through_find_spec(world):
    out = reader.call("find_spec", {"query": "countWords"})
    assert out["ranker"] == "hybrid" and out["hits"][0]["spec"] == "wordcount"
    assert "count_words" in out["hits"][0]["text"]


def test_embedding_off_gives_bm25_only(world, monkeypatch):
    monkeypatch.setenv("GAN_EMBED", "0")
    out = reader.call("find_spec", {"query": "blackjack split"})
    assert out["ranker"] == "bm25" and out["hits"][0]["spec"] == "blackjack-split"
    assert "cosine" not in out["hits"][0] and "BM25 only" in out["embed_note"]
    assert "vec" not in all_text(world[2].values), "no vectors stored with GAN_EMBED=0"


# ---- spec tools: cascade, invalidation, blindness ----------------------------------------------------

def test_spec_tools_cascade_and_if_sha(world):
    specs, index, store, _, _ = world
    first = reader.call("find_spec", {"query": "blackjack split aces"})
    assert first["tiers"]["L3"] == 3 and first["hits"][0]["spec"] == "blackjack-split"
    keys = store.keys("spec:")
    assert keys and all(k.count(":") == 2 for k in keys), "keys are spec:<source-sha>:<n>"
    again = reader.call("find_spec", {"query": "blackjack split aces"})
    assert again["tiers"] == {"L1": 3, "L2": 0, "L3": 0} and again["sha"] == first["sha"]
    index.l1.clear()                                   # a new gan-memory process: L2 serves
    assert reader.call("find_spec", {"query": "blackjack split aces"})["tiers"]["L2"] == 3
    same = reader.call("find_spec", {"query": "blackjack split aces", "if_sha": first["sha"]})
    assert same["unchanged"] is True and "hits" not in same
    listing = reader.call("spec_index", {})
    assert {row[0] for row in listing["specs"]} == {"wordcount", "blackjack-split"}
    row = next(r for r in listing["specs"] if r[0] == "wordcount")
    assert row[2] == "python" and row[3] == "PASS" and len(all_text(listing)) <= 4000
    assert reader.call("spec_index", {"if_sha": listing["sha"]})["unchanged"] is True


def test_a_spec_edit_invalidates(world):
    specs = world[0]
    before = reader.call("find_spec", {"query": "blackjack split"})
    (specs / "blackjack-split" / "spec.md").write_text(BLACKJACK.replace("aces get one card", "tens resplit freely"),
                                                       encoding="utf-8")
    after = reader.call("find_spec", {"query": "blackjack split resplit"})
    assert after["tiers"]["L3"] == 1 and after["sha"] != before["sha"]
    assert "resplit freely" in all_text(after) and "aces get one card" not in all_text(after)
    page = reader.call("spec", {"name": "blackjack-split"})
    assert "resplit freely" in page["content"]


def test_run_tests_logs_and_sealed_are_never_indexed(world):
    specs, _, store, _, _ = world
    (specs / "sealed-spec").mkdir()
    (specs / "sealed-spec" / "spec.md").write_text("# Sealed\n\nstate gAAAAABlongfernettoken" + "x" * 60 + "\n")
    for query in ("zebra hidden", "quokkaroundnote", "quokkalog marmoset", "sealed state"):
        out = reader.call("find_spec", {"query": query, "k": 10})
        text = all_text(out["hits"])
        assert "test_hidden_zebra" not in text and "quokkaroundnote" not in text and "quokkalog" not in text
        assert "gAAAAA" not in text
    stored = all_text([e["payload"]["text"] for e in store.values.values()])
    assert "test_hidden_zebra" not in stored and "quokka" not in stored and "gAAAAA" not in stored
    assert all(json.loads(json.dumps(e))["payload"]["source"].split("/")[1] in ("spec.md", "intake.md")
               for e in store.values.values())
    with pytest.raises(ValueError, match="sealed"):
        reader.call("spec", {"name": "sealed-spec"})
    for bad in ({"name": "wordcount", "file": "run/rounds.json"}, {"name": "wordcount", "file": "notes.log"},
                {"name": "wordcount", "file": "run/tests/test_feature.py"}):
        with pytest.raises(ValueError, match="refused"):
            reader.call("spec", bad)


def test_leaks_tests_text_is_refused(world):
    specs = world[0]
    (specs / "leaky").mkdir()
    (specs / "leaky" / "spec.md").write_text("# Leaky\n\nExample:\nassert walrus_total(3) == 9\n")
    out = reader.call("find_spec", {"query": "walrus total leaky", "k": 10})
    assert "walrus" not in all_text(out["hits"])
    with pytest.raises(ValueError, match="test body"):
        reader.call("spec", {"name": "leaky"})
    assert "leaky" in reader.call("spec_index", {}).get("refused", [])


def test_traversal_and_links_are_refused(world, tmp_path):
    specs = world[0]
    for name in ("..", "../repo", "wordcount/../blackjack-split", "C:", "/etc", "Wordcount"):
        with pytest.raises(ValueError, match="refused"):
            reader.call("spec", {"name": name})
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "spec.md").write_text("# Outside\n\nplatypus secret\n")
    try:
        os.symlink(outside, specs / "linked", target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("this account cannot make symlinks")
    with pytest.raises(ValueError, match="refused"):
        reader.call("spec", {"name": "linked"})
    assert "platypus" not in all_text(reader.call("find_spec", {"query": "platypus secret"})["hits"])


def test_output_caps_hold(world):
    specs = world[0]
    (specs / "big").mkdir()
    (specs / "big" / "spec.md").write_text("# Big\n\n" + "The ledger reconciles walrus entries nightly. " * 900)
    out = reader.call("find_spec", {"query": "walrus ledger reconciles", "k": 10})
    assert len(all_text(out)) <= ri.FIND_MAX and out["hits"]
    page = reader.call("spec", {"name": "big", "max_chars": 99999})
    assert len(page["content"]) == ri.PAGE_MAX and page["next_offset"] == ri.PAGE_MAX
    rest = reader.call("spec", {"name": "big", "offset": page["next_offset"], "max_chars": 99999})
    assert page["content"] + rest["content"] == (specs / "big" / "spec.md").read_bytes().decode()[:2 * ri.PAGE_MAX]


def test_l2_down_still_answers(world):
    _, index, store, _, _ = world
    store.down = True
    out = reader.call("find_spec", {"query": "blackjack split"})
    assert out["hits"][0]["spec"] == "blackjack-split" and out["fallback"] is True
    assert "answered from L1/L3" in out["lookup_reason"]
    again = reader.call("find_spec", {"query": "blackjack split"})
    assert again["tiers"]["L1"] == 3, "L1 kept them while L2 was down"


def test_sweep_cold_saves_spec_chunks_as_pointers(world):
    _, index, store, cold_store, clock = world
    reader.call("find_spec", {"query": "blackjack"})
    clock.now += 8 * lookup_cache.DAY
    result = index.sweep()
    assert result["namespace"] == "gan-retrieval" and result["evicted"] == len(cold_store.hgetall("index"))
    rows = cold_store.hgetall("index").values()
    assert rows and all(r["kind"] == "pointer" for r in rows), "disk rebuilds spec chunks"
    assert not store.keys("spec:")


# ---- embedder safety ----------------------------------------------------------------------------------

def test_non_loopback_embed_url_is_refused(monkeypatch):
    monkeypatch.setenv("GAN_EMBED_URL", "http://10.1.2.3:11434/api/embed")
    monkeypatch.setenv("GAN_EMBED_MODEL", "nomic-embed-text")
    called = []
    monkeypatch.setattr(ri.LocalEmbedder, "__call__", lambda self, texts: called.append(1) or [])
    eid, note = ri.current()
    assert eid == "hash-v1" and "refused" in note and "10.1.2.3" in note
    assert ri.embed(["a b"])[0] == "hash-v1" and not called, "no request to a non-loopback host"
    for url in ("http://example.com/api/embed", "http://127.0.0.1.example.com/x", "ftp://127.0.0.1/x"):
        assert ri.loopback(url)
    for url in ("http://127.0.0.1:11434/api/embed", "http://localhost:11434/x", "http://[::1]:11434/x"):
        assert ri.loopback(url) == ""


def test_a_failing_loopback_embedder_falls_back_and_says_so(monkeypatch):
    monkeypatch.setenv("GAN_EMBED_URL", "http://127.0.0.1:9/api/embed")
    monkeypatch.setenv("GAN_EMBED_MODEL", "nomic-embed-text")

    def refuse(self, texts):
        raise ConnectionRefusedError("nothing listening")
    monkeypatch.setattr(ri.LocalEmbedder, "__call__", refuse)
    assert ri.current()[0] == "local:nomic-embed-text"
    eid, vecs = ri.embed(["count words"])
    assert eid == "hash-v1" and vecs[0] == ri.hash_vector("count words")
    assert "fell back to hash-v1" in ri.embed_note()


def test_vectors_from_another_embedder_are_re_embedded():
    other = ri.pack([1.0] + [0.0] * 767)           # 768-dim, from some other embedder
    docs = [("a", "count_words splits text", other, "local:other:768"), ("b", "blackjack rules", None, None)]
    ranker, hits = ri.rank(docs, "countWords", 2)
    assert ranker == "hybrid" and hits[0]["key"] == "a"


# ---- journal ------------------------------------------------------------------------------------------

def test_find_note_never_reads_daily_or_feelings(world, tmp_path, monkeypatch):
    journal = tmp_path / "journal"
    for rel, text in (("Projects/GAN.md", "# GAN\n\nThe rust adapter admission is PROVEN.\n"),
                      ("Daily/2026-12-02.md", "# Day\n\nrust adapter admission diary capybara\n"),
                      ("Projects/feelings/x.md", "# F\n\nrust adapter capybara\n"),
                      ("Feelings/y.md", "# F\n\nrust adapter capybara\n")):
        (journal / rel).parent.mkdir(parents=True, exist_ok=True)
        (journal / rel).write_text(text, encoding="utf-8")
    monkeypatch.setenv("GAN_JOURNAL_DIR", str(journal))
    out = reader.call("find_note", {"query": "rust adapter admission capybara", "k": 10})
    assert [h["path"] for h in out["hits"]] == ["Projects/GAN.md"] and out["sources"] == 1
    assert "capybara" not in all_text(out["hits"]) and "capybara" not in all_text(world[2].values)
    monkeypatch.setenv("GAN_JOURNAL_DIR", "")
    assert reader.call("find_note", {"query": "rust"})["enabled"] is False


# ---- other retrieval paths ----------------------------------------------------------------------------

def test_old_research_chunk_values_without_vectors_still_rank():
    value = chunk_search.chunk_value("https://example.org/doc", "# A\n\nRust crate root import rules.\n\n"
                                     "# B\n\nPostgres backend selection by environment.\n", "2026-12-02")
    assert value["embedder"] == "hash-v1" and all("vec" in c for c in value["chunks"])
    old = {k: v for k, v in value.items() if k not in ("embedder", "dim")}
    old["chunks"] = [{k: v for k, v in c.items() if k != "vec"} for c in value["chunks"]]
    label, ranked = chunk_search.hybrid([old], "postgres backend", 2)
    assert label.startswith("hybrid") and "Postgres" in old["chunks"][ranked[0][1][1]]["body"]
    os.environ["GAN_EMBED"] = "0"
    try:
        label, ranked = chunk_search.hybrid([old], "postgres backend", 2)
        assert label == "BM25" and ranked
        assert "embedder" not in chunk_search.chunk_value("https://example.org/d", "# A\n\nx y\n", "2026")
    finally:
        del os.environ["GAN_EMBED"]


def test_docs_provider_serves_cached_chunks_on_a_hit(tmp_path):
    from adapters import docs_provider as dp
    clock = Clock()
    index = (ri, ri.Index(MemoryStore(clock), None, clock))

    class Fetch:
        name, calls = "cached_fetch", []

        def available(self):
            return ""

        def urls_for(self, language):
            return ["https://doc.rust-lang.org/cargo/commands/cargo-test.html"]

        def fetch(self, language, query):
            self.calls.append(query)
            return [{"source": self.urls_for(language)[0],
                     "text": "# cargo test\n\n" + "Compile and execute unit tests. " * 200 + "\n\n## Crate root\n\n"
                             "The crate root is src/lib.rs; tests import it with use crate::.\n"}]
    provider = Fetch()
    miss = dp.gather("rust", "crate root import", public=[provider], index=index)
    assert miss["cache"] == "miss" and len(provider.calls) == 1 and "crate root" in miss["text"]
    hit = dp.gather("rust", "crate root import", public=[provider], index=index)
    assert hit["cache"] == "hit" and len(provider.calls) == 1, "no fetch on a hit"
    assert "src/lib.rs" in hit["text"] and len(hit["text"]) < dp.MAX_CHARS + 200
    assert hit["sources"] == ["https://doc.rust-lang.org/cargo/commands/cargo-test.html"]


def test_prefill_warms_spec_index_and_changed_specs(world, tmp_path):
    import time as _time
    import cache_prefill as cp
    specs = world[0]
    old = _time.time() - 10 * lookup_cache.DAY
    os.utime(specs / "wordcount" / "spec.md", (old, old))    # unchanged for 10 days, named by no job
    clock = Clock()
    clock.now = _time.time()
    store, cold_store = MemoryStore(clock), MemoryStore(clock)
    cold = lookup_cache.ColdStore(cold_store, spool=tmp_path / "cold2", clock=clock, head=lambda: "HEAD")
    (tmp_path / "handoffs").mkdir()
    pf = cp.Prefill(store, cold, MemoryStore(clock), cp.live_builders(reader), clock=clock,
                    handoffs=tmp_path / "handoffs", ledger=tmp_path / "none.txt", specs=spec_map)
    meta = pf.run()
    assert 'spec_index:{}' in meta["keys"]
    assert 'spec:{"file":"spec.md","name":"blackjack-split"}' in meta["keys"]
    assert 'spec:{"file":"intake.md","name":"blackjack-split"}' in meta["keys"]
    assert not any('"wordcount"' in k for k in meta["keys"]), "an old, unnamed spec is not warmed"
    assert meta["bytes"] <= cp.max_bytes()


def test_a_slow_l2_does_not_hold_the_reply(world, monkeypatch):
    import time as _time
    _, index, store, _, _ = world
    reader.call("find_spec", {"query": "blackjack"})          # chunks now in L2
    index.l1.clear()
    real = store.keys
    monkeypatch.setattr(store, "keys", lambda prefix="": (_time.sleep(1.0), real(prefix))[1])
    monkeypatch.setenv("GAN_RETRIEVAL_L2_SECONDS", "0.1")
    began = _time.perf_counter()
    out = reader.call("find_spec", {"query": "blackjack split"})
    assert _time.perf_counter() - began < 0.9 and out["tiers"]["L3"] == 3
    assert "slower than 0.1 s" in out["lookup_reason"] and out["hits"][0]["spec"] == "blackjack-split"


def test_leftover_keys_from_an_older_chunking_do_not_block_l2(world):
    _, index, store, _, clock = world
    reader.call("find_spec", {"query": "blackjack"})
    key = next(k for k in store.keys("spec:") if k.endswith(":0"))
    sha = key.split(":")[1]
    stale = dict(store.get(key))
    stale["payload"] = {**stale["payload"], "n": 7, "of": 9}
    store.put(f"spec:{sha}:7", stale, 3600)                    # a chunk 7 of 9 from an older chunk size
    index.l1.clear()
    assert reader.call("find_spec", {"query": "blackjack"})["tiers"] == {"L1": 0, "L2": 3, "L3": 0}
