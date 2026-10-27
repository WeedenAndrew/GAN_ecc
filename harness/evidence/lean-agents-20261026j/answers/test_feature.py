import json
import math
import pytest

from feature import (
    compare_prompt_tokens,
    huffman_encode,
    huffman_decode,
    shorten_prompt,
)


class Boom(Exception):
    pass


def recorder(values):
    calls = []
    it = iter(values)

    def counter(s):
        calls.append(s)
        return next(it)

    return counter, calls


# ---------------- R1 ----------------

def test_compare_selects_candidate():
    c, calls = recorder([20, 12])
    r = compare_prompt_tokens("orig", "cand", c)
    assert r == {"prompt": "cand", "original_tokens": 20,
                 "candidate_tokens": 12, "saved_tokens": 8}
    assert calls == ["orig", "cand"]
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens", "saved_tokens"}


def test_compare_one_less_selects():
    c, _ = recorder([5, 4])
    r = compare_prompt_tokens("a", "b", c)
    assert r["prompt"] == "b" and r["saved_tokens"] == 1


def test_compare_tie_retains_original():
    c, _ = recorder([7, 7])
    r = compare_prompt_tokens("a", "b", c)
    assert r == {"prompt": "a", "original_tokens": 7,
                 "candidate_tokens": 7, "saved_tokens": 0}


def test_compare_one_more_retains_original():
    c, _ = recorder([7, 8])
    r = compare_prompt_tokens("a", "b", c)
    assert r == {"prompt": "a", "original_tokens": 7,
                 "candidate_tokens": 8, "saved_tokens": 0}


def test_compare_zero_counts():
    c, _ = recorder([0, 0])
    r = compare_prompt_tokens("", "", c)
    assert r == {"prompt": "", "original_tokens": 0,
                 "candidate_tokens": 0, "saved_tokens": 0}
    c, _ = recorder([1, 0])
    r = compare_prompt_tokens("a", "", c)
    assert r["prompt"] == "" and r["saved_tokens"] == 1 and r["candidate_tokens"] == 0


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, 2.0, "3", None])
def test_compare_invalid_original_count_stops(bad):
    c, calls = recorder([bad, 1])
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", c)
    assert calls == ["a"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, 2.0, "3", None])
def test_compare_invalid_candidate_count(bad):
    c, calls = recorder([5, bad])
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", c)
    assert calls == ["a", "b"]


@pytest.mark.parametrize("o,cand", [(1, "a"), ("a", 1), (None, "a"), ("a", b"x"), ("a", None)])
def test_compare_non_string_prompts(o, cand):
    calls = []

    def c(s):
        calls.append(s)
        return 1

    with pytest.raises(ValueError):
        compare_prompt_tokens(o, cand, c)
    assert calls == []


def test_compare_counter_exception_propagates():
    err = Boom("x")

    def c(s):
        raise err

    with pytest.raises(Boom) as ei:
        compare_prompt_tokens("a", "b", c)
    assert ei.value is err


def test_compare_counter_exception_on_candidate():
    calls = []

    def c(s):
        calls.append(s)
        if s == "b":
            raise Boom()
        return 3

    with pytest.raises(Boom):
        compare_prompt_tokens("a", "b", c)
    assert calls == ["a", "b"]


def test_compare_non_callable():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", 5)


# ---------------- R2 ----------------

def canon(obj):
    return json.dumps(obj, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def test_encode_empty():
    p = huffman_encode("")
    assert p == '{"bit_length":0,"codebook":{},"data":""}'
    assert huffman_decode(p) == ""


def test_encode_single_char():
    p = huffman_encode("aaaa")
    assert p == '{"bit_length":4,"codebook":{"a":"0"},"data":"AA=="}'
    assert huffman_decode(p) == "aaaa"


def test_encode_single_one_char():
    p = huffman_encode("a")
    assert p == '{"bit_length":1,"codebook":{"a":"0"},"data":"AA=="}'
    assert huffman_decode(p) == "a"


def test_encode_ab():
    p = huffman_encode("ab")
    assert p == '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'
    assert huffman_decode(p) == "ab"


def test_encode_tiebreak_tree():
    p = huffman_encode("aabbc")
    assert p == '{"bit_length":8,"codebook":{"a":"11","b":"0","c":"10"},"data":"8g=="}'
    assert huffman_decode(p) == "aabbc"


def test_encode_unicode():
    s = "snowman ☃ and café\n"
    p = huffman_encode(s)
    assert p.isascii()
    assert "\\u2603" in p
    assert huffman_decode(p) == s
    assert p == canon(json.loads(p))


def test_encode_astral_and_mixed():
    s = "😀 hello 😀 wörld ☃☃☃\t\r\n"
    p = huffman_encode(s)
    assert p.isascii()
    assert huffman_decode(p) == s


@pytest.mark.parametrize("s", [
    "x", "xy", "abracadabra", "the quick brown fox jumps over the lazy dog " * 5,
    "\n\n\n", " ", "0101", "a" * 1000 + "b", "".join(chr(i) for i in range(32, 200)),
])
def test_roundtrip_and_structure(s):
    p = huffman_encode(s)
    assert p == huffman_encode(s)
    d = json.loads(p)
    assert set(d) == {"codebook", "data", "bit_length"}
    cb = d["codebook"]
    assert set(cb) == set(s)
    codes = list(cb.values())
    for a in codes:
        assert a and set(a) <= {"0", "1"}
        for b in codes:
            if a is not b:
                assert not b.startswith(a)
    assert d["bit_length"] == sum(len(cb[ch]) for ch in s)
    assert p == canon(d)
    assert huffman_decode(p) == s


def test_decode_noncanonical_json_ok():
    p = ' { "data" : "QA==", "bit_length": 2, "codebook": {"b":"1", "a":"0"} } '
    assert huffman_decode(p) == "ab"


def test_decode_valid_incomplete_prefix_free_codebook():
    p = canon({"bit_length": 4, "codebook": {"a": "00", "b": "01"}, "data": "EA=="})
    assert huffman_decode(p) == "ab"


def test_decode_bit_length_boundaries():
    cb = {"a": "0", "b": "1"}
    assert huffman_decode(canon({"bit_length": 8, "codebook": cb, "data": "QA=="})) == "ab" + "a" * 6
    assert huffman_decode(canon({"bit_length": 9, "codebook": cb, "data": "QAA="})) == "ab" + "a" * 7
    assert huffman_decode(canon({"bit_length": 1, "codebook": cb, "data": "AA=="})) == "a"


def test_decode_valid_multi_bit_codes():
    cb = {"a": "0", "b": "10", "c": "11"}
    assert huffman_decode(canon({"bit_length": 2, "codebook": cb, "data": "gA=="})) == "b"


def P(bl, cb, data):
    return canon({"bit_length": bl, "codebook": cb, "data": data})


AB = {"a": "0", "b": "1"}
ABC = {"a": "0", "b": "10", "c": "11"}

BAD_PACKETS = [
    "",
    "{",
    "not json",
    "[]",
    "null",
    '"x"',
    "5",
    '{"bit_length":0,"bit_length":0,"codebook":{},"data":""}',
    '{"bit_length":2,"codebook":{"a":"0","a":"1"},"data":"QA=="}',
    '{"bit_length":0,"codebook":{},"data":"","data":""}',
    '{"bit_length":0,"codebook":{}}',
    '{"bit_length":0,"data":""}',
    '{"codebook":{},"data":""}',
    '{"bit_length":0,"codebook":{},"data":"","extra":1}',
    "{}",
    P(2, AB, "@@@@"),
    P(1, AB, "!"),
    P(2, {"a": "0", "b": "01"}, "QA=="),
    P(2, {"a": "0", "b": "0"}, "QA=="),
    P(2, {"a": "", "b": "1"}, "QA=="),
    P(2, {"a": "2", "b": "1"}, "QA=="),
    P(2, {"a": "0x", "b": "1"}, "QA=="),
    P(2, {"ab": "0", "b": "1"}, "QA=="),
    P(2, {"": "0", "b": "1"}, "QA=="),
    P(2, {"a": 0, "b": "1"}, "QA=="),
    P(2, {"a": None, "b": "1"}, "QA=="),
    P(2, ["0", "1"], "QA=="),
    P(2, "x", "QA=="),
    P(2, AB, "QQ=="),            # nonzero padding
    P(2, AB, "QAA="),            # too many bytes
    P(9, AB, "QA=="),            # too few bytes
    P(16, AB, "QA=="),
    P(1, AB, ""),
    P(0, {}, "AA=="),
    P(0, AB, ""),
    P(1, {}, "AA=="),
    P(2, {}, "QA=="),
    P(1, ABC, "gA=="),           # unfinished final code
    P(3, ABC, "oA=="),           # b then unfinished 1
    P(1, {"a": "00", "b": "01"}, "gA=="),  # unknown path
    P(-1, AB, "QA=="),
    P(-8, {}, ""),
    P(True, AB, "QA=="),
    P(False, {}, ""),
    P(2.0, AB, "QA=="),
    P("2", AB, "QA=="),
    P(None, AB, "QA=="),
    P(2, AB, 5),
    P(2, AB, None),
    P(2, AB, ["QA=="]),
]


@pytest.mark.parametrize("packet", BAD_PACKETS)
def test_decode_rejects(packet):
    with pytest.raises(ValueError):
        huffman_decode(packet)


@pytest.mark.parametrize("bad", [None, 1, b"{}", ["x"], {}])
def test_decode_non_string(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


@pytest.mark.parametrize("bad", [None, 1, b"abc", ["x"]])
def test_encode_non_string(bad):
    with pytest.raises(ValueError):
        huffman_encode(bad)


# ---------------- R3 ----------------

def S(prompt, protected=(), counter=len):
    return shorten_prompt(prompt, counter, protected)


def cand(prompt, protected=()):
    return S(prompt, protected)["candidate"]


def test_shorten_basic():
    o = "Use Python in order to parse JSON."
    r = S(o)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["original_tokens"] == len(o)
    assert r["candidate_tokens"] == len("Use Python to parse JSON.")
    assert r["saved_tokens"] == len(o) - len("Use Python to parse JSON.")
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens",
                      "saved_tokens", "candidate"}


def test_shorten_all_phrases():
    assert cand("due to the fact that x") == "because x"
    assert cand("for the purpose of x") == "for x"
    assert cand("in order to") == "to"
    assert cand("in order to in order to") == "to to"
    assert cand("a in order to, due to the fact that, for the purpose of.") == "a to, because, for."


@pytest.mark.parametrize("t", [
    "IN ORDER TO", "In order to", "in order today", "xin order to", "in order to_x",
    "in  order to", "éin order to", "in order toé", "Due to the fact that",
    "for the purpose off", "in order",
])
def test_shorten_no_change(t):
    r = S(t)
    assert r["candidate"] == t
    assert r["prompt"] == t
    assert r["saved_tokens"] == 0


def test_shorten_whitespace_numbers_preserved():
    t = "Step 1:  in order to\n\n  do 2 for the purpose of x\t."
    assert cand(t) == "Step 1:  to\n\n  do 2 for x\t."


@pytest.mark.parametrize("t", [
    "```\nin order to\n```",
    "```\nin order to",
    "~~~\nin order to\n~~~",
    "~~~\nin order to",
    "```python\nin order to\n```",
    "````\nin order to\n```\nin order to",
    "```\nin order to\n~~~\nin order to",
    "```\nin order to\n``` a\nin order to",
    "`in order to`",
    "``in order to``",
    "`a in order to",
    "`a\n\nin order to`",
    "    ``` a\n\nin order to",
])
def test_shorten_protected_unchanged(t):
    assert cand(t) == t


@pytest.mark.parametrize("t,exp", [
    ("```\nx\n```\nin order to", "```\nx\n```\nto"),
    ("   ```\nin order to\n```\nin order to", "   ```\nin order to\n```\nto"),
    ("```\nin order to\n```  \t\nin order to", "```\nin order to\n```  \t\nto"),
    ("````\nin order to\n````\nin order to", "````\nin order to\n````\nto"),
    ("````\nin order to\n``````\nin order to", "````\nin order to\n``````\nto"),
    ("~~~\n```\nin order to\n~~~\nin order to", "~~~\n```\nin order to\n~~~\nto"),
    ("`in order to` in order to", "`in order to` to"),
    ("``a ` in order to`` in order to", "``a ` in order to`` to"),
    ("` `` in order to ` in order to", "` `` in order to ` to"),
    ("`a\n\nin order to` in order to", "`a\n\nin order to` to"),
    ("`a` in order to `b`", "`a` to `b`"),
    ("in order to `x` in order to", "to `x` to"),
])
def test_shorten_code_cases(t, exp):
    assert cand(t) == exp


def test_shorten_spec_four_space_example():
    t = "    ```\nin order to go\n```\nin order to x"
    assert cand(t) == t


def test_shorten_spec_inline_closed_by_non_fence():
    t = "    ``` a\nin order to\nb ```\nin order to"
    assert cand(t) == "    ``` a\nin order to\nb ```\nto"


def test_shorten_spec_double_backtick_lines():
    t = "``\nin order to\n``\nin order to"
    assert cand(t) == "``\nin order to\n``\nto"


def test_shorten_inline_before_fence_unmatched():
    t = "`\n```\nin order to\n```\nin order to"
    assert cand(t) == t


def test_shorten_protected_strings():
    t = "in order to x in order to"
    r = S(t, ("in order to",))
    assert r["candidate"] == t and r["prompt"] == t and r["saved_tokens"] == 0


def test_shorten_protected_partial():
    assert cand("in order to y", ("order t",)) == "in order to y"
    assert cand("in order to y in order to", ("to y in",)) == "in order to y in order to"
    assert cand("keep in order to z in order to", ("keep",)) == "keep to z to"


def test_shorten_protected_selective():
    assert cand("A in order to B in order to", ("A in order to",)) == "A in order to B to"


def test_shorten_protected_overlapping_occurrences():
    t = "in order to in order to in order to"
    assert cand(t, ("in order to in order to",)) == t


def test_shorten_protected_empty_tuple():
    assert cand("in order to", ()) == "to"


def test_shorten_retains_original_on_tie():
    o = "Use in order to"
    r = shorten_prompt(o, lambda s: 3, ())
    assert r["prompt"] == o
    assert r["candidate"] == "Use to"
    assert r["saved_tokens"] == 0
    assert r["original_tokens"] == 3 == r["candidate_tokens"]


def test_shorten_retains_original_on_expansion():
    o = "Use in order to"
    r = shorten_prompt(o, lambda s: 1 if s == o else 5)
    assert r["prompt"] == o
    assert r["candidate"] == "Use to"
    assert r["original_tokens"] == 1 and r["candidate_tokens"] == 5
    assert r["saved_tokens"] == 0


def test_shorten_no_replacements_calls_counter_twice():
    calls = []

    def c(s):
        calls.append(s)
        return 4

    r = shorten_prompt("hello", c)
    assert calls == ["hello", "hello"]
    assert r["prompt"] == "hello" and r["candidate"] == "hello"
    assert r["saved_tokens"] == 0


def test_shorten_counter_calls_order():
    calls = []

    def c(s):
        calls.append(s)
        return len(s)

    shorten_prompt("a in order to b", c)
    assert calls == ["a in order to b", "a to b"]


def test_shorten_empty_prompt():
    r = S("")
    assert r["prompt"] == "" and r["candidate"] == "" and r["saved_tokens"] == 0


@pytest.mark.parametrize("bad", [True, -1, 1.5, None, "1"])
def test_shorten_bad_counts(bad):
    calls = []

    def c(s):
        calls.append(s)
        return bad

    with pytest.raises(ValueError):
        shorten_prompt("a in order to b", c)
    assert len(calls) == 1


def test_shorten_counter_exception():
    def c(s):
        raise Boom()

    with pytest.raises(Boom):
        shorten_prompt("a", c)


def test_shorten_non_callable():
    with pytest.raises(TypeError):
        shorten_prompt("a", None)


@pytest.mark.parametrize("p", [None, 1, b"x", ["a"]])
def test_shorten_non_string_prompt(p):
    calls = []

    def c(s):
        calls.append(s)
        return 1

    with pytest.raises(ValueError):
        shorten_prompt(p, c)
    assert calls == []


@pytest.mark.parametrize("prot", [["a"], "a", None, ("a", 1), ("",), ("a", ""), (None,), {"a"}, (b"a",)])
def test_shorten_bad_protected(prot):
    calls = []

    def c(s):
        calls.append(s)
        return 1

    with pytest.raises(ValueError):
        shorten_prompt("a in order to", c, prot)
    assert calls == []


def test_shorten_protected_keyword():
    r = shorten_prompt("in order to", len, protected=("in order to",))
    assert r["candidate"] == "in order to"


def test_shorten_with_huffman_candidate_via_compare():
    o = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    packet = huffman_encode(o)
    r = compare_prompt_tokens(o, packet, len)
    assert r["prompt"] in (o, packet)
    assert r["saved_tokens"] == (len(o) - len(packet) if r["prompt"] == packet else 0)
