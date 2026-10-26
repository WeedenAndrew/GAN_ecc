import base64
import json

import pytest

from feature import (
    compare_prompt_tokens,
    huffman_decode,
    huffman_encode,
    shorten_prompt,
)


def make_counter(mapping=None, default=None):
    calls = []

    def counter(s):
        calls.append(s)
        if mapping is not None and s in mapping:
            return mapping[s]
        if default is not None:
            return default
        return len(s)

    counter.calls = calls
    return counter


def packet(codebook, bits, bit_length=None, data=None):
    if data is None:
        padded = bits + "0" * (-len(bits) % 8)
        raw = bytes(int(padded[i:i + 8], 2) for i in range(0, len(padded), 8))
        data = base64.b64encode(raw).decode("ascii")
    if bit_length is None:
        bit_length = len(bits)
    return json.dumps(
        {"codebook": codebook, "data": data, "bit_length": bit_length},
        ensure_ascii=True, sort_keys=True, separators=(",", ":"),
    )


# ---------- R1 ----------

def test_compare_selects_candidate():
    c = make_counter({"orig": 20, "cand": 12})
    r = compare_prompt_tokens("orig", "cand", c)
    assert r == {"prompt": "cand", "original_tokens": 20,
                 "candidate_tokens": 12, "saved_tokens": 8}
    assert c.calls == ["orig", "cand"]


def test_compare_tie_retains_original():
    c = make_counter({"a": 5, "b": 5})
    r = compare_prompt_tokens("a", "b", c)
    assert r == {"prompt": "a", "original_tokens": 5,
                 "candidate_tokens": 5, "saved_tokens": 0}


def test_compare_expansion_retains_original():
    c = make_counter({"a": 5, "b": 9})
    r = compare_prompt_tokens("a", "b", c)
    assert r["prompt"] == "a"
    assert r["saved_tokens"] == 0
    assert r["candidate_tokens"] == 9


def test_compare_zero_counts_valid():
    c = make_counter(default=0)
    r = compare_prompt_tokens("", "", c)
    assert r == {"prompt": "", "original_tokens": 0,
                 "candidate_tokens": 0, "saved_tokens": 0}
    c2 = make_counter({"x": 3, "": 0})
    r = compare_prompt_tokens("x", "", c2)
    assert r["prompt"] == "" and r["saved_tokens"] == 3


@pytest.mark.parametrize("orig,cand", [(1, "a"), ("a", 1), (None, "a"), ("a", None), (b"a", "a"), ("a", b"a")])
def test_compare_non_string(orig, cand):
    c = make_counter(default=1)
    with pytest.raises(ValueError):
        compare_prompt_tokens(orig, cand, c)
    assert c.calls == []


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_bad_original_count_stops(bad):
    calls = []

    def counter(s):
        calls.append(s)
        return bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", counter)
    assert calls == ["a"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_bad_candidate_count(bad):
    calls = []

    def counter(s):
        calls.append(s)
        return 4 if s == "a" else bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", counter)
    assert calls == ["a", "b"]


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
    def counter(s):
        if s == "b":
            raise KeyError("k")
        return 1

    with pytest.raises(KeyError):
        compare_prompt_tokens("a", "b", counter)


def test_compare_non_callable_counter():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", 5)


# ---------- R2 ----------

def test_encode_empty():
    p = huffman_encode("")
    assert p == '{"bit_length":0,"codebook":{},"data":""}'
    assert huffman_decode(p) == ""


def test_encode_single_char():
    p = huffman_encode("aaaa")
    assert p == '{"bit_length":4,"codebook":{"a":"0"},"data":"AA=="}'
    assert huffman_decode(p) == "aaaa"


def test_encode_ab():
    p = huffman_encode("ab")
    assert p == '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'
    assert huffman_decode(p) == "ab"


def test_encode_tiebreak_codes():
    p = json.loads(huffman_encode("aabbc"))
    assert p["codebook"] == {"b": "0", "c": "10", "a": "11"}
    assert p["bit_length"] == 2 * 2 + 2 * 1 + 2
    assert huffman_decode(huffman_encode("aabbc")) == "aabbc"


def test_encode_fields_and_format():
    p = huffman_encode("hello world")
    d = json.loads(p)
    assert set(d) == {"codebook", "data", "bit_length"}
    assert p == json.dumps(d, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    raw = base64.b64decode(d["data"], validate=True)
    assert len(raw) == (d["bit_length"] + 7) // 8
    for k, v in d["codebook"].items():
        assert len(k) == 1 and v and set(v) <= {"0", "1"}


def test_unicode_roundtrip_and_ascii():
    s = "snowman ☃ and café\n"
    p = huffman_encode(s)
    assert p.isascii()
    assert huffman_decode(p) == s


def test_astral_roundtrip():
    s = "a😀b😀😀"
    assert huffman_decode(huffman_encode(s)) == s


@pytest.mark.parametrize("s", ["", "a", "abracadabra", "The quick brown fox.\n\tTab", "x" * 1000, "ééé☃☃a"])
def test_roundtrip(s):
    assert huffman_decode(huffman_encode(s)) == s


def test_encode_deterministic():
    s = "some prompt with repeated words words words"
    assert huffman_encode(s) == huffman_encode(s)


def test_encode_non_string():
    with pytest.raises(ValueError):
        huffman_encode(5)


def test_decode_non_string():
    with pytest.raises(ValueError):
        huffman_decode(5)
    with pytest.raises(ValueError):
        huffman_decode(None)


def test_decode_accepts_noncanonical_json():
    p = ' { "data" : "QA==", "bit_length": 2, "codebook": {"b":"1","a":"0"} } '
    assert huffman_decode(p) == "ab"


def test_decode_accepts_noncanonical_valid_codebook():
    # a=1, b=0 is a valid prefix-free codebook
    p = packet({"a": "1", "b": "0"}, "10")
    assert huffman_decode(p) == "ab"


@pytest.mark.parametrize("p", [
    "", "not json", "{", "[]", "null", '"str"', "5",
    '{"codebook":{},"data":"","bit_length":0,"extra":1}',
    '{"codebook":{},"data":""}',
    '{"data":"","bit_length":0}',
    '{"codebook":[],"data":"","bit_length":0}',
    '{"codebook":{},"data":5,"bit_length":0}',
    '{"codebook":{},"data":"","bit_length":"0"}',
    '{"codebook":{},"data":"","bit_length":0.0}',
    '{"codebook":{},"data":"","bit_length":false}',
    '{"codebook":{"a":"0"},"data":"AA==","bit_length":true}',
    '{"codebook":{"a":"0"},"data":"AA==","bit_length":-1}',
    '{"codebook":{},"data":"","bit_length":0,"bit_length":0}',
    '{"codebook":{"a":"0","a":"0"},"data":"AA==","bit_length":1}',
])
def test_decode_malformed(p):
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_invalid_base64():
    p = '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"Q"}'
    with pytest.raises(ValueError):
        huffman_decode(p)
    p = '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"!!!!"}'
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_prefix_collision():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "01"}, "01"))


def test_decode_duplicate_codes():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "0"}, "00"))


def test_decode_bad_codebook_entries():
    for cb in [{"ab": "0"}, {"": "0"}, {"a": ""}, {"a": "2"}, {"a": 0}, {"a": "0b"}]:
        with pytest.raises(ValueError):
            huffman_decode(packet(cb, "0", bit_length=1, data="AA=="))


def test_decode_bad_padding():
    # bits "01" but padding bit set
    data = base64.b64encode(bytes([0b01000001])).decode()
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "1"}, "", bit_length=2, data=data))


def test_decode_length_mismatch():
    data = base64.b64encode(bytes([0x40, 0x00])).decode()
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "1"}, "", bit_length=2, data=data))
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "1"}, "", bit_length=9, data="QA=="))


def test_decode_unfinished_final_code():
    # codes a=0, b=10, c=11; bits "01" ends mid-code
    cb = {"a": "0", "b": "10", "c": "11"}
    with pytest.raises(ValueError):
        huffman_decode(packet(cb, "01"))


def test_decode_unknown_path():
    # incomplete codebook: a=0, b=10; bits "11" has no match
    cb = {"a": "0", "b": "10"}
    with pytest.raises(ValueError):
        huffman_decode(packet(cb, "11"))


def test_decode_zero_bits_requirements():
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":0,"codebook":{"a":"0"},"data":""}')
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":0,"codebook":{},"data":"AA=="}')


def test_decode_positive_bits_need_codebook():
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":1,"codebook":{},"data":"AA=="}')


# ---------- R3 ----------

def test_shorten_basic():
    r = shorten_prompt("Use Python in order to parse JSON.", len)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["original_tokens"] == len("Use Python in order to parse JSON.")
    assert r["candidate_tokens"] == len("Use Python to parse JSON.")
    assert r["saved_tokens"] == 9
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens",
                      "saved_tokens", "candidate"}


def test_shorten_all_phrases():
    s = "A in order to B, due to the fact that C, for the purpose of D."
    r = shorten_prompt(s, len)
    assert r["candidate"] == "A to B, because C, for D."


def test_shorten_multiple_and_whitespace():
    s = "in order to  x\n\tin order to y 42  "
    r = shorten_prompt(s, len)
    assert r["candidate"] == "to  x\n\tto y 42  "


def test_shorten_case_sensitive():
    s = "IN ORDER TO win. In order to win."
    r = shorten_prompt(s, len)
    assert r["candidate"] == s


def test_shorten_word_boundary():
    for s in ["in order today", "xin order to", "in order tomorrow", "in order to_x"]:
        assert shorten_prompt(s, len)["candidate"] == s


def test_shorten_boundary_with_punctuation():
    assert shorten_prompt("(in order to) go", len)["candidate"] == "(to) go"


def test_shorten_inline_code():
    s = "Keep `in order to` here but in order to change."
    assert shorten_prompt(s, len)["candidate"] == "Keep `in order to` here but to change."


def test_shorten_double_backtick_inline():
    s = "x ``a ` in order to`` y in order to z"
    assert shorten_prompt(s, len)["candidate"] == "x ``a ` in order to`` y to z"


def test_shorten_fenced_code():
    s = "in order to a\n```\nin order to b\n```\nin order to c"
    assert shorten_prompt(s, len)["candidate"] == "to a\n```\nin order to b\n```\nto c"


def test_shorten_tilde_fence_and_longer_close():
    s = "~~~py\nin order to b\n~~~~\nin order to c"
    assert shorten_prompt(s, len)["candidate"] == "~~~py\nin order to b\n~~~~\nto c"


def test_shorten_fence_not_closed_by_other_char():
    s = "```\nin order to b\n~~~\nin order to c\n```\nin order to d"
    assert shorten_prompt(s, len)["candidate"] == "```\nin order to b\n~~~\nin order to c\n```\nto d"


def test_shorten_unclosed_fence():
    s = "in order to a\n```\nin order to b\nin order to c"
    assert shorten_prompt(s, len)["candidate"] == "to a\n```\nin order to b\nin order to c"


def test_shorten_unmatched_inline_run():
    s = "in order to a `in order to b"
    assert shorten_prompt(s, len)["candidate"] == "to a `in order to b"


def test_shorten_fence_indent_up_to_three():
    s = "   ```\nin order to b\n   ```\nin order to c"
    assert shorten_prompt(s, len)["candidate"] == "   ```\nin order to b\n   ```\nto c"


def test_shorten_protected_string():
    s = "in order to a. Say 'in order to' then in order to b."
    r = shorten_prompt(s, len, protected=("in order to",))
    assert r["candidate"] == s
    assert r["prompt"] == s
    assert r["saved_tokens"] == 0


def test_shorten_protected_partial_overlap():
    s = "do it in order to win"
    r = shorten_prompt(s, len, protected=("order to win",))
    assert r["candidate"] == s
    r = shorten_prompt(s, len, protected=("it in",))
    assert r["candidate"] == s


def test_shorten_protected_overlapping_matches():
    s = "aaa in order to b"
    r = shorten_prompt(s, len, protected=("aa",))
    assert r["candidate"] == "aaa to b"
    s2 = "in order to in order to"
    r = shorten_prompt(s2, len, protected=("to in", "o in"))
    # the first phrase overlaps protected text; the second does not
    assert r["candidate"] == "in order to in order to"[:0] + "in order to to"


def test_shorten_protected_other_text_still_replaced():
    s = "keep X. in order to go"
    r = shorten_prompt(s, len, protected=("X",))
    assert r["candidate"] == "keep X. to go"


def test_shorten_no_replacements_calls_counter_once_each():
    c = make_counter(default=3)
    r = shorten_prompt("nothing here", c)
    assert c.calls == ["nothing here", "nothing here"]
    assert r["prompt"] == "nothing here"
    assert r["candidate"] == "nothing here"
    assert r["saved_tokens"] == 0


def test_shorten_tie_returns_original_keeps_candidate():
    s = "go in order to win"
    c = make_counter(default=7)
    r = shorten_prompt(s, c)
    assert r["prompt"] == s
    assert r["candidate"] == "go to win"
    assert r["original_tokens"] == 7 and r["candidate_tokens"] == 7
    assert r["saved_tokens"] == 0


def test_shorten_expansion_returns_original():
    s = "go in order to win"
    c = make_counter({s: 3, "go to win": 10})
    r = shorten_prompt(s, c)
    assert r["prompt"] == s
    assert r["candidate"] == "go to win"
    assert r["saved_tokens"] == 0
    assert r["candidate_tokens"] == 10


def test_shorten_counter_order():
    s = "go in order to win"
    c = make_counter()
    shorten_prompt(s, c)
    assert c.calls == [s, "go to win"]


def test_shorten_empty_prompt():
    r = shorten_prompt("", len)
    assert r["prompt"] == "" and r["candidate"] == ""


def test_shorten_non_string_prompt():
    c = make_counter()
    with pytest.raises(ValueError):
        shorten_prompt(5, c)
    assert c.calls == []


@pytest.mark.parametrize("prot", [["a"], "abc", None, ("a", 1), ("",), ("a", ""), {"a"}])
def test_shorten_bad_protected(prot):
    c = make_counter()
    with pytest.raises(ValueError):
        shorten_prompt("text", c, protected=prot)
    assert c.calls == []


def test_shorten_empty_protected_tuple_ok():
    assert shorten_prompt("in order to x", len, protected=())["candidate"] == "to x"


@pytest.mark.parametrize("bad", [True, -1, 1.5, "2"])
def test_shorten_bad_counter_result(bad):
    calls = []

    def counter(s):
        calls.append(s)
        return bad

    with pytest.raises(ValueError):
        shorten_prompt("in order to x", counter)
    assert len(calls) == 1


def test_shorten_counter_exception_propagates():
    def counter(s):
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        shorten_prompt("in order to x", counter)


def test_shorten_non_callable_counter():
    with pytest.raises(TypeError):
        shorten_prompt("in order to x", None)


def test_shorten_numbers_and_order_preserved():
    s = "Step 1: in order to run 10 tests, wait 5s.\nStep 2: due to the fact that it is slow, stop at 99."
    r = shorten_prompt(s, len)
    assert r["candidate"] == "Step 1: to run 10 tests, wait 5s.\nStep 2: because it is slow, stop at 99."


def test_shorten_does_not_apply_to_replacement_output():
    s = "for the purpose of in order to"
    assert shorten_prompt(s, len)["candidate"] == "for to"


def test_huffman_packet_comparable_via_r1():
    s = "abcabc"
    p = huffman_encode(s)
    r = compare_prompt_tokens(s, p, len)
    assert r["prompt"] in (s, p)
    assert r["candidate_tokens"] == len(p)
