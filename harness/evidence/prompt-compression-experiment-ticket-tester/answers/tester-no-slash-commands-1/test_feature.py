import base64
import json
import math

import pytest

from feature import (
    compare_prompt_tokens,
    huffman_decode,
    huffman_encode,
    shorten_prompt,
)


# ---------- helpers ----------

def make_counter(mapping):
    calls = []

    def counter(s):
        calls.append(s)
        return mapping[s]

    counter.calls = calls
    return counter


def packet(codebook, data, bit_length):
    return json.dumps(
        {"codebook": codebook, "data": data, "bit_length": bit_length},
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    )


def b64(bits):
    padded = bits + "0" * (-len(bits) % 8)
    raw = bytes(int(padded[i:i + 8], 2) for i in range(0, len(padded), 8))
    return base64.b64encode(raw).decode("ascii")


# ---------- R1: compare_prompt_tokens ----------

def test_compare_selects_candidate_when_strictly_lower():
    c = make_counter({"orig": 20, "cand": 12})
    r = compare_prompt_tokens("orig", "cand", c)
    assert r == {
        "prompt": "cand",
        "original_tokens": 20,
        "candidate_tokens": 12,
        "saved_tokens": 8,
    }
    assert c.calls == ["orig", "cand"]


def test_compare_tie_retains_original():
    c = make_counter({"orig": 10, "cand": 10})
    r = compare_prompt_tokens("orig", "cand", c)
    assert r["prompt"] == "orig"
    assert r["saved_tokens"] == 0
    assert r["original_tokens"] == 10
    assert r["candidate_tokens"] == 10


def test_compare_expansion_retains_original():
    c = make_counter({"orig": 5, "cand": 9})
    r = compare_prompt_tokens("orig", "cand", c)
    assert r == {
        "prompt": "orig",
        "original_tokens": 5,
        "candidate_tokens": 9,
        "saved_tokens": 0,
    }


def test_compare_exact_keys():
    r = compare_prompt_tokens("a", "b", lambda s: 1)
    assert set(r.keys()) == {"prompt", "original_tokens", "candidate_tokens", "saved_tokens"}


def test_compare_zero_counts_valid():
    r = compare_prompt_tokens("", "", lambda s: 0)
    assert r == {"prompt": "", "original_tokens": 0, "candidate_tokens": 0, "saved_tokens": 0}


def test_compare_zero_candidate_selected():
    c = make_counter({"abc": 3, "": 0})
    r = compare_prompt_tokens("abc", "", c)
    assert r["prompt"] == ""
    assert r["saved_tokens"] == 3


def test_compare_empty_strings_allowed():
    r = compare_prompt_tokens("", "x", lambda s: len(s))
    assert r["prompt"] == ""


@pytest.mark.parametrize("orig,cand", [(1, "a"), ("a", 1), (None, "a"), ("a", None), (b"a", "a"), ("a", b"a")])
def test_compare_non_string_raises_before_counter(orig, cand):
    calls = []

    def c(s):
        calls.append(s)
        return 1

    with pytest.raises(ValueError):
        compare_prompt_tokens(orig, cand, c)
    assert calls == []


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_invalid_original_count_stops_immediately(bad):
    calls = []

    def c(s):
        calls.append(s)
        return bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", c)
    assert calls == ["a"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5])
def test_compare_invalid_candidate_count(bad):
    calls = []

    def c(s):
        calls.append(s)
        return 5 if s == "a" else bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", c)
    assert calls == ["a", "b"]


class Boom(Exception):
    pass


def test_compare_counter_exception_propagates_unchanged_and_stops():
    err = Boom("x")
    calls = []

    def c(s):
        calls.append(s)
        raise err

    with pytest.raises(Boom) as ei:
        compare_prompt_tokens("a", "b", c)
    assert ei.value is err
    assert calls == ["a"]


def test_compare_candidate_counter_exception_propagates():
    def c(s):
        if s == "b":
            raise Boom("late")
        return 3

    with pytest.raises(Boom):
        compare_prompt_tokens("a", "b", c)


def test_compare_non_callable_counter_type_error():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", None)
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", 5)


# ---------- R2: Huffman ----------

def test_huffman_empty():
    p = huffman_encode("")
    assert p == '{"bit_length":0,"codebook":{},"data":""}'
    assert huffman_decode(p) == ""


def test_huffman_single_distinct_char():
    p = huffman_encode("aaaa")
    assert p == packet({"a": "0"}, "AA==", 4)
    assert huffman_decode(p) == "aaaa"


def test_huffman_two_chars_tie():
    p = huffman_encode("ab")
    assert p == packet({"a": "0", "b": "1"}, "QA==", 2)
    assert huffman_decode(p) == "ab"


def test_huffman_tie_break_by_lowest_codepoint():
    p = huffman_encode("aabbc")
    assert p == packet({"a": "11", "b": "0", "c": "10"}, "8g==", 8)
    assert huffman_decode(p) == "aabbc"


def test_huffman_unicode_roundtrip():
    s = "snowman ☃ and café\n"
    assert huffman_decode(huffman_encode(s)) == s


def test_huffman_astral_char_counts_as_one_char():
    s = "😀😀a"
    p = huffman_encode(s)
    book = json.loads(p)["codebook"]
    assert "😀" in book and "a" in book
    assert all(len(k) == 1 for k in book)
    assert huffman_decode(p) == s


def test_huffman_ordinary_prompt_roundtrip():
    s = "Use Python in order to parse JSON. Return 42 results, please!\n\tThanks."
    assert huffman_decode(huffman_encode(s)) == s


def test_huffman_deterministic():
    s = "the quick brown fox jumps over the lazy dog"
    assert huffman_encode(s) == huffman_encode(s)


def test_huffman_output_format():
    s = "snowman ☃ café"
    p = huffman_encode(s)
    obj = json.loads(p)
    assert set(obj) == {"codebook", "data", "bit_length"}
    assert p == json.dumps(obj, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    assert p.isascii()
    assert isinstance(obj["bit_length"], int) and not isinstance(obj["bit_length"], bool)
    raw = base64.b64decode(obj["data"], validate=True)
    assert len(raw) == math.ceil(obj["bit_length"] / 8)


def test_huffman_codes_prefix_free_and_binary():
    p = huffman_encode("abracadabra alakazam")
    book = json.loads(p)["codebook"]
    codes = list(book.values())
    assert len(set(codes)) == len(codes)
    for c in codes:
        assert c and set(c) <= {"0", "1"}
    for x in codes:
        for y in codes:
            if x != y:
                assert not y.startswith(x)


def test_huffman_bit_length_matches_codes():
    s = "mississippi"
    obj = json.loads(huffman_encode(s))
    assert obj["bit_length"] == sum(len(obj["codebook"][ch]) for ch in s)


def test_decode_accepts_noncanonical_json():
    p = ' { "data" : "QA==", "bit_length" : 2, "codebook" : {"b":"1","a":"0"} } '
    assert huffman_decode(p) == "ab"


def test_decode_accepts_noncanonical_valid_codebook():
    # a=00 b=01 c=1 ; "cab" -> 1 00 01
    p = packet({"a": "00", "b": "01", "c": "1"}, b64("10001"), 5)
    assert huffman_decode(p) == "cab"


@pytest.mark.parametrize("bad", [1, None, b"{}", [], {}])
def test_decode_non_string_packet(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


@pytest.mark.parametrize("bad", [
    "",
    "not json",
    "{",
    "[]",
    '"str"',
    "5",
    "null",
    "[1,2,3]",
])
def test_decode_malformed_or_non_object(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


def test_decode_duplicate_keys():
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":0,"bit_length":0,"codebook":{},"data":""}')


def test_decode_duplicate_codebook_keys():
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":2,"codebook":{"a":"0","a":"0","b":"1"},"data":"QA=="}')


def test_decode_missing_fields():
    for obj in [
        {"codebook": {}, "data": ""},
        {"codebook": {}, "bit_length": 0},
        {"data": "", "bit_length": 0},
        {},
    ]:
        with pytest.raises(ValueError):
            huffman_decode(json.dumps(obj))


def test_decode_extra_fields():
    obj = {"codebook": {}, "data": "", "bit_length": 0, "extra": 1}
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(obj))


@pytest.mark.parametrize("obj", [
    {"codebook": [], "data": "", "bit_length": 0},
    {"codebook": None, "data": "", "bit_length": 0},
    {"codebook": {}, "data": 5, "bit_length": 0},
    {"codebook": {}, "data": None, "bit_length": 0},
    {"codebook": {}, "data": "", "bit_length": "0"},
    {"codebook": {}, "data": "", "bit_length": 0.0},
    {"codebook": {}, "data": "", "bit_length": None},
])
def test_decode_wrong_types(obj):
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(obj))


def test_decode_invalid_base64():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0"}, "!!!!", 1))
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0"}, "AA=", 1))


def test_decode_boolean_bit_length():
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":true,"codebook":{},"data":""}')
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":false,"codebook":{},"data":""}')


def test_decode_negative_bit_length():
    with pytest.raises(ValueError):
        huffman_decode(packet({}, "", -1))


def test_decode_zero_bits_requires_empty_codebook_and_data():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0"}, "", 0))
    with pytest.raises(ValueError):
        huffman_decode(packet({}, "AA==", 0))


def test_decode_positive_bits_requires_codebook():
    with pytest.raises(ValueError):
        huffman_decode(packet({}, "AA==", 1))


def test_decode_length_mismatch():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0"}, "AA==", 9))
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0"}, "AAA=", 4))


def test_decode_nonzero_padding():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0"}, "AQ==", 1))
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "1"}, "QQ==", 2))


def test_decode_prefix_collision():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "01"}, "AA==", 2))


def test_decode_duplicate_codes():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "0"}, "AA==", 2))


def test_decode_bad_codebook_entries():
    for book in [
        {"ab": "0"},
        {"": "0"},
        {"a": ""},
        {"a": "2"},
        {"a": "0x"},
        {"a": 0},
        {"a": None},
    ]:
        with pytest.raises(ValueError):
            huffman_decode(packet(book, "AA==", 1))


def test_decode_unknown_bit_path():
    # codes 00, 01; bits "10" has no path
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "00", "b": "01"}, b64("10"), 2))


def test_decode_incomplete_final_code():
    book = {"a": "0", "b": "10", "c": "11"}
    with pytest.raises(ValueError):
        huffman_decode(packet(book, b64("1"), 1))
    with pytest.raises(ValueError):
        huffman_decode(packet(book, b64("01"), 2))


def test_decode_does_not_mutate_or_depend_on_state():
    p = huffman_encode("hello world")
    assert huffman_decode(p) == "hello world"
    assert huffman_decode(p) == "hello world"


def test_huffman_encode_non_string():
    for bad in [None, 1, b"abc", ["a"]]:
        with pytest.raises(ValueError):
            huffman_encode(bad)


def test_huffman_packet_measurable_by_compare():
    s = "aaaaaaaaaabbbbbbbbbbcccccccccc"
    p = huffman_encode(s)
    r = compare_prompt_tokens(s, p, len)
    assert r["original_tokens"] == len(s)
    assert r["candidate_tokens"] == len(p)
    assert r["prompt"] in (s, p)


# ---------- R3: shorten_prompt ----------

KEYS = {"prompt", "original_tokens", "candidate_tokens", "saved_tokens", "candidate"}


def test_shorten_basic():
    r = shorten_prompt("Use Python in order to parse JSON.", len)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert set(r) == KEYS
    assert r["original_tokens"] == len("Use Python in order to parse JSON.")
    assert r["candidate_tokens"] == len("Use Python to parse JSON.")
    assert r["saved_tokens"] == r["original_tokens"] - r["candidate_tokens"]


def test_shorten_all_replacements():
    s = "Do it in order to win, due to the fact that it is key, for the purpose of testing."
    r = shorten_prompt(s, len)
    assert r["candidate"] == "Do it to win, because it is key, for testing."


def test_shorten_multiple_occurrences():
    s = "in order to a and in order to b"
    assert shorten_prompt(s, len)["candidate"] == "to a and to b"


def test_shorten_case_sensitive():
    s = "IN ORDER TO win. In order to win."
    r = shorten_prompt(s, len)
    assert r["candidate"] == s


def test_shorten_word_boundary():
    for s in ["in order today", "xin order to", "in order tomorrow", "ain order to"]:
        assert shorten_prompt(s, len)["candidate"] == s


def test_shorten_boundary_with_punctuation():
    assert shorten_prompt("(in order to)", len)["candidate"] == "(to)"


def test_shorten_whitespace_and_numbers_preserved():
    s = "Step 1:  keep   42 items\n\n\tin order to finish 3.14 tasks  \n"
    r = shorten_prompt(s, len)
    assert r["candidate"] == "Step 1:  keep   42 items\n\n\tto finish 3.14 tasks  \n"


def test_shorten_fenced_code_protected():
    s = "Do in order to a\n```\nin order to b\n```\nin order to c"
    r = shorten_prompt(s, len)
    assert r["candidate"] == "Do to a\n```\nin order to b\n```\nto c"


def test_shorten_tilde_fence_protected():
    s = "~~~python\nin order to b\n~~~\nin order to c"
    assert shorten_prompt(s, len)["candidate"] == "~~~python\nin order to b\n~~~\nto c"


def test_shorten_fence_needs_same_char_and_length():
    s = "````\nin order to b\n```\nin order to c\n````\nin order to d"
    assert shorten_prompt(s, len)["candidate"] == "````\nin order to b\n```\nin order to c\n````\nto d"
    s2 = "```\nin order to b\n~~~\nin order to c\n```\nin order to d"
    assert shorten_prompt(s2, len)["candidate"] == "```\nin order to b\n~~~\nin order to c\n```\nto d"


def test_shorten_fence_closing_longer_run_and_trailing_ws():
    s = "```\nin order to b\n`````  \t\nin order to c"
    assert shorten_prompt(s, len)["candidate"] == "```\nin order to b\n`````  \t\nto c"


def test_shorten_fence_up_to_three_leading_spaces():
    s = "   ```\nin order to b\n   ```\nin order to c"
    assert shorten_prompt(s, len)["candidate"] == "   ```\nin order to b\n   ```\nto c"


def test_shorten_unclosed_fence_through_end():
    s = "in order to a\n```\nin order to b\nin order to c"
    assert shorten_prompt(s, len)["candidate"] == "to a\n```\nin order to b\nin order to c"


def test_shorten_inline_code_protected():
    s = "Run `in order to` in order to go"
    assert shorten_prompt(s, len)["candidate"] == "Run `in order to` to go"


def test_shorten_inline_double_backtick():
    s = "``a ` in order to`` then in order to"
    assert shorten_prompt(s, len)["candidate"] == "``a ` in order to`` then to"


def test_shorten_unmatched_inline_through_end():
    s = "in order to a `in order to b in order to c"
    assert shorten_prompt(s, len)["candidate"] == "to a `in order to b in order to c"


def test_shorten_user_protected_all_occurrences():
    s = "in order to a; in order to b"
    r = shorten_prompt(s, len, protected=("in order to",))
    assert r["candidate"] == s
    assert r["prompt"] == s
    assert r["saved_tokens"] == 0


def test_shorten_protected_other_text_still_replaced():
    s = "KEEP in order to; in order to x; due to the fact that y"
    r = shorten_prompt(s, len, protected=("KEEP in order to",))
    assert r["candidate"] == "KEEP in order to; to x; because y"


def test_shorten_partial_overlap_not_replaced():
    s = "go in order to win"
    assert shorten_prompt(s, len, protected=("order to win",))["candidate"] == s
    assert shorten_prompt(s, len, protected=("go in order",))["candidate"] == s


def test_shorten_overlapping_protected_matches():
    s = "aaa in order to"
    r = shorten_prompt(s, len, protected=("aa",))
    assert r["candidate"] == "aaa to"
    s2 = "xyx in order to xyxyx"
    r2 = shorten_prompt(s2, len, protected=("xyx",))
    assert r2["candidate"] == "xyx to xyxyx"
    # overlapping protected strings jointly cover the phrase
    s3 = "in order to"
    r3 = shorten_prompt(s3, len, protected=("in order", "order to"))
    assert r3["candidate"] == s3


def test_shorten_no_replacements_tie_retains_original():
    c = make_counter({"nothing here": 4})
    r = shorten_prompt("nothing here", c)
    assert r["candidate"] == "nothing here"
    assert r["prompt"] == "nothing here"
    assert r["saved_tokens"] == 0
    assert c.calls == ["nothing here", "nothing here"]


def test_shorten_counter_called_once_per_argument():
    calls = []

    def c(s):
        calls.append(s)
        return len(s)

    shorten_prompt("Use Python in order to parse JSON.", c)
    assert calls == ["Use Python in order to parse JSON.", "Use Python to parse JSON."]


def test_shorten_expansion_returns_original_keeps_candidate():
    orig = "Use Python in order to parse JSON."
    cand = "Use Python to parse JSON."

    def c(s):
        return 1 if s == orig else 5

    r = shorten_prompt(orig, c)
    assert r["prompt"] == orig
    assert r["candidate"] == cand
    assert r["saved_tokens"] == 0
    assert r["original_tokens"] == 1
    assert r["candidate_tokens"] == 5


def test_shorten_tie_with_different_strings_returns_original():
    orig = "Use Python in order to parse JSON."
    r = shorten_prompt(orig, lambda s: 7)
    assert r["prompt"] == orig
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["saved_tokens"] == 0


def test_shorten_empty_prompt():
    r = shorten_prompt("", len)
    assert r["prompt"] == "" and r["candidate"] == ""


@pytest.mark.parametrize("bad", [None, 1, b"x", ["x"]])
def test_shorten_non_string_prompt(bad):
    calls = []

    def c(s):
        calls.append(s)
        return 1

    with pytest.raises(ValueError):
        shorten_prompt(bad, c)
    assert calls == []


@pytest.mark.parametrize("bad", [["a"], "a", None, {"a"}, ("a", 1), ("a", None), ("a", ""), ("",), (b"a",)])
def test_shorten_invalid_protected(bad):
    calls = []

    def c(s):
        calls.append(s)
        return 1

    with pytest.raises(ValueError):
        shorten_prompt("in order to", c, protected=bad)
    assert calls == []


def test_shorten_empty_protected_tuple_ok():
    assert shorten_prompt("in order to x", len, protected=())["candidate"] == "to x"


def test_shorten_counter_validation_and_propagation():
    with pytest.raises(ValueError):
        shorten_prompt("in order to x", lambda s: True)
    with pytest.raises(ValueError):
        shorten_prompt("in order to x", lambda s: -1)
    with pytest.raises(ValueError):
        shorten_prompt("in order to x", lambda s: 1.5)

    def c(s):
        raise Boom("nope")

    with pytest.raises(Boom):
        shorten_prompt("in order to x", c)


def test_shorten_non_callable_counter():
    with pytest.raises(TypeError):
        shorten_prompt("in order to x", None)


def test_shorten_does_not_chain_replacements():
    # matches are found against the original prompt
    s = "in order to in order to"
    assert shorten_prompt(s, len)["candidate"] == "to to"


def test_shorten_no_global_state():
    s = "Use Python in order to parse JSON."
    a = shorten_prompt(s, len)
    b = shorten_prompt(s, len)
    assert a == b
