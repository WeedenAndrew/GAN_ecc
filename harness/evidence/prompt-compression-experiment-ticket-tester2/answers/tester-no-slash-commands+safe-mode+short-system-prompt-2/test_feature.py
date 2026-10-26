import base64
import json
import pytest

from feature import (
    compare_prompt_tokens,
    huffman_encode,
    huffman_decode,
    shorten_prompt,
)


def counter_map(d):
    calls = []

    def c(s):
        calls.append(s)
        return d[s]

    c.calls = calls
    return c


# ---------- R1 ----------
def test_compare_selects_candidate():
    c = counter_map({"orig": 20, "cand": 12})
    r = compare_prompt_tokens("orig", "cand", c)
    assert r == {"prompt": "cand", "original_tokens": 20,
                 "candidate_tokens": 12, "saved_tokens": 8}
    assert c.calls == ["orig", "cand"]


def test_compare_tie_retains_original():
    c = counter_map({"a": 5, "b": 5})
    r = compare_prompt_tokens("a", "b", c)
    assert r["prompt"] == "a" and r["saved_tokens"] == 0


def test_compare_expansion_retains_original():
    c = counter_map({"a": 5, "b": 9})
    r = compare_prompt_tokens("a", "b", c)
    assert r == {"prompt": "a", "original_tokens": 5,
                 "candidate_tokens": 9, "saved_tokens": 0}


def test_compare_zero_counts_valid():
    r = compare_prompt_tokens("", "", lambda s: 0)
    assert r["prompt"] == "" and r["saved_tokens"] == 0


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_invalid_original_count(bad):
    calls = []

    def c(s):
        calls.append(s)
        return bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", c)
    assert calls == ["a"]


@pytest.mark.parametrize("bad", [True, -1, 1.5])
def test_compare_invalid_candidate_count(bad):
    def c(s):
        return 3 if s == "a" else bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", c)


@pytest.mark.parametrize("o,c", [(1, "a"), ("a", 1), (None, "a"), ("a", b"x")])
def test_compare_non_string(o, c):
    calls = []

    def f(s):
        calls.append(s)
        return 1

    with pytest.raises(ValueError):
        compare_prompt_tokens(o, c, f)
    assert calls == []


def test_compare_counter_exception_propagates():
    class Boom(Exception):
        pass

    calls = []

    def c(s):
        calls.append(s)
        raise Boom("x")

    with pytest.raises(Boom):
        compare_prompt_tokens("a", "b", c)
    assert calls == ["a"]


def test_compare_non_callable():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", None)


# ---------- R2 ----------
def test_huffman_empty():
    p = huffman_encode("")
    assert json.loads(p) == {"codebook": {}, "data": "", "bit_length": 0}
    assert p == '{"bit_length":0,"codebook":{},"data":""}'
    assert huffman_decode(p) == ""


def test_huffman_single_char():
    p = huffman_encode("aaaa")
    d = json.loads(p)
    assert d["codebook"] == {"a": "0"}
    assert d["bit_length"] == 4
    assert base64.b64decode(d["data"]) == b"\x00"
    assert huffman_decode(p) == "aaaa"


def test_huffman_ab():
    p = huffman_encode("ab")
    d = json.loads(p)
    assert d["codebook"] == {"a": "0", "b": "1"}
    assert d["bit_length"] == 2
    assert base64.b64decode(d["data"]) == bytes([0b01000000])
    assert p == '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'
    assert huffman_decode(p) == "ab"


def test_huffman_tiebreak_structure():
    # a:1 b:1 c:2 -> merge a,b (a left) -> node(2, min 'a'); tie with c(min 'c'): 'a' node first
    d = json.loads(huffman_encode("abcc"))
    assert d["codebook"] == {"a": "00", "b": "01", "c": "1"}


@pytest.mark.parametrize("s", [
    "snowman ☃ and café\n",
    "hello world, this is a test prompt",
    "😀😀x",
    "a" * 100 + "b" * 7 + "c",
    "x",
])
def test_huffman_roundtrip(s):
    p = huffman_encode(s)
    assert huffman_decode(p) == s
    assert huffman_encode(s) == p
    assert p.isascii()
    assert p == json.dumps(json.loads(p), ensure_ascii=True, sort_keys=True,
                           separators=(",", ":"))


def pkt(codebook, data, bits):
    return json.dumps({"codebook": codebook, "data": data, "bit_length": bits})


def b64(b):
    return base64.b64encode(b).decode()


def test_decode_noncanonical_ok():
    p = '{ "data": "QA==", "bit_length": 2, "codebook": {"a": "0", "b": "1"} }'
    assert huffman_decode(p) == "ab"


@pytest.mark.parametrize("bad", [
    5, None, b"x", [],
])
def test_decode_non_string(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


@pytest.mark.parametrize("p", [
    "not json",
    "",
    "[]",
    "5",
    '"x"',
    '{"codebook":{},"data":"","bit_length":0,"extra":1}',
    '{"codebook":{},"data":""}',
    '{"codebook":{},"data":"","bit_length":0,"bit_length":0}',
    '{"codebook":[],"data":"","bit_length":0}',
    '{"codebook":{},"data":5,"bit_length":0}',
    '{"codebook":{},"data":"","bit_length":false}',
    '{"codebook":{},"data":"","bit_length":0.0}',
    '{"codebook":{},"data":"","bit_length":-1}',
    '{"codebook":{},"data":"QA==","bit_length":0}',
    '{"codebook":{"a":"0"},"data":"","bit_length":0}',
    '{"codebook":{},"data":"QA==","bit_length":2}',
])
def test_decode_malformed_json_and_fields(p):
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_invalid_base64():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0", "b": "1"}, "!!!!", 2))


def test_decode_prefix_collision():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0", "b": "01"}, b64(b"\x00"), 2))


def test_decode_duplicate_codes():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0", "b": "0"}, b64(b"\x00"), 1))


def test_decode_bad_padding():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0", "b": "1"}, b64(bytes([0b01000001])), 2))


def test_decode_length_mismatch():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0", "b": "1"}, b64(b"\x00\x00"), 2))
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0", "b": "1"}, b64(b"\x00"), 9))


def test_decode_unfinished_code():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "00", "b": "01", "c": "1"}, b64(bytes([0b00000000])), 1))


def test_decode_unknown_path():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "00", "b": "01"}, b64(bytes([0b10000000])), 2))


@pytest.mark.parametrize("cb", [
    {"ab": "0"}, {"": "0"}, {"a": ""}, {"a": "2"}, {"a": 0}, {"a": "0 "},
])
def test_decode_bad_codebook_entries(cb):
    with pytest.raises(ValueError):
        huffman_decode(pkt(cb, b64(b"\x00"), 1))


def test_decode_positive_bits_empty_codebook():
    with pytest.raises(ValueError):
        huffman_decode(pkt({}, b64(b"\x00"), 1))


# ---------- R3 ----------
def wc(s):
    return len(s)


def test_shorten_basic():
    r = shorten_prompt("Use Python in order to parse JSON.", wc)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["original_tokens"] == 34
    assert r["candidate_tokens"] == 25
    assert r["saved_tokens"] == 9
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens",
                      "saved_tokens", "candidate"}


def test_shorten_all_phrases():
    r = shorten_prompt("A due to the fact that B for the purpose of C in order to D", wc)
    assert r["candidate"] == "A because B for C to D"


def test_shorten_case_sensitive():
    s = "IN ORDER TO win"
    assert shorten_prompt(s, wc)["candidate"] == s
    s = "In order to win"
    assert shorten_prompt(s, wc)["candidate"] == s


def test_shorten_boundary():
    s = "in order today"
    assert shorten_prompt(s, wc)["candidate"] == s
    s = "xin order to y"
    assert shorten_prompt(s, wc)["candidate"] == s


def test_shorten_inline_code():
    s = "Run `in order to` and in order to go"
    assert shorten_prompt(s, wc)["candidate"] == "Run `in order to` and to go"


def test_shorten_double_backtick_inline():
    s = "x ``a ` in order to`` in order to y"
    assert shorten_prompt(s, wc)["candidate"] == "x ``a ` in order to`` to y"


def test_shorten_unmatched_inline():
    s = "go in order to `rest in order to"
    assert shorten_prompt(s, wc)["candidate"] == "go to `rest in order to"


def test_shorten_fenced():
    s = "in order to a\n```\nin order to b\n```\nin order to c"
    assert shorten_prompt(s, wc)["candidate"] == "to a\n```\nin order to b\n```\nto c"


def test_shorten_tilde_fence_and_unclosed():
    s = "~~~\nin order to b\n~~~\nin order to c\n```\nin order to d"
    assert shorten_prompt(s, wc)["candidate"] == \
        "~~~\nin order to b\n~~~\nto c\n```\nin order to d"


def test_shorten_fence_not_closed_by_other_char():
    s = "```\nin order to b\n~~~\nin order to c"
    assert shorten_prompt(s, wc)["candidate"] == s


def test_shorten_protected():
    s = "in order to a and in order to b"
    r = shorten_prompt(s, wc, protected=("in order to",))
    assert r["candidate"] == s
    assert r["prompt"] == s and r["saved_tokens"] == 0


def test_shorten_partial_overlap_protected():
    s = "do in order to x"
    r = shorten_prompt(s, wc, protected=("order to x",))
    assert r["candidate"] == s


def test_shorten_overlapping_protected_matches():
    s = "aaa in order to b"
    r = shorten_prompt(s, wc, protected=("aa", "r to"))
    assert r["candidate"] == s


def test_shorten_preserves_whitespace_numbers():
    s = "Step 1:  in order to  do 42\n\n  x"
    assert shorten_prompt(s, wc)["candidate"] == "Step 1:  to  do 42\n\n  x"


def test_shorten_tie_retains_original_keeps_candidate():
    r = shorten_prompt("in order to x", lambda s: 5)
    assert r["prompt"] == "in order to x"
    assert r["candidate"] == "to x"
    assert r["saved_tokens"] == 0


def test_shorten_expansion_retains_original():
    r = shorten_prompt("in order to x", lambda s: 1 if s.startswith("in") else 9)
    assert r["prompt"] == "in order to x"
    assert r["candidate"] == "to x"
    assert r["candidate_tokens"] == 9


def test_shorten_no_replacements_calls_counter_twice():
    calls = []

    def c(s):
        calls.append(s)
        return 3

    r = shorten_prompt("nothing here", c)
    assert calls == ["nothing here", "nothing here"]
    assert r["candidate"] == "nothing here"
    assert r["prompt"] == "nothing here"


@pytest.mark.parametrize("prot", [["a"], "a", ("a", 1), ("",), None])
def test_shorten_invalid_protected(prot):
    calls = []

    def c(s):
        calls.append(s)
        return 1

    with pytest.raises(ValueError):
        shorten_prompt("x", c, protected=prot)
    assert calls == []


def test_shorten_invalid_prompt():
    with pytest.raises(ValueError):
        shorten_prompt(5, wc)


def test_shorten_counter_validation_and_propagation():
    with pytest.raises(ValueError):
        shorten_prompt("in order to x", lambda s: True)

    def boom(s):
        raise RuntimeError("no")

    with pytest.raises(RuntimeError):
        shorten_prompt("x", boom)


def test_shorten_does_not_mutate_and_stateless():
    p = ("in order to x",)
    a = shorten_prompt("in order to x", wc, p)
    b = shorten_prompt("in order to x", wc, p)
    assert a == b and p == ("in order to x",)
