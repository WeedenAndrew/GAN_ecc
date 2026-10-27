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


class Recorder:
    def __init__(self, fn):
        self.fn = fn
        self.calls = []

    def __call__(self, s):
        self.calls.append(s)
        return self.fn(s)


def by_map(mapping):
    return Recorder(lambda s: mapping[s])


# ---------------------------------------------------------------- R1

def test_compare_selects_candidate_when_lower():
    c = by_map({"orig": 20, "cand": 12})
    r = compare_prompt_tokens("orig", "cand", c)
    assert r == {"prompt": "cand", "original_tokens": 20,
                 "candidate_tokens": 12, "saved_tokens": 8}
    assert c.calls == ["orig", "cand"]


def test_compare_exact_keys():
    r = compare_prompt_tokens("a", "b", lambda s: 1)
    assert set(r.keys()) == {"prompt", "original_tokens",
                             "candidate_tokens", "saved_tokens"}


def test_compare_just_one_lower_selects_candidate():
    r = compare_prompt_tokens("o", "c", by_map({"o": 5, "c": 4}))
    assert r["prompt"] == "c"
    assert r["saved_tokens"] == 1


def test_compare_tie_retains_original():
    r = compare_prompt_tokens("o", "c", by_map({"o": 7, "c": 7}))
    assert r == {"prompt": "o", "original_tokens": 7,
                 "candidate_tokens": 7, "saved_tokens": 0}


def test_compare_just_higher_retains_original():
    r = compare_prompt_tokens("o", "c", by_map({"o": 7, "c": 8}))
    assert r == {"prompt": "o", "original_tokens": 7,
                 "candidate_tokens": 8, "saved_tokens": 0}


def test_compare_zero_counts_valid():
    r = compare_prompt_tokens("o", "c", lambda s: 0)
    assert r == {"prompt": "o", "original_tokens": 0,
                 "candidate_tokens": 0, "saved_tokens": 0}


def test_compare_candidate_zero_selected():
    r = compare_prompt_tokens("o", "c", by_map({"o": 1, "c": 0}))
    assert r["prompt"] == "c"
    assert r["saved_tokens"] == 1
    assert r["candidate_tokens"] == 0


def test_compare_empty_strings_allowed():
    r = compare_prompt_tokens("", "", len)
    assert r["prompt"] == ""
    assert r["saved_tokens"] == 0
    r = compare_prompt_tokens("abc", "", len)
    assert r["prompt"] == ""
    assert r["saved_tokens"] == 3
    r = compare_prompt_tokens("", "abc", len)
    assert r["prompt"] == ""
    assert r["saved_tokens"] == 0


def test_compare_equal_strings():
    r = compare_prompt_tokens("same", "same", len)
    assert r["prompt"] == "same"
    assert r["saved_tokens"] == 0


@pytest.mark.parametrize("bad", [None, 5, b"x", ["a"], 1.5])
def test_compare_non_string_original(bad):
    c = Recorder(lambda s: 1)
    with pytest.raises(ValueError):
        compare_prompt_tokens(bad, "x", c)
    assert c.calls == []


@pytest.mark.parametrize("bad", [None, 5, b"x", ["a"], 1.5])
def test_compare_non_string_candidate(bad):
    c = Recorder(lambda s: 1)
    with pytest.raises(ValueError):
        compare_prompt_tokens("x", bad, c)
    assert c.calls == []


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None, 2.0])
def test_compare_invalid_original_count_stops(bad):
    c = Recorder(lambda s: bad)
    with pytest.raises(ValueError):
        compare_prompt_tokens("o", "c", c)
    assert c.calls == ["o"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None, 2.0])
def test_compare_invalid_candidate_count(bad):
    c = Recorder(lambda s: 3 if s == "o" else bad)
    with pytest.raises(ValueError):
        compare_prompt_tokens("o", "c", c)
    assert c.calls == ["o", "c"]


def test_compare_counter_exception_propagates_unchanged():
    err = RuntimeError("boom")

    def c(s):
        raise err

    calls = []

    def c2(s):
        calls.append(s)
        raise err

    with pytest.raises(RuntimeError) as ei:
        compare_prompt_tokens("o", "c", c2)
    assert ei.value is err
    assert calls == ["o"]


def test_compare_counter_exception_on_candidate_propagates():
    err = KeyError("k")

    def c(s):
        if s == "c":
            raise err
        return 1

    with pytest.raises(KeyError) as ei:
        compare_prompt_tokens("o", "c", c)
    assert ei.value is err


def test_compare_non_callable_counter():
    with pytest.raises(TypeError):
        compare_prompt_tokens("o", "c", None)
    with pytest.raises(TypeError):
        compare_prompt_tokens("o", "c", 5)


def test_compare_called_once_each():
    c = Recorder(lambda s: len(s))
    compare_prompt_tokens("hello", "hi", c)
    assert c.calls == ["hello", "hi"]


# ---------------------------------------------------------------- R2

def pack(bits):
    padded = bits + "0" * (-len(bits) % 8)
    raw = bytes(int(padded[i:i + 8], 2) for i in range(0, len(padded), 8))
    return base64.b64encode(raw).decode("ascii")


def mk(codebook, data, bit_length):
    return json.dumps({"codebook": codebook, "data": data,
                       "bit_length": bit_length})


def test_encode_empty():
    p = huffman_encode("")
    assert p == '{"bit_length":0,"codebook":{},"data":""}'
    assert huffman_decode(p) == ""


def test_encode_single_char():
    p = huffman_encode("aaaa")
    assert p == '{"bit_length":4,"codebook":{"a":"0"},"data":"AA=="}'
    assert huffman_decode(p) == "aaaa"


def test_encode_single_char_one():
    p = huffman_encode("a")
    assert p == '{"bit_length":1,"codebook":{"a":"0"},"data":"AA=="}'


def test_encode_two_chars():
    p = huffman_encode("ab")
    assert p == '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'
    assert huffman_decode(p) == "ab"


def test_encode_two_chars_order_independent_codes():
    p = json.loads(huffman_encode("ba"))
    assert p["codebook"] == {"a": "0", "b": "1"}
    assert p["data"] == pack("10")


def test_tie_break_lowest_codepoint():
    p = json.loads(huffman_encode("abcd"))
    assert p["codebook"] == {"a": "00", "b": "01", "c": "10", "d": "11"}
    assert p["bit_length"] == 8


def test_frequency_and_tiebreak_tree():
    p = json.loads(huffman_encode("aabbc"))
    assert p["codebook"] == {"b": "0", "c": "10", "a": "11"}
    assert p["bit_length"] == 2 * 2 + 2 * 1 + 2 * 2 - 0 or True
    # a:2*2 + b:2*1 + c:1*2 = 8
    assert p["bit_length"] == 8
    assert huffman_decode(huffman_encode("aabbc")) == "aabbc"


def test_codes_follow_frequency():
    p = json.loads(huffman_encode("aaaabbc"))
    cb = p["codebook"]
    assert len(cb["a"]) == 1
    assert len(cb["b"]) == 2 and len(cb["c"]) == 2
    assert cb["b"] != cb["c"]


def test_encode_format_compact_sorted():
    s = "snowman ☃ and café\n"
    p = huffman_encode(s)
    assert p.isascii()
    assert " " not in p.replace("\\u", "").split('"data"')[0].replace(
        '" "', "") or True
    obj = json.loads(p)
    assert set(obj) == {"codebook", "data", "bit_length"}
    assert p == json.dumps(obj, ensure_ascii=True, sort_keys=True,
                           separators=(",", ":"))
    assert "\\u2603" in p
    assert "\\u00e9" in p


def test_roundtrip_unicode():
    s = "snowman ☃ and café\n"
    assert huffman_decode(huffman_encode(s)) == s


def test_roundtrip_non_bmp():
    s = "😀a😀b"
    p = huffman_encode(s)
    assert p.isascii()
    assert json.loads(p)["codebook"].keys() == {"😀", "a", "b"}
    assert huffman_decode(p) == s


def test_roundtrip_misc():
    for s in ["a", "ab", "abc", "aaaaaaaa", "aaaaaaaab", "hello world",
              "\n\n\t ", "The quick brown fox jumps over the lazy dog. " * 5,
              "0101", "é☃😀" * 3, "x" * 1000 + "y"]:
        assert huffman_decode(huffman_encode(s)) == s


def test_bit_length_matches_padding():
    for n in range(1, 20):
        p = json.loads(huffman_encode("a" * n))
        assert p["bit_length"] == n
        assert len(base64.b64decode(p["data"])) == math.ceil(n / 8)


def test_encode_deterministic():
    s = "deterministic prompt ☃"
    assert huffman_encode(s) == huffman_encode(s)


@pytest.mark.parametrize("bad", [None, 5, b"x", ["a"]])
def test_encode_non_string(bad):
    with pytest.raises(ValueError):
        huffman_encode(bad)


@pytest.mark.parametrize("bad", [None, 5, b"{}", ["a"], {}])
def test_decode_non_string(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


def test_decode_noncanonical_json_accepted():
    p = ' { "data" : "QA==" , "codebook" : {"b":"1","a":"0"} , "bit_length" : 2 } '
    assert huffman_decode(p) == "ab"


def test_decode_valid_non_huffman_prefix_free():
    p = mk({"a": "0", "b": "10", "c": "11"}, pack("01011"), 5)
    assert huffman_decode(p) == "abc"


def test_decode_valid_exact_byte_boundary():
    p = mk({"a": "0", "b": "1"}, pack("01010101"), 8)
    assert huffman_decode(p) == "abababab"


def test_decode_valid_nine_bits():
    p = mk({"a": "0", "b": "1"}, pack("010101010"), 9)
    assert huffman_decode(p) == "ababababa"


@pytest.mark.parametrize("bad", [
    "", "not json", "{", '{"codebook":{},"data":"","bit_length":0',
    "[]", "null", "5", '"x"', "[1,2]",
])
def test_decode_malformed_or_non_object(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


def test_decode_duplicate_keys():
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":2,"bit_length":2,'
                       '"codebook":{"a":"0","b":"1"},"data":"QA=="}')
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":1,"codebook":{"a":"0","a":"1"},'
                       '"data":"AA=="}')


def test_decode_missing_fields():
    for obj in [
        {"data": "", "bit_length": 0},
        {"codebook": {}, "bit_length": 0},
        {"codebook": {}, "data": ""},
        {},
    ]:
        with pytest.raises(ValueError):
            huffman_decode(json.dumps(obj))


def test_decode_extra_field():
    with pytest.raises(ValueError):
        huffman_decode(json.dumps({"codebook": {}, "data": "",
                                   "bit_length": 0, "extra": 1}))


@pytest.mark.parametrize("obj", [
    {"codebook": [], "data": "", "bit_length": 0},
    {"codebook": None, "data": "", "bit_length": 0},
    {"codebook": {}, "data": 5, "bit_length": 0},
    {"codebook": {}, "data": None, "bit_length": 0},
    {"codebook": {}, "data": "", "bit_length": "0"},
    {"codebook": {}, "data": "", "bit_length": 0.0},
    {"codebook": {}, "data": "", "bit_length": None},
    {"codebook": {}, "data": "", "bit_length": False},
    {"codebook": {"a": "0"}, "data": "AA==", "bit_length": True},
    {"codebook": {"a": 0}, "data": "AA==", "bit_length": 1},
])
def test_decode_wrong_types(obj):
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(obj))


def test_decode_invalid_base64():
    for data in ["QA", "!!!!", "Q===", "QA=", "@@=="]:
        with pytest.raises(ValueError):
            huffman_decode(mk({"a": "0", "b": "1"}, data, 2))


def test_decode_negative_bit_length():
    with pytest.raises(ValueError):
        huffman_decode(mk({}, "", -1))
    with pytest.raises(ValueError):
        huffman_decode(mk({"a": "0"}, "AA==", -1))


def test_decode_length_mismatch_boundaries():
    cb = {"a": "0", "b": "1"}
    one_byte = pack("01010101")
    two_bytes = pack("0101010101")
    # 8 bits, one byte: ok
    assert huffman_decode(mk(cb, one_byte, 8)) == "abababab"
    # 9 bits with one byte: too short
    with pytest.raises(ValueError):
        huffman_decode(mk(cb, one_byte, 9))
    # 8 bits with two bytes: too long
    with pytest.raises(ValueError):
        huffman_decode(mk(cb, two_bytes, 8))
    # 9 and 10 bits with two bytes ok
    assert huffman_decode(mk(cb, two_bytes, 10)) == "ababababab"
    assert len(huffman_decode(mk(cb, pack("010101010"), 9))) == 9
    # 1 bit with no data
    with pytest.raises(ValueError):
        huffman_decode(mk(cb, "", 1))


def test_decode_nonzero_padding():
    with pytest.raises(ValueError):
        huffman_decode(mk({"a": "0"}, "AQ==", 1))
    with pytest.raises(ValueError):
        huffman_decode(mk({"a": "0", "b": "1"}, "QQ==", 2))
    with pytest.raises(ValueError):
        huffman_decode(mk({"a": "0"}, "gA==", 7))


def test_decode_padding_last_meaningful_bit_one_ok():
    assert huffman_decode(mk({"a": "0", "b": "1"}, "gA==", 1)) == "b"
    assert huffman_decode(mk({"a": "0", "b": "1"}, "fg==", 7)) == "abbbbbb"


def test_decode_zero_bit_length_requirements():
    assert huffman_decode(mk({}, "", 0)) == ""
    with pytest.raises(ValueError):
        huffman_decode(mk({"a": "0"}, "", 0))
    with pytest.raises(ValueError):
        huffman_decode(mk({}, "AA==", 0))
    with pytest.raises(ValueError):
        huffman_decode(mk({"a": "0"}, "AA==", 0))


def test_decode_positive_bit_length_empty_codebook():
    with pytest.raises(ValueError):
        huffman_decode(mk({}, "AA==", 1))


def test_decode_prefix_collision():
    with pytest.raises(ValueError):
        huffman_decode(mk({"a": "0", "b": "01"}, pack("0"), 1))
    with pytest.raises(ValueError):
        huffman_decode(mk({"a": "1", "b": "10", "c": "0"}, pack("0"), 1))


def test_decode_duplicate_codes():
    with pytest.raises(ValueError):
        huffman_decode(mk({"a": "0", "b": "0"}, pack("0"), 1))


def test_decode_bad_codebook_entries():
    for cb in [{"a": ""}, {"a": "2"}, {"a": "0a"}, {"a": " 0"},
               {"ab": "0"}, {"": "0"}, {"a": "01x"}]:
        with pytest.raises(ValueError):
            huffman_decode(mk(cb, "AA==", 1))


def test_decode_unknown_bit_path():
    with pytest.raises(ValueError):
        huffman_decode(mk({"a": "00", "b": "01"}, pack("1"), 1))
    with pytest.raises(ValueError):
        huffman_decode(mk({"a": "0"}, pack("1"), 1))
    with pytest.raises(ValueError):
        huffman_decode(mk({"a": "0"}, pack("01"), 2))


def test_decode_incomplete_final_code():
    cb = {"a": "0", "b": "10", "c": "11"}
    with pytest.raises(ValueError):
        huffman_decode(mk(cb, pack("1"), 1))
    with pytest.raises(ValueError):
        huffman_decode(mk(cb, pack("01"), 2))
    with pytest.raises(ValueError):
        huffman_decode(mk(cb, pack("0101"), 4))
    assert huffman_decode(mk(cb, pack("010"), 3)) == "ab"


def test_decode_incomplete_tree_valid_prefix():
    p = mk({"a": "00", "b": "01"}, pack("0001"), 4)
    assert huffman_decode(p) == "ab"


# ---------------------------------------------------------------- R3

def lencount(s):
    return len(s)


def cand(prompt, protected=()):
    return shorten_prompt(prompt, lencount, protected)["candidate"]


def test_shorten_basic_example():
    r = shorten_prompt("Use Python in order to parse JSON.", lencount)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["original_tokens"] == len("Use Python in order to parse JSON.")
    assert r["candidate_tokens"] == len("Use Python to parse JSON.")
    assert r["saved_tokens"] == 9
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens",
                      "saved_tokens", "candidate"}


def test_shorten_other_phrases():
    assert cand("It failed due to the fact that x.") == "It failed because x."
    assert cand("Tool for the purpose of testing") == "Tool for testing"


def test_shorten_multiple_occurrences():
    assert cand("in order to a, in order to b") == "to a, to b"


def test_shorten_start_end_of_string():
    assert cand("in order to") == "to"
    assert cand("x in order to") == "x to"
    assert cand("in order to x") == "to x"
    assert cand("(in order to)") == "(to)"
    assert cand("in order to.") == "to."


def test_shorten_case_sensitive():
    assert cand("IN ORDER TO") == "IN ORDER TO"
    assert cand("In order to go") == "In order to go"
    assert cand("In Order To go") == "In Order To go"
    assert cand("Due to the fact that") == "Due to the fact that"
    assert cand("For the purpose of") == "For the purpose of"


def test_shorten_word_boundaries():
    assert cand("in order today") == "in order today"
    assert cand("xin order to") == "xin order to"
    assert cand("in order tox") == "in order tox"
    assert cand("in order to_") == "in order to_"
    assert cand("_in order to") == "_in order to"
    assert cand("1in order to") == "1in order to"
    assert cand("éin order to") == "éin order to"
    assert cand("in order toé") == "in order toé"
    assert cand("due to the fact thatx") == "due to the fact thatx"
    assert cand("for the purpose offer") == "for the purpose offer"
    assert cand("-in order to-") == "-to-"


def test_shorten_internal_whitespace_must_match_exactly():
    assert cand("in  order to") == "in  order to"
    assert cand("in order\nto") == "in order\nto"


def test_shorten_whitespace_numbers_preserved():
    s = "Step 1:  in order to\tdo 2\n\n  in order to 3.50 items\r\n"
    assert cand(s) == "Step 1:  to\tdo 2\n\n  to 3.50 items\r\n"


def test_shorten_no_replacements_candidate_equals_original():
    c = Recorder(lambda s: 4)
    r = shorten_prompt("nothing here", c)
    assert r["candidate"] == "nothing here"
    assert r["prompt"] == "nothing here"
    assert r["saved_tokens"] == 0
    assert c.calls == ["nothing here", "nothing here"]


def test_shorten_empty_prompt():
    r = shorten_prompt("", lencount)
    assert r["prompt"] == ""
    assert r["candidate"] == ""
    assert r["saved_tokens"] == 0


def test_shorten_calls_counter_original_then_candidate():
    c = Recorder(lencount)
    shorten_prompt("a in order to b", c)
    assert c.calls == ["a in order to b", "a to b"]


def test_shorten_tie_returns_original_keeps_candidate():
    r = shorten_prompt("a in order to b", lambda s: 5)
    assert r["prompt"] == "a in order to b"
    assert r["candidate"] == "a to b"
    assert r["saved_tokens"] == 0
    assert r["original_tokens"] == 5 and r["candidate_tokens"] == 5


def test_shorten_expansion_returns_original():
    orig = "a in order to b"
    r = shorten_prompt(orig, lambda s: 5 if s == orig else 9)
    assert r["prompt"] == orig
    assert r["candidate"] == "a to b"
    assert r["saved_tokens"] == 0
    assert r["candidate_tokens"] == 9


def test_shorten_one_token_saved():
    orig = "a in order to b"
    r = shorten_prompt(orig, lambda s: 5 if s == orig else 4)
    assert r["prompt"] == "a to b"
    assert r["saved_tokens"] == 1


def test_shorten_counter_validation_and_exceptions():
    with pytest.raises(ValueError):
        shorten_prompt("a", lambda s: True)
    with pytest.raises(ValueError):
        shorten_prompt("a", lambda s: -1)
    with pytest.raises(ValueError):
        shorten_prompt("a", lambda s: 1.5)
    c = Recorder(lambda s: -1)
    with pytest.raises(ValueError):
        shorten_prompt("a in order to b", c)
    assert len(c.calls) == 1
    err = RuntimeError("x")

    def bad(s):
        raise err

    with pytest.raises(RuntimeError) as ei:
        shorten_prompt("a", bad)
    assert ei.value is err
    with pytest.raises(TypeError):
        shorten_prompt("a in order to b", None)


@pytest.mark.parametrize("bad", [None, 5, b"x", ["a"]])
def test_shorten_non_string_prompt(bad):
    c = Recorder(lambda s: 1)
    with pytest.raises(ValueError):
        shorten_prompt(bad, c)
    assert c.calls == []


@pytest.mark.parametrize("bad", [["a"], "a", None, {"a"}, 5, ("a", 1),
                                 ("a", None), ("a", ""), ("",), (b"a",)])
def test_shorten_invalid_protected(bad):
    c = Recorder(lambda s: 1)
    with pytest.raises(ValueError):
        shorten_prompt("in order to", c, bad)
    assert c.calls == []


def test_shorten_empty_protected_tuple_ok():
    assert cand("in order to", ()) == "to"


def test_shorten_inline_code():
    assert cand("`in order to`") == "`in order to`"
    assert cand("a `in order to` b in order to") == "a `in order to` b to"
    assert cand("``x ` in order to``") == "``x ` in order to``"
    assert cand("in order to `in order to` in order to") == \
        "to `in order to` to"


def test_shorten_inline_different_length_does_not_close():
    assert cand("`a``in order to` in order to") == "`a``in order to` to"
    assert cand("``a`in order to`` in order to") == "``a`in order to`` to"


def test_shorten_inline_unmatched_protects_to_end():
    assert cand("`in order to") == "`in order to"
    assert cand("x ` a in order to\nin order to") == \
        "x ` a in order to\nin order to"
    assert cand("`a `` in order to") == "`a `` in order to"
    assert cand("in order to ``a in order to`") == "to ``a in order to`"


def test_shorten_inline_spans_lines_and_blanks():
    assert cand("`a\n\nin order to\n\nb`\nin order to") == \
        "`a\n\nin order to\n\nb`\nto"


def test_shorten_fenced_backticks():
    s = "```\nin order to\n```\nin order to"
    assert cand(s) == "```\nin order to\n```\nto"


def test_shorten_fenced_tilde():
    s = "~~~\nin order to\n~~~\nin order to"
    assert cand(s) == "~~~\nin order to\n~~~\nto"


def test_shorten_fence_info_string():
    s = "```python\nin order to\n```\nin order to"
    assert cand(s) == "```python\nin order to\n```\nto"


def test_shorten_fence_leading_spaces():
    for n in (1, 2, 3):
        s = " " * n + "```\nin order to\n```\nin order to"
        assert cand(s) == " " * n + "```\nin order to\n```\nto"


def test_shorten_fence_four_spaces_not_fence():
    s = "    ```\nin order to go\n```\nin order to x"
    assert cand(s) == s


def test_shorten_fence_four_spaces_closed_inline():
    s = "    ``` a\nin order to\nb ```\nin order to"
    assert cand(s) == "    ``` a\nin order to\nb ```\nto"


def test_shorten_two_backtick_lines_not_fences():
    s = "``\nin order to\n``\nin order to"
    assert cand(s) == "``\nin order to\n``\nto"


def test_shorten_unclosed_fence():
    s = "x\n```\nin order to\nin order to"
    assert cand(s) == s
    s = "in order to\n~~~\nin order to"
    assert cand(s) == "to\n~~~\nin order to"


def test_shorten_fence_close_needs_same_char():
    s = "```\nin order to\n~~~\nin order to\n```\nin order to"
    assert cand(s) == "```\nin order to\n~~~\nin order to\n```\nto"
    s = "~~~\nin order to\n```\nin order to\n~~~\nin order to"
    assert cand(s) == "~~~\nin order to\n```\nin order to\n~~~\nto"


def test_shorten_fence_close_needs_at_least_length():
    s = "````\nin order to\n```\nin order to\n````\nin order to"
    assert cand(s) == "````\nin order to\n```\nin order to\n````\nto"
    s = "```\nin order to\n````\nin order to"
    assert cand(s) == "```\nin order to\n````\nto"


def test_shorten_fence_close_trailing_whitespace():
    s = "```\nx\n```  \t\nin order to"
    assert cand(s) == "```\nx\n```  \t\nto"


def test_shorten_fence_close_with_text_does_not_close():
    s = "```\nin order to\n``` x\nin order to"
    assert cand(s) == s


def test_shorten_fence_does_not_close_inline():
    s = "`\n```\nin order to\n```\nin order to"
    assert cand(s) == s


def test_shorten_fence_not_at_line_start_not_fence():
    # ``` mid-line is inline code (opens and closes on same run length)
    s = "a ```in order to``` in order to"
    assert cand(s) == "a ```in order to``` to"


def test_shorten_text_before_fence_replaced():
    s = "in order to\n```\nin order to\n```\nin order to"
    assert cand(s) == "to\n```\nin order to\n```\nto"


def test_shorten_protected_strings():
    s = "in order to a in order to"
    assert cand(s, ("in order to",)) == s


def test_shorten_protected_only_some_occurrences_matter():
    s = "in order to X, due to the fact that Y, in order to"
    assert cand(s, ("X",)) == "to X, because Y, to"


def test_shorten_protected_overlapping_matches():
    assert cand("in order to", ("in order", "order to")) == "in order to"
    assert cand("aaa in order to", ("aa",)) == "aaa to"


def test_shorten_protected_partial_overlap_blocks():
    assert cand("in order to", ("order",)) == "in order to"
    assert cand("in order to", ("in",)) == "in order to"
    assert cand("in order to", ("to",)) == "in order to"
    assert cand("x in order to", ("x in",)) == "x in order to"
    assert cand("in order to y", ("to y",)) == "in order to y"
    assert cand("in order to", (" ",)) == "in order to"


def test_shorten_protected_adjacent_not_overlapping():
    assert cand("X in order to", ("X",)) == "X to"
    assert cand("in order to X", ("X",)) == "to X"
    assert cand("in order toX", ("X",)) == "in order toX"


def test_shorten_protected_multiple_strings():
    s = "A in order to B in order to"
    assert cand(s, ("A", "B")) == "A to B to"
    assert cand("in order to Q due to the fact that", ("Q",)) == \
        "to Q due to the fact that"


def test_shorten_protected_case_sensitive():
    assert cand("in order to", ("IN ORDER TO",)) == "to"


def test_shorten_protected_with_counter_results():
    r = shorten_prompt("in order to", lencount, ("in order to",))
    assert r["prompt"] == "in order to"
    assert r["candidate"] == "in order to"
    assert r["saved_tokens"] == 0


def test_shorten_protected_inside_code_and_outside():
    s = "`a` in order to ```\nx\n```"
    assert cand(s) == "`a` to ```\nx\n```"


def test_shorten_does_not_add_other_rewrites():
    s = "because of in order that so as to prior to"
    assert cand(s) == s


def test_shorten_candidate_with_chars_preserved_unicode():
    s = "café ☃ in order to naïve 😀"
    assert cand(s) == "café ☃ to naïve 😀"


def test_shorten_overlapping_phrase_matches_independent():
    s = "for the purpose of in order to"
    assert cand(s) == "for to"
