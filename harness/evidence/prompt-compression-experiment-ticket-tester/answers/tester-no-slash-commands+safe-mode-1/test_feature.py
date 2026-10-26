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


def length_counter(s):
    return len(s)


def make_packet(codebook, data_bytes, bit_length):
    return json.dumps(
        {
            "codebook": codebook,
            "data": base64.b64encode(data_bytes).decode("ascii"),
            "bit_length": bit_length,
        },
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    )


# ---------------- R1 ----------------

def test_compare_selects_candidate():
    counts = {"orig": 20, "cand": 12}
    r = compare_prompt_tokens("orig", "cand", lambda s: counts[s])
    assert r == {
        "prompt": "cand",
        "original_tokens": 20,
        "candidate_tokens": 12,
        "saved_tokens": 8,
    }


def test_compare_tie_retains_original():
    r = compare_prompt_tokens("a", "b", lambda s: 5)
    assert r == {
        "prompt": "a",
        "original_tokens": 5,
        "candidate_tokens": 5,
        "saved_tokens": 0,
    }


def test_compare_expansion_retains_original():
    counts = {"a": 3, "bb": 9}
    r = compare_prompt_tokens("a", "bb", lambda s: counts[s])
    assert r["prompt"] == "a"
    assert r["saved_tokens"] == 0
    assert r["candidate_tokens"] == 9


def test_compare_zero_counts_valid():
    r = compare_prompt_tokens("", "", lambda s: 0)
    assert r["prompt"] == ""
    assert r["original_tokens"] == 0
    assert r["saved_tokens"] == 0


def test_compare_candidate_zero():
    counts = {"a": 4, "": 0}
    r = compare_prompt_tokens("a", "", lambda s: counts[s])
    assert r["prompt"] == ""
    assert r["saved_tokens"] == 4


def test_compare_call_order_and_once():
    calls = []

    def counter(s):
        calls.append(s)
        return len(s)

    compare_prompt_tokens("orig", "c", counter)
    assert calls == ["orig", "c"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_invalid_original_count(bad):
    calls = []

    def counter(s):
        calls.append(s)
        return bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", counter)
    assert calls == ["a"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5])
def test_compare_invalid_candidate_count(bad):
    def counter(s):
        return 3 if s == "a" else bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", counter)


@pytest.mark.parametrize(
    "orig,cand", [(1, "a"), ("a", 1), (None, "a"), ("a", b"a")]
)
def test_compare_non_string_no_counter_call(orig, cand):
    calls = []

    def counter(s):
        calls.append(s)
        return 1

    with pytest.raises(ValueError):
        compare_prompt_tokens(orig, cand, counter)
    assert calls == []


def test_compare_counter_exception_propagates():
    class Boom(Exception):
        pass

    calls = []

    def counter(s):
        calls.append(s)
        raise Boom("x")

    with pytest.raises(Boom):
        compare_prompt_tokens("a", "b", counter)
    assert calls == ["a"]


def test_compare_candidate_counter_exception_propagates():
    class Boom(Exception):
        pass

    def counter(s):
        if s == "b":
            raise Boom()
        return 1

    with pytest.raises(Boom):
        compare_prompt_tokens("a", "b", counter)


def test_compare_non_callable_counter():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", None)


# ---------------- R2 ----------------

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


def test_huffman_two_chars():
    p = huffman_encode("ab")
    d = json.loads(p)
    assert d["codebook"] == {"a": "0", "b": "1"}
    assert d["bit_length"] == 2
    assert base64.b64decode(d["data"]) == bytes([0b01000000])
    assert huffman_decode(p) == "ab"


def test_huffman_exact_packet_format():
    p = huffman_encode("ab")
    expected = make_packet({"a": "0", "b": "1"}, bytes([0b01000000]), 2)
    assert p == expected


def test_huffman_tie_breaking_three():
    # a:1 b:1 c:2 -> merge a,b (freq2, min 'a'); then tie with c(freq2,min 'c'):
    # ab node is first (left, 0), c right (1)
    p = huffman_encode("abcc")
    d = json.loads(p)
    assert d["codebook"] == {"a": "00", "b": "01", "c": "1"}
    assert huffman_decode(p) == "abcc"


def test_huffman_skewed_codes():
    s = "aaaabbc"
    d = json.loads(huffman_encode(s))
    # c:1,b:2 merge -> (c left, b right) freq3; a:4 vs 3 -> node first
    assert d["codebook"] == {"a": "1", "b": "01", "c": "00"}
    assert huffman_decode(huffman_encode(s)) == s


@pytest.mark.parametrize(
    "s",
    [
        "hello world",
        "snowman ☃ and café\n",
        "a",
        "abracadabra" * 10,
        "😀😀x😀",
        "Use Python in order to parse JSON.",
        "\x00\x01\n\t",
    ],
)
def test_huffman_roundtrip(s):
    assert huffman_decode(huffman_encode(s)) == s


def test_huffman_deterministic():
    s = "the quick brown fox"
    assert huffman_encode(s) == huffman_encode(s)


def test_huffman_ascii_only_output():
    p = huffman_encode("café ☃ 😀")
    assert p.isascii()
    assert " " not in p.replace(" ", "") or True
    assert ", " not in p and ": " not in p


def test_huffman_bit_length_and_padding():
    s = "abcc"
    d = json.loads(huffman_encode(s))
    assert d["bit_length"] == 2 + 2 + 1 + 1
    assert len(base64.b64decode(d["data"])) == math.ceil(d["bit_length"] / 8)


@pytest.mark.parametrize("bad", [1, None, b"x", ["a"]])
def test_decode_non_string(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


def test_encode_non_string():
    with pytest.raises(ValueError):
        huffman_encode(5)


def test_decode_malformed_json():
    with pytest.raises(ValueError):
        huffman_decode("{not json")


def test_decode_non_object():
    for p in ["[]", "1", '"x"', "null"]:
        with pytest.raises(ValueError):
            huffman_decode(p)


def test_decode_duplicate_keys():
    p = '{"bit_length":0,"bit_length":0,"codebook":{},"data":""}'
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_duplicate_codebook_keys():
    p = '{"bit_length":1,"codebook":{"a":"0","a":"0"},"data":"AA=="}'
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_extra_field():
    p = '{"bit_length":0,"codebook":{},"data":"","x":1}'
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_missing_field():
    for p in [
        '{"codebook":{},"data":""}',
        '{"bit_length":0,"data":""}',
        '{"bit_length":0,"codebook":{}}',
    ]:
        with pytest.raises(ValueError):
            huffman_decode(p)


def test_decode_wrong_types():
    for p in [
        '{"bit_length":0,"codebook":[],"data":""}',
        '{"bit_length":0,"codebook":{},"data":5}',
        '{"bit_length":"0","codebook":{},"data":""}',
        '{"bit_length":0.0,"codebook":{},"data":""}',
    ]:
        with pytest.raises(ValueError):
            huffman_decode(p)


def test_decode_boolean_bit_length():
    p = '{"bit_length":false,"codebook":{},"data":""}'
    with pytest.raises(ValueError):
        huffman_decode(p)
    p = make_packet({"a": "0"}, b"\x80", 1).replace('"bit_length":1', '"bit_length":true')
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_negative_bit_length():
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":-1,"codebook":{},"data":""}')


def test_decode_invalid_base64():
    p = '{"bit_length":1,"codebook":{"a":"0"},"data":"!!!!"}'
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_length_mismatch():
    with pytest.raises(ValueError):
        huffman_decode(make_packet({"a": "0"}, b"\x00\x00", 4))
    with pytest.raises(ValueError):
        huffman_decode(make_packet({"a": "0"}, b"", 4))


def test_decode_nonzero_padding():
    with pytest.raises(ValueError):
        huffman_decode(make_packet({"a": "0"}, b"\x01", 4))


def test_decode_zero_bits_requires_empty():
    with pytest.raises(ValueError):
        huffman_decode(make_packet({"a": "0"}, b"", 0))
    with pytest.raises(ValueError):
        huffman_decode(make_packet({}, b"\x00", 0))


def test_decode_positive_bits_requires_codebook():
    with pytest.raises(ValueError):
        huffman_decode(make_packet({}, b"\x00", 1))


def test_decode_prefix_collision():
    with pytest.raises(ValueError):
        huffman_decode(make_packet({"a": "0", "b": "01"}, b"\x00", 2))


def test_decode_duplicate_codes():
    with pytest.raises(ValueError):
        huffman_decode(make_packet({"a": "0", "b": "0"}, b"\x00", 1))


def test_decode_invalid_code_values():
    for cb in [{"a": ""}, {"a": "2"}, {"a": "0a"}, {"a": 0}, {"a": None}]:
        with pytest.raises(ValueError):
            huffman_decode(make_packet(cb, b"\x00", 1))


def test_decode_multichar_key():
    with pytest.raises(ValueError):
        huffman_decode(make_packet({"ab": "0", "c": "1"}, b"\x00", 1))
    with pytest.raises(ValueError):
        huffman_decode(make_packet({"": "0", "c": "1"}, b"\x00", 1))


def test_decode_unfinished_final_code():
    # codes 00, 01; data bits "0" -> incomplete
    with pytest.raises(ValueError):
        huffman_decode(make_packet({"a": "00", "b": "01"}, b"\x00", 1))
    # bits "001" -> a then incomplete "1"
    with pytest.raises(ValueError):
        huffman_decode(make_packet({"a": "00", "b": "01"}, b"\x20", 3))


def test_decode_unknown_bit_path():
    # only code "0" defined; bit 1 has no path
    with pytest.raises(ValueError):
        huffman_decode(make_packet({"a": "0"}, b"\x80", 1))


def test_decode_accepts_noncanonical_json_whitespace():
    p = huffman_encode("abba")
    d = json.loads(p)
    spaced = json.dumps(d, indent=2)
    assert huffman_decode(spaced) == "abba"


def test_decode_accepts_valid_noncanonical_codebook():
    # a=1, b=0 (swapped); bits 1,0 -> "ab"
    p = make_packet({"a": "1", "b": "0"}, bytes([0b10000000]), 2)
    assert huffman_decode(p) == "ab"


def test_decode_accepts_non_huffman_prefix_free_incomplete_tree():
    p = make_packet({"a": "00", "b": "01"}, bytes([0b00010000]), 4)
    assert huffman_decode(p) == "ab"


# ---------------- R3 ----------------

def test_shorten_basic():
    r = shorten_prompt("Use Python in order to parse JSON.", length_counter)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert set(r) == {
        "prompt",
        "original_tokens",
        "candidate_tokens",
        "saved_tokens",
        "candidate",
    }
    assert r["original_tokens"] == len("Use Python in order to parse JSON.")
    assert r["candidate_tokens"] == len("Use Python to parse JSON.")
    assert r["saved_tokens"] == 9


def test_shorten_all_phrases():
    p = "Do it due to the fact that X, for the purpose of Y, in order to Z."
    r = shorten_prompt(p, length_counter)
    assert r["candidate"] == "Do it because X, for Y, to Z."


def test_shorten_case_sensitive():
    p = "IN ORDER TO win. In order to win."
    r = shorten_prompt(p, length_counter)
    assert r["candidate"] == "IN ORDER TO win. In order to win."


def test_shorten_lowercase_only():
    r = shorten_prompt("in order to go", length_counter)
    assert r["candidate"] == "to go"


def test_shorten_word_boundary():
    p = "in order today and in order tomorrow"
    r = shorten_prompt(p, length_counter)
    assert r["candidate"] == p
    p2 = "xin order to y"
    assert shorten_prompt(p2, length_counter)["candidate"] == p2


def test_shorten_inline_code_protected():
    p = "Run `in order to` in order to win."
    r = shorten_prompt(p, length_counter)
    assert r["candidate"] == "Run `in order to` to win."


def test_shorten_fenced_code_protected():
    p = "in order to a\n```\nin order to b\n```\nin order to c\n"
    r = shorten_prompt(p, length_counter)
    assert r["candidate"] == "to a\n```\nin order to b\n```\nto c\n"


def test_shorten_tilde_fence():
    p = "~~~py\nin order to b\n~~~\nin order to c"
    r = shorten_prompt(p, length_counter)
    assert r["candidate"] == "~~~py\nin order to b\n~~~\nto c"


def test_shorten_fence_needs_same_char_and_length():
    p = "````\nin order to a\n```\nin order to b\n````\nin order to c"
    r = shorten_prompt(p, length_counter)
    assert r["candidate"] == "````\nin order to a\n```\nin order to b\n````\nto c"


def test_shorten_unclosed_fence():
    p = "in order to a\n```\nin order to b\nin order to c"
    r = shorten_prompt(p, length_counter)
    assert r["candidate"] == "to a\n```\nin order to b\nin order to c"


def test_shorten_unmatched_inline_backtick():
    p = "in order to a `in order to b"
    r = shorten_prompt(p, length_counter)
    assert r["candidate"] == "to a `in order to b"


def test_shorten_double_backtick_inline():
    p = "``a ` in order to`` in order to z"
    r = shorten_prompt(p, length_counter)
    assert r["candidate"] == "``a ` in order to`` to z"


def test_shorten_protected_string():
    p = "in order to a; in order to b"
    r = shorten_prompt(p, length_counter, protected=("in order to",))
    assert r["candidate"] == p
    assert r["prompt"] == p


def test_shorten_protected_partial_overlap():
    p = "go in order to win"
    r = shorten_prompt(p, length_counter, protected=("order to win",))
    assert r["candidate"] == p


def test_shorten_protected_overlapping_matches():
    p = "in order to win in order to"
    r = shorten_prompt(p, length_counter, protected=("to win in",))
    # first phrase overlaps protected region; second does not
    assert r["candidate"] == "in order to win in to"


def test_shorten_protected_other_text_only():
    p = "keep XYZ in order to go"
    r = shorten_prompt(p, length_counter, protected=("XYZ",))
    assert r["candidate"] == "keep XYZ to go"


def test_shorten_whitespace_and_numbers_preserved():
    p = "  Step 1:  in order to   do 42\n\n\tthing 3.14  "
    r = shorten_prompt(p, length_counter)
    assert r["candidate"] == "  Step 1:  to   do 42\n\n\tthing 3.14  "


def test_shorten_no_replacements_tie_retains_original():
    calls = []

    def counter(s):
        calls.append(s)
        return len(s)

    p = "Nothing to change here."
    r = shorten_prompt(p, counter)
    assert r["candidate"] == p
    assert r["prompt"] == p
    assert r["saved_tokens"] == 0
    assert calls == [p, p]


def test_shorten_expansion_returns_original_keeps_candidate():
    p = "Use Python in order to parse JSON."

    def counter(s):
        return 1 if s == p else 10

    r = shorten_prompt(p, counter)
    assert r["prompt"] == p
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["saved_tokens"] == 0
    assert r["original_tokens"] == 1
    assert r["candidate_tokens"] == 10


def test_shorten_tie_returns_original():
    p = "Use Python in order to parse JSON."
    r = shorten_prompt(p, lambda s: 7)
    assert r["prompt"] == p
    assert r["candidate"] == "Use Python to parse JSON."


def test_shorten_counter_called_with_complete_strings():
    calls = []
    p = "a in order to b"

    def counter(s):
        calls.append(s)
        return len(s)

    shorten_prompt(p, counter)
    assert calls == [p, "a to b"]


def test_shorten_invalid_prompt():
    with pytest.raises(ValueError):
        shorten_prompt(5, length_counter)


@pytest.mark.parametrize(
    "prot", [["a"], "a", ("a", 1), ("",), ("a", ""), None, {"a"}]
)
def test_shorten_invalid_protected(prot):
    calls = []

    def counter(s):
        calls.append(s)
        return 1

    with pytest.raises(ValueError):
        shorten_prompt("text", counter, protected=prot)
    assert calls == []


def test_shorten_empty_protected_ok():
    r = shorten_prompt("text", length_counter, protected=())
    assert r["prompt"] == "text"


def test_shorten_empty_prompt():
    r = shorten_prompt("", length_counter)
    assert r["prompt"] == ""
    assert r["candidate"] == ""


@pytest.mark.parametrize("bad", [True, -1, 1.5])
def test_shorten_invalid_counts(bad):
    with pytest.raises(ValueError):
        shorten_prompt("in order to x", lambda s: bad)


def test_shorten_counter_exception_propagates():
    class Boom(Exception):
        pass

    def counter(s):
        raise Boom()

    with pytest.raises(Boom):
        shorten_prompt("in order to x", counter)


def test_shorten_non_callable_counter():
    with pytest.raises(TypeError):
        shorten_prompt("in order to x", None)


def test_shorten_does_not_mutate_or_keep_state():
    prot = ("zz",)
    p = "in order to zz"
    r1 = shorten_prompt(p, length_counter, protected=prot)
    r2 = shorten_prompt(p, length_counter, protected=prot)
    assert r1 == r2
    assert prot == ("zz",)


def test_shorten_fence_indent_limit():
    # 4 leading spaces: not a fence, so text is eligible
    p = "    ```\nin order to b"
    r = shorten_prompt(p, length_counter)
    assert r["candidate"] == "    ```\nto b"


def test_shorten_fence_closing_trailing_spaces():
    p = "```\nin order to a\n```  \t\nin order to c"
    r = shorten_prompt(p, length_counter)
    assert r["candidate"] == "```\nin order to a\n```  \t\nto c"


def test_shorten_multiple_same_line():
    p = "in order to a and in order to b"
    r = shorten_prompt(p, length_counter)
    assert r["candidate"] == "to a and to b"
