import json
import base64
import pytest

from feature import (
    compare_prompt_tokens,
    huffman_encode,
    huffman_decode,
    shorten_prompt,
)


class Recorder:
    def __init__(self, fn=len):
        self.calls = []
        self.fn = fn

    def __call__(self, s):
        self.calls.append(s)
        return self.fn(s)


def table(mapping):
    return lambda s: mapping[s]


def packet(codebook, data, bit_length):
    return json.dumps(
        {"codebook": codebook, "data": data, "bit_length": bit_length},
        ensure_ascii=True, sort_keys=True, separators=(",", ":"),
    )


def b64(bits):
    padded = bits + "0" * (-len(bits) % 8)
    raw = bytes(int(padded[i:i + 8], 2) for i in range(0, len(padded), 8))
    return base64.b64encode(raw).decode("ascii")


# ---------- R1 ----------

def test_compare_selects_lower():
    r = compare_prompt_tokens("orig", "cand", table({"orig": 20, "cand": 12}))
    assert r == {"prompt": "cand", "original_tokens": 20,
                 "candidate_tokens": 12, "saved_tokens": 8}


def test_compare_one_less_selects():
    r = compare_prompt_tokens("o", "c", table({"o": 5, "c": 4}))
    assert r["prompt"] == "c" and r["saved_tokens"] == 1


def test_compare_tie_retains_original():
    r = compare_prompt_tokens("o", "c", table({"o": 7, "c": 7}))
    assert r == {"prompt": "o", "original_tokens": 7,
                 "candidate_tokens": 7, "saved_tokens": 0}


def test_compare_one_more_retains_original():
    r = compare_prompt_tokens("o", "c", table({"o": 7, "c": 8}))
    assert r == {"prompt": "o", "original_tokens": 7,
                 "candidate_tokens": 8, "saved_tokens": 0}


def test_compare_zero_counts_valid():
    r = compare_prompt_tokens("", "", lambda s: 0)
    assert r == {"prompt": "", "original_tokens": 0,
                 "candidate_tokens": 0, "saved_tokens": 0}
    r = compare_prompt_tokens("o", "", table({"o": 1, "": 0}))
    assert r["prompt"] == "" and r["saved_tokens"] == 1


def test_compare_empty_strings_allowed():
    r = compare_prompt_tokens("abc", "", len)
    assert r["prompt"] == "" and r["saved_tokens"] == 3


def test_compare_call_order_and_count():
    rec = Recorder()
    compare_prompt_tokens("aaa", "b", rec)
    assert rec.calls == ["aaa", "b"]


def test_compare_same_string_both_args_still_two_calls():
    rec = Recorder()
    r = compare_prompt_tokens("x", "x", rec)
    assert rec.calls == ["x", "x"]
    assert r["saved_tokens"] == 0


@pytest.mark.parametrize("orig,cand", [(1, "a"), ("a", 1), (None, "a"),
                                       ("a", None), (b"a", "a"), ("a", b"a")])
def test_compare_non_string_no_counter_call(orig, cand):
    rec = Recorder()
    with pytest.raises(ValueError):
        compare_prompt_tokens(orig, cand, rec)
    assert rec.calls == []


@pytest.mark.parametrize("bad", [-1, 1.5, True, False, "3", None, 2.0])
def test_compare_invalid_original_count_stops(bad):
    rec = Recorder(lambda s: bad)
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", rec)
    assert rec.calls == ["a"]


@pytest.mark.parametrize("bad", [-1, 1.5, True, False, "3", None, 2.0])
def test_compare_invalid_candidate_count(bad):
    rec = Recorder(lambda s: 5 if s == "a" else bad)
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", rec)
    assert rec.calls == ["a", "b"]


def test_compare_counter_exception_propagates_unchanged():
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


def test_compare_counter_exception_on_candidate():
    def counter(s):
        if s == "b":
            raise KeyError("k")
        return 3
    with pytest.raises(KeyError):
        compare_prompt_tokens("a", "b", counter)


def test_compare_non_callable_counter():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", 5)


# ---------- R2 encode ----------

def test_encode_empty():
    assert huffman_encode("") == '{"bit_length":0,"codebook":{},"data":""}'
    assert huffman_decode(huffman_encode("")) == ""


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


def test_encode_lowest_freq_is_left():
    p = json.loads(huffman_encode("aab"))
    assert p["codebook"] == {"b": "0", "a": "1"}
    assert p["data"] == "wA=="
    assert p["bit_length"] == 3


def test_encode_tie_break_by_min_codepoint():
    p = json.loads(huffman_encode("abcc"))
    assert p["codebook"] == {"a": "00", "b": "01", "c": "1"}
    assert p["bit_length"] == 6
    assert p["data"] == b64("00" + "01" + "1" + "1")


def test_encode_tie_break_independent_of_order():
    assert json.loads(huffman_encode("ccba"))["codebook"] == \
        {"a": "00", "b": "01", "c": "1"}


def test_encode_ascii_escaping_and_roundtrip():
    s = "snowman ☃ and café\n"
    p = huffman_encode(s)
    assert p.isascii()
    assert "\\u2603" in p and "\\u00e9" in p and "\\n" in p
    assert huffman_decode(p) == s


def test_encode_single_unicode_char():
    p = huffman_encode("☃☃")
    assert p == '{"bit_length":2,"codebook":{"\\u2603":"0"},"data":"AA=="}'
    assert huffman_decode(p) == "☃☃"


def test_encode_non_bmp_chars_counted_as_characters():
    s = "😀😀a"
    p = huffman_encode(s)
    assert p.isascii()
    cb = json.loads(p)["codebook"]
    assert set(cb) == {"😀", "a"}
    assert huffman_decode(p) == s


def test_encode_format_compact_sorted():
    p = huffman_encode("hello world")
    obj = json.loads(p)
    assert set(obj) == {"codebook", "data", "bit_length"}
    assert p == json.dumps(obj, ensure_ascii=True, sort_keys=True,
                           separators=(",", ":"))


def test_encode_deterministic():
    s = "the quick brown fox jumps over the lazy dog"
    assert huffman_encode(s) == huffman_encode(s)


def test_encode_bit_length_matches_codes():
    s = "abracadabra"
    obj = json.loads(huffman_encode(s))
    cb = obj["codebook"]
    assert obj["bit_length"] == sum(len(cb[c]) for c in s)
    assert len(base64.b64decode(obj["data"])) == -(-obj["bit_length"] // 8)


def test_encode_prefix_free():
    cb = json.loads(huffman_encode("mississippi river"))["codebook"]
    codes = list(cb.values())
    assert len(set(codes)) == len(codes)
    for a in codes:
        for b in codes:
            if a != b:
                assert not b.startswith(a)


def test_roundtrip_various():
    for s in ["x", "xy", "xyz", "a" * 100, "ab" * 50, "Hello, World!",
              "line1\nline2\ttab", "日本語のテキスト", "a" * 8, "a" * 9,
              bytes(range(1, 128)).decode("ascii"), "\x00\x01 nul"]:
        assert huffman_decode(huffman_encode(s)) == s


def test_encode_non_string():
    for bad in [None, 1, b"a", ["a"]]:
        with pytest.raises(ValueError):
            huffman_encode(bad)


def test_decode_non_string():
    for bad in [None, 1, b"{}", {}]:
        with pytest.raises(ValueError):
            huffman_decode(bad)


# ---------- R2 decode ----------

def test_decode_noncanonical_json_accepted():
    p = ('{ "data" : "QA==", "codebook" : {"b":"1","a":"0"}, '
         '"bit_length" : 2 }')
    assert huffman_decode(p) == "ab"


def test_decode_incomplete_but_prefix_free_codebook_accepted():
    p = packet({"a": "0", "b": "10"}, b64("010"), 3)
    assert huffman_decode(p) == "ab"


def test_decode_byte_boundary_exact():
    p = packet({"a": "0", "b": "1"}, b64("01010101"), 8)
    assert huffman_decode(p) == "abababab"


def test_decode_nine_bits():
    p = packet({"a": "0", "b": "1"}, b64("010101010"), 9)
    assert huffman_decode(p) == "ababababa"


def test_decode_empty_zero_length():
    assert huffman_decode(packet({}, "", 0)) == ""


def test_decode_bit_length_too_large_for_data():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "1"}, b64("01010101"), 9))


def test_decode_data_too_long_for_bit_length():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "1"},
                              b64("0101010101010101"), 8))


def test_decode_data_too_long_by_zero_byte():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "1"}, b64("01" + "0" * 14), 2))


def test_decode_nonzero_padding():
    raw = base64.b64encode(bytes([0b01000001])).decode()
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "1"}, raw, 2))


def test_decode_nonzero_padding_last_bit_of_byte():
    raw = base64.b64encode(bytes([0b01000001])).decode()
    # bit_length 7 -> only the last bit is padding
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "1"}, raw, 7))


def test_decode_zero_length_with_data():
    with pytest.raises(ValueError):
        huffman_decode(packet({}, "AA==", 0))


def test_decode_zero_length_with_codebook():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0"}, "", 0))


def test_decode_positive_length_empty_codebook():
    with pytest.raises(ValueError):
        huffman_decode(packet({}, "AA==", 1))


def test_decode_negative_bit_length():
    with pytest.raises(ValueError):
        huffman_decode(packet({}, "", -1))


@pytest.mark.parametrize("bad", [True, False, 1.0, 0.0, "0", None, [0]])
def test_decode_bad_bit_length_types(bad):
    raw = ('{"bit_length":%s,"codebook":{},"data":""}' % json.dumps(bad))
    with pytest.raises(ValueError):
        huffman_decode(raw)


def test_decode_invalid_base64():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0"}, "!!!!", 1))


def test_decode_base64_wrong_padding():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0"}, "A", 1))


@pytest.mark.parametrize("raw", [
    "", "not json", "{", "[]", "null", "5", '"x"', "true",
    '{"bit_length":0,"codebook":{}}',
    '{"bit_length":0,"data":""}',
    '{"codebook":{},"data":""}',
    '{"bit_length":0,"codebook":{},"data":"","extra":1}',
    '{"bit_length":0,"codebook":{},"data":"","data":""}',
    '{"bit_length":0,"bit_length":0,"codebook":{},"data":""}',
    '{"bit_length":0,"codebook":{"a":"0","a":"1"},"data":""}',
    '{"bit_length":0,"codebook":[],"data":""}',
    '{"bit_length":0,"codebook":{},"data":5}',
    '{"bit_length":0,"codebook":{},"data":null}',
    '{"bit_length":0,"codebook":null,"data":""}',
])
def test_decode_malformed_packets(raw):
    with pytest.raises(ValueError):
        huffman_decode(raw)


def test_decode_codebook_bad_keys():
    for key in ["ab", ""]:
        with pytest.raises(ValueError):
            huffman_decode(packet({key: "0"}, "AA==", 1))


def test_decode_codebook_bad_values():
    for val in ["", "2", "01a", " 0", 0, None, ["0"], "٠"]:
        with pytest.raises(ValueError):
            huffman_decode(packet({"a": val}, "AA==", 1))


def test_decode_duplicate_codes():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "0"}, "AA==", 1))


def test_decode_prefix_collision():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "01"}, b64("01"), 2))


def test_decode_prefix_collision_unused_codes():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "1", "b": "10"}, b64("1"), 1))


def test_decode_unknown_path():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "00", "b": "01"}, b64("1"), 1))


def test_decode_unknown_path_single_code():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0"}, b64("1"), 1))


def test_decode_incomplete_final_code():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "00"}, b64("0"), 1))


def test_decode_incomplete_final_code_after_complete():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "00", "b": "01"}, b64("000"), 3))


# ---------- R3 ----------

def test_shorten_example():
    r = shorten_prompt("Use Python in order to parse JSON.", len)
    assert r == {
        "prompt": "Use Python to parse JSON.",
        "candidate": "Use Python to parse JSON.",
        "original_tokens": 34,
        "candidate_tokens": 25,
        "saved_tokens": 9,
    }


def test_shorten_keys():
    r = shorten_prompt("x", len)
    assert set(r) == {"prompt", "candidate", "original_tokens",
                      "candidate_tokens", "saved_tokens"}


def test_shorten_all_phrases():
    p = "A due to the fact that B for the purpose of C in order to D"
    r = shorten_prompt(p, len)
    assert r["candidate"] == "A because B for C to D"
    assert r["prompt"] == r["candidate"]


def test_shorten_multiple_occurrences():
    r = shorten_prompt("in order to a, in order to b", len)
    assert r["candidate"] == "to a, to b"


def test_shorten_adjacent_phrases():
    r = shorten_prompt("in order to in order to", len)
    assert r["candidate"] == "to to"


def test_shorten_phrase_at_edges():
    assert shorten_prompt("in order to", len)["candidate"] == "to"
    assert shorten_prompt("(in order to)", len)["candidate"] == "(to)"
    assert shorten_prompt("in order to-do", len)["candidate"] == "to-do"


@pytest.mark.parametrize("p", [
    "IN ORDER TO", "In order to x", "in Order to", "in order today",
    "within order to x", "in order to_x", "_in order to", "in order tomorrow",
    "in order to9", "9in order to", "éin order to", "in order toé",
    "in  order to", "in order  to", "in\norder to", "in order\tto",
    "Due to the fact that", "due to the fact thatx", "xfor the purpose of",
    "for the purposes of", "for the purpose off",
])
def test_shorten_non_matches_unchanged(p):
    r = shorten_prompt(p, len)
    assert r["candidate"] == p
    assert r["prompt"] == p
    assert r["saved_tokens"] == 0


def test_shorten_whitespace_numbers_order_preserved():
    p = "  Step 1:\tin order to  run 42 tests\n\nStep 2: due to the fact that x  \n"
    r = shorten_prompt(p, len)
    assert r["candidate"] == "  Step 1:\tto  run 42 tests\n\nStep 2: because x  \n"


def test_shorten_no_replacements_calls_counter_twice():
    rec = Recorder()
    r = shorten_prompt("nothing here", rec)
    assert rec.calls == ["nothing here", "nothing here"]
    assert r["prompt"] == "nothing here"
    assert r["candidate"] == "nothing here"
    assert r["saved_tokens"] == 0


def test_shorten_calls_original_then_candidate():
    rec = Recorder()
    shorten_prompt("a in order to b", rec)
    assert rec.calls == ["a in order to b", "a to b"]


def test_shorten_tie_retains_original_keeps_candidate():
    p = "a in order to b"
    r = shorten_prompt(p, lambda s: 5)
    assert r["prompt"] == p
    assert r["candidate"] == "a to b"
    assert r["original_tokens"] == 5 and r["candidate_tokens"] == 5
    assert r["saved_tokens"] == 0


def test_shorten_expansion_retains_original():
    p = "a in order to b"
    r = shorten_prompt(p, lambda s: 10 if s == p else 11)
    assert r["prompt"] == p
    assert r["candidate"] == "a to b"
    assert r["saved_tokens"] == 0
    assert r["candidate_tokens"] == 11


def test_shorten_one_token_saving_selected():
    p = "a in order to b"
    r = shorten_prompt(p, lambda s: 10 if s == p else 9)
    assert r["prompt"] == "a to b"
    assert r["saved_tokens"] == 1


def test_shorten_fenced_code_protected():
    p = "```\nin order to\n```\n"
    assert shorten_prompt(p, len)["candidate"] == p


def test_shorten_fence_then_text_after():
    p = "```\nin order to\n```\nin order to go"
    assert shorten_prompt(p, len)["candidate"] == "```\nin order to\n```\nto go"


def test_shorten_text_before_fence():
    p = "in order to x\n```py\nin order to\n```\n"
    assert shorten_prompt(p, len)["candidate"] == "to x\n```py\nin order to\n```\n"


def test_shorten_tilde_fence():
    p = "~~~\nin order to\n~~~\nin order to z"
    assert shorten_prompt(p, len)["candidate"] == "~~~\nin order to\n~~~\nto z"


def test_shorten_fence_three_leading_spaces():
    p = "   ```\nin order to\n```\nin order to z"
    assert shorten_prompt(p, len)["candidate"] == "   ```\nin order to\n```\nto z"


def test_shorten_fence_closing_trailing_whitespace():
    p = "```\nx\n``` \t\nin order to z"
    assert shorten_prompt(p, len)["candidate"] == "```\nx\n``` \t\nto z"


def test_shorten_fence_longer_close_ok():
    p = "```\nin order to\n`````\nin order to z"
    assert shorten_prompt(p, len)["candidate"] == "```\nin order to\n`````\nto z"


def test_shorten_fence_short_close_does_not_close():
    p = "````\nin order to\n```\nin order to z"
    assert shorten_prompt(p, len)["candidate"] == p


def test_shorten_fence_different_char_does_not_close():
    p = "```\nin order to\n~~~\nin order to z"
    assert shorten_prompt(p, len)["candidate"] == p


def test_shorten_tilde_fence_backtick_does_not_close():
    p = "~~~\nin order to\n```\nin order to z"
    assert shorten_prompt(p, len)["candidate"] == p


def test_shorten_closing_fence_with_text_does_not_close():
    p = "```\nin order to\n``` x\nin order to z"
    assert shorten_prompt(p, len)["candidate"] == p


def test_shorten_unclosed_fence_to_end():
    p = "in order to a\n```\nin order to b\nin order to c"
    assert shorten_prompt(p, len)["candidate"] == \
        "to a\n```\nin order to b\nin order to c"


def test_shorten_inline_code_protected():
    p = "`in order to` in order to go"
    assert shorten_prompt(p, len)["candidate"] == "`in order to` to go"


def test_shorten_inline_double_backticks():
    p = "``a ` in order to`` in order to go"
    assert shorten_prompt(p, len)["candidate"] == "``a ` in order to`` to go"


def test_shorten_inline_unmatched_to_end():
    p = "in order to a `in order to b"
    assert shorten_prompt(p, len)["candidate"] == "to a `in order to b"


def test_shorten_inline_mismatched_run_lengths():
    p = "``in order to` in order to"
    assert shorten_prompt(p, len)["candidate"] == p


def test_shorten_inline_phrase_partly_in_code():
    p = "in `order` to"
    assert shorten_prompt(p, len)["candidate"] == p


def test_shorten_protected_string_all_occurrences():
    p = "in order to a; in order to b"
    r = shorten_prompt(p, len, protected=("in order to",))
    assert r["candidate"] == p
    assert r["prompt"] == p


def test_shorten_protected_other_text_still_changes():
    p = "keep XYZ in order to a"
    r = shorten_prompt(p, len, protected=("XYZ",))
    assert r["candidate"] == "keep XYZ to a"


def test_shorten_protected_partial_overlap_not_replaced():
    p = "x in order to y"
    r = shorten_prompt(p, len, protected=("order to y",))
    assert r["candidate"] == p
    r = shorten_prompt(p, len, protected=("x in order",))
    assert r["candidate"] == p


def test_shorten_protected_adjacent_not_overlapping_replaced():
    p = "x in order to y"
    r = shorten_prompt(p, len, protected=("x ", " y"))
    assert r["candidate"] == "x to y"


def test_shorten_protected_overlapping_matches():
    p = "in in in order to"
    r = shorten_prompt(p, len, protected=("in in",))
    assert r["candidate"] == p


def test_shorten_protected_multiple_strings():
    p = "in order to a due to the fact that b"
    r = shorten_prompt(p, len, protected=("due to the fact that", "zzz"))
    assert r["candidate"] == "to a due to the fact that b"


def test_shorten_protected_empty_tuple():
    assert shorten_prompt("in order to", len, protected=())["candidate"] == "to"


def test_shorten_matches_found_in_original_not_after_replacement():
    # Replacement must not create new matches.
    p = "in order in order to to"
    r = shorten_prompt(p, len)
    assert r["candidate"] == "in order to to"


@pytest.mark.parametrize("bad", [["a"], "a", None, {"a"}, ("a", 1), ("",),
                                 ("a", ""), (None,), (b"a",)])
def test_shorten_invalid_protected(bad):
    rec = Recorder()
    with pytest.raises(ValueError):
        shorten_prompt("in order to", rec, protected=bad)
    assert rec.calls == []


@pytest.mark.parametrize("bad", [None, 5, b"x", ["x"]])
def test_shorten_non_string_prompt(bad):
    rec = Recorder()
    with pytest.raises(ValueError):
        shorten_prompt(bad, rec)
    assert rec.calls == []


def test_shorten_empty_prompt():
    r = shorten_prompt("", len)
    assert r == {"prompt": "", "candidate": "", "original_tokens": 0,
                 "candidate_tokens": 0, "saved_tokens": 0}


@pytest.mark.parametrize("bad", [-1, 1.5, True, False])
def test_shorten_invalid_counts(bad):
    with pytest.raises(ValueError):
        shorten_prompt("in order to", lambda s: bad)


def test_shorten_invalid_candidate_count():
    p = "in order to"
    with pytest.raises(ValueError):
        shorten_prompt(p, lambda s: 3 if s == p else -1)


def test_shorten_counter_exception_propagates():
    class Boom(Exception):
        pass
    calls = []

    def c(s):
        calls.append(s)
        raise Boom()
    with pytest.raises(Boom):
        shorten_prompt("in order to", c)
    assert len(calls) == 1


def test_shorten_non_callable_counter():
    with pytest.raises(TypeError):
        shorten_prompt("in order to", None)


def test_shorten_does_not_mutate_or_keep_state():
    prot = ("in order to",)
    p = "in order to x"
    shorten_prompt(p, len, protected=prot)
    assert prot == ("in order to",)
    # protection from earlier call must not leak
    assert shorten_prompt(p, len)["candidate"] == "to x"
