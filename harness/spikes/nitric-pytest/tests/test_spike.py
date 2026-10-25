"""Does pytest work against `nitric start`? Each test proves one thing the
GAN_ecc loop and custom_Database depend on. Findings that are facts rather
than pass/fail go to spike-out/findings.json."""
import asyncio
import json
import os
import uuid
from pathlib import Path

import pytest

LOOP = asyncio.new_event_loop()
asyncio.set_event_loop(LOOP)   # set BEFORE the Nitric SDK is imported: its own get_event_loop() at import
                               # then finds this loop (Python 3.14 makes get_event_loop() with no loop an error)

import cache_feature as cf

OUT = Path(__file__).resolve().parent.parent / "spike-out"
FINDINGS = OUT / "findings.json"


def run(coro):
    return LOOP.run_until_complete(coro)


def note(key, value):
    data = json.loads(FINDINGS.read_text()) if FINDINGS.exists() else {}
    data[key] = value
    FINDINGS.write_text(json.dumps(data, indent=2))


def uid(prefix="k"):
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


def test_set_then_get_round_trip():
    k = uid()
    run(cf.put(k, {"price_usd": 4200, "vin": "1HGCM82633A004352"}))
    assert run(cf.fetch(k)) == {"price_usd": 4200, "vin": "1HGCM82633A004352"}


def test_set_again_replaces():
    k = uid()
    run(cf.put(k, {"v": 1}))
    run(cf.put(k, {"v": 2}))
    assert run(cf.fetch(k)) == {"v": 2}


def test_keys_by_prefix():
    p = uid("pfx")
    for i in range(3):
        run(cf.put(f"{p}:{i}", {"i": i}))
    assert sorted(run(cf.keys_with(p))) == [f"{p}:0", f"{p}:1", f"{p}:2"]


def test_delete_then_get_raises_and_records_what():
    k = uid()
    run(cf.put(k, {"v": 1}))
    run(cf.drop(k))
    with pytest.raises(Exception) as e:
        run(cf.fetch(k))
    note("get_after_delete_raises", f"{type(e.value).__module__}.{type(e.value).__name__}")


def test_missing_key_raises_and_records_what():
    with pytest.raises(Exception) as e:
        run(cf.fetch(uid("never")))
    note("get_missing_raises", f"{type(e.value).__module__}.{type(e.value).__name__}")


def test_non_dict_value_records_what_happens():
    try:
        run(cf.put(uid(), "a plain string"))
        note("plain_string_value", "accepted")
    except Exception as e:  # expected: values must be dicts
        note("plain_string_value", f"rejected: {type(e).__name__}")


def test_nested_and_typed_values_survive():
    k = uid()
    v = {"s": "x", "n": 1.5, "i": 7, "b": True, "none": None, "list": [1, "a"], "obj": {"deep": [0]}}
    run(cf.put(k, v))
    got = run(cf.fetch(k))
    note("typed_round_trip", {"sent": v, "got": got})
    note("ints_come_back_as", type(got["i"]).__name__)   # protobuf Struct keeps numbers as doubles
    assert got["s"] == "x" and got["b"] is True and got["obj"] == {"deep": [0]}


def test_service_address_came_from_nitric_start():
    addr = os.environ.get("SERVICE_ADDRESS", "")
    note("service_address", addr)
    assert addr and addr != "127.0.0.1:50051", "not given by nitric start"
