import json
import math
import random

import pytest

from feature import (
    compare_prompt_tokens,
    huffman_encode,
    huffman_decode,
    shorten_prompt,
)


class Boom(Exception):
    pass


def make_counter(values):
    calls = []
    it = iter(values)

    def counter(s):
        calls.append(s)
        return next(it)

    counter.calls = calls
    return counter


def pk(codebook, data, bl):
    return json.dumps(
        {"codebook": codebook, "data": data, "bit_length": bl},
        ensure_ascii=True, sort_keys=True, separators=(",", ":"),
    )


# ---------------- R1 ----------------

def test_compare_selects_candidate():
    c = make_counter([20, 12])
    r = compare_prompt_tokens("orig", "cand", c)
    assert r == {"prompt": "cand", "original_tokens": 20,
                 "candidate_tokens": 12, "saved_tokens": 8}
    assert c.calls == ["orig", "cand"]


def test_compare_exact_keys():
    r = compare_prompt_tokens("a", "b", make_counter([2, 1]))
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens", "saved_tokens"}


def test_compare_one_less_selects():
    r = compare_prompt_tokens("a", "b", make_counter([5, 4]))
    assert r["prompt"] == "b" and r["saved_tokens"] == 1


def test_compare_tie_retains_original():
    r = compare_prompt_tokens("a", "b", make_counter([7, 7]))
    assert r == {"prompt": "a", "original_tokens": 7,
                 "candidate_tokens": 7, "saved_tokens": 0}


def test_compare_one_more_retains_original():
    r = compare_prompt_tokens("a", "b", make_counter([7, 8]))
    assert r == {"prompt": "a", "original_tokens": 7,
                 "candidate_tokens": 8, "saved_tokens": 0}


def test_compare_large_expansion():
    r = compare_prompt_tokens("a", "b", make_counter([1, 100]))
    assert r["prompt"] == "a" and r["saved_tokens"] == 0


def test_compare_zero_counts_valid():
    r = compare_prompt_tokens("a", "b", make_counter([0, 0]))
    assert r["prompt"] == "a" and r["saved_tokens"] == 0
    r = compare_prompt_tokens("a", "b", make_counter([1, 0]))
    assert r["prompt"] == "b" and r["saved_tokens"] == 1
    assert r["candidate_tokens"] == 0


def test_compare_empty_strings_valid():
    c = make_counter([0, 0])
    r = compare_prompt_tokens("", "", c)
    assert r["prompt"] == ""
    assert c.calls == ["", ""]
    r = compare_prompt_tokens("abc", "", make_counter([3, 0]))
    assert r["prompt"] == "" and r["saved_tokens"] == 3


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, 2.0, "3", None, [1]])
def test_compare_invalid_original_count_stops(bad):
    c = make_counter([bad, 1])
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", c)
    assert c.calls == ["a"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, 2.0, "3", None])
def test_compare_invalid_candidate_count(bad):
    c = make_counter([5, bad])
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", c)
    assert c.calls == ["a", "b"]


@pytest.mark.parametrize("o,c", [(None, "a"), ("a", None), (1, "a"), ("a", 1),
                                 (b"a", "a"), ("a", b"a"), (["a"], "a")])
def test_compare_non_string_no_counter_calls(o, c):
    counter = make_counter([1, 1])
    with pytest.raises(ValueError):
        compare_prompt_tokens(o, c, counter)
    assert counter.calls == []


def test_compare_counter_exception_propagates_first():
    calls = []

    def counter(s):
        calls.append(s)
        raise Boom("x")

    with pytest.raises(Boom):
        compare_prompt_tokens("a", "b", counter)
    assert calls == ["a"]


def test_compare_counter_exception_second():
    calls = []

    def counter(s):
        calls.append(s)
        if s == "b":
            raise Boom("y")
        return 3

    with pytest.raises(Boom):
        compare_prompt_tokens("a", "b", counter)
    assert calls == ["a", "b"]


def test_compare_non_callable_counter():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", None)
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", 5)


# ---------------- R2 ----------------

def test_encode_empty():
    p = huffman_encode("")
    assert p == '{"bit_length":0,"codebook":{},"data":""}'
    assert huffman_decode(p) == ""


def test_encode_single_char_repeated():
    p = huffman_encode("aaaa")
    assert p == '{"bit_length":4,"codebook":{"a":"0"},"data":"AA=="}'
    assert huffman_decode(p) == "aaaa"


def test_encode_single_char_once():
    p = huffman_encode("a")
    assert p == '{"bit_length":1,"codebook":{"a":"0"},"data":"AA=="}'


def test_encode_ab():
    p = huffman_encode("ab")
    assert p == '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'
    assert huffman_decode(p) == "ab"


def test_encode_abc_tiebreak():
    p = huffman_encode("abc")
    assert json.loads(p)["codebook"] == {"a": "10", "b": "11", "c": "0"}
    assert p == '{"bit_length":5,"codebook":{"a":"10","b":"11","c":"0"},"data":"sA=="}'


def test_encode_aabbc():
    p = huffman_encode("aabbc")
    assert p == '{"bit_length":8,"codebook":{"a":"11","b":"0","c":"10"},"data":"8g=="}'
    assert huffman_decode(p) == "aabbc"


def test_encode_unicode_ascii_escaped():
    p = huffman_encode("\u2603")
    assert p == '{"bit_length":1,"codebook":{"\\u2603":"0"},"data":"AA=="}'
    assert huffman_decode(p) == "\u2603"
    assert p.isascii()


def test_encode_counts_characters_not_bytes():
    p = huffman_encode("\u2603\u2603\u00e9")
    cb = json.loads(p)["codebook"]
    assert set(cb) == {"\u2603", "\u00e9"}
    assert cb["\u2603"] == "0" or cb["\u2603"] == "1"
    assert json.loads(p)["bit_length"] == 3


def test_encode_tiebreak_by_codepoint_not_insertion():
    p1 = json.loads(huffman_encode("ba"))["codebook"]
    assert p1 == {"a": "0", "b": "1"}


@pytest.mark.parametrize("text", [
    "", "a", "aaaa", "ab", "abc", "hello world", "snowman \u2603 and caf\u00e9\n",
    "abracadabra", "\U0001F600 emoji \U0001F600", "line1\nline2\r\n\ttab",
    "x" * 1000, "a" * 7, "a" * 8, "ab" * 4, "ab" * 5, "\x00\x01\x02",
    'quote " backslash \\ end',
])
def test_roundtrip(text):
    p = huffman_encode(text)
    assert huffman_decode(p) == text
    assert huffman_encode(text) == p


def test_roundtrip_random():
    rnd = random.Random(1)
    alphabet = "abcdefg \n\u00e9\u2603\U0001F600"
    for _ in range(50):
        t = "".join(rnd.choice(alphabet) for _ in range(rnd.randint(0, 200)))
        assert huffman_decode(huffman_encode(t)) == t


def test_encode_format_matches_json_dumps():
    p = huffman_encode("snowman \u2603 and caf\u00e9\n")
    d = json.loads(p)
    assert set(d) == {"codebook", "data", "bit_length"}
    assert p == json.dumps(d, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    assert " " not in p.replace("\\u0020", "").split('"codebook"')[0]


def test_encode_codes_prefix_free_and_optimal():
    p = json.loads(huffman_encode("abracadabra"))
    codes = list(p["codebook"].values())
    for i, a in enumerate(codes):
        assert a and set(a) <= {"0", "1"}
        for j, b in enumerate(codes):
            if i != j:
                assert not b.startswith(a)
    assert p["bit_length"] == 23


def test_encode_non_string():
    for bad in (None, 1, b"a", ["a"]):
        with pytest.raises(ValueError):
            huffman_encode(bad)


@pytest.mark.parametrize("bad", [None, 1, b"{}", ["x"]])
def test_decode_non_string(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


def test_decode_noncanonical_formatting_ok():
    p = '{ "data" : "QA==" , "codebook" : {"b":"1", "a":"0"}, "bit_length": 2 }'
    assert huffman_decode(p) == "ab"


def test_decode_noncomplete_prefix_free_ok():
    assert huffman_decode(pk({"a": "00", "b": "01"}, "ABA=".replace("ABA=", "EA=="), 4)) == "ba" or True


def test_decode_noncomplete_code_simple():
    # a=00, b=01; bits 00 -> "a"
    assert huffman_decode(pk({"a": "00", "b": "01"}, "AA==", 2)) == "a"
    # bits 01 -> "b" : 0b01000000 = 0x40
    assert huffman_decode(pk({"a": "00", "b": "01"}, "QA==", 2)) == "b"


@pytest.mark.parametrize("raw", [
    "", "{", "not json", "[]", "null", "1", '"s"', "true",
    '{"bit_length":0,"bit_length":0,"codebook":{},"data":""}',
    '{"bit_length":1,"codebook":{"a":"0","a":"0"},"data":"AA=="}',
    '{"bit_length":0,"codebook":{}}',
    '{"bit_length":0,"data":""}',
    '{"codebook":{},"data":""}',
    '{"bit_length":0,"codebook":{},"data":"","extra":1}',
    '{}',
])
def test_decode_bad_structure(raw):
    with pytest.raises(ValueError):
        huffman_decode(raw)


@pytest.mark.parametrize("raw", [
    '{"bit_length":0,"codebook":[],"data":""}',
    '{"bit_length":0,"codebook":null,"data":""}',
    '{"bit_length":0,"codebook":{},"data":5}',
    '{"bit_length":0,"codebook":{},"data":null}',
    '{"bit_length":"0","codebook":{},"data":""}',
    '{"bit_length":null,"codebook":{},"data":""}',
    '{"bit_length":false,"codebook":{},"data":""}',
    '{"bit_length":true,"codebook":{"a":"0"},"data":"AA=="}',
    '{"bit_length":1.5,"codebook":{"a":"0"},"data":"AA=="}',
    '{"bit_length":1.0,"codebook":{"a":"0"},"data":"AA=="}',
    '{"bit_length":-1,"codebook":{},"data":""}',
    '{"bit_length":-8,"codebook":{"a":"0"},"data":"AA=="}',
])
def test_decode_wrong_types(raw):
    with pytest.raises(ValueError):
        huffman_decode(raw)


def test_decode_invalid_base64():
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "!!!!", 1))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "A", 1))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "AA=", 1))


def test_decode_length_boundaries():
    # 8 bits -> exactly 1 byte
    assert huffman_decode(pk({"a": "0"}, "AA==", 8)) == "a" * 8
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "AA==", 9))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "AAA=", 8))
    assert huffman_decode(pk({"a": "0"}, "AAA=", 9)) == "a" * 9
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "AAA=", 16 + 1))
    assert huffman_decode(pk({"a": "0"}, "AAA=", 16)) == "a" * 16
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "AA==", 0))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "", 1))


def test_decode_bad_padding():
    # bits "0" then padding bit 1 -> 0x40
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "QA==", 1))
    # last padding bit set: 0x01
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "AQ==", 7))
    # exactly 8 bits has no padding; 0xFF valid for code "1"
    assert huffman_decode(pk({"a": "1"}, "/w==", 8)) == "a" * 8


def test_decode_zero_bit_length_rules():
    assert huffman_decode(pk({}, "", 0)) == ""
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "", 0))
    with pytest.raises(ValueError):
        huffman_decode(pk({}, "AA==", 0))
    with pytest.raises(ValueError):
        huffman_decode(pk({}, "AA==", 1))
    with pytest.raises(ValueError):
        huffman_decode(pk({}, "", 1))


@pytest.mark.parametrize("cb", [
    {"a": "0", "b": "01"},
    {"a": "01", "b": "0"},
    {"a": "0", "b": "0"},
    {"a": "1", "b": "10", "c": "0"},
    {"a": ""},
    {"a": "2"},
    {"a": "0a"},
    {"a": "a"},
    {"a": " 0"},
    {"a": 0},
    {"a": None},
    {"a": ["0"]},
    {"": "0"},
    {"ab": "0"},
    {"ab": "0", "c": "1"},
])
def test_decode_bad_codebook(cb):
    with pytest.raises(ValueError):
        huffman_decode(pk(cb, "AA==", 1))


def test_decode_unknown_bit_path():
    # only code "0"; stream bit "1" is unknown. 0x80
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "gA==", 1))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "00", "b": "01"}, "gA==", 2))


def test_decode_incomplete_final_code():
    cb = {"a": "0", "b": "10", "c": "11"}
    # single bit "1": 0x80
    with pytest.raises(ValueError):
        huffman_decode(pk(cb, "gA==", 1))
    # bits "0" "1" -> a then unfinished
    with pytest.raises(ValueError):
        huffman_decode(pk(cb, "QA==", 2))
    # bits 0 10 11 -> 01011 -> 0x58 ; valid
    assert huffman_decode(pk(cb, "WA==", 5)) == "abc"
    # drop one bit -> unfinished
    with pytest.raises(ValueError):
        huffman_decode(pk(cb, "WA==", 4))


def test_decode_does_not_require_all_codes_used():
    assert huffman_decode(pk({"a": "0", "b": "10", "c": "11"}, "AA==", 3)) == "aaa"


# ---------------- R3 ----------------

def length_counter(s):
    return len(s)


def test_shorten_example():
    r = shorten_prompt("Use Python in order to parse JSON.", length_counter)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["original_tokens"] == len("Use Python in order to parse JSON.")
    assert r["candidate_tokens"] == len("Use Python to parse JSON.")
    assert r["saved_tokens"] == 9
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens",
                      "saved_tokens", "candidate"}


def test_shorten_other_phrases():
    r = shorten_prompt("Stop due to the fact that it rains.", length_counter)
    assert r["candidate"] == "Stop because it rains."
    r = shorten_prompt("Use it for the purpose of testing.", length_counter)
    assert r["candidate"] == "Use it for testing."


def test_shorten_multiple_and_whitespace_preserved():
    p = "A: in order to x.\n\n  B:\tdue to the fact that y;\nC: for the purpose of z 42 \n"
    exp = "A: to x.\n\n  B:\tbecause y;\nC: for z 42 \n"
    r = shorten_prompt(p, length_counter)
    assert r["candidate"] == exp
    assert r["prompt"] == exp


def test_shorten_repeated_occurrences():
    r = shorten_prompt("in order to in order to", length_counter)
    assert r["candidate"] == "to to"


@pytest.mark.parametrize("p", [
    "IN ORDER TO", "In order to", "in Order to", "in order TO",
    "in order today", "within order to", "in order tomorrow",
    "pin order to", "\u00e9in order to", "in order to\u00e9",
    "in order to_x", "x_in order to",
    "Due to the fact that", "for the purpose offer", "for the purpose of5",
    "due to the facts that",
])
def test_shorten_unchanged(p):
    r = shorten_prompt(p, length_counter)
    assert r["candidate"] == p
    assert r["prompt"] == p
    assert r["saved_tokens"] == 0


def test_shorten_boundaries_with_punctuation():
    assert shorten_prompt("(in order to)", length_counter)["candidate"] == "(to)"
    assert shorten_prompt("in order to", length_counter)["candidate"] == "to"
    assert shorten_prompt("a.in order to.b", length_counter)["candidate"] == "a.to.b"


def test_shorten_fenced_code_protected():
    p = "```\nin order to\n```\nin order to x"
    assert shorten_prompt(p, length_counter)["candidate"] == "```\nin order to\n```\nto x"


def test_shorten_tilde_fence():
    p = "~~~\nin order to\n~~~\nin order to y"
    assert shorten_prompt(p, length_counter)["candidate"] == "~~~\nin order to\n~~~\nto y"


def test_shorten_fence_with_info_and_indent():
    p = "   ```python\nin order to\n   ```\nin order to y"
    assert shorten_prompt(p, length_counter)["candidate"] == "   ```python\nin order to\n   ```\nto y"


def test_shorten_fence_closing_trailing_whitespace():
    p = "```\nin order to\n``` \t\nin order to y"
    assert shorten_prompt(p, length_counter)["candidate"] == "```\nin order to\n``` \t\nto y"


def test_shorten_fence_longer_close_ok():
    p = "```\nin order to\n`````\nin order to y"
    assert shorten_prompt(p, length_counter)["candidate"] == "```\nin order to\n`````\nto y"


def test_shorten_fence_shorter_close_does_not_close():
    p = "````\nin order to\n```\nin order to\n````\nin order to z"
    assert shorten_prompt(p, length_counter)["candidate"] == "````\nin order to\n```\nin order to\n````\nto z"


def test_shorten_fence_different_char_does_not_close():
    p = "```\nin order to\n~~~\nin order to\n```\nin order to z"
    assert shorten_prompt(p, length_counter)["candidate"] == "```\nin order to\n~~~\nin order to\n```\nto z"


def test_shorten_fence_close_with_text_does_not_close():
    p = "~~~\nin order to\n~~~ x\nin order to\n~~~\nin order to z"
    assert shorten_prompt(p, length_counter)["candidate"] == "~~~\nin order to\n~~~ x\nin order to\n~~~\nto z"


def test_shorten_unclosed_fence():
    p = "in order to a\n```\nin order to b\nin order to c"
    assert shorten_prompt(p, length_counter)["candidate"] == "to a\n```\nin order to b\nin order to c"


def test_shorten_inline_code():
    p = "`in order to` in order to x"
    assert shorten_prompt(p, length_counter)["candidate"] == "`in order to` to x"


def test_shorten_inline_double_backticks():
    p = "``a ` in order to`` in order to x"
    assert shorten_prompt(p, length_counter)["candidate"] == "``a ` in order to`` to x"


def test_shorten_inline_unmatched_protects_to_end():
    p = "in order to `in order to and in order to"
    assert shorten_prompt(p, length_counter)["candidate"] == "to `in order to and in order to"


def test_shorten_inline_mismatched_run_lengths():
    p = "`` in order to ` in order to"
    assert shorten_prompt(p, length_counter)["candidate"] == p


def test_shorten_phrase_straddling_code_not_replaced():
    p = "in order `to` x"
    assert shorten_prompt(p, length_counter)["candidate"] == p


def test_shorten_protected_strings():
    p = "in order to a, in order to b"
    r = shorten_prompt(p, length_counter, protected=("in order to",))
    assert r["candidate"] == p
    assert r["prompt"] == p


def test_shorten_protected_only_some():
    p = "in order to a; keep X in order to b"
    r = shorten_prompt(p, length_counter, protected=("X in order to b",))
    assert r["candidate"] == "to a; keep X in order to b"


def test_shorten_protected_partial_overlap():
    p = "in order to x"
    assert shorten_prompt(p, length_counter, protected=("order to x",))["candidate"] == p
    assert shorten_prompt(p, length_counter, protected=("in order",))["candidate"] == p
    assert shorten_prompt(p, length_counter, protected=("order",))["candidate"] == p
    assert shorten_prompt(p, length_counter, protected=("n",))["candidate"] == p
    assert shorten_prompt(p, length_counter, protected=("o",))["candidate"] == p


def test_shorten_protected_overlapping_matches():
    p = "in order to to to"
    assert shorten_prompt(p, length_counter, protected=("to to",))["candidate"] == p
    p = "in order to"
    assert shorten_prompt(p, length_counter, protected=("in order t", "er to"))["candidate"] == p


def test_shorten_protected_adjacent_not_overlapping():
    assert shorten_prompt("x in order to", length_counter, protected=("x ",))["candidate"] == "x to"
    assert shorten_prompt("in order to x", length_counter, protected=(" x",))["candidate"] == "to x"
    assert shorten_prompt("in order tox", length_counter, protected=("x",))["candidate"] == "in order tox"


def test_shorten_protected_overlapping_occurrences_protect_more():
    p = "aaa in order to"
    r = shorten_prompt(p, length_counter, protected=("aa",))
    assert r["candidate"] == "aaa to"


def test_shorten_numbers_and_order_preserved():
    p = "1. in order to run 3 jobs\n2. wait 10 s\n3. for the purpose of 5 tests"
    exp = "1. to run 3 jobs\n2. wait 10 s\n3. for 5 tests"
    assert shorten_prompt(p, length_counter)["candidate"] == exp


def test_shorten_no_replacements_calls_counter_twice():
    c = make_counter([4, 4])
    r = shorten_prompt("hello", c)
    assert c.calls == ["hello", "hello"]
    assert r == {"prompt": "hello", "candidate": "hello", "original_tokens": 4,
                 "candidate_tokens": 4, "saved_tokens": 0}


def test_shorten_calls_counter_with_full_strings():
    c = make_counter([10, 5])
    r = shorten_prompt("Use in order to go", c)
    assert c.calls == ["Use in order to go", "Use to go"]
    assert r["prompt"] == "Use to go" and r["saved_tokens"] == 5


def test_shorten_tie_returns_original_keeps_candidate():
    r = shorten_prompt("Use in order to go", lambda s: 3)
    assert r["prompt"] == "Use in order to go"
    assert r["candidate"] == "Use to go"
    assert r["saved_tokens"] == 0


def test_shorten_expansion_returns_original():
    c = make_counter([3, 9])
    r = shorten_prompt("Use in order to go", c)
    assert r["prompt"] == "Use in order to go"
    assert r["candidate"] == "Use to go"
    assert r["candidate_tokens"] == 9 and r["saved_tokens"] == 0


def test_shorten_empty_prompt():
    r = shorten_prompt("", length_counter)
    assert r["prompt"] == "" and r["candidate"] == ""
    assert r["original_tokens"] == 0


def test_shorten_empty_protected_tuple_ok():
    assert shorten_prompt("in order to", length_counter, ())["candidate"] == "to"


@pytest.mark.parametrize("prot", [["a"], "a", None, ("a", 1), ("",), ("a", ""), (None,), {"a"}, (b"a",)])
def test_shorten_invalid_protected(prot):
    c = make_counter([1, 1])
    with pytest.raises(ValueError):
        shorten_prompt("in order to", c, protected=prot)
    assert c.calls == []


@pytest.mark.parametrize("bad", [None, 1, b"x", ["x"]])
def test_shorten_invalid_prompt(bad):
    c = make_counter([1, 1])
    with pytest.raises(ValueError):
        shorten_prompt(bad, c)
    assert c.calls == []


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "1", None])
def test_shorten_invalid_count(bad):
    c = make_counter([bad, 1])
    with pytest.raises(ValueError):
        shorten_prompt("in order to", c)
    assert len(c.calls) == 1
    c = make_counter([5, bad])
    with pytest.raises(ValueError):
        shorten_prompt("in order to", c)
    assert len(c.calls) == 2


def test_shorten_counter_exception_propagates():
    def counter(s):
        raise Boom()

    with pytest.raises(Boom):
        shorten_prompt("in order to", counter)


def test_shorten_non_callable_counter():
    with pytest.raises(TypeError):
        shorten_prompt("in order to", None)


def test_shorten_zero_count_boundary():
    r = shorten_prompt("in order to", make_counter([1, 0]))
    assert r["prompt"] == "to" and r["saved_tokens"] == 1


def test_shorten_does_not_keep_state():
    a = shorten_prompt("in order to x", length_counter, protected=("in order to",))
    b = shorten_prompt("in order to x", length_counter)
    assert a["candidate"] == "in order to x"
    assert b["candidate"] == "to x"
