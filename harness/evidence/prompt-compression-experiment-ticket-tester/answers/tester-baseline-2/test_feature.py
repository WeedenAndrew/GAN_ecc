import json
import base64
import math

import pytest

from feature import (
    compare_prompt_tokens,
    huffman_encode,
    huffman_decode,
    shorten_prompt,
)


class Recorder:
    def __init__(self, fn=len):
        self.fn = fn
        self.calls = []

    def __call__(self, s):
        self.calls.append(s)
        return self.fn(s)


def table_counter(mapping):
    calls = []

    def counter(s):
        calls.append(s)
        return mapping[s]

    counter.calls = calls
    return counter


# ---------------------------------------------------------------- R1

def test_compare_selects_candidate_when_lower():
    c = table_counter({"orig": 20, "cand": 12})
    r = compare_prompt_tokens("orig", "cand", c)
    assert r == {
        "prompt": "cand",
        "original_tokens": 20,
        "candidate_tokens": 12,
        "saved_tokens": 8,
    }
    assert c.calls == ["orig", "cand"]


def test_compare_tie_retains_original():
    c = table_counter({"orig": 5, "cand": 5})
    r = compare_prompt_tokens("orig", "cand", c)
    assert r == {
        "prompt": "orig",
        "original_tokens": 5,
        "candidate_tokens": 5,
        "saved_tokens": 0,
    }


def test_compare_expansion_retains_original():
    c = table_counter({"orig": 5, "cand": 9})
    r = compare_prompt_tokens("orig", "cand", c)
    assert r["prompt"] == "orig"
    assert r["original_tokens"] == 5
    assert r["candidate_tokens"] == 9
    assert r["saved_tokens"] == 0


def test_compare_exact_keys():
    r = compare_prompt_tokens("a", "b", lambda s: 1)
    assert set(r.keys()) == {"prompt", "original_tokens", "candidate_tokens", "saved_tokens"}


def test_compare_zero_counts_valid():
    r = compare_prompt_tokens("a", "", lambda s: 0)
    assert r["original_tokens"] == 0
    assert r["candidate_tokens"] == 0
    assert r["saved_tokens"] == 0
    assert r["prompt"] == "a"


def test_compare_candidate_zero_saves_all():
    r = compare_prompt_tokens("abc", "", len)
    assert r["prompt"] == ""
    assert r["saved_tokens"] == 3


def test_compare_empty_strings_allowed():
    r = compare_prompt_tokens("", "", len)
    assert r == {"prompt": "", "original_tokens": 0, "candidate_tokens": 0, "saved_tokens": 0}


@pytest.mark.parametrize("orig,cand", [(1, "a"), ("a", 1), (None, "a"), ("a", None), (b"a", "a"), ("a", b"a")])
def test_compare_non_string_rejected_before_counter(orig, cand):
    rec = Recorder()
    with pytest.raises(ValueError):
        compare_prompt_tokens(orig, cand, rec)
    assert rec.calls == []


@pytest.mark.parametrize("bad", [-1, 1.5, True, False, "3", None, 2.0])
def test_compare_invalid_original_count_stops_immediately(bad):
    calls = []

    def counter(s):
        calls.append(s)
        return bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", counter)
    assert calls == ["a"]


@pytest.mark.parametrize("bad", [-1, 1.5, True, False, "3", None])
def test_compare_invalid_candidate_count(bad):
    calls = []

    def counter(s):
        calls.append(s)
        return 3 if s == "a" else bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", counter)
    assert calls == ["a", "b"]


class Boom(Exception):
    pass


def test_compare_counter_exception_propagates_on_original():
    err = Boom("x")
    calls = []

    def counter(s):
        calls.append(s)
        raise err

    with pytest.raises(Boom) as ei:
        compare_prompt_tokens("a", "b", counter)
    assert ei.value is err
    assert calls == ["a"]


def test_compare_counter_exception_propagates_on_candidate():
    err = Boom("y")

    def counter(s):
        if s == "b":
            raise err
        return 1

    with pytest.raises(Boom) as ei:
        compare_prompt_tokens("a", "b", counter)
    assert ei.value is err


def test_compare_non_callable_counter_typeerror():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", None)
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", 5)


# ---------------------------------------------------------------- R2

def test_encode_empty_packet():
    assert huffman_encode("") == '{"bit_length":0,"codebook":{},"data":""}'
    assert huffman_decode(huffman_encode("")) == ""


def test_encode_single_char_code_zero():
    p = huffman_encode("aaaa")
    assert p == '{"bit_length":4,"codebook":{"a":"0"},"data":"AA=="}'
    assert huffman_decode(p) == "aaaa"


def test_encode_ab_exact():
    p = huffman_encode("ab")
    assert p == '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'
    assert huffman_decode(p) == "ab"


def test_encode_tie_break_by_lowest_codepoint():
    p = json.loads(huffman_encode("aabbc"))
    assert p["codebook"] == {"b": "0", "c": "10", "a": "11"}
    assert p["bit_length"] == 2 * 2 + 2 * 1 + 1 * 2
    assert huffman_decode(huffman_encode("aabbc")) == "aabbc"


def test_encode_tie_break_independent_of_order():
    assert huffman_encode("abcd") == huffman_encode("abcd")
    p = json.loads(huffman_encode("dcba"))
    assert p["codebook"] == {"a": "00", "b": "01", "c": "10", "d": "11"}


def test_encode_deterministic():
    s = "the quick brown fox jumps over the lazy dog"
    assert huffman_encode(s) == huffman_encode(s)


def test_encode_roundtrip_various():
    samples = [
        "",
        "a",
        "aaaa",
        "ab",
        "abracadabra",
        "snowman ☃ and café\n",
        "Use Python in order to parse JSON.",
        "😀 emoji and 日本語 text",
        "line1\nline2\r\n\ttabbed \"quoted\" \\ back",
        "".join(chr(i) for i in range(32, 127)) * 3,
        "x" * 1000 + "y" * 10 + "z",
    ]
    for s in samples:
        assert huffman_decode(huffman_encode(s)) == s


def test_encode_format_ascii_and_compact():
    s = "snowman ☃ and café\n"
    p = huffman_encode(s)
    assert p.isascii()
    obj = json.loads(p)
    assert set(obj.keys()) == {"codebook", "data", "bit_length"}
    expected = json.dumps(obj, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    assert p == expected


def test_encode_structure_properties():
    s = "mississippi river ☃☃"
    obj = json.loads(huffman_encode(s))
    cb = obj["codebook"]
    assert set(cb.keys()) == set(s)
    codes = list(cb.values())
    assert all(c and set(c) <= {"0", "1"} for c in codes)
    assert len(set(codes)) == len(codes)
    for a in codes:
        for b in codes:
            if a is not b:
                assert not (a != b and b.startswith(a))
    total = sum(len(cb[ch]) for ch in s)
    assert obj["bit_length"] == total
    raw = base64.b64decode(obj["data"], validate=True)
    assert len(raw) == math.ceil(total / 8)
    bits = "".join(format(b, "08b") for b in raw)
    assert bits[:total] == "".join(cb[ch] for ch in s)
    assert set(bits[total:]) <= {"0"}


def test_encode_non_string():
    for bad in (None, 1, b"a", ["a"]):
        with pytest.raises(ValueError):
            huffman_encode(bad)


def test_decode_non_string():
    for bad in (None, 1, b"{}", {}):
        with pytest.raises(ValueError):
            huffman_decode(bad)


def pk(codebook, data, bit_length, **extra):
    d = {"codebook": codebook, "data": data, "bit_length": bit_length}
    d.update(extra)
    return json.dumps(d)


def test_decode_noncanonical_formatting_accepted():
    p = '{ "data" : "QA==", "bit_length" : 2, "codebook" : {"b":"1", "a":"0"} }'
    assert huffman_decode(p) == "ab"


def test_decode_valid_incomplete_prefix_free_codebook():
    # codes 00, 01 ; bits 0001 -> "ab"
    assert huffman_decode(pk({"a": "00", "b": "01"}, "EA==", 4)) == "ab"


def test_decode_rejects_malformed_json():
    for bad in ["", "{", "not json", '{"codebook":{},"data":"","bit_length":0', "null"]:
        with pytest.raises(ValueError):
            huffman_decode(bad)


def test_decode_rejects_duplicate_keys():
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":0,"bit_length":0,"codebook":{},"data":""}')
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":2,"codebook":{"a":"0","a":"0","b":"1"},"data":"QA=="}')


def test_decode_rejects_non_object():
    for bad in ["[]", '"x"', "5", "true"]:
        with pytest.raises(ValueError):
            huffman_decode(bad)


def test_decode_rejects_missing_fields():
    with pytest.raises(ValueError):
        huffman_decode('{"codebook":{},"data":""}')
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":0,"data":""}')
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":0,"codebook":{}}')


def test_decode_rejects_extra_fields():
    with pytest.raises(ValueError):
        huffman_decode(pk({}, "", 0, extra=1))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0", "b": "1"}, "QA==", 2, version=1))


def test_decode_rejects_wrong_types():
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, 5, 4))
    with pytest.raises(ValueError):
        huffman_decode(pk([], "", 0))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "AA==", "4"))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "AA==", 4.0))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": 0}, "AA==", 4))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": None}, "AA==", 4))


def test_decode_rejects_invalid_base64():
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "!!!!", 4))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "A", 4))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "AA=", 4))


def test_decode_rejects_bool_and_negative_bit_length():
    with pytest.raises(ValueError):
        huffman_decode(pk({}, "", False))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "AA==", True))
    with pytest.raises(ValueError):
        huffman_decode(pk({}, "", -1))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "AA==", -4))


def test_decode_rejects_nonzero_padding():
    # bit_length 2 but trailing bits set (0x41 = 01000001)
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0", "b": "1"}, "QQ==", 2))


def test_decode_rejects_length_mismatch():
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0", "b": "1"}, "QAA=", 2))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0", "b": "1"}, "", 2))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0", "b": "1"}, "QA==", 9))


def test_decode_zero_bit_length_requires_empty():
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "", 0))
    with pytest.raises(ValueError):
        huffman_decode(pk({}, "AA==", 0))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "AA==", 0))


def test_decode_positive_bit_length_requires_codebook():
    with pytest.raises(ValueError):
        huffman_decode(pk({}, "AA==", 4))


def test_decode_rejects_bad_codebook_entries():
    with pytest.raises(ValueError):
        huffman_decode(pk({"ab": "0"}, "AA==", 4))
    with pytest.raises(ValueError):
        huffman_decode(pk({"": "0"}, "AA==", 4))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": ""}, "AA==", 4))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "2"}, "AA==", 4))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0x"}, "AA==", 4))


def test_decode_rejects_prefix_collision():
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0", "b": "01"}, "AA==", 4))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "1", "b": "10"}, "gA==", 2))


def test_decode_rejects_duplicate_codes():
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0", "b": "0"}, "AA==", 4))


def test_decode_rejects_unknown_bit_path():
    # codes 00, 01; bit "1" has no path
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "00", "b": "01"}, "gA==", 1))


def test_decode_rejects_incomplete_final_code():
    # codes 00, 01, 1 ; single bit "0" is an unfinished code
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "00", "b": "01", "c": "1"}, "AA==", 1))
    # "a" then dangling "0"
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "00", "b": "01", "c": "1"}, "AA==", 3))


# ---------------------------------------------------------------- R3

def test_shorten_basic_example():
    r = shorten_prompt("Use Python in order to parse JSON.", len)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["original_tokens"] == len("Use Python in order to parse JSON.")
    assert r["candidate_tokens"] == len("Use Python to parse JSON.")
    assert r["saved_tokens"] == 9
    assert set(r.keys()) == {
        "prompt", "original_tokens", "candidate_tokens", "saved_tokens", "candidate"
    }


def test_shorten_counter_calls_once_each_original_first():
    rec = Recorder()
    p = "Use Python in order to parse JSON."
    shorten_prompt(p, rec)
    assert rec.calls == [p, "Use Python to parse JSON."]


def test_shorten_all_replacements():
    p = "Do it in order to win, due to the fact that it is good, for the purpose of fun."
    r = shorten_prompt(p, len)
    assert r["candidate"] == "Do it to win, because it is good, for fun."


def test_shorten_multiple_occurrences():
    p = "in order to a; in order to b"
    assert shorten_prompt(p, len)["candidate"] == "to a; to b"


def test_shorten_case_sensitive():
    p = "IN ORDER TO and In Order To"
    r = shorten_prompt(p, len)
    assert r["candidate"] == p
    assert r["prompt"] == p
    assert r["saved_tokens"] == 0


def test_shorten_word_boundaries():
    for p in ["in order today", "begin order to", "in order tomorrow", "xin order to", "in order too"]:
        assert shorten_prompt(p, len)["candidate"] == p
    assert shorten_prompt("(in order to)", len)["candidate"] == "(to)"


def test_shorten_fenced_code_protected():
    p = "```\nin order to\n```\nin order to go"
    assert shorten_prompt(p, len)["candidate"] == "```\nin order to\n```\nto go"


def test_shorten_fenced_code_with_language_and_indent():
    p = "   ```python\nin order to\n   ```\nin order to go"
    assert shorten_prompt(p, len)["candidate"] == "   ```python\nin order to\n   ```\nto go"


def test_shorten_tilde_fence():
    p = "~~~\nin order to\n~~~\nin order to go"
    assert shorten_prompt(p, len)["candidate"] == "~~~\nin order to\n~~~\nto go"


def test_shorten_fence_requires_same_char_and_length():
    # closing run shorter than opener does not close; ``` does not close ~~~
    p = "````\nin order to\n```\nin order to\n````\nin order to go"
    assert shorten_prompt(p, len)["candidate"] == "````\nin order to\n```\nin order to\n````\nto go"
    p2 = "~~~\nin order to\n```\nin order to\n~~~\nin order to go"
    assert shorten_prompt(p2, len)["candidate"] == "~~~\nin order to\n```\nin order to\n~~~\nto go"


def test_shorten_unclosed_fence_protected_to_end():
    p = "in order to a\n```\nin order to b\nin order to c"
    assert shorten_prompt(p, len)["candidate"] == "to a\n```\nin order to b\nin order to c"


def test_shorten_inline_code_protected():
    p = "`in order to` in order to go"
    assert shorten_prompt(p, len)["candidate"] == "`in order to` to go"


def test_shorten_inline_double_backtick():
    p = "``a ` in order to b`` in order to go"
    assert shorten_prompt(p, len)["candidate"] == "``a ` in order to b`` to go"


def test_shorten_unmatched_inline_run_protects_to_end():
    p = "in order to a `in order to b in order to c"
    assert shorten_prompt(p, len)["candidate"] == "to a `in order to b in order to c"


def test_shorten_protected_strings():
    p = "in order to x in order to y"
    r = shorten_prompt(p, len, protected=("in order to",))
    assert r["candidate"] == p
    assert r["prompt"] == p


def test_shorten_protected_partial_literal():
    p = "keep ORDERID in order to go; in order to stop"
    r = shorten_prompt(p, len, protected=("go; in order",))
    assert r["candidate"] == "keep ORDERID to go; in order to stop"


def test_shorten_partial_overlap_not_replaced():
    p = "in order to go"
    assert shorten_prompt(p, len, protected=("order",))["candidate"] == p
    assert shorten_prompt(p, len, protected=("to go",))["candidate"] == p
    assert shorten_prompt(p, len, protected=("in o",))["candidate"] == p


def test_shorten_overlapping_protected_matches():
    p = "in order to in order to"
    # protected "to in" overlaps both phrase occurrences partially
    assert shorten_prompt(p, len, protected=("to in",))["candidate"] == p
    # overlapping protected matches of "aa" inside "aaa"
    q = "aaa in order to"
    assert shorten_prompt(q, len, protected=("aa",))["candidate"] == "aaa to"
    p3 = "in order to in order to"
    assert shorten_prompt(p3, len, protected=("order to in order", "to in o"))["candidate"] == p3


def test_shorten_preserves_numbers_whitespace_order():
    p = "Step 1:  in order to  run 42 tests\n\n  Step 2: due to the fact that\t3.14 > 3\n"
    r = shorten_prompt(p, len)
    assert r["candidate"] == "Step 1:  to  run 42 tests\n\n  Step 2: because\t3.14 > 3\n"


def test_shorten_no_replacements_tie_retains_original():
    rec = Recorder()
    p = "Nothing to change here."
    r = shorten_prompt(p, rec)
    assert r["candidate"] == p
    assert r["prompt"] == p
    assert r["saved_tokens"] == 0
    assert rec.calls == [p, p]


def test_shorten_expansion_returns_original_keeps_candidate():
    p = "Use Python in order to parse JSON."
    r = shorten_prompt(p, lambda s: 1000 - len(s))
    assert r["prompt"] == p
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["saved_tokens"] == 0
    assert r["candidate_tokens"] > r["original_tokens"]


def test_shorten_tie_returns_original():
    p = "Use Python in order to parse JSON."
    r = shorten_prompt(p, lambda s: 7)
    assert r["prompt"] == p
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["saved_tokens"] == 0


def test_shorten_empty_prompt():
    r = shorten_prompt("", len)
    assert r["prompt"] == ""
    assert r["candidate"] == ""


def test_shorten_unicode_boundaries():
    # Unicode word chars adjacent to phrase block the match (like re \b)
    assert shorten_prompt("éin order to", len)["candidate"] == "éin order to"
    assert shorten_prompt("in order toé", len)["candidate"] == "in order toé"
    assert shorten_prompt("«in order to»", len)["candidate"] == "«to»"


@pytest.mark.parametrize("bad", [None, 5, b"x", ["a"]])
def test_shorten_non_string_prompt(bad):
    rec = Recorder()
    with pytest.raises(ValueError):
        shorten_prompt(bad, rec)
    assert rec.calls == []


@pytest.mark.parametrize("bad", [["a"], "a", None, ("a", 1), ("",), ("a", ""), (None,), 5, {"a"}])
def test_shorten_invalid_protected(bad):
    rec = Recorder()
    with pytest.raises(ValueError):
        shorten_prompt("hello", rec, protected=bad)
    assert rec.calls == []


def test_shorten_empty_protected_tuple_ok():
    assert shorten_prompt("in order to", len, protected=())["candidate"] == "to"


def test_shorten_counter_validation_propagates():
    for bad in (-1, 1.5, True):
        with pytest.raises(ValueError):
            shorten_prompt("in order to x", lambda s: bad)


def test_shorten_counter_exception_propagates():
    err = Boom("z")

    def counter(s):
        raise err

    with pytest.raises(Boom) as ei:
        shorten_prompt("in order to x", counter)
    assert ei.value is err


def test_shorten_non_callable_counter():
    with pytest.raises(TypeError):
        shorten_prompt("in order to x", None)


def test_shorten_does_not_mutate_or_keep_state():
    protected = ("in order to",)
    p = "in order to x"
    r1 = shorten_prompt(p, len, protected=protected)
    r2 = shorten_prompt(p, len)
    assert protected == ("in order to",)
    assert r1["candidate"] == p
    assert r2["candidate"] == "to x"


def test_shorten_candidate_measured_by_compare_semantics():
    p = "Use Python in order to parse JSON."
    c = table_counter({p: 20, "Use Python to parse JSON.": 12})
    r = shorten_prompt(p, c)
    assert r["original_tokens"] == 20
    assert r["candidate_tokens"] == 12
    assert r["saved_tokens"] == 8
    assert c.calls == [p, "Use Python to parse JSON."]
