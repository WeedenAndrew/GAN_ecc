"""Digest-chunk cache contract, exercised without sending requests."""
import base64
from contextvars import ContextVar
import json
import random

import pytest

import chunk_store
import lookup_cache

NAMESPACE = "test-chunks"
OWNER = "fixture"
PREFIX = OWNER + chunk_store.CHUNK_PATH
ITEMS = {"a": {"text": "é" * 30}, "b": {"text": "b" * 30}}


class FakeCache:
    CALL_TIMEOUT = ContextVar("fake_cache_timeout", default=30.0)

    def __init__(self):
        self.data = {}
        self.calls = []
        self.fail = None

    @staticmethod
    def b64(key):
        return base64.urlsafe_b64encode(key.encode()).rstrip(b"=").decode()

    def request(self, method, namespace, route, body=None):
        assert namespace == NAMESPACE, "Chunk storage stays in the caller's namespace"
        encoded = route.split("=" if route.startswith("keys?prefix=") else "/", 1)[1]
        key = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)).decode()
        self.calls.append((method, key, body))
        if self.fail == (method, key):
            raise ConnectionResetError("fixture connection reset")
        if method == "PUT":
            self.data[key] = body["value"]
        elif method == "DELETE":
            self.data.pop(key)
            return {"deleted": True}
        elif route.startswith("keys?prefix="):
            return {"keys": sorted(k for k in self.data if k.startswith(key))}
        elif key in self.data:
            return {"value": self.data[key]}


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setattr(chunk_store.tempfile, "gettempdir", lambda: str(tmp_path))
    fake = FakeCache()
    return fake, chunk_store.ChunkStore(fake, NAMESPACE)


def publish(store):
    store.publish(OWNER, ITEMS, 95, {"tag": "index"})


def test_round_trip_publication_order_and_pruning(world):
    fake, store = world
    old_key = PREFIX + "0" * 64
    other_key = "other/chunks/" + "0" * 64
    fake.data.update({old_key: {}, other_key: {}})
    publish(store)

    record = fake.data[OWNER]["v"]
    manifest = record["chunk_manifest"]
    chunks = [PREFIX + digest for digest in manifest["chunks"]]
    assert len(chunks) == 2, "Two items are split across the byte cap"
    assert [(method, key) for method, key, _ in fake.calls] == [
        ("PUT", chunks[0]), ("PUT", chunks[1]), ("PUT", OWNER), ("GET", PREFIX), ("DELETE", old_key),
    ], "Publish chunks first and prune only after the manifest is written"
    assert all(fake.data[key]["v"].keys() == {lookup_cache.JSON_VALUE} for key in chunks), (
        "Chunks use the shared gzip and base64 envelope"
    )
    assert record["tag"] == "index", "The caller's metadata shares the owner record"
    assert other_key in fake.data and old_key not in fake.data, "Pruning stays within the owner"
    assert store.read(OWNER) == ITEMS, "Reading merges the verified chunks"


@pytest.mark.parametrize("oversize", ["later chunk", "manifest"])
def test_over_cap_body_refuses_before_any_request(world, oversize):
    fake, store = world
    large = base64.b64encode(random.Random(1).randbytes(chunk_store.MAX_HTTP_BODY)).decode()
    items = {"a": "x" * 900_000, "b": large} if oversize == "later chunk" else ITEMS
    metadata = {"tag": large} if oversize == "manifest" else {}
    with pytest.raises(chunk_store.CacheRefusal, match=r"REFUSED: cache PUT .*HTTP body exceeds 1048576 bytes"):
        store.publish(OWNER, items, 2 * chunk_store.MAX_HTTP_BODY, metadata)
    assert fake.calls == [], "Preflight blocks every request if any PUT body exceeds the cap"


@pytest.mark.parametrize("version", [True, 1.0, 2])
def test_read_refuses_non_integer_one_before_fetching_chunks(world, version):
    fake, store = world
    publish(store)
    fake.data[OWNER]["v"]["chunk_manifest"]["format"] = version
    fake.calls.clear()
    with pytest.raises(chunk_store.CacheRefusal, match=r"REFUSED: cache GET .*invalid chunk manifest format"):
        store.read(OWNER)
    assert fake.calls == [("GET", OWNER, None)], "An invalid format cannot trigger chunk lookups"


def test_read_refuses_non_string_chunk_list(world):
    fake, store = world
    fake.data[OWNER] = {"v": {"chunk_manifest": {"format": 1, "chunks": [1]}}}
    with pytest.raises(chunk_store.CacheRefusal, match="manifest chunks must be a list"):
        store.read(OWNER)
    assert fake.calls == [("GET", OWNER, None)], "Invalid digests cannot trigger chunk lookups"


@pytest.mark.parametrize("damage", ["missing", "tampered"])
def test_read_refuses_missing_or_tampered_chunk(world, damage):
    fake, store = world
    publish(store)
    digest = fake.data[OWNER]["v"]["chunk_manifest"]["chunks"][0]
    if damage == "missing":
        fake.data.pop(PREFIX + digest)
        reason = "a listed chunk is missing"
    else:
        fake.data[PREFIX + digest]["v"] = lookup_cache.encode_json_value("{}")
        reason = "Chunk digest does not match its text"
    with pytest.raises(chunk_store.CacheRefusal, match=reason):
        store.read(OWNER)


def test_failed_put_names_failed_write_and_preserves_previous_manifest(world):
    fake, store = world
    publish(store)
    previous = fake.data[OWNER]
    fake.calls.clear()
    fake.fail = ("PUT", OWNER)
    with pytest.raises(chunk_store.CacheRefusal) as error:
        store.publish(OWNER, {"new": {}}, 95, {})
    failed_body = fake.calls[-1][2]
    size = len(json.dumps(failed_body, allow_nan=False).encode())
    assert str(error.value).startswith(f"REFUSED: cache PUT {NAMESPACE}/{OWNER} failed after "), (
        "The refusal identifies the failed PUT"
    )
    assert str(error.value).endswith(
        f" s, {size} bytes (timeout 30.0 s): ConnectionResetError: fixture connection reset"
    ), "The PUT refusal includes wire size, timeout and the cause"
    assert fake.data[OWNER] == previous and all(method == "PUT" for method, _, _ in fake.calls), (
        "A failed manifest PUT leaves the previous generation readable without pruning"
    )
    assert store.read(OWNER) == ITEMS, "The prior generation still passes digest checks"


def test_failed_get_names_the_chunk_request(world):
    fake, store = world
    publish(store)
    key = PREFIX + fake.data[OWNER]["v"]["chunk_manifest"]["chunks"][0]
    fake.fail = ("GET", key)
    with pytest.raises(chunk_store.CacheRefusal) as error:
        store.read(OWNER)
    assert str(error.value).startswith(f"REFUSED: cache GET {NAMESPACE}/{key} failed after "), (
        "The refusal identifies the exact chunk GET"
    )
    assert str(error.value).endswith(" s, 0 bytes (timeout 30.0 s): ConnectionResetError: fixture connection reset"), (
        "The GET refusal includes the empty request body size, timeout and cause"
    )
