import json
import base64
import pytest

from feature import (
    compare_prompt_tokens,
    huffman_encode,
    huffman_decode,
    shorten_prompt,
)


def table_counter(table):
    calls = []

    def f(s):
        calls.append(s)
        return table[s]

    f.calls = calls
    return f


# ---------- R1 ----------

def test_compare_selects_candidate():
    c = table_counter({"o": 20, "c": 12})
    r = compare_prompt_tokens("o", "c", c)
    assert r == {"prompt": "c", "original_tokens": 20,
                 "candidate_tokens": 12, "saved_tokens": 8}
    assert c.calls == ["o", "c"]


def test_compare_one_less_selected():
    r = compare_prompt_tokens("o", "c", table_counter({"o": 5, "c": 4}))
    assert r["prompt"] == "c" and r["saved_tokens"] == 1


def test_compare_tie_retains_original():
    r = compare_prompt_tokens("o", "c", table_counter({"o": 7, "c": 7}))
    assert r == {"prompt": "o", "original_tokens": 7,
                 "candidate_tokens": 7, "saved_tokens": 0}


def test_compare_expansion_retains_original():
    r = compare_prompt_tokens("o", "c", table_counter({"o": 7, "c": 8}))
    assert r["prompt"] == "o" and r["saved_tokens"] == 0
    assert r["candidate_tokens"] == 8


def test_compare_zero_counts_valid():
    r = compare_prompt_tokens("", "", lambda s: 0)
    assert r == {"prompt": "", "original_tokens": 0,
                 "candidate_tokens": 0, "saved_tokens": 0}
    r = compare_prompt_tokens("o", "c", table_counter({"o": 1, "c": 0}))
    assert r["saved_tokens"] == 1 and r["prompt"] == "c"


def test_compare_exact_keys():
    r = compare_prompt_tokens("a", "b", lambda s: 1)
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens",
                      "saved_tokens"}


@pytest.mark.parametrize("o,c", [(1, "a"), ("a", 1), (None, "a"), ("a", None), (b"a", "a")])
def test_compare_non_string(o, c):
    calls = []

    def f(s):
        calls.append(s)
        return 1

    with pytest.raises(ValueError):
        compare_prompt_tokens(o, c, f)
    assert calls == []


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None, 2.0])
def test_compare_bad_original_count_stops(bad):
    calls = []

    def f(s):
        calls.append(s)
        return bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("o", "c", f)
    assert calls == ["o"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5])
def test_compare_bad_candidate_count(bad):
    calls = []

    def f(s):
        calls.append(s)
        return 3 if s == "o" else bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("o", "c", f)
    assert calls == ["o", "c"]


def test_compare_counter_exception_propagates():
    class Boom(Exception):
        pass

    calls = []

    def f(s):
        calls.append(s)
        raise Boom("x")

    with pytest.raises(Boom):
        compare_prompt_tokens("o", "c", f)
    assert calls == ["o"]


def test_compare_candidate_counter_exception():
    def f(s):
        if s == "c":
            raise KeyError("k")
        return 1

    with pytest.raises(KeyError):
        compare_prompt_tokens("o", "c", f)


def test_compare_non_callable():
    with pytest.raises(TypeError):
        compare_prompt_tokens("o", "c", 5)


# ---------- R2 ----------

def test_encode_empty():
    p = huffman_encode("")
    assert p == '{"bit_length":0,"codebook":{},"data":""}'
    assert huffman_decode(p) == ""


def test_encode_repeated():
    p = huffman_encode("aaaa")
    d = json.loads(p)
    assert d["codebook"] == {"a": "0"}
    assert d["bit_length"] == 4
    assert d["data"] == "AA=="
    assert huffman_decode(p) == "aaaa"


def test_encode_single_char():
    p = huffman_encode("a")
    assert json.loads(p)["bit_length"] == 1
    assert huffman_decode(p) == "a"


def test_encode_ab_exact():
    p = huffman_encode("ab")
    assert p == '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'
    assert huffman_decode(p) == "ab"


def test_encode_frequency_order():
    d = json.loads(huffman_encode("aab"))
    assert d["codebook"] == {"b": "0", "a": "1"}
    assert d["data"] == "wA=="
    assert d["bit_length"] == 3


def test_encode_tiebreak_three():
    d = json.loads(huffman_encode("abc"))
    assert d["codebook"] == {"a": "10", "b": "11", "c": "0"}
    assert d["data"] == "sA=="
    assert d["bit_length"] == 5


def test_encode_ascii_sorted_compact():
    p = huffman_encode("☃é")
    assert p.isascii()
    assert " " not in p and "\n" not in p
    d = json.loads(p)
    assert p == json.dumps(d, ensure_ascii=True, sort_keys=True,
                           separators=(",", ":"))
    assert set(d) == {"codebook", "data", "bit_length"}


def test_encode_multibyte_boundary():
    # 8 bits exactly and 9 bits
    for s in ["abcdefgh", "abcdefghi", "a" * 8, "a" * 9, "a" * 7]:
        p = huffman_encode(s)
        d = json.loads(p)
        assert len(base64.b64decode(d["data"])) == (d["bit_length"] + 7) // 8
        assert huffman_decode(p) == s


@pytest.mark.parametrize("s", [
    "snowman ☃ and café\n",
    "The quick brown fox jumps over the lazy dog.",
    "😀😀😁 emoji",
    "\n\n\t ",
    "ab" * 50 + "c",
])
def test_roundtrip(s):
    assert huffman_decode(huffman_encode(s)) == s


def test_encode_deterministic():
    s = "snowman ☃ and café\n"
    assert huffman_encode(s) == huffman_encode(s)


def test_encode_non_string():
    with pytest.raises(ValueError):
        huffman_encode(1)


def test_decode_non_string():
    with pytest.raises(ValueError):
        huffman_decode(None)
    with pytest.raises(ValueError):
        huffman_decode(b"{}")


def pkt(cb, data, bl, **extra):
    d = {"codebook": cb, "data": data, "bit_length": bl}
    d.update(extra)
    return json.dumps(d)


def test_decode_valid_noncanonical():
    p = '{ "data": "WA==", "bit_length": 5, "codebook": {"a":"0","b":"10","c":"11"} }'
    assert huffman_decode(p) == "abc"


def test_decode_exact_byte_boundary():
    # 8 bits of 'a'
    assert huffman_decode(pkt({"a": "0"}, "AA==", 8)[:0] or pkt({"a": "0"}, "AA==", 8)) == "a" * 8


def test_decode_valid_nonminimal_codebook_ok():
    assert huffman_decode(pkt({"a": "00", "b": "01"}, "ABA=".replace("ABA=", "EA=="), 4)) == "ab"


@pytest.mark.parametrize("packet", [
    "",
    "{",
    "not json",
    "[]",
    "null",
    '"x"',
    "5",
    '{"codebook":{},"data":"","bit_length":0,"bit_length":0}',
    '{"codebook":{"a":"0","a":"1"},"data":"QA==","bit_length":2}',
])
def test_decode_bad_json(packet):
    with pytest.raises(ValueError):
        huffman_decode(packet)


def test_decode_missing_fields():
    for k in ["codebook", "data", "bit_length"]:
        d = {"codebook": {}, "data": "", "bit_length": 0}
        del d[k]
        with pytest.raises(ValueError):
            huffman_decode(json.dumps(d))


def test_decode_extra_field():
    with pytest.raises(ValueError):
        huffman_decode(pkt({}, "", 0, extra=1))


@pytest.mark.parametrize("cb,data,bl", [
    ([], "", 0),
    ({}, 5, 0),
    ({}, None, 0),
    ({}, "", "0"),
    ({}, "", 0.0),
    ({}, "", None),
    ({}, "", False),
    ({"a": "0"}, "AA==", True),
    ({"a": "0"}, "AA==", -1),
    ({"a": 0}, "AA==", 1),
    ({"a": ""}, "AA==", 1),
    ({"a": "2"}, "AA==", 1),
    ({"a": "0 "}, "AA==", 1),
    ({"ab": "0"}, "AA==", 1),
    ({"": "0"}, "AA==", 1),
])
def test_decode_wrong_types_or_values(cb, data, bl):
    with pytest.raises(ValueError):
        huffman_decode(pkt(cb, data, bl))


def test_decode_invalid_base64():
    for data in ["!!!!", "A", "AA=", "AAA", "QA"]:
        with pytest.raises(ValueError):
            huffman_decode(pkt({"a": "0", "b": "1"}, data, 2))


def test_decode_zero_bits_requires_empty():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0"}, "", 0))
    with pytest.raises(ValueError):
        huffman_decode(pkt({}, "AA==", 0))


def test_decode_positive_bits_requires_codebook():
    with pytest.raises(ValueError):
        huffman_decode(pkt({}, "AA==", 1))


def test_decode_length_mismatch():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0", "b": "1"}, "QA==", 9))
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0", "b": "1"}, "QAA=", 2))
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0", "b": "1"}, "", 2))


def test_decode_length_boundary_8_vs_9():
    assert huffman_decode(pkt({"a": "0"}, "AA==", 8)) == "a" * 8
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0"}, "AA==", 9))
    assert huffman_decode(pkt({"a": "0"}, "AAA=", 9)) == "a" * 9
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0"}, "AAA=", 8))


def test_decode_nonzero_padding():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0", "b": "10", "c": "11"}, "WQ==", 5))
    # last meaningful bit may be 1 with zero padding
    assert huffman_decode(pkt({"a": "0", "b": "10", "c": "11"}, "WA==", 5)) == "abc"


def test_decode_prefix_collision():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0", "b": "01"}, "AA==", 2))


def test_decode_duplicate_codes():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0", "b": "0"}, "AA==", 2))


def test_decode_unfinished_final_code():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0", "b": "10", "c": "11"}, "gA==", 1))


def test_decode_unknown_path():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "00", "b": "01"}, "gA==", 1))
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "00", "b": "01"}, "gA==", 2))


# ---------- R3 ----------

def length(s):
    return len(s)


def test_shorten_basic():
    r = shorten_prompt("Use Python in order to parse JSON.", length)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["original_tokens"] == 34
    assert r["candidate_tokens"] == 25
    assert r["saved_tokens"] == 9
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens",
                      "saved_tokens", "candidate"}


def test_shorten_other_phrases():
    r = shorten_prompt("Stop due to the fact that it failed, for the purpose of testing.", length)
    assert r["candidate"] == "Stop because it failed, for testing."


def test_shorten_multiple_and_whitespace():
    s = "a  in order to b\n\tin order to c  "
    assert shorten_prompt(s, length)["candidate"] == "a  to b\n\tto c  "


def test_shorten_case_sensitive():
    r = shorten_prompt("IN ORDER TO", length)
    assert r["candidate"] == "IN ORDER TO"
    assert r["saved_tokens"] == 0
    assert shorten_prompt("In order to go", length)["candidate"] == "In order to go"


def test_shorten_word_boundaries():
    for s in ["in order today", "main order to", "in order tox", "xin order to y"]:
        assert shorten_prompt(s, length)["candidate"] == s
    assert shorten_prompt("(in order to)", length)["candidate"] == "(to)"
    assert shorten_prompt("in order to", length)["candidate"] == "to"


def test_shorten_unicode_boundary():
    s = "éin order to x"
    assert shorten_prompt(s, length)["candidate"] == s


def test_shorten_fenced_code_protected():
    s = "```\nin order to\n```\nin order to go"
    assert shorten_prompt(s, length)["candidate"] == "```\nin order to\n```\nto go"


def test_shorten_tilde_fence():
    s = "~~~\nin order to\n~~~\nin order to go"
    assert shorten_prompt(s, length)["candidate"] == "~~~\nin order to\n~~~\nto go"


def test_shorten_fence_with_info_and_indent():
    s = "   ```python\nin order to\n```   \nin order to go"
    assert shorten_prompt(s, length)["candidate"] == "   ```python\nin order to\n```   \nto go"


def test_shorten_fence_unclosed():
    s = "in order to a\n```\nin order to b\nin order to c"
    assert shorten_prompt(s, length)["candidate"] == "to a\n```\nin order to b\nin order to c"


def test_shorten_fence_needs_longer_close():
    s = "````\nin order to\n```\nin order to z"
    assert shorten_prompt(s, length)["candidate"] == s


def test_shorten_fence_close_longer_ok():
    s = "```\nin order to\n`````\nin order to z"
    assert shorten_prompt(s, length)["candidate"] == "```\nin order to\n`````\nto z"


def test_shorten_fence_mixed_char_not_close():
    s = "```\nin order to\n~~~\nin order to z"
    assert shorten_prompt(s, length)["candidate"] == s


def test_shorten_inline_code():
    s = "`in order to` in order to x"
    assert shorten_prompt(s, length)["candidate"] == "`in order to` to x"


def test_shorten_inline_double_backtick():
    s = "``a ` in order to`` in order to x"
    assert shorten_prompt(s, length)["candidate"] == "``a ` in order to`` to x"


def test_shorten_inline_unmatched():
    s = "in order to a `in order to b"
    assert shorten_prompt(s, length)["candidate"] == "to a `in order to b"


def test_shorten_protected_string():
    s = "in order to a in order to b"
    r = shorten_prompt(s, length, protected=("in order to",))
    assert r["candidate"] == s
    assert r["prompt"] == s
    assert r["saved_tokens"] == 0


def test_shorten_protected_partial_overlap():
    s = "in order to go"
    assert shorten_prompt(s, length, ("order to",))["candidate"] == s
    assert shorten_prompt(s, length, ("in order",))["candidate"] == s
    assert shorten_prompt(s, length, ("to go",))["candidate"] == s
    assert shorten_prompt(s, length, ("go",))["candidate"] == "to go"


def test_shorten_protected_overlapping_matches():
    s = "in order to ."
    # overlapping occurrences of "aa" style: "..": protect ". " etc
    assert shorten_prompt(s, length, ("to .", "r to"))["candidate"] == s


def test_shorten_protected_other_text():
    s = "keep 42 in order to run in order to stop"
    r = shorten_prompt(s, length, ("run in",))
    assert r["candidate"] == "keep 42 to run in order to stop"


def test_shorten_numbers_and_order_kept():
    s = "1. in order to a\n2. due to the fact that 10 > 9\n3. for the purpose of 3"
    assert shorten_prompt(s, length)["candidate"] == "1. to a\n2. because 10 > 9\n3. for 3"


def test_shorten_no_replacements_calls_counter_twice():
    calls = []

    def f(s):
        calls.append(s)
        return 4

    r = shorten_prompt("nothing here", f)
    assert calls == ["nothing here", "nothing here"]
    assert r == {"prompt": "nothing here", "original_tokens": 4,
                 "candidate_tokens": 4, "saved_tokens": 0,
                 "candidate": "nothing here"}


def test_shorten_tie_returns_original_keeps_candidate():
    r = shorten_prompt("Use Python in order to parse JSON.", lambda s: 5)
    assert r["prompt"] == "Use Python in order to parse JSON."
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["saved_tokens"] == 0


def test_shorten_expansion_returns_original():
    def f(s):
        return 10 if "in order to" in s else 11

    r = shorten_prompt("Use in order to x", f)
    assert r["prompt"] == "Use in order to x"
    assert r["candidate"] == "Use to x"
    assert r["original_tokens"] == 10
    assert r["candidate_tokens"] == 11
    assert r["saved_tokens"] == 0


def test_shorten_empty_prompt():
    r = shorten_prompt("", length)
    assert r["candidate"] == "" and r["prompt"] == ""


def test_shorten_call_order():
    calls = []

    def f(s):
        calls.append(s)
        return len(s)

    shorten_prompt("x in order to y", f)
    assert calls == ["x in order to y", "x to y"]


def test_shorten_validation():
    with pytest.raises(ValueError):
        shorten_prompt(5, length)
    for bad in [["a"], "abc", None, ("a", 1), ("",), ("a", ""), (None,)]:
        calls = []

        def f(s):
            calls.append(s)
            return 1

        with pytest.raises(ValueError):
            shorten_prompt("x", f, bad)
        assert calls == []
    assert shorten_prompt("x", length, ())["candidate"] == "x"


def test_shorten_count_errors():
    with pytest.raises(ValueError):
        shorten_prompt("x", lambda s: True)
    with pytest.raises(ValueError):
        shorten_prompt("x", lambda s: -1)
    with pytest.raises(ValueError):
        shorten_prompt("x", lambda s: 1.5)


def test_shorten_counter_exception_propagates():
    def f(s):
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        shorten_prompt("x", f)


def test_shorten_non_callable():
    with pytest.raises(TypeError):
        shorten_prompt("x", None)


def test_shorten_does_not_mutate_between_calls():
    s = "Use in order to x"
    a = shorten_prompt(s, length)
    b = shorten_prompt(s, length)
    assert a == b
    assert s == "Use in order to x"
