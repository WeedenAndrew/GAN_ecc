import json
import base64
import pytest
from feature import (compare_prompt_tokens, huffman_encode, huffman_decode,
                     shorten_prompt)


def mk(counts):
    calls = []

    def c(s):
        calls.append(s)
        return counts[s] if isinstance(counts, dict) else counts(s)
    c.calls = calls
    return c


def test_compare_selects_candidate():
    c = mk({"o": 20, "c": 12})
    r = compare_prompt_tokens("o", "c", c)
    assert r == {"prompt": "c", "original_tokens": 20,
                 "candidate_tokens": 12, "saved_tokens": 8}
    assert c.calls == ["o", "c"]


def test_compare_tie_and_expansion():
    r = compare_prompt_tokens("o", "c", mk({"o": 5, "c": 5}))
    assert r["prompt"] == "o" and r["saved_tokens"] == 0
    r = compare_prompt_tokens("o", "c", mk({"o": 5, "c": 9}))
    assert r == {"prompt": "o", "original_tokens": 5,
                 "candidate_tokens": 9, "saved_tokens": 0}


def test_compare_zero_and_empty():
    r = compare_prompt_tokens("", "", lambda s: 0)
    assert r["prompt"] == "" and r["original_tokens"] == 0


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_bad_counts(bad):
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", lambda s: bad)


def test_compare_bad_second_count_and_stops():
    n = []

    def c(s):
        n.append(s)
        return 1 if s == "a" else -1
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", c)
    assert n == ["a", "b"]


def test_compare_first_error_stops():
    n = []

    def c(s):
        n.append(s)
        return -1
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", c)
    assert n == ["a"]


def test_compare_non_string_no_calls():
    c = mk(lambda s: 1)
    for a, b in [(1, "a"), ("a", None)]:
        with pytest.raises(ValueError):
            compare_prompt_tokens(a, b, c)
    assert c.calls == []


def test_counter_exception_propagates_and_noncallable():
    class E(Exception):
        pass

    def c(s):
        raise E("x")
    with pytest.raises(E):
        compare_prompt_tokens("a", "b", c)
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", None)


def test_huffman_empty():
    p = huffman_encode("")
    assert json.loads(p) == {"codebook": {}, "data": "", "bit_length": 0}
    assert p == '{"bit_length":0,"codebook":{},"data":""}'
    assert huffman_decode(p) == ""


def test_huffman_single_and_two():
    p = json.loads(huffman_encode("aaaa"))
    assert p["codebook"] == {"a": "0"} and p["bit_length"] == 4
    assert base64.b64decode(p["data"]) == b"\x00"
    p = json.loads(huffman_encode("ab"))
    assert p["codebook"] == {"a": "0", "b": "1"}
    assert base64.b64decode(p["data"]) == bytes([0b01000000])
    assert huffman_decode(huffman_encode("ab")) == "ab"


def test_huffman_roundtrip_and_deterministic():
    s = "snowman ☃ and café\n"
    p = huffman_encode(s)
    assert huffman_decode(p) == s
    assert p == huffman_encode(s)
    assert p.isascii() and " " not in p.replace("\\u", "")[:0] + ""
    assert p == json.dumps(json.loads(p), ensure_ascii=True, sort_keys=True,
                           separators=(",", ":"))
    t = "the quick brown fox jumps over the lazy dog " * 3
    assert huffman_decode(huffman_encode(t)) == t


def test_huffman_tiebreak_tree():
    # a:1 b:1 c:2 -> merge a,b (min cp a) =>"ab"(2) vs c(2): tie, a<c so ab left
    cb = json.loads(huffman_encode("abcc"))["codebook"]
    assert cb == {"a": "00", "b": "01", "c": "1"}


def pk(cb, data, n):
    return json.dumps({"codebook": cb, "data": data, "bit_length": n})


def b64(b):
    return base64.b64encode(bytes(b)).decode()


def test_decode_valid_noncanonical():
    assert huffman_decode(pk({"a": "0", "b": "1"}, b64([0x40]), 2)) == "ab"
    assert huffman_decode(" " + pk({"b": "1", "a": "0"}, b64([0x40]), 2)) == "ab"


@pytest.mark.parametrize("packet", [
    "not json",
    '{"bit_length":2,"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}',
    "[]",
    json.dumps({"codebook": {}, "data": ""}),
    json.dumps({"codebook": {}, "data": "", "bit_length": 0, "x": 1}),
    json.dumps({"codebook": [], "data": "", "bit_length": 0}),
    json.dumps({"codebook": {}, "data": 1, "bit_length": 0}),
    pk({"a": "0", "b": "1"}, "!!!", 2),
    pk({"a": "0", "b": "1"}, b64([0x40]), True),
    pk({"a": "0", "b": "1"}, b64([0x40]), -1),
    pk({"a": "0", "b": "1"}, b64([0x40]), 1.0),
    pk({"a": "0", "b": "1"}, b64([0x40, 0]), 2),
    pk({"a": "0", "b": "1"}, b64([0x41]), 2),
    pk({"a": "0", "b": "01"}, b64([0x40]), 3),
    pk({"a": "0", "b": "0"}, b64([0]), 1),
    pk({"a": "0", "b": "00"}, b64([0]), 1),
    pk({"a": "0", "b": "12"}, b64([0]), 1),
    pk({"a": ""}, b64([0]), 1),
    pk({"ab": "0"}, b64([0]), 1),
    pk({"a": "00", "b": "01"}, b64([0]), 3),
    pk({"a": "0", "b": "10"}, b64([0x80]), 1),
    pk({"a": "0"}, b64([0x80]), 1),
    pk({}, b64([0]), 1),
    pk({"a": "0"}, "", 0),
    pk({}, b64([0]), 0),
])
def test_decode_malformed(packet):
    with pytest.raises(ValueError):
        huffman_decode(packet)


def test_decode_non_string():
    with pytest.raises(ValueError):
        huffman_decode(None)
    with pytest.raises(ValueError):
        huffman_encode(5)


def test_shorten_basic():
    r = shorten_prompt("Use Python in order to parse JSON.", lambda s: len(s))
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == r["candidate"]
    assert set(r) == {"prompt", "candidate", "original_tokens",
                      "candidate_tokens", "saved_tokens"}
    assert r["saved_tokens"] == 9


def test_shorten_all_phrases():
    r = shorten_prompt("a due to the fact that b for the purpose of c 42\n d",
                       len)
    assert r["candidate"] == "a because b for c 42\n d"


def test_shorten_no_change_cases():
    for s in ["IN ORDER TO x", "in order today", "xin order to y"]:
        r = shorten_prompt(s, len)
        assert r["candidate"] == s and r["prompt"] == s


def test_shorten_code_protected():
    s = "in order to `in order to` ```\nin order to\n```\nin order to"
    r = shorten_prompt(s, len)
    assert r["candidate"] == "to `in order to` ```\nin order to\n```\nto"
    s = "~~~~\nin order to\n~~~\nin order to\n~~~~\nin order to"
    assert shorten_prompt(s, len)["candidate"] == s.rsplit("in order to", 1)[0] + "to"
    s = "ok\n```\nin order to"
    assert shorten_prompt(s, len)["candidate"] == s
    s = "``a ` in order to`` in order to"
    assert shorten_prompt(s, len)["candidate"] == "``a ` in order to`` to"
    s = "x ` in order to"
    assert shorten_prompt(s, len)["candidate"] == s


def test_shorten_protected_strings():
    s = "in order to and in order to"
    r = shorten_prompt(s, len, protected=("in order to",))
    assert r["candidate"] == s
    s = "in order to x"
    assert shorten_prompt(s, len, protected=("order",))["candidate"] == s
    assert shorten_prompt("aaa in order to", len,
                          protected=("aa", "a "))["candidate"] == "aaa in order to"


def test_shorten_tie_returns_original():
    s = "in order to x"
    r = shorten_prompt(s, lambda t: 1)
    assert r["prompt"] == s and r["candidate"] == "to x" and r["saved_tokens"] == 0
    c = mk(lambda t: 1)
    r = shorten_prompt("plain", c)
    assert r["candidate"] == "plain" and c.calls == ["plain", "plain"]


@pytest.mark.parametrize("kw", [dict(protected=["a"]), dict(protected=(1,)),
                                dict(protected=("",))])
def test_shorten_bad_protected(kw):
    with pytest.raises(ValueError):
        shorten_prompt("a", len, **kw)


def test_shorten_bad_prompt_and_counter():
    with pytest.raises(ValueError):
        shorten_prompt(3, len)
    with pytest.raises(ValueError):
        shorten_prompt("a", lambda s: True)
    with pytest.raises(TypeError):
        shorten_prompt("a", None)
