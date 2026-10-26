import base64
import json
import math

import pytest

from feature import (
    compare_prompt_tokens,
    huffman_encode,
    huffman_decode,
    shorten_prompt,
)


# ---------- helpers ----------

def make_packet(codebook, bits, bit_length=None, data=None):
    if bit_length is None:
        bit_length = len(bits)
    if data is None:
        padded = bits + "0" * (-len(bits) % 8)
        raw = bytes(int(padded[i:i + 8], 2) for i in range(0, len(padded), 8))
        data = base64.b64encode(raw).decode("ascii")
    return json.dumps(
        {"codebook": codebook, "data": data, "bit_length": bit_length},
        ensure_ascii=True, sort_keys=True, separators=(",", ":"),
    )


def length_counter(s):
    return len(s)


class Recorder:
    def __init__(self, values=None):
        self.calls = []
        self.values = values

    def __call__(self, s):
        self.calls.append(s)
        if self.values is None:
            return len(s)
        return self.values[len(self.calls) - 1]


# ---------- R1 ----------

def test_compare_selects_candidate():
    rec = Recorder([20, 12])
    r = compare_prompt_tokens("orig", "cand", rec)
    assert r == {"prompt": "cand", "original_tokens": 20,
                 "candidate_tokens": 12, "saved_tokens": 8}
    assert rec.calls == ["orig", "cand"]


def test_compare_tie_retains_original():
    r = compare_prompt_tokens("orig", "other", Recorder([5, 5]))
    assert r == {"prompt": "orig", "original_tokens": 5,
                 "candidate_tokens": 5, "saved_tokens": 0}


def test_compare_expansion_retains_original():
    r = compare_prompt_tokens("orig", "other", Recorder([5, 9]))
    assert r["prompt"] == "orig"
    assert r["saved_tokens"] == 0
    assert r["candidate_tokens"] == 9
    assert r["original_tokens"] == 5


def test_compare_zero_counts_valid():
    r = compare_prompt_tokens("", "", Recorder([0, 0]))
    assert r == {"prompt": "", "original_tokens": 0,
                 "candidate_tokens": 0, "saved_tokens": 0}
    r = compare_prompt_tokens("abc", "", Recorder([3, 0]))
    assert r["prompt"] == "" and r["saved_tokens"] == 3


def test_compare_exact_keys():
    r = compare_prompt_tokens("a", "b", Recorder([1, 1]))
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens", "saved_tokens"}


@pytest.mark.parametrize("orig,cand", [(1, "a"), ("a", 1), (None, "a"), ("a", None), (b"a", "a")])
def test_compare_non_string_raises_before_counter(orig, cand):
    rec = Recorder([1, 1])
    with pytest.raises(ValueError):
        compare_prompt_tokens(orig, cand, rec)
    assert rec.calls == []


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_invalid_original_count_stops(bad):
    calls = []

    def counter(s):
        calls.append(s)
        return bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", counter)
    assert calls == ["a"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5])
def test_compare_invalid_candidate_count(bad):
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", Recorder([3, bad]))


def test_compare_counter_exception_propagates():
    class Boom(Exception):
        pass

    err = Boom("x")
    calls = []

    def counter(s):
        calls.append(s)
        raise err

    with pytest.raises(Boom) as ei:
        compare_prompt_tokens("a", "b", counter)
    assert ei.value is err
    assert calls == ["a"]


def test_compare_candidate_counter_exception_propagates():
    n = []

    def counter(s):
        n.append(s)
        if len(n) == 2:
            raise KeyError("k")
        return 3

    with pytest.raises(KeyError):
        compare_prompt_tokens("a", "b", counter)
    assert len(n) == 2


def test_compare_non_callable_counter():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", None)


# ---------- R2 encode ----------

def test_encode_empty():
    assert huffman_encode("") == '{"bit_length":0,"codebook":{},"data":""}'
    assert huffman_decode(huffman_encode("")) == ""


def test_encode_single_char():
    p = huffman_encode("aaaa")
    assert p == '{"bit_length":4,"codebook":{"a":"0"},"data":"AA=="}'
    assert huffman_decode(p) == "aaaa"


def test_encode_two_chars():
    p = huffman_encode("ab")
    assert p == '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'
    assert huffman_decode(p) == "ab"


def test_encode_tie_breaking_codes():
    p = huffman_encode("aabbc")
    d = json.loads(p)
    assert d["codebook"] == {"b": "0", "c": "10", "a": "11"}
    assert d["bit_length"] == 8
    assert base64.b64decode(d["data"]) == bytes([0b11110010])
    assert p == json.dumps(d, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    assert huffman_decode(p) == "aabbc"


def test_encode_unicode_roundtrip_and_ascii():
    s = "snowman ☃ and café\n"
    p = huffman_encode(s)
    assert p.isascii()
    assert huffman_decode(p) == s
    d = json.loads(p)
    assert set(d) == {"codebook", "data", "bit_length"}
    assert set(d["codebook"]) == set(s)
    assert d["bit_length"] == sum(len(d["codebook"][c]) for c in s)
    assert len(base64.b64decode(d["data"])) == math.ceil(d["bit_length"] / 8)


def test_encode_deterministic():
    s = "the quick brown fox jumps over the lazy dog"
    assert huffman_encode(s) == huffman_encode(s)


def test_encode_roundtrip_various():
    for s in ["a", "abc", "hello world " * 10, "\u00e9\u2603\U0001F600x", "aaabbbccc", "line1\nline2\n\n"]:
        assert huffman_decode(huffman_encode(s)) == s


def test_encode_prefix_free():
    d = json.loads(huffman_encode("abracadabra alakazam"))
    codes = list(d["codebook"].values())
    assert len(set(codes)) == len(codes)
    for a in codes:
        assert a
        for b in codes:
            if a is not b:
                assert not b.startswith(a) or a == b


def test_encode_non_string():
    with pytest.raises(ValueError):
        huffman_encode(5)


# ---------- R2 decode ----------

def test_decode_non_string():
    for bad in [None, 5, b"{}", {}]:
        with pytest.raises(ValueError):
            huffman_decode(bad)


def test_decode_non_canonical_formatting_ok():
    p = ' { "data" : "QA==", "codebook" : {"b":"1","a":"0"}, "bit_length": 2 } '
    assert huffman_decode(p) == "ab"


def test_decode_valid_custom_codebook():
    cb = {"x": "0", "y": "10", "z": "11"}
    assert huffman_decode(make_packet(cb, "0" + "10" + "11" + "0")) == "xyzx"


@pytest.mark.parametrize("p", ["", "not json", "{", "[]", "null", '"s"', "5"])
def test_decode_malformed_or_non_object(p):
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_duplicate_keys():
    p = '{"bit_length":2,"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'
    with pytest.raises(ValueError):
        huffman_decode(p)
    p = '{"bit_length":2,"codebook":{"a":"0","a":"1"},"data":"QA=="}'
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_missing_fields():
    for missing in ["codebook", "data", "bit_length"]:
        d = {"codebook": {"a": "0", "b": "1"}, "data": "QA==", "bit_length": 2}
        del d[missing]
        with pytest.raises(ValueError):
            huffman_decode(json.dumps(d))


def test_decode_extra_field():
    d = {"codebook": {"a": "0", "b": "1"}, "data": "QA==", "bit_length": 2, "extra": 1}
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(d))


@pytest.mark.parametrize("d", [
    {"codebook": [], "data": "QA==", "bit_length": 2},
    {"codebook": {"a": "0", "b": "1"}, "data": 5, "bit_length": 2},
    {"codebook": {"a": "0", "b": "1"}, "data": "QA==", "bit_length": "2"},
    {"codebook": {"a": "0", "b": "1"}, "data": "QA==", "bit_length": 2.0},
    {"codebook": {"a": "0", "b": "1"}, "data": "QA==", "bit_length": True},
    {"codebook": {"a": "0", "b": "1"}, "data": "QA==", "bit_length": -2},
    {"codebook": {"a": 0, "b": 1}, "data": "QA==", "bit_length": 2},
    {"codebook": {"a": "", "b": "1"}, "data": "QA==", "bit_length": 2},
    {"codebook": {"a": "0", "b": "12"}, "data": "QA==", "bit_length": 2},
    {"codebook": {"ab": "0", "b": "1"}, "data": "QA==", "bit_length": 2},
    {"codebook": {"": "0", "b": "1"}, "data": "QA==", "bit_length": 2},
])
def test_decode_wrong_types_and_values(d):
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(d))


def test_decode_bool_bit_length_zero():
    d = {"codebook": {}, "data": "", "bit_length": False}
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(d))


def test_decode_invalid_base64():
    for data in ["!!!!", "QA=", "Q", "QA==QA=="]:
        d = {"codebook": {"a": "0", "b": "1"}, "data": data, "bit_length": 2}
        with pytest.raises(ValueError):
            huffman_decode(json.dumps(d))


def test_decode_length_mismatch():
    # two bytes of data but bit_length 2
    data = base64.b64encode(b"\x40\x00").decode()
    with pytest.raises(ValueError):
        huffman_decode(make_packet({"a": "0", "b": "1"}, "01", data=data))
    # bit_length needs 2 bytes but data has one
    with pytest.raises(ValueError):
        huffman_decode(make_packet({"a": "0", "b": "1"}, "01", bit_length=9))


def test_decode_nonzero_padding():
    data = base64.b64encode(bytes([0b01000001])).decode()
    with pytest.raises(ValueError):
        huffman_decode(make_packet({"a": "0", "b": "1"}, "01", data=data))


def test_decode_prefix_collision():
    with pytest.raises(ValueError):
        huffman_decode(make_packet({"a": "0", "b": "01"}, "001"))
    with pytest.raises(ValueError):
        huffman_decode(make_packet({"a": "0", "b": "1", "c": "10"}, "01"))


def test_decode_duplicate_codes():
    with pytest.raises(ValueError):
        huffman_decode(make_packet({"a": "0", "b": "0"}, "00"))


def test_decode_unknown_path():
    with pytest.raises(ValueError):
        huffman_decode(make_packet({"a": "00", "b": "01"}, "1"))


def test_decode_unfinished_final_code():
    with pytest.raises(ValueError):
        huffman_decode(make_packet({"a": "00", "b": "01"}, "000"))


def test_decode_zero_length_requirements():
    with pytest.raises(ValueError):
        huffman_decode(make_packet({"a": "0"}, "", bit_length=0, data=""))
    with pytest.raises(ValueError):
        huffman_decode(make_packet({}, "", bit_length=0, data="AA=="))


def test_decode_positive_length_requires_codebook():
    with pytest.raises(ValueError):
        huffman_decode(make_packet({}, "", bit_length=1, data="AA=="))


# ---------- R3 ----------

def test_shorten_basic():
    r = shorten_prompt("Use Python in order to parse JSON.", length_counter)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["original_tokens"] == len("Use Python in order to parse JSON.")
    assert r["candidate_tokens"] == len("Use Python to parse JSON.")
    assert r["saved_tokens"] == 9
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens", "saved_tokens", "candidate"}


def test_shorten_all_phrases():
    p = "A in order to B, due to the fact that C, for the purpose of D."
    r = shorten_prompt(p, length_counter)
    assert r["candidate"] == "A to B, because C, for D."


def test_shorten_counter_calls():
    rec = Recorder()
    shorten_prompt("x in order to y", rec)
    assert rec.calls == ["x in order to y", "x to y"]


def test_shorten_case_sensitive():
    p = "IN ORDER TO win. In order to lose."
    r = shorten_prompt(p, length_counter)
    assert r["candidate"] == p.replace("In order to", "In order to")
    assert "IN ORDER TO" in r["candidate"]


def test_shorten_word_boundary():
    p = "do it in order today"
    r = shorten_prompt(p, length_counter)
    assert r["candidate"] == p
    p2 = "xin order to y"
    assert shorten_prompt(p2, length_counter)["candidate"] == p2


def test_shorten_no_replacements_calls_counter_twice_and_retains():
    rec = Recorder()
    p = "Nothing to change 42."
    r = shorten_prompt(p, rec)
    assert rec.calls == [p, p]
    assert r["candidate"] == p
    assert r["prompt"] == p
    assert r["saved_tokens"] == 0


def test_shorten_fenced_code_protected():
    p = "in order to a\n```\nin order to b\n```\nin order to c"
    r = shorten_prompt(p, length_counter)
    assert r["candidate"] == "to a\n```\nin order to b\n```\nto c"


def test_shorten_tilde_fence_and_indent():
    p = "  ~~~py\nin order to b\n~~~  \nin order to c"
    r = shorten_prompt(p, length_counter)
    assert r["candidate"] == "  ~~~py\nin order to b\n~~~  \nto c"


def test_shorten_fence_close_needs_length():
    p = "````\nin order to b\n```\nin order to c\n````\nin order to d"
    r = shorten_prompt(p, length_counter)
    assert r["candidate"] == "````\nin order to b\n```\nin order to c\n````\nto d"


def test_shorten_unclosed_fence():
    p = "in order to a\n```\nin order to b\nin order to c"
    r = shorten_prompt(p, length_counter)
    assert r["candidate"] == "to a\n```\nin order to b\nin order to c"


def test_shorten_inline_code():
    p = "run `in order to` in order to go"
    r = shorten_prompt(p, length_counter)
    assert r["candidate"] == "run `in order to` to go"


def test_shorten_inline_double_backticks():
    p = "x ``a ` in order to`` in order to y"
    r = shorten_prompt(p, length_counter)
    assert r["candidate"] == "x ``a ` in order to`` to y"


def test_shorten_unmatched_inline_run():
    p = "in order to a ` in order to b"
    r = shorten_prompt(p, length_counter)
    assert r["candidate"] == "to a ` in order to b"


def test_shorten_caller_protected():
    p = "in order to a and in order to b"
    r = shorten_prompt(p, length_counter, protected=("in order to",))
    assert r["candidate"] == p
    assert r["prompt"] == p


def test_shorten_protected_partial_overlap():
    p = "go in order to win in order to"
    r = shorten_prompt(p, length_counter, protected=("order to win",))
    assert r["candidate"] == p


def test_shorten_protected_other_text_only():
    p = "keep SECRET here in order to go"
    r = shorten_prompt(p, length_counter, protected=("SECRET",))
    assert r["candidate"] == "keep SECRET here to go"


def test_shorten_protected_overlapping_matches():
    p = "in order to x in order to"
    r = shorten_prompt(p, length_counter, protected=("in order", "order to x"))
    assert r["candidate"] == "in order to x to"


def test_shorten_preserves_numbers_whitespace_order():
    p = "Step 1:  in order to  go\n\tStep 2:   due to the fact that 3.14 > 2\n"
    r = shorten_prompt(p, length_counter)
    assert r["candidate"] == "Step 1:  to  go\n\tStep 2:   because 3.14 > 2\n"


def test_shorten_tie_returns_original_keeps_candidate():
    p = "a in order to b"
    r = shorten_prompt(p, lambda s: 7)
    assert r["prompt"] == p
    assert r["candidate"] == "a to b"
    assert r["saved_tokens"] == 0
    assert r["original_tokens"] == 7 and r["candidate_tokens"] == 7


def test_shorten_expansion_returns_original():
    p = "a in order to b"
    r = shorten_prompt(p, Recorder([5, 9]))
    assert r["prompt"] == p
    assert r["candidate"] == "a to b"
    assert r["saved_tokens"] == 0


def test_shorten_empty_prompt():
    r = shorten_prompt("", length_counter)
    assert r["prompt"] == "" and r["candidate"] == ""


def test_shorten_invalid_prompt():
    rec = Recorder()
    with pytest.raises(ValueError):
        shorten_prompt(5, rec)
    assert rec.calls == []


@pytest.mark.parametrize("prot", [["a"], "a", None, ("a", 1), ("",), ("a", ""), {"a"}])
def test_shorten_invalid_protected(prot):
    rec = Recorder()
    with pytest.raises(ValueError):
        shorten_prompt("hello", rec, prot)
    assert rec.calls == []


def test_shorten_empty_protected_tuple_ok():
    assert shorten_prompt("hi", length_counter, ())["prompt"] == "hi"


@pytest.mark.parametrize("bad", [True, -1, 1.5])
def test_shorten_counter_validation(bad):
    with pytest.raises(ValueError):
        shorten_prompt("a in order to b", lambda s: bad)


def test_shorten_counter_exception_propagates():
    class Boom(Exception):
        pass

    def counter(s):
        raise Boom()

    with pytest.raises(Boom):
        shorten_prompt("a", counter)


def test_shorten_non_callable_counter():
    with pytest.raises(TypeError):
        shorten_prompt("a in order to b", None)


def test_shorten_with_huffman_packet_overhead_comparison():
    p = "aaaaaaaaaaaaaaaaaaaa"
    packet = huffman_encode(p)
    r = compare_prompt_tokens(p, packet, length_counter)
    assert r["prompt"] == p
    assert r["saved_tokens"] == 0
