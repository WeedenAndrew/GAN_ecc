import base64
import json
import pytest

from feature import (
    compare_prompt_tokens,
    huffman_encode,
    huffman_decode,
    shorten_prompt,
)


def mk(mapping):
    calls = []

    def c(s):
        calls.append(s)
        return mapping[s] if isinstance(mapping, dict) else mapping(s)

    c.calls = calls
    return c


# ---------- R1 ----------
def test_compare_selects_candidate():
    c = mk({"a": 20, "b": 12})
    r = compare_prompt_tokens("a", "b", c)
    assert r == {"prompt": "b", "original_tokens": 20,
                 "candidate_tokens": 12, "saved_tokens": 8}
    assert c.calls == ["a", "b"]


def test_compare_tie_and_expansion():
    r = compare_prompt_tokens("a", "b", mk({"a": 5, "b": 5}))
    assert r["prompt"] == "a" and r["saved_tokens"] == 0
    r = compare_prompt_tokens("a", "b", mk({"a": 5, "b": 9}))
    assert r == {"prompt": "a", "original_tokens": 5,
                 "candidate_tokens": 9, "saved_tokens": 0}


def test_compare_zero_and_empty():
    r = compare_prompt_tokens("", "x", mk({"": 0, "x": 0}))
    assert r["prompt"] == "" and r["saved_tokens"] == 0


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_bad_counts(bad):
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", lambda s: bad)


def test_compare_bad_candidate_count():
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", lambda s: 1 if s == "a" else True)


def test_compare_stops_after_original_error():
    c = mk(lambda s: -1)
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", c)
    assert c.calls == ["a"]


@pytest.mark.parametrize("o,c", [(1, "a"), ("a", 1), (None, "a"), ("a", b"a")])
def test_compare_non_string(o, c):
    counter = mk(lambda s: 1)
    with pytest.raises(ValueError):
        compare_prompt_tokens(o, c, counter)
    assert counter.calls == []


def test_counter_exception_propagates():
    class Boom(Exception):
        pass

    def c(s):
        raise Boom("x")

    with pytest.raises(Boom):
        compare_prompt_tokens("a", "b", c)


def test_non_callable_counter():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", 5)


# ---------- R2 ----------
@pytest.mark.parametrize("s", ["", "aaaa", "ab", "hello world, hello!",
                               "snowman ☃ and café\n", "😀😀a"])
def test_roundtrip(s):
    assert huffman_decode(huffman_encode(s)) == s


def test_empty_packet():
    p = huffman_encode("")
    assert p == '{"bit_length":0,"codebook":{},"data":""}'


def test_single_char_packet():
    p = json.loads(huffman_encode("aaaa"))
    assert p["codebook"] == {"a": "0"}
    assert p["bit_length"] == 4
    assert base64.b64decode(p["data"]) == b"\x00"


def test_ab_packet():
    p = huffman_encode("ab")
    d = json.loads(p)
    assert d["codebook"] == {"a": "0", "b": "1"}
    assert d["bit_length"] == 2
    assert base64.b64decode(d["data"]) == bytes([0b01000000])
    assert p == json.dumps(d, ensure_ascii=True, sort_keys=True,
                           separators=(",", ":"))


def test_deterministic_and_ascii():
    s = "snowman ☃ café"
    assert huffman_encode(s) == huffman_encode(s)
    assert huffman_encode(s).isascii()


def test_tie_break_three():
    # a:1 b:1 c:2 -> merge a,b (a left) => ab:2; then ab vs c tie, lowest cp a -> ab left
    d = json.loads(huffman_encode("abcc"))
    assert d["codebook"] == {"a": "00", "b": "01", "c": "1"}


def mkpacket(codebook, data, bits):
    return json.dumps({"codebook": codebook, "data": data, "bit_length": bits})


def b64(b):
    return base64.b64encode(bytes(b)).decode()


def test_decode_accepts_noncanonical():
    p = mkpacket({"a": "0", "b": "1"}, b64([0b01000000]), 2)
    assert huffman_decode(p) == "ab"
    assert huffman_decode(" " + p + " ") == "ab"


@pytest.mark.parametrize("p", [
    "not json",
    "[]",
    '"x"',
    "{}",
    '{"codebook":{},"data":"","bit_length":0,"extra":1}',
    '{"codebook":{},"data":""}',
    '{"codebook":{},"data":"","bit_length":0,"bit_length":0}',
    '{"codebook":{},"data":"","bit_length":true}',
    '{"codebook":{},"data":"","bit_length":false}',
    '{"codebook":{},"data":"","bit_length":-1}',
    '{"codebook":{},"data":"","bit_length":0.0}',
    '{"codebook":{},"data":1,"bit_length":0}',
    '{"codebook":[],"data":"","bit_length":0}',
    '{"codebook":{"a":"0"},"data":"","bit_length":0}',
    '{"codebook":{},"data":"AA==","bit_length":0}',
    '{"codebook":{},"data":"","bit_length":1}',
])
def test_decode_malformed(p):
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_invalid_base64():
    with pytest.raises(ValueError):
        huffman_decode(mkpacket({"a": "0"}, "!!!!", 1))


def test_prefix_collision():
    with pytest.raises(ValueError):
        huffman_decode(mkpacket({"a": "0", "b": "01"}, b64([0]), 2))


def test_duplicate_codes():
    with pytest.raises(ValueError):
        huffman_decode(mkpacket({"a": "0", "b": "0"}, b64([0]), 2))


def test_bad_codes():
    for cb in ({"a": ""}, {"a": "2"}, {"ab": "0"}, {"": "0"}, {"a": 0}):
        with pytest.raises(ValueError):
            huffman_decode(mkpacket(cb, b64([0]), 1))


def test_bad_padding():
    with pytest.raises(ValueError):
        huffman_decode(mkpacket({"a": "0", "b": "1"}, b64([0b01000001]), 2))


def test_length_mismatch():
    with pytest.raises(ValueError):
        huffman_decode(mkpacket({"a": "0", "b": "1"}, b64([0, 0]), 2))
    with pytest.raises(ValueError):
        huffman_decode(mkpacket({"a": "0", "b": "1"}, b64([0]), 9))


def test_unfinished_final_code():
    with pytest.raises(ValueError):
        huffman_decode(mkpacket({"a": "00", "b": "01", "c": "1"},
                                b64([0b00000000]), 3))


def test_unknown_path():
    with pytest.raises(ValueError):
        huffman_decode(mkpacket({"a": "00", "b": "01"}, b64([0b10000000]), 2))


@pytest.mark.parametrize("p", [None, 1, b"{}"])
def test_decode_non_string(p):
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_encode_non_string():
    with pytest.raises(ValueError):
        huffman_encode(1)


# ---------- R3 ----------
def count_len(s):
    return len(s)


def test_shorten_basic():
    r = shorten_prompt("Use Python in order to parse JSON.", count_len)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["saved_tokens"] == len("Use Python in order to parse JSON.") - len(r["candidate"])
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens",
                      "saved_tokens", "candidate"}


def test_shorten_all_phrases():
    r = shorten_prompt("a due to the fact that b for the purpose of c", count_len)
    assert r["candidate"] == "a because b for c"


def test_shorten_case_and_boundary():
    assert shorten_prompt("IN ORDER TO", count_len)["candidate"] == "IN ORDER TO"
    assert shorten_prompt("in order today", count_len)["candidate"] == "in order today"
    assert shorten_prompt("xin order to", count_len)["candidate"] == "xin order to"


def test_shorten_inline_code():
    s = "run `in order to` in order to go"
    assert shorten_prompt(s, count_len)["candidate"] == "run `in order to` to go"


def test_shorten_fenced_code():
    s = "in order to\n```\nin order to\n```\nin order to"
    assert shorten_prompt(s, count_len)["candidate"] == "to\n```\nin order to\n```\nto"


def test_shorten_tilde_fence_and_unclosed():
    s = "~~~\nin order to\n~~~\nx"
    assert shorten_prompt(s, count_len)["candidate"] == s
    s = "a\n```\nin order to\nmore in order to"
    assert shorten_prompt(s, count_len)["candidate"] == s


def test_shorten_unmatched_inline():
    s = "go `in order to run"
    assert shorten_prompt(s, count_len)["candidate"] == s


def test_shorten_protected():
    s = "in order to a in order to"
    r = shorten_prompt(s, count_len, protected=("in order to",))
    assert r["candidate"] == s


def test_shorten_protected_partial_overlap():
    s = "x in order to y"
    r = shorten_prompt(s, count_len, protected=("order to y",))
    assert r["candidate"] == s


def test_shorten_preserves_whitespace_numbers():
    s = "Step 1:  in order to  do 42\n\nthen   2"
    assert shorten_prompt(s, count_len)["candidate"] == "Step 1:  to  do 42\n\nthen   2"


def test_shorten_no_change_calls_counter_twice():
    calls = []

    def c(x):
        calls.append(x)
        return 3

    r = shorten_prompt("hello", c)
    assert calls == ["hello", "hello"]
    assert r["candidate"] == "hello" and r["prompt"] == "hello"
    assert r["saved_tokens"] == 0


def test_shorten_tie_keeps_original():
    s = "Use in order to go"
    r = shorten_prompt(s, lambda x: 7)
    assert r["prompt"] == s
    assert r["candidate"] == "Use to go"
    assert r["saved_tokens"] == 0


def test_shorten_expansion_keeps_original():
    s = "Use in order to go"
    r = shorten_prompt(s, lambda x: 10 if x == s else 11)
    assert r["prompt"] == s and r["candidate"] == "Use to go"


def test_shorten_validation():
    with pytest.raises(ValueError):
        shorten_prompt(1, count_len)
    with pytest.raises(ValueError):
        shorten_prompt("a", count_len, protected=["x"])
    with pytest.raises(ValueError):
        shorten_prompt("a", count_len, protected=("",))
    with pytest.raises(ValueError):
        shorten_prompt("a", count_len, protected=(1,))
    shorten_prompt("a", count_len, protected=())


def test_shorten_bad_count():
    with pytest.raises(ValueError):
        shorten_prompt("a", lambda s: True)


def test_shorten_counter_error_propagates():
    def c(s):
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        shorten_prompt("a", c)
