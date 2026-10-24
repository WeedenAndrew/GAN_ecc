import asyncio
import math
import uuid

import pytest

from feature import Cache

LOOP = asyncio.get_event_loop()


def run(coro):
    return LOOP.run_until_complete(coro)


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t

    def advance(self, d):
        self.t += d


def ns(prefix="t"):
    return f"{prefix}-{uuid.uuid4().hex}"


def make(clock=None, namespace=None):
    clock = clock or Clock()
    return Cache(namespace or ns(), clock=clock), clock


# ---------- core ----------

def test_set_get_basic():
    c, _ = make()
    assert run(c.get("a")) is None
    run(c.set("a", "x"))
    assert run(c.get("a")) == "x"


def test_exact_types():
    c, _ = make()
    big = 2 ** 60 + 1
    run(c.set("i", big))
    v = run(c.get("i"))
    assert v == big and type(v) is int
    run(c.set("f", 1.0))
    v = run(c.get("f"))
    assert v == 1.0 and type(v) is float
    run(c.set("b", True))
    assert run(c.get("b")) is True
    run(c.set("z", 0))
    assert type(run(c.get("z"))) is int
    nested = {"a": [1, 1.0, True, {"b": [False, "s", 2 ** 70]}], "c": {}}
    run(c.set("n", nested))
    got = run(c.get("n"))
    assert got == nested
    assert type(got["a"][0]) is int
    assert type(got["a"][1]) is float
    assert got["a"][2] is True
    assert type(got["a"][3]["b"][2]) is int
    run(c.set("l", []))
    assert run(c.get("l")) == []


def test_set_replaces_type():
    c, _ = make()
    run(c.set("k", 1))
    run(c.set("k", "s"))
    assert run(c.get("k")) == "s"


def test_delete():
    c, _ = make()
    assert run(c.delete("k")) is False
    run(c.set("k", 1))
    assert run(c.delete("k")) is True
    assert run(c.get("k")) is None
    assert run(c.delete("k")) is False


def test_expiry_and_ttl():
    c, clk = make()
    assert run(c.ttl("k")) == -2.0
    run(c.set("k", 1, ttl=10))
    t = run(c.ttl("k"))
    assert isinstance(t, float) and abs(t - 10.0) < 1e-6
    clk.advance(4)
    assert abs(run(c.ttl("k")) - 6.0) < 1e-6
    assert run(c.get("k")) == 1
    clk.advance(7)
    assert run(c.get("k")) is None
    assert run(c.ttl("k")) == -2.0
    assert run(c.delete("k")) is False
    assert run(c.keys()) == []


def test_ttl_no_expiry():
    c, _ = make()
    run(c.set("k", 1))
    t = run(c.ttl("k"))
    assert t == -1.0 and isinstance(t, float)


def test_set_none_ttl_ok_and_clears_expiry():
    c, _ = make()
    run(c.set("k", 1, ttl=None))
    assert run(c.ttl("k")) == -1.0
    run(c.set("k", 1, ttl=5))
    run(c.set("k", 2))
    assert run(c.ttl("k")) == -1.0


def test_float_ttl():
    c, clk = make()
    run(c.set("k", 1, ttl=0.5))
    clk.advance(0.6)
    assert run(c.get("k")) is None


def test_expire():
    c, clk = make()
    assert run(c.expire("k", 5)) is False
    run(c.set("k", 1))
    assert run(c.expire("k", 5)) is True
    assert abs(run(c.ttl("k")) - 5.0) < 1e-6
    clk.advance(6)
    assert run(c.expire("k", 5)) is False
    assert run(c.get("k")) is None


def test_incr():
    c, clk = make()
    assert run(c.incr("n")) == 1
    assert run(c.incr("n", 5)) == 6
    assert run(c.incr("n", by=-10)) == -4
    v = run(c.get("n"))
    assert v == -4 and type(v) is int
    assert run(c.ttl("n")) == -1.0


def test_incr_keeps_expiry():
    c, clk = make()
    run(c.set("n", 1, ttl=10))
    clk.advance(3)
    assert run(c.incr("n")) == 2
    assert abs(run(c.ttl("n")) - 7.0) < 1e-6


def test_incr_expired_counts_zero():
    c, clk = make()
    run(c.set("n", 100, ttl=1))
    clk.advance(2)
    assert run(c.incr("n")) == 1
    assert run(c.ttl("n")) == -1.0


def test_incr_errors():
    c, _ = make()
    run(c.set("s", "x"))
    run(c.set("b", True))
    run(c.set("f", 1.5))
    for k in ("s", "b", "f"):
        with pytest.raises(ValueError):
            run(c.incr(k))
    with pytest.raises(ValueError):
        run(c.incr("new", by=1.5))
    with pytest.raises(ValueError):
        run(c.incr("new", by=True))
    assert run(c.get("new")) is None
    assert run(c.get("s")) == "x"


def test_keys_sorted_prefix():
    c, clk = make()
    for k in ["b", "a", "ab", "c:d", "x/y", "é"]:
        run(c.set(k, 1))
    run(c.set("gone", 1, ttl=1))
    clk.advance(2)
    assert run(c.keys()) == sorted(["b", "a", "ab", "c:d", "x/y", "é"])
    assert run(c.keys("a")) == ["a", "ab"]
    assert run(c.keys("zzz")) == []


def test_weird_keys():
    c, _ = make()
    for k in ["a b", ":", "::", "/", "ключ", "a:b:c", "_", "-", ".", "\n", "%41"]:
        run(c.set(k, k))
    for k in ["a b", ":", "::", "/", "ключ", "a:b:c", "_", "-", ".", "\n", "%41"]:
        assert run(c.get(k)) == k


# ---------- isolation ----------

def test_namespace_collisions():
    base = uuid.uuid4().hex
    clk = Clock()
    a = Cache(f"{base}a", clock=clk)
    ab = Cache(f"{base}a:b", clock=clk)
    run(a.set("b:c", 1))
    run(ab.set("c", 2))
    assert run(a.get("b:c")) == 1
    assert run(ab.get("c")) == 2
    assert run(a.keys()) == ["b:c"]
    assert run(ab.keys()) == ["c"]
    run(a.delete("b:c"))
    assert run(ab.get("c")) == 2


def test_no_peeking():
    clk = Clock()
    a = Cache(ns(), clock=clk)
    b = Cache(ns(), clock=clk)
    run(a.set("k", 1))
    run(a.hset("h", "f", 1))
    run(a.rpush("l", 1))
    assert run(b.get("k")) is None
    assert run(b.keys()) == []
    assert run(b.delete("k")) is False
    assert run(b.ttl("k")) == -2.0
    assert run(b.hgetall("h")) == {}
    assert run(b.llen("l")) == 0
    assert run(b.expire("k", 5)) is False
    assert run(a.get("k")) == 1


def test_prefix_namespaces_do_not_leak():
    base = ns()
    clk = Clock()
    a = Cache(base, clock=clk)
    b = Cache(base + "x", clock=clk)
    run(a.set("k", 1))
    run(b.set("k", 2))
    assert run(a.keys()) == ["k"]
    assert run(b.keys()) == ["k"]


def test_two_handles_same_namespace():
    name = ns()
    clk = Clock()
    a = Cache(name, clock=clk)
    b = Cache(name, clock=clk)
    run(a.set("k", "v"))
    assert run(b.get("k")) == "v"
    run(b.rpush("l", 1, 2))
    assert run(a.lrange("l", 0, -1)) == [1, 2]


# ---------- hashes ----------

def test_hash_basic():
    c, _ = make()
    assert run(c.hset("h", "f", 1)) is True
    assert run(c.hset("h", "f", 2)) is False
    assert run(c.hset("h", "g", [1, 2.0, True])) is True
    assert run(c.hget("h", "f")) == 2
    assert run(c.hget("h", "nope")) is None
    assert run(c.hget("nokey", "f")) is None
    got = run(c.hgetall("h"))
    assert got == {"f": 2, "g": [1, 2.0, True]}
    assert type(got["g"][0]) is int and type(got["g"][1]) is float
    assert got["g"][2] is True
    assert run(c.hkeys("h")) == ["f", "g"]
    assert run(c.hgetall("nokey")) == {}
    assert run(c.hkeys("nokey")) == []


def test_hash_types_preserved():
    c, _ = make()
    run(c.hset("h", "i", 2 ** 60 + 3))
    run(c.hset("h", "f", 1.0))
    run(c.hset("h", "b", True))
    assert type(run(c.hget("h", "i"))) is int
    assert run(c.hget("h", "i")) == 2 ** 60 + 3
    assert type(run(c.hget("h", "f"))) is float
    assert run(c.hget("h", "b")) is True


def test_hkeys_sorted():
    c, _ = make()
    for f in ["z", "a", "m", "B"]:
        run(c.hset("h", f, 1))
    assert run(c.hkeys("h")) == sorted(["z", "a", "m", "B"])


def test_hdel():
    c, _ = make()
    run(c.hset("h", "a", 1))
    run(c.hset("h", "b", 2))
    run(c.hset("h", "c", 3))
    assert run(c.hdel("h", "a", "zzz")) == 1
    assert run(c.hkeys("h")) == ["b", "c"]
    assert run(c.hdel("nokey", "a")) == 0
    with pytest.raises(ValueError):
        run(c.hdel("h"))


def test_hash_emptied_deletes_key():
    c, _ = make()
    run(c.hset("h", "a", 1))
    run(c.expire("h", 100))
    assert run(c.hdel("h", "a")) == 1
    assert run(c.keys()) == []
    assert run(c.ttl("h")) == -2.0
    # key is reusable as another type, with no leftover expiry
    run(c.rpush("h", 1))
    assert run(c.ttl("h")) == -1.0
    run(c.delete("h"))
    run(c.set("h", 5))
    assert run(c.get("h")) == 5


def test_hash_generic_ops():
    c, clk = make()
    run(c.hset("h", "a", 1))
    assert run(c.keys()) == ["h"]
    assert run(c.expire("h", 10)) is True
    assert abs(run(c.ttl("h")) - 10.0) < 1e-6
    clk.advance(11)
    assert run(c.hgetall("h")) == {}
    assert run(c.hget("h", "a")) is None
    assert run(c.hkeys("h")) == []
    assert run(c.keys()) == []
    assert run(c.hset("h", "a", 1)) is True
    assert run(c.ttl("h")) == -1.0


def test_hash_delete():
    c, _ = make()
    run(c.hset("h", "a", 1))
    assert run(c.delete("h")) is True
    assert run(c.hgetall("h")) == {}


def test_hash_field_validation():
    c, _ = make()
    for bad in ["", 1, None, "x" * 513, b"a"]:
        with pytest.raises(ValueError):
            run(c.hset("h", bad, 1))
    assert run(c.hset("h", "x" * 512, 1)) is True
    assert run(c.hkeys("h")) == ["x" * 512]


def test_hash_value_validation():
    c, _ = make()
    for bad in [None, (1,), {1}, b"x", float("nan"), {"a": None}, [None], {1: 2}]:
        with pytest.raises(ValueError):
            run(c.hset("h", "f", bad))
    assert run(c.keys()) == []


# ---------- lists ----------

def test_list_push_order():
    c, _ = make()
    assert run(c.lpush("l", 1, 2)) == 2
    assert run(c.lrange("l", 0, -1)) == [2, 1]
    assert run(c.rpush("l", 3, 4)) == 4
    assert run(c.lrange("l", 0, -1)) == [2, 1, 3, 4]
    assert run(c.lpush("l", 0)) == 5
    assert run(c.llen("l")) == 5


def test_list_pop():
    c, _ = make()
    assert run(c.lpop("l")) is None
    assert run(c.rpop("l")) is None
    run(c.rpush("l", 1, 2, 3))
    assert run(c.lpop("l")) == 1
    assert run(c.rpop("l")) == 3
    assert run(c.llen("l")) == 1
    assert run(c.lpop("l")) == 2
    assert run(c.llen("l")) == 0
    assert run(c.keys()) == []


def test_list_emptied_removes_expiry():
    c, _ = make()
    run(c.rpush("l", 1))
    run(c.expire("l", 100))
    assert run(c.rpop("l")) == 1
    assert run(c.ttl("l")) == -2.0
    assert run(c.keys()) == []
    run(c.rpush("l", 1))
    assert run(c.ttl("l")) == -1.0


def test_lrange_semantics():
    c, _ = make()
    run(c.rpush("l", 0, 1, 2, 3, 4))
    assert run(c.lrange("l", 0, 0)) == [0]
    assert run(c.lrange("l", 1, 3)) == [1, 2, 3]
    assert run(c.lrange("l", -2, -1)) == [3, 4]
    assert run(c.lrange("l", 0, 100)) == [0, 1, 2, 3, 4]
    assert run(c.lrange("l", -100, 2)) == [0, 1, 2]
    assert run(c.lrange("l", 3, 1)) == []
    assert run(c.lrange("l", 10, 20)) == []
    assert run(c.lrange("l", -100, -50)) == []
    assert run(c.lrange("nokey", 0, -1)) == []
    with pytest.raises(ValueError):
        run(c.lrange("l", "0", 1))
    with pytest.raises(ValueError):
        run(c.lrange("l", 0, 1.0))


def test_list_types():
    c, _ = make()
    run(c.rpush("l", 1, 1.0, True, "s", [1, 2.0], {"a": 1}, 2 ** 60 + 1))
    got = run(c.lrange("l", 0, -1))
    assert got == [1, 1.0, True, "s", [1, 2.0], {"a": 1}, 2 ** 60 + 1]
    assert type(got[0]) is int
    assert type(got[1]) is float
    assert got[2] is True
    assert type(got[6]) is int
    assert type(run(c.lpop("l"))) is int


def test_list_generic_ops():
    c, clk = make()
    run(c.rpush("l", 1))
    assert run(c.keys()) == ["l"]
    run(c.expire("l", 5))
    clk.advance(6)
    assert run(c.llen("l")) == 0
    assert run(c.lpop("l")) is None
    assert run(c.keys()) == []
    assert run(c.rpush("l", 9)) == 1
    assert run(c.lrange("l", 0, -1)) == [9]


def test_list_value_validation():
    c, _ = make()
    for bad in [None, (1,), {1}, b"x", float("inf"), {"a": [None]}]:
        with pytest.raises(ValueError):
            run(c.rpush("l", 1, bad))
        with pytest.raises(ValueError):
            run(c.lpush("l", bad))
    assert run(c.llen("l")) == 0
    with pytest.raises(ValueError):
        run(c.lpush("l"))
    with pytest.raises(ValueError):
        run(c.rpush("l"))


# ---------- one type per key ----------

def test_wrong_type_on_hash():
    c, _ = make()
    run(c.hset("h", "f", 1))
    for call in (
        lambda: c.get("h"),
        lambda: c.incr("h"),
        lambda: c.lpush("h", 1),
        lambda: c.rpush("h", 1),
        lambda: c.lpop("h"),
        lambda: c.rpop("h"),
        lambda: c.lrange("h", 0, -1),
        lambda: c.llen("h"),
    ):
        with pytest.raises(ValueError):
            run(call())
    assert run(c.hgetall("h")) == {"f": 1}


def test_wrong_type_on_list():
    c, _ = make()
    run(c.rpush("l", 1))
    for call in (
        lambda: c.get("l"),
        lambda: c.incr("l"),
        lambda: c.hset("l", "f", 1),
        lambda: c.hget("l", "f"),
        lambda: c.hdel("l", "f"),
        lambda: c.hgetall("l"),
        lambda: c.hkeys("l"),
    ):
        with pytest.raises(ValueError):
            run(call())
    assert run(c.lrange("l", 0, -1)) == [1]


def test_wrong_type_on_value():
    c, _ = make()
    run(c.set("v", 1))
    for call in (
        lambda: c.hset("v", "f", 1),
        lambda: c.hget("v", "f"),
        lambda: c.hdel("v", "f"),
        lambda: c.hgetall("v"),
        lambda: c.hkeys("v"),
        lambda: c.lpush("v", 1),
        lambda: c.rpush("v", 1),
        lambda: c.lpop("v"),
        lambda: c.rpop("v"),
        lambda: c.lrange("v", 0, -1),
        lambda: c.llen("v"),
    ):
        with pytest.raises(ValueError):
            run(call())
    assert run(c.get("v")) == 1


def test_set_replaces_any_type():
    c, _ = make()
    run(c.hset("k", "f", 1))
    run(c.set("k", "plain"))
    assert run(c.get("k")) == "plain"
    run(c.rpush("k2", 1))
    run(c.set("k2", 3))
    assert run(c.get("k2")) == 3
    with pytest.raises(ValueError):
        run(c.llen("k2"))


def test_expired_key_changes_type_freely():
    c, clk = make()
    run(c.set("k", 1, ttl=1))
    clk.advance(2)
    assert run(c.hset("k", "f", 1)) is True
    assert run(c.hgetall("k")) == {"f": 1}
    run(c.delete("k"))
    run(c.hset("k2", "f", 1))
    run(c.expire("k2", 1))
    clk.advance(2)
    assert run(c.rpush("k2", 1)) == 1


# ---------- validation ----------

def test_bad_namespace():
    for bad in ["", None, 1, b"a", "x" * 129]:
        with pytest.raises(ValueError):
            Cache(bad)
    Cache("x" * 128)


def test_long_namespace_and_key_work():
    c = Cache("n" * 128 + "", clock=Clock())
    k = "k" * 512
    run(c.set(k, 1))
    assert run(c.get(k)) == 1
    assert run(c.keys()) == [k]
    run(c.delete(k))


def test_bad_keys():
    c, _ = make()
    for bad in ["", None, 1, b"a", "x" * 513]:
        with pytest.raises(ValueError):
            run(c.set(bad, 1))
        with pytest.raises(ValueError):
            run(c.get(bad))
        with pytest.raises(ValueError):
            run(c.delete(bad))
        with pytest.raises(ValueError):
            run(c.hset(bad, "f", 1))
        with pytest.raises(ValueError):
            run(c.rpush(bad, 1))
    with pytest.raises(ValueError):
        run(c.keys(1))
    with pytest.raises(ValueError):
        run(c.keys(None))
    assert run(c.keys()) == []


def test_bad_values():
    c, _ = make()
    bads = [
        None, (1, 2), {1, 2}, b"x", object(), float("nan"), float("inf"),
        float("-inf"), {1: "a"}, {"a": None}, [1, [None]], [(1,)],
        {"a": {"b": float("nan")}}, [math.inf],
    ]
    for bad in bads:
        with pytest.raises(ValueError):
            run(c.set("k", bad))
    assert run(c.get("k")) is None
    assert run(c.keys()) == []


def test_bad_set_ttl():
    c, _ = make()
    for bad in [0, -1, -0.5, True, False, "5", [1]]:
        with pytest.raises(ValueError):
            run(c.set("k", 1, ttl=bad))
    assert run(c.get("k")) is None
    assert run(c.keys()) == []


def test_bad_set_ttl_does_not_overwrite():
    c, _ = make()
    run(c.set("k", "orig"))
    with pytest.raises(ValueError):
        run(c.set("k", "new", ttl=0))
    assert run(c.get("k")) == "orig"


def test_bad_expire_ttl():
    c, _ = make()
    run(c.set("k", 1))
    for bad in [None, 0, -1, True, "5"]:
        with pytest.raises(ValueError):
            run(c.expire("k", bad))
    assert run(c.ttl("k")) == -1.0


def test_input_not_mutated_and_isolated():
    c, _ = make()
    v = {"a": [1, 2]}
    run(c.set("k", v))
    v["a"].append(3)
    assert run(c.get("k")) == {"a": [1, 2]}


def test_bool_not_int_roundtrip_in_containers():
    c, _ = make()
    run(c.set("k", [True, 1, False, 0]))
    got = run(c.get("k"))
    assert [type(x) for x in got] == [bool, int, bool, int]
