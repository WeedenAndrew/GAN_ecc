import json
import base64
import pytest

from feature import (
    compare_prompt_tokens,
    huffman_encode,
    huffman_decode,
    shorten_prompt,
)


def words(s):
    return len(s.split())


def mapping_counter(mapping):
    calls = []

    def f(s):
        calls.append(s)
        return mapping[s]

    f.calls = calls
    return f


# ---------------- R1 ----------------

def test_compare_selects_candidate():
    c = mapping_counter({"orig": 20, "cand": 12})
    r = compare_prompt_tokens("orig", "cand", c)
    assert r == {"prompt": "cand", "original_tokens": 20,
                 "candidate_tokens": 12, "saved_tokens": 8}
    assert c.calls == ["orig", "cand"]


def test_compare_one_lower_boundary():
    c = mapping_counter({"o": 5, "c": 4})
    r = compare_prompt_tokens("o", "c", c)
    assert r["prompt"] == "c" and r["saved_tokens"] == 1


def test_compare_tie_retains_original():
    c = mapping_counter({"o": 5, "c": 5})
    r = compare_prompt_tokens("o", "c", c)
    assert r == {"prompt": "o", "original_tokens": 5,
                 "candidate_tokens": 5, "saved_tokens": 0}


def test_compare_one_higher_retains_original():
    c = mapping_counter({"o": 5, "c": 6})
    r = compare_prompt_tokens("o", "c", c)
    assert r == {"prompt": "o", "original_tokens": 5,
                 "candidate_tokens": 6, "saved_tokens": 0}


def test_compare_zero_counts():
    c = mapping_counter({"o": 0, "c": 0})
    r = compare_prompt_tokens("o", "c", c)
    assert r["prompt"] == "o" and r["saved_tokens"] == 0
    c = mapping_counter({"o": 1, "c": 0})
    r = compare_prompt_tokens("o", "c", c)
    assert r["prompt"] == "c" and r["saved_tokens"] == 1
    assert r["candidate_tokens"] == 0


def test_compare_empty_strings_allowed():
    r = compare_prompt_tokens("", "", len)
    assert r == {"prompt": "", "original_tokens": 0,
                 "candidate_tokens": 0, "saved_tokens": 0}
    r = compare_prompt_tokens("abc", "", len)
    assert r["prompt"] == "" and r["saved_tokens"] == 3
    r = compare_prompt_tokens("", "abc", len)
    assert r["prompt"] == "" and r["saved_tokens"] == 0


def test_compare_exact_keys():
    r = compare_prompt_tokens("a", "b", len)
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens",
                      "saved_tokens"}


@pytest.mark.parametrize("o,c", [(1, "a"), ("a", 1), (None, "a"),
                                 ("a", None), (b"a", "a"), ("a", b"a")])
def test_compare_non_string_rejected_before_counter(o, c):
    calls = []

    def counter(s):
        calls.append(s)
        return 1

    with pytest.raises(ValueError):
        compare_prompt_tokens(o, c, counter)
    assert calls == []


@pytest.mark.parametrize("bad", [-1, 1.5, True, False, "3", None, 2.0])
def test_compare_invalid_original_count_stops(bad):
    calls = []

    def counter(s):
        calls.append(s)
        return bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("o", "c", counter)
    assert calls == ["o"]


@pytest.mark.parametrize("bad", [-1, 1.5, True, False, "3", None, 2.0])
def test_compare_invalid_candidate_count(bad):
    calls = []

    def counter(s):
        calls.append(s)
        return 3 if s == "o" else bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("o", "c", counter)
    assert calls == ["o", "c"]


def test_compare_counter_exception_propagates_unchanged():
    err = RuntimeError("boom")
    calls = []

    def counter(s):
        calls.append(s)
        raise err

    with pytest.raises(RuntimeError) as ei:
        compare_prompt_tokens("o", "c", counter)
    assert ei.value is err
    assert calls == ["o"]


def test_compare_counter_exception_on_candidate():
    err = KeyError("x")

    def counter(s):
        if s == "c":
            raise err
        return 1

    with pytest.raises(KeyError) as ei:
        compare_prompt_tokens("o", "c", counter)
    assert ei.value is err


def test_compare_non_callable_counter():
    with pytest.raises(TypeError):
        compare_prompt_tokens("o", "c", 5)


# ---------------- R2 encode ----------------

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
    assert json.loads(p) == {"bit_length": 1, "codebook": {"a": "0"},
                             "data": "AA=="}
    assert huffman_decode(p) == "a"


def test_encode_ab():
    p = huffman_encode("ab")
    assert p == '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'
    assert huffman_decode(p) == "ab"


def test_encode_aab():
    p = huffman_encode("aab")
    d = json.loads(p)
    assert d["codebook"] == {"b": "0", "a": "1"}
    assert d["bit_length"] == 3
    assert d["data"] == "wA=="
    assert huffman_decode(p) == "aab"


def test_encode_abc_tiebreak():
    p = huffman_encode("abc")
    d = json.loads(p)
    assert d["codebook"] == {"c": "0", "a": "10", "b": "11"}
    assert d["bit_length"] == 5
    assert d["data"] == "sA=="
    assert huffman_decode(p) == "abc"


def test_encode_input_order_does_not_change_tiebreak():
    assert json.loads(huffman_encode("cba"))["codebook"] == \
        {"c": "0", "a": "10", "b": "11"}


def test_encode_exact_byte_boundary_no_padding():
    # 8 bits: "aaaaaaaa" single char -> 8 zero bits
    p = huffman_encode("a" * 8)
    d = json.loads(p)
    assert d["bit_length"] == 8
    assert len(base64.b64decode(d["data"])) == 1
    p = huffman_encode("a" * 9)
    d = json.loads(p)
    assert d["bit_length"] == 9
    assert len(base64.b64decode(d["data"])) == 2
    assert huffman_decode(p) == "a" * 9


def test_encode_format_is_compact_sorted_ascii():
    s = "snowman ☃ and café\n"
    p = huffman_encode(s)
    d = json.loads(p)
    assert set(d) == {"codebook", "data", "bit_length"}
    assert p == json.dumps(d, ensure_ascii=True, sort_keys=True,
                           separators=(",", ":"))
    assert p.isascii()
    assert "\\u2603" in p


def test_encode_codebook_prefix_free_and_consistent():
    s = "the quick brown fox jumps over the lazy dog"
    d = json.loads(huffman_encode(s))
    cb = d["codebook"]
    assert set(cb) == set(s)
    codes = list(cb.values())
    assert len(set(codes)) == len(codes)
    for a in codes:
        assert a and set(a) <= {"0", "1"}
        for b in codes:
            if a != b:
                assert not b.startswith(a)
    total = sum(len(cb[ch]) for ch in s)
    assert d["bit_length"] == total
    assert len(base64.b64decode(d["data"])) == (total + 7) // 8


@pytest.mark.parametrize("s", [
    "", "a", "aaaa", "ab", "abc", "hello world",
    "snowman ☃ and café\n", "😀😀x😀", "line1\nline2\r\n\ttab",
    "\x00\x01", 'quote " and \\ backslash', "a" * 1000,
    "".join(chr(i) for i in range(32, 400)),
])
def test_roundtrip(s):
    assert huffman_decode(huffman_encode(s)) == s


def test_encode_deterministic():
    s = "snowman ☃ and café\n"
    assert huffman_encode(s) == huffman_encode(s)
    assert huffman_encode(s) == huffman_encode(str(s))


def test_encode_non_string():
    for bad in (None, 1, b"abc", ["a"]):
        with pytest.raises(ValueError):
            huffman_encode(bad)


def test_packet_measurable_by_r1():
    s = "abcabc"
    p = huffman_encode(s)
    r = compare_prompt_tokens(s, p, len)
    assert r["candidate_tokens"] == len(p)


# ---------------- R2 decode ----------------

def packet(codebook, bits, bit_length=None, raw=None, **over):
    if raw is None:
        pad = (-len(bits)) % 8
        b = bits + "0" * pad
        raw = bytes(int(b[i:i + 8], 2) for i in range(0, len(b), 8))
    d = {
        "codebook": codebook,
        "data": base64.b64encode(raw).decode(),
        "bit_length": len(bits) if bit_length is None else bit_length,
    }
    d.update(over)
    return json.dumps(d)


def test_decode_valid_handmade():
    p = packet({"a": "0", "b": "10", "c": "11"}, "0" "10" "11" "0")
    assert huffman_decode(p) == "abca"


def test_decode_noncanonical_json_accepted():
    p = ' { "data" : "QA==" , "bit_length" : 2 , "codebook" : {"a":"0","b":"1"} } '
    assert huffman_decode(p) == "ab"


def test_decode_nonstandard_codebook_accepted():
    # valid prefix-free but not what encoder produces
    p = packet({"x": "1", "y": "0"}, "10")
    assert huffman_decode(p) == "xy"


def test_decode_incomplete_codebook_used_paths_ok():
    p = packet({"a": "00", "b": "01"}, "0001")
    assert huffman_decode(p) == "ab"


def test_decode_exact_eight_bits():
    p = packet({"a": "0", "b": "1"}, "01010101")
    assert huffman_decode(p) == "abababab"


def test_decode_nine_bits():
    p = packet({"a": "0", "b": "1"}, "010101010")
    assert huffman_decode(p) == "ababababa"


@pytest.mark.parametrize("bad", [None, 1, b"{}", ["x"]])
def test_decode_non_string(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


@pytest.mark.parametrize("bad", [
    "", "not json", "{", '{"codebook":{},"data":"","bit_length":0',
    "[]", '"s"', "1", "null", "true",
])
def test_decode_malformed_or_nonobject(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


def test_decode_duplicate_keys():
    raw = '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA==","data":"QA=="}'
    with pytest.raises(ValueError):
        huffman_decode(raw)
    raw = '{"bit_length":2,"codebook":{"a":"0","a":"1"},"data":"QA=="}'
    with pytest.raises(ValueError):
        huffman_decode(raw)


def test_decode_missing_fields():
    for k in ("codebook", "data", "bit_length"):
        d = json.loads(packet({"a": "0", "b": "1"}, "01"))
        del d[k]
        with pytest.raises(ValueError):
            huffman_decode(json.dumps(d))
    with pytest.raises(ValueError):
        huffman_decode("{}")


def test_decode_extra_field():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "1"}, "01", extra=1))


@pytest.mark.parametrize("field,val", [
    ("codebook", []), ("codebook", None), ("codebook", "x"),
    ("data", 5), ("data", None), ("data", []),
    ("bit_length", "2"), ("bit_length", None), ("bit_length", 2.5),
    ("bit_length", True), ("bit_length", False), ("bit_length", -1),
    ("bit_length", [2]),
])
def test_decode_wrong_types(field, val):
    d = json.loads(packet({"a": "0", "b": "1"}, "01"))
    d[field] = val
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(d))


def test_decode_false_bit_length_with_empty_packet():
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":false,"codebook":{},"data":""}')
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":-1,"codebook":{},"data":""}')


@pytest.mark.parametrize("data", ["!!!!", "QA=", "QA", "Q", "@@==", "QA==QA=="])
def test_decode_invalid_base64(data):
    d = {"codebook": {"a": "0", "b": "1"}, "data": data, "bit_length": 2}
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(d))


def test_decode_nonzero_padding():
    # bits 01 then padding 000001
    raw = bytes([0b01000001])
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "1"}, "01", raw=raw))


def test_decode_padding_top_padding_bit_nonzero():
    raw = bytes([0b01100000])
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "1"}, "01", raw=raw))


def test_decode_length_mismatch():
    # 8 bits needs 1 byte; give 2
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "1"}, "01010101",
                              raw=b"\x55\x00"))
    # 9 bits needs 2 bytes; give 1
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "1"}, "01", bit_length=9,
                              raw=b"\x40"))
    # bit_length 2 but 2 bytes
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "1"}, "01", raw=b"\x40\x00"))
    # bit_length 1 byte 0 bytes
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "1"}, "01", bit_length=2,
                              raw=b""))


def test_decode_bit_length_larger_than_meaningful():
    # claims 8 bits in one byte, codebook with 2-bit codes: ok 4 chars
    p = packet({"a": "00", "b": "11"}, "00110011")
    assert huffman_decode(p) == "abab"


def test_decode_prefix_collision():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "01"}, "01"))
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "10", "b": "1"}, "10"))


def test_decode_duplicate_codes():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "0"}, "00"))


@pytest.mark.parametrize("code", ["", "2", "a", "0 ", "01x", "٠"])
def test_decode_invalid_code_values(code):
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": code, "b": "1"}, "01"))


def test_decode_code_value_not_string():
    d = {"codebook": {"a": 0, "b": "1"}, "data": "QA==", "bit_length": 2}
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(d))


@pytest.mark.parametrize("key", ["", "ab"])
def test_decode_invalid_codebook_keys(key):
    with pytest.raises(ValueError):
        huffman_decode(packet({key: "0", "b": "1"}, "01"))


def test_decode_unknown_bit_path():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "00", "b": "01"}, "1"))
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "00", "b": "01"}, "0010"))


def test_decode_unfinished_final_code():
    cb = {"a": "0", "b": "10", "c": "11"}
    with pytest.raises(ValueError):
        huffman_decode(packet(cb, "01"))
    with pytest.raises(ValueError):
        huffman_decode(packet(cb, "1"))


def test_decode_zero_bit_length_rules():
    assert huffman_decode('{"bit_length":0,"codebook":{},"data":""}') == ""
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":0,"codebook":{"a":"0"},"data":""}')
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":0,"codebook":{},"data":"AA=="}')
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":0,"codebook":{"a":"0"},"data":"AA=="}')


def test_decode_positive_bit_length_needs_codebook():
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":1,"codebook":{},"data":"AA=="}')
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":8,"codebook":{},"data":"AA=="}')


# ---------------- R3 ----------------

def test_shorten_basic():
    r = shorten_prompt("Use Python in order to parse JSON.", words)
    assert r == {
        "prompt": "Use Python to parse JSON.",
        "original_tokens": 7,
        "candidate_tokens": 5,
        "saved_tokens": 2,
        "candidate": "Use Python to parse JSON.",
    }


def test_shorten_exact_keys():
    r = shorten_prompt("hi", words)
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens",
                      "saved_tokens", "candidate"}


def test_shorten_all_phrases():
    p = "A due to the fact that B, for the purpose of C, in order to D."
    r = shorten_prompt(p, words)
    assert r["candidate"] == "A because B, for C, to D."
    assert r["prompt"] == r["candidate"]


def test_shorten_multiple_occurrences():
    p = "in order to a in order to b"
    assert shorten_prompt(p, words)["candidate"] == "to a to b"


def test_shorten_case_sensitive():
    for p in ("IN ORDER TO", "In order to go", "In Order To go",
              "Due to the fact that x", "FOR THE PURPOSE OF y"):
        r = shorten_prompt(p, words)
        assert r["candidate"] == p
        assert r["prompt"] == p
        assert r["saved_tokens"] == 0


def test_shorten_word_boundaries():
    for p in ("in order today", "xin order to", "in order tomorrow",
              "in order to_", "_in order to", "in order too",
              "din order to", "for the purpose offer",
              "due to the fact thatch", "afor the purpose of"):
        assert shorten_prompt(p, words)["candidate"] == p


def test_shorten_boundaries_with_punctuation_and_edges():
    assert shorten_prompt("in order to", words)["candidate"] == "to"
    assert shorten_prompt("(in order to)", words)["candidate"] == "(to)"
    assert shorten_prompt("a-in order to-b", words)["candidate"] == "a-to-b"
    assert shorten_prompt("in order to.", words)["candidate"] == "to."


def test_shorten_internal_whitespace_must_match_exactly():
    p = "in  order to go"
    assert shorten_prompt(p, words)["candidate"] == p
    p = "in order\nto go"
    assert shorten_prompt(p, words)["candidate"] == p


def test_shorten_no_other_changes():
    p = "  Step 1:  do 42 things\n\n\tthen   3.14 more  \nin order to stop\n"
    r = shorten_prompt(p, words)
    assert r["candidate"] == "  Step 1:  do 42 things\n\n\tthen   3.14 more  \nto stop\n"


def test_shorten_no_replacements_tie():
    calls = []

    def c(s):
        calls.append(s)
        return 3

    p = "nothing to change"
    r = shorten_prompt(p, c)
    assert calls == [p, p]
    assert r == {"prompt": p, "original_tokens": 3, "candidate_tokens": 3,
                 "saved_tokens": 0, "candidate": p}


def test_shorten_tie_returns_original_keeps_candidate():
    p = "go in order to win"
    r = shorten_prompt(p, lambda s: 4)
    assert r["prompt"] == p
    assert r["candidate"] == "go to win"
    assert r["saved_tokens"] == 0


def test_shorten_expansion_returns_original():
    p = "go in order to win"
    r = shorten_prompt(p, lambda s: 10 if s == p else 11)
    assert r["prompt"] == p
    assert r["candidate"] == "go to win"
    assert r["original_tokens"] == 10
    assert r["candidate_tokens"] == 11
    assert r["saved_tokens"] == 0


def test_shorten_one_token_saving_boundary():
    p = "go in order to win"
    r = shorten_prompt(p, lambda s: 10 if s == p else 9)
    assert r["prompt"] == "go to win" and r["saved_tokens"] == 1


def test_shorten_counter_called_in_order():
    calls = []

    def c(s):
        calls.append(s)
        return len(s)

    p = "x in order to y"
    shorten_prompt(p, c)
    assert calls == [p, "x to y"]


def test_shorten_inline_code():
    p = "run `in order to` in order to go"
    assert shorten_prompt(p, words)["candidate"] == "run `in order to` to go"


def test_shorten_inline_code_double_backticks():
    p = "``a ` in order to`` in order to b"
    assert shorten_prompt(p, words)["candidate"] == "``a ` in order to`` to b"


def test_shorten_inline_code_mismatched_run_lengths():
    # single-backtick run never matches the double run; unmatched opening
    # run protects to the end
    p = "`a in order to`` in order to b"
    assert shorten_prompt(p, words)["candidate"] == p


def test_shorten_unmatched_inline_opening_protects_rest():
    p = "in order to a ` in order to b"
    assert shorten_prompt(p, words)["candidate"] == "to a ` in order to b"


def test_shorten_inline_code_matches_across_lines_or_not_phrase_between():
    p = "`x` in order to `y`"
    assert shorten_prompt(p, words)["candidate"] == "`x` to `y`"


def test_shorten_fenced_code_backticks():
    p = "```\nin order to\n```\nin order to go"
    assert shorten_prompt(p, words)["candidate"] == "```\nin order to\n```\nto go"


def test_shorten_fence_with_info_string():
    p = "```python\nin order to\n```\nin order to go"
    assert shorten_prompt(p, words)["candidate"] == "```python\nin order to\n```\nto go"


def test_shorten_fenced_code_tilde():
    p = "~~~\nin order to\n~~~\nin order to go"
    assert shorten_prompt(p, words)["candidate"] == "~~~\nin order to\n~~~\nto go"


def test_shorten_fence_leading_spaces_up_to_three():
    p = "   ```\nin order to\n   ```\nin order to go"
    assert shorten_prompt(p, words)["candidate"] == "   ```\nin order to\n   ```\nto go"


def test_shorten_four_leading_spaces_not_a_fence():
    p = "    ```\nin order to go\n"
    # not a fence; but inline code run of 3 backticks unmatched protects rest
    assert shorten_prompt(p, words)["candidate"] == p
    p2 = "    ```\nin order to go\n```\nin order to x"
    # inline backtick runs of equal length match across, protecting middle
    assert shorten_prompt(p2, words)["candidate"] == p2.replace(
        "in order to x", "to x")


def test_shorten_unclosed_fence_protects_to_end():
    p = "in order to a\n```\nin order to b\nin order to c"
    assert shorten_prompt(p, words)["candidate"] == \
        "to a\n```\nin order to b\nin order to c"


def test_shorten_closing_fence_must_use_same_char():
    p = "~~~\nin order to\n```\nin order to\n~~~\nin order to z"
    assert shorten_prompt(p, words)["candidate"] == \
        "~~~\nin order to\n```\nin order to\n~~~\nto z"


def test_shorten_closing_fence_must_be_long_enough():
    p = "````\n```\nin order to\n````\nin order to z"
    assert shorten_prompt(p, words)["candidate"] == \
        "````\n```\nin order to\n````\nto z"


def test_shorten_closing_fence_longer_ok():
    p = "```\nin order to\n`````\nin order to z"
    assert shorten_prompt(p, words)["candidate"] == \
        "```\nin order to\n`````\nto z"


def test_shorten_closing_fence_trailing_whitespace_ok():
    p = "```\nin order to\n``` \t\nin order to z"
    assert shorten_prompt(p, words)["candidate"] == \
        "```\nin order to\n``` \t\nto z"


def test_shorten_closing_fence_with_text_does_not_close():
    p = "```\nin order to\n``` text\nin order to z"
    assert shorten_prompt(p, words)["candidate"] == p


def test_shorten_two_backtick_run_not_fence():
    p = "``\nin order to\n``\nin order to z"
    # inline double-backtick pair protects the middle
    assert shorten_prompt(p, words)["candidate"] == \
        "``\nin order to\n``\nto z"


def test_shorten_protected_string_all_occurrences():
    p = "in order to a. in order to b. due to the fact that c"
    r = shorten_prompt(p, words, protected=("in order to",))
    assert r["candidate"] == "in order to a. in order to b. because c"


def test_shorten_protected_overlapping_matches():
    p = "aaa in order to"
    r = shorten_prompt(p, words, protected=("aa",))
    assert r["candidate"] == "aaa to"
    # overlapping protected occurrences cover whole "xyxyx"
    p = "xyxyx in order to"
    r = shorten_prompt(p, words, protected=("xyx",))
    assert r["candidate"] == "xyxyx to"


def test_shorten_overlapping_protected_chain_blocks_phrase():
    # "ab" and "bc" overlap occurrences in "abcabc"? use phrase straddle
    p = "in order to"
    r = shorten_prompt(p, words, protected=("in order", "r to"))
    assert r["candidate"] == p


def test_shorten_partial_overlap_not_replaced():
    p = "go in order to win"
    for prot in ("order to w", "go in o", "in", "to", "r", "in order to w"):
        r = shorten_prompt(p, words, protected=(prot,))
        assert r["candidate"] == p, prot


def test_shorten_protected_adjacent_not_overlapping_is_replaced():
    p = "go in order to win"
    r = shorten_prompt(p, words, protected=("go ", " win"))
    assert r["candidate"] == "go to win"


def test_shorten_protected_unrelated():
    p = "in order to win"
    r = shorten_prompt(p, words, protected=("zzz",))
    assert r["candidate"] == "to win"


def test_shorten_protected_multiple():
    p = "A in order to B due to the fact that C for the purpose of D"
    r = shorten_prompt(p, words,
                       protected=("due to the fact that", "for the purpose of"))
    assert r["candidate"] == "A to B due to the fact that C for the purpose of D"


def test_shorten_protected_default_empty_tuple():
    assert shorten_prompt("in order to x", words, ())["candidate"] == "to x"
    assert shorten_prompt("in order to x", words, protected=())["candidate"] == "to x"


def test_shorten_matches_found_in_original_not_after_replacement():
    # replacement must not create new matches
    p = "in order in order to to"
    r = shorten_prompt(p, words)
    assert r["candidate"] == "in order to to"


def test_shorten_adjacent_phrases():
    p = "in order to in order to"
    assert shorten_prompt(p, words)["candidate"] == "to to"


def test_shorten_unicode_word_boundary():
    # \b is Unicode aware: 'é' is a word char
    assert shorten_prompt("éin order to x", words)["candidate"] == "éin order to x"
    assert shorten_prompt("in order toé", words)["candidate"] == "in order toé"
    assert shorten_prompt("☃in order to☃", words)["candidate"] == "☃to☃"


@pytest.mark.parametrize("bad", [None, 1, b"x", ["a"]])
def test_shorten_non_string_prompt(bad):
    calls = []

    def c(s):
        calls.append(s)
        return 1

    with pytest.raises(ValueError):
        shorten_prompt(bad, c)
    assert calls == []


@pytest.mark.parametrize("bad", [
    ["a"], "abc", None, ("a", 1), (1,), ("",), ("a", ""), {"a"}, (None,),
    ("a", b"b"),
])
def test_shorten_invalid_protected(bad):
    calls = []

    def c(s):
        calls.append(s)
        return 1

    with pytest.raises(ValueError):
        shorten_prompt("in order to", c, protected=bad)
    assert calls == []


def test_shorten_empty_prompt():
    r = shorten_prompt("", len)
    assert r == {"prompt": "", "original_tokens": 0, "candidate_tokens": 0,
                 "saved_tokens": 0, "candidate": ""}


@pytest.mark.parametrize("bad", [-1, 1.5, True, False])
def test_shorten_invalid_count_propagates(bad):
    with pytest.raises(ValueError):
        shorten_prompt("in order to x", lambda s: bad)


def test_shorten_invalid_candidate_count_after_valid_original():
    p = "in order to x"
    calls = []

    def c(s):
        calls.append(s)
        return 5 if s == p else -1

    with pytest.raises(ValueError):
        shorten_prompt(p, c)
    assert calls == [p, "to x"]


def test_shorten_counter_exception_unchanged():
    err = OSError("nope")
    calls = []

    def c(s):
        calls.append(s)
        raise err

    with pytest.raises(OSError) as ei:
        shorten_prompt("in order to x", c)
    assert ei.value is err
    assert len(calls) == 1


def test_shorten_non_callable_counter():
    with pytest.raises(TypeError):
        shorten_prompt("in order to x", None)


def test_shorten_does_not_mutate_or_keep_state():
    prot = ("in order to",)
    r1 = shorten_prompt("in order to x", words, protected=prot)
    r2 = shorten_prompt("in order to x", words)
    assert r1["candidate"] == "in order to x"
    assert r2["candidate"] == "to x"
    assert prot == ("in order to",)


def test_shorten_fence_and_inline_and_protected_combined():
    p = ("in order to a `in order to` b\n"
         "```\nin order to\n```\n"
         "SECRET in order to c\n"
         "due to the fact that d")
    r = shorten_prompt(p, words, protected=("SECRET in order to",))
    assert r["candidate"] == (
        "to a `in order to` b\n"
        "```\nin order to\n```\n"
        "SECRET in order to c\n"
        "because d")
