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

    def advance(self, dt):
        self.t += dt


def ns(prefix="t"):
    return f"{prefix}-{uuid.uuid4().hex}"


def make(clock=None, namespace=None):
    clock = clock or Clock()
    return Cache(namespace or ns(), clock=clock), clock


def test_set_get_basic():
    c, _ = make()
    run(c.set("k", "v"))
    assert run(c.get("k")) == "v"


def test_get_missing_is_none():
    c, _ = make()
    assert run(c.get("nope")) is None


def test_exact_types_int_float_bool():
    c, _ = make()
    run(c.set("i", 5))
    run(c.set("f", 1.0))
    run(c.set("t", True))
    run(c.set("fa", False))
    run(c.set("z", 0))
    i, f, t, fa, z = (run(c.get(k)) for k in ("i", "f", "t", "fa", "z"))
    assert i == 5 and type(i) is int
    assert f == 1.0 and type(f) is float
    assert t is True
    assert fa is False
    assert z == 0 and type(z) is int


def test_big_int_preserved():
    c, _ = make()
    for n in (2**53 + 1, 2**63 + 12345, -(2**70) - 1):
        run(c.set("big", n))
        v = run(c.get("big"))
        assert v == n and type(v) is int


def test_nested_structures_preserve_types():
    c, _ = make()
    value = {
        "a": [1, 1.0, True, "x", {"b": [2**60 + 1, False, 2.5]}],
        "empty_l": [],
        "empty_d": {},
        "s": "",
        "n": {"m": {"o": [[1, [2.0]]]}},
    }
    run(c.set("nest", value))
    got = run(c.get("nest"))
    assert got == value

    def check(a, b):
        assert type(a) is type(b)
        if isinstance(a, dict):
            assert list(a.keys()) == list(b.keys()) or set(a) == set(b)
            for k in a:
                check(a[k], b[k])
        elif isinstance(a, list):
            assert len(a) == len(b)
            for x, y in zip(a, b):
                check(x, y)

    check(got, value)


def test_float_values():
    c, _ = make()
    run(c.set("f", 3.14159))
    assert run(c.get("f")) == 3.14159
    run(c.set("f2", -0.5))
    assert run(c.get("f2")) == -0.5


def test_overwrite_changes_type():
    c, _ = make()
    run(c.set("k", 1))
    run(c.set("k", "one"))
    assert run(c.get("k")) == "one"
    run(c.set("k", [1, 2]))
    assert run(c.get("k")) == [1, 2]


def test_delete():
    c, _ = make()
    run(c.set("k", 1))
    assert run(c.delete("k")) is True
    assert run(c.get("k")) is None
    assert run(c.delete("k")) is False
    assert run(c.delete("never")) is False


def test_ttl_values():
    c, clock = make()
    run(c.set("k", 1))
    assert run(c.ttl("k")) == -1.0
    assert run(c.ttl("missing")) == -2.0
    run(c.set("e", 1, ttl=10))
    t = run(c.ttl("e"))
    assert isinstance(t, float)
    assert t == pytest.approx(10.0)
    clock.advance(4)
    assert run(c.ttl("e")) == pytest.approx(6.0)


def test_expiry_get():
    c, clock = make()
    run(c.set("k", "v", ttl=5))
    clock.advance(2)
    assert run(c.get("k")) == "v"
    clock.advance(10)
    assert run(c.get("k")) is None
    assert run(c.ttl("k")) == -2.0


def test_float_ttl():
    c, clock = make()
    run(c.set("k", "v", ttl=0.5))
    assert run(c.get("k")) == "v"
    clock.advance(1)
    assert run(c.get("k")) is None


def test_set_without_ttl_clears_expiry():
    c, clock = make()
    run(c.set("k", 1, ttl=5))
    run(c.set("k", 2))
    assert run(c.ttl("k")) == -1.0
    clock.advance(100)
    assert run(c.get("k")) == 2


def test_set_with_new_ttl_replaces_old():
    c, clock = make()
    run(c.set("k", 1, ttl=5))
    run(c.set("k", 2, ttl=100))
    clock.advance(50)
    assert run(c.get("k")) == 2


def test_delete_expired_returns_false():
    c, clock = make()
    run(c.set("k", 1, ttl=1))
    clock.advance(5)
    assert run(c.delete("k")) is False


def test_expire_live_key():
    c, clock = make()
    run(c.set("k", 1))
    assert run(c.expire("k", 10)) is True
    assert run(c.ttl("k")) == pytest.approx(10.0)
    clock.advance(11)
    assert run(c.get("k")) is None


def test_expire_replaces_existing_expiry():
    c, clock = make()
    run(c.set("k", 1, ttl=2))
    assert run(c.expire("k", 100)) is True
    clock.advance(50)
    assert run(c.get("k")) == 1


def test_expire_missing_and_expired():
    c, clock = make()
    assert run(c.expire("nope", 5)) is False
    run(c.set("k", 1, ttl=1))
    clock.advance(5)
    assert run(c.expire("k", 5)) is False
    assert run(c.get("k")) is None


def test_incr_basic():
    c, _ = make()
    assert run(c.incr("n")) == 1
    assert run(c.incr("n")) == 2
    assert run(c.incr("n", by=5)) == 7
    assert run(c.incr("n", by=-10)) == -3
    v = run(c.get("n"))
    assert v == -3 and type(v) is int


def test_incr_missing_has_no_expiry():
    c, _ = make()
    r = run(c.incr("n", 4))
    assert r == 4 and type(r) is int
    assert run(c.ttl("n")) == -1.0


def test_incr_keeps_expiry():
    c, clock = make()
    run(c.set("n", 10, ttl=10))
    clock.advance(3)
    assert run(c.incr("n")) == 11
    assert run(c.ttl("n")) == pytest.approx(7.0)
    clock.advance(8)
    assert run(c.get("n")) is None


def test_incr_expired_counts_as_zero_no_expiry():
    c, clock = make()
    run(c.set("n", 100, ttl=1))
    clock.advance(5)
    assert run(c.incr("n", 2)) == 2
    assert run(c.ttl("n")) == -1.0
    clock.advance(1000)
    assert run(c.get("n")) == 2


def test_incr_big_int():
    c, _ = make()
    run(c.set("n", 2**60))
    assert run(c.incr("n")) == 2**60 + 1
    assert run(c.get("n")) == 2**60 + 1


@pytest.mark.parametrize("bad", ["s", 1.5, True, False, [1], {"a": 1}])
def test_incr_non_int_stored_raises(bad):
    c, _ = make()
    run(c.set("k", bad))
    with pytest.raises(ValueError):
        run(c.incr("k"))
    assert run(c.get("k")) == bad


@pytest.mark.parametrize("by", [1.5, "1", None, [1]])
def test_incr_bad_by(by):
    c, _ = make()
    run(c.set("k", 1))
    with pytest.raises(ValueError):
        run(c.incr("k", by))
    assert run(c.get("k")) == 1


def test_keys_sorted_and_prefix():
    c, _ = make()
    for k in ["b", "a", "ab", "abc", "c", "B"]:
        run(c.set(k, 1))
    assert run(c.keys()) == sorted(["b", "a", "ab", "abc", "c", "B"])
    assert run(c.keys("a")) == ["a", "ab", "abc"]
    assert run(c.keys("ab")) == ["ab", "abc"]
    assert run(c.keys("zzz")) == []
    assert run(c.keys(prefix="c")) == ["c"]


def test_keys_empty_namespace():
    c, _ = make()
    assert run(c.keys()) == []


def test_keys_excludes_expired_and_deleted():
    c, clock = make()
    run(c.set("a", 1))
    run(c.set("b", 1, ttl=1))
    run(c.set("c", 1))
    run(c.delete("c"))
    clock.advance(5)
    assert run(c.keys()) == ["a"]


def test_odd_keys_roundtrip():
    c, _ = make()
    odd = ["a:b", "a/b", "with space", "ünï©ödé", "日本語", "a:b:c", "__", "-", ".", "..",
           "x\ny", "emoji😀", "%20", "a\\b", "#", "?q=1", "0x41", "41"]
    for i, k in enumerate(odd):
        run(c.set(k, i))
    for i, k in enumerate(odd):
        assert run(c.get(k)) == i
    assert run(c.keys()) == sorted(odd)
    assert run(c.keys("a:")) == sorted(k for k in odd if k.startswith("a:"))
    assert run(c.keys("日")) == ["日本語"]


def test_key_length_limits():
    c, _ = make()
    k = "k" * 512
    run(c.set(k, 1))
    assert run(c.get(k)) == 1
    with pytest.raises(ValueError):
        run(c.set("k" * 513, 1))
    with pytest.raises(ValueError):
        run(c.get("k" * 513))


def test_namespace_isolation_basic():
    a = ns("a")
    b = ns("b")
    ca, _ = make(namespace=a)
    cb, _ = make(namespace=b)
    run(ca.set("k", "A"))
    assert run(cb.get("k")) is None
    run(cb.set("k", "B"))
    assert run(ca.get("k")) == "A"
    assert run(cb.keys()) == ["k"]
    assert run(cb.delete("k")) is True
    assert run(ca.get("k")) == "A"
    assert run(ca.keys()) == ["k"]


def test_namespace_no_collision_colon():
    base = ns("a")
    c1, _ = make(namespace=base)
    c2, _ = make(namespace=base + ":b")
    run(c1.set("b:c", "one"))
    run(c2.set("c", "two"))
    assert run(c1.get("b:c")) == "one"
    assert run(c2.get("c")) == "two"
    assert run(c1.keys()) == ["b:c"]
    assert run(c2.keys()) == ["c"]
    run(c2.delete("c"))
    assert run(c1.get("b:c")) == "one"


def test_namespace_prefix_namespaces_do_not_peek():
    base = ns("p")
    c1, _ = make(namespace=base)
    c2, _ = make(namespace=base + "x")
    run(c1.set("k", 1))
    run(c2.set("k", 2))
    run(c2.set("j", 3))
    assert run(c1.keys()) == ["k"]
    assert run(c2.keys()) == ["j", "k"]
    assert run(c1.keys("")) == ["k"]


def test_namespace_separator_like_chars():
    base = ns("s")
    names = [base, base + "-", base + "_", base + ".", base + "--", base + "/", base + " "]
    caches = [make(namespace=n)[0] for n in names]
    for i, c in enumerate(caches):
        run(c.set("key", i))
        run(c.set("-", i))
    for i, c in enumerate(caches):
        assert run(c.get("key")) == i
        assert run(c.keys()) == ["-", "key"]


def test_same_namespace_two_handles_share():
    n = ns()
    c1, clock = make(namespace=n)
    c2 = Cache(n, clock=clock)
    run(c1.set("k", {"a": 1}))
    assert run(c2.get("k")) == {"a": 1}
    run(c2.set("j", 2))
    assert run(c1.keys()) == ["j", "k"]
    assert run(c2.delete("k")) is True
    assert run(c1.get("k")) is None


def test_expiry_uses_each_handles_clock():
    n = ns()
    clock = Clock(1000.0)
    c = Cache(n, clock=clock)
    run(c.set("k", 1, ttl=10))
    clock.advance(20)
    assert run(c.get("k")) is None


def test_default_clock_works():
    c = Cache(ns())
    run(c.set("k", 1, ttl=100))
    t = run(c.ttl("k"))
    assert 90 < t <= 100
    assert run(c.get("k")) == 1


@pytest.mark.parametrize("bad", ["", None, 5, b"x", ["a"], "n" * 129])
def test_bad_namespace(bad):
    with pytest.raises(ValueError):
        c = Cache(bad)
        run(c.get("k"))


def test_namespace_128_ok():
    c = Cache("n" * 127 + uuid.uuid4().hex[:1])
    run(c.set("k", 1))
    assert run(c.get("k")) == 1


@pytest.mark.parametrize("bad", ["", None, 5, b"k", ["k"], 1.5])
def test_bad_key(bad):
    c, _ = make()
    for call in (
        lambda: c.get(bad),
        lambda: c.set(bad, 1),
        lambda: c.delete(bad),
        lambda: c.incr(bad),
        lambda: c.expire(bad, 5),
        lambda: c.ttl(bad),
    ):
        with pytest.raises(ValueError):
            run(call())


@pytest.mark.parametrize("bad", [None, 5, b"x", ["a"]])
def test_bad_prefix(bad):
    c, _ = make()
    with pytest.raises(ValueError):
        run(c.keys(bad))


BAD_VALUES = [
    None,
    (1, 2),
    {1, 2},
    frozenset([1]),
    b"bytes",
    bytearray(b"x"),
    object(),
    {1: "a"},
    {None: "a"},
    {(1,): "a"},
    float("nan"),
    float("inf"),
    float("-inf"),
    [None],
    [1, [2, [None]]],
    {"a": None},
    {"a": {"b": [1, (2,)]}},
    [{"a": {1: 2}}],
    [float("nan")],
    {"a": [float("inf")]},
    {"a": {"b": b"x"}},
    [{1, 2}],
]


@pytest.mark.parametrize("bad", BAD_VALUES)
def test_bad_value_raises_and_writes_nothing(bad):
    c, _ = make()
    with pytest.raises(ValueError):
        run(c.set("fresh", bad))
    assert run(c.get("fresh")) is None
    assert run(c.keys()) == []


@pytest.mark.parametrize("bad", [None, (1,), float("nan"), {1: 2}])
def test_bad_value_leaves_existing_untouched(bad):
    c, clock = make()
    run(c.set("k", "orig", ttl=50))
    with pytest.raises(ValueError):
        run(c.set("k", bad, ttl=500))
    assert run(c.get("k")) == "orig"
    assert run(c.ttl("k")) == pytest.approx(50.0)


@pytest.mark.parametrize("bad", [0, -1, -0.5, True, False, "5", None.__class__, [5], float("nan")])
def test_bad_ttl_set(bad):
    c, _ = make()
    with pytest.raises(ValueError):
        run(c.set("k", 1, ttl=bad))
    assert run(c.get("k")) is None


def test_bad_ttl_set_leaves_existing():
    c, _ = make()
    run(c.set("k", "orig"))
    with pytest.raises(ValueError):
        run(c.set("k", "new", ttl=0))
    assert run(c.get("k")) == "orig"
    assert run(c.ttl("k")) == -1.0


@pytest.mark.parametrize("bad", [0, -1, True, False, "5", None, [5]])
def test_bad_ttl_expire(bad):
    c, _ = make()
    run(c.set("k", 1))
    with pytest.raises(ValueError):
        run(c.expire("k", bad))
    assert run(c.ttl("k")) == -1.0


def test_bad_ttl_expire_on_missing_key_raises():
    c, _ = make()
    with pytest.raises(ValueError):
        run(c.expire("missing", 0))


def test_value_isolated_from_caller_mutation():
    c, _ = make()
    v = {"a": [1, 2]}
    run(c.set("k", v))
    v["a"].append(3)
    assert run(c.get("k")) == {"a": [1, 2]}


def test_string_values_that_look_like_json():
    c, _ = make()
    for s in ['{"a": 1}', "123", "true", "null", "[1,2]", '"quoted"', ""]:
        run(c.set("k", s))
        v = run(c.get("k"))
        assert v == s and type(v) is str


def test_dict_keys_arbitrary_strings():
    c, _ = make()
    d = {"": 1, "a:b": 2, "ü": 3, " ": 4, "1": 5}
    run(c.set("k", d))
    assert run(c.get("k")) == d


def test_unicode_namespace():
    n = "ns-ü-日本-" + uuid.uuid4().hex
    c, _ = make(namespace=n)
    run(c.set("k", 1))
    assert run(c.get("k")) == 1
    assert run(c.keys()) == ["k"]
