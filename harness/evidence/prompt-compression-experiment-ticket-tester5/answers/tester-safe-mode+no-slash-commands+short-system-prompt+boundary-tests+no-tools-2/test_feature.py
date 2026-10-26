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


# ---------------------------------------------------------------- helpers

def pack_bits(bits):
    if not bits:
        return b""
    padded = bits + "0" * (-len(bits) % 8)
    return bytes(int(padded[i:i + 8], 2) for i in range(0, len(padded), 8))


def make_packet(codebook, bits, bit_length=None):
    if bit_length is None:
        bit_length = len(bits)
    return json.dumps(
        {
            "codebook": codebook,
            "data": base64.b64encode(pack_bits(bits)).decode("ascii"),
            "bit_length": bit_length,
        },
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    )


def raw_packet(codebook, data, bit_length):
    return json.dumps(
        {"codebook": codebook, "data": data, "bit_length": bit_length},
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    )


def recorder(*values):
    calls = []
    it = iter(values)

    def counter(s):
        calls.append(s)
        return next(it)

    return counter, calls


# ---------------------------------------------------------------- R1

def test_compare_selects_candidate_when_lower():
    counter, calls = recorder(20, 12)
    r = compare_prompt_tokens("orig", "cand", counter)
    assert r == {
        "prompt": "cand",
        "original_tokens": 20,
        "candidate_tokens": 12,
        "saved_tokens": 8,
    }
    assert calls == ["orig", "cand"]


def test_compare_one_token_saving_boundary():
    counter, _ = recorder(20, 19)
    r = compare_prompt_tokens("o", "c", counter)
    assert r["prompt"] == "c"
    assert r["saved_tokens"] == 1


def test_compare_tie_retains_original_even_if_strings_differ():
    counter, _ = recorder(20, 20)
    r = compare_prompt_tokens("o", "c", counter)
    assert r == {
        "prompt": "o",
        "original_tokens": 20,
        "candidate_tokens": 20,
        "saved_tokens": 0,
    }


def test_compare_expansion_by_one_retains_original():
    counter, _ = recorder(20, 21)
    r = compare_prompt_tokens("o", "c", counter)
    assert r["prompt"] == "o"
    assert r["candidate_tokens"] == 21
    assert r["saved_tokens"] == 0


def test_compare_exact_keys():
    counter, _ = recorder(2, 1)
    r = compare_prompt_tokens("a", "b", counter)
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens", "saved_tokens"}


def test_compare_zero_counts_valid():
    counter, _ = recorder(0, 0)
    r = compare_prompt_tokens("", "", counter)
    assert r["prompt"] == ""
    assert r["original_tokens"] == 0
    assert r["candidate_tokens"] == 0
    assert r["saved_tokens"] == 0


def test_compare_candidate_zero_saves_all():
    counter, _ = recorder(1, 0)
    r = compare_prompt_tokens("a", "", counter)
    assert r["prompt"] == ""
    assert r["saved_tokens"] == 1


def test_compare_empty_strings_passed_to_counter():
    calls = []

    def counter(s):
        calls.append(s)
        return 3

    compare_prompt_tokens("", "", counter)
    assert calls == ["", ""]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, 2.0, "3", None])
def test_compare_invalid_original_count(bad):
    calls = []

    def counter(s):
        calls.append(s)
        return bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", counter)
    assert calls == ["a"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, 2.0, "3", None])
def test_compare_invalid_candidate_count(bad):
    counter, calls = recorder(5, bad)
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", counter)
    assert calls == ["a", "b"]


@pytest.mark.parametrize(
    "orig,cand", [(1, "a"), ("a", 1), (None, "a"), ("a", None), (b"a", "a"), ("a", b"a")]
)
def test_compare_non_string_prompts_before_counter(orig, cand):
    calls = []

    def counter(s):
        calls.append(s)
        return 1

    with pytest.raises(ValueError):
        compare_prompt_tokens(orig, cand, counter)
    assert calls == []


def test_compare_counter_exception_propagates_unchanged_on_original():
    err = RuntimeError("boom")
    calls = []

    def counter(s):
        calls.append(s)
        raise err

    with pytest.raises(RuntimeError) as ei:
        compare_prompt_tokens("a", "b", counter)
    assert ei.value is err
    assert calls == ["a"]


def test_compare_counter_exception_propagates_on_candidate():
    err = KeyError("x")
    calls = []

    def counter(s):
        calls.append(s)
        if s == "b":
            raise err
        return 4

    with pytest.raises(KeyError) as ei:
        compare_prompt_tokens("a", "b", counter)
    assert ei.value is err
    assert calls == ["a", "b"]


def test_compare_non_callable_counter_type_error():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", 5)


def test_compare_large_counts():
    counter, _ = recorder(10**12, 10**12 - 1)
    r = compare_prompt_tokens("a", "b", counter)
    assert r["saved_tokens"] == 1


# ---------------------------------------------------------------- R2 encode

def test_encode_empty_exact():
    assert huffman_encode("") == '{"bit_length":0,"codebook":{},"data":""}'


def test_encode_single_distinct_char_exact():
    assert huffman_encode("aaaa") == '{"bit_length":4,"codebook":{"a":"0"},"data":"AA=="}'


def test_encode_single_char_length_one():
    assert huffman_encode("a") == '{"bit_length":1,"codebook":{"a":"0"},"data":"AA=="}'


def test_encode_two_equal_frequency_exact():
    assert (
        huffman_encode("ab")
        == '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'
    )


def test_encode_two_chars_order_independent_codes():
    p = json.loads(huffman_encode("ba"))
    assert p["codebook"] == {"a": "0", "b": "1"}
    # data bits: b=1, a=0 -> 10 -> 0x80
    assert p["data"] == "gA=="


def test_encode_tie_breaking_and_left_right():
    # freq a2 b2 c1: c removed first (0), a second (1); then b (0), merged (1)
    p = json.loads(huffman_encode("aabbc"))
    assert p["codebook"] == {"b": "0", "c": "10", "a": "11"}
    assert p["bit_length"] == 8
    assert p["data"] == "8g=="


def test_encode_lowest_frequency_gets_left():
    # a3 b1 c1 -> b,c merged (b=0,c=1 by codepoint tie) then merged node(2) vs a(3)
    p = json.loads(huffman_encode("aaabc"))
    assert p["codebook"]["a"] == "1"
    assert p["codebook"]["b"] == "00"
    assert p["codebook"]["c"] == "01"


def test_encode_ensure_ascii_exact():
    assert (
        huffman_encode("\u2603")
        == '{"bit_length":1,"codebook":{"\\u2603":"0"},"data":"AA=="}'
    )


def test_encode_is_compact_and_sorted():
    packet = huffman_encode("snowman \u2603 and caf\u00e9\n")
    assert packet.isascii()
    obj = json.loads(packet)
    assert set(obj) == {"bit_length", "codebook", "data"}
    assert packet == json.dumps(
        obj, ensure_ascii=True, sort_keys=True, separators=(",", ":")
    )


def test_encode_data_matches_bit_length_and_padding():
    text = "hello world, hello huffman"
    obj = json.loads(huffman_encode(text))
    raw = base64.b64decode(obj["data"], validate=True)
    assert len(raw) == math.ceil(obj["bit_length"] / 8)
    bits = "".join(f"{b:08b}" for b in raw)
    assert set(bits[obj["bit_length"]:]) <= {"0"}
    assert obj["bit_length"] == sum(len(obj["codebook"][c]) for c in text)


def test_encode_codebook_prefix_free_and_complete_chars():
    text = "the quick brown fox jumps over the lazy dog"
    cb = json.loads(huffman_encode(text))["codebook"]
    assert set(cb) == set(text)
    codes = list(cb.values())
    assert len(set(codes)) == len(codes)
    for a in codes:
        assert set(a) <= {"0", "1"} and a
        for b in codes:
            if a is not b:
                assert not b.startswith(a)


def test_encode_counts_characters_not_bytes():
    obj = json.loads(huffman_encode("\u2603\u2603"))
    assert obj["bit_length"] == 2
    assert obj["codebook"] == {"\u2603": "0"}


def test_encode_deterministic():
    text = "deterministic output please \u2603 \U0001F600"
    assert huffman_encode(text) == huffman_encode(text)


@pytest.mark.parametrize("bad", [None, 1, b"abc", ["a"], 1.5])
def test_encode_non_string(bad):
    with pytest.raises(ValueError):
        huffman_encode(bad)


# ---------------------------------------------------------------- R2 round trips

@pytest.mark.parametrize(
    "text",
    [
        "",
        "a",
        "aaaa",
        "ab",
        "ba",
        "aabbc",
        "snowman \u2603 and caf\u00e9\n",
        "\U0001F600\U0001F600x",
        "Use Python in order to parse JSON.",
        "line1\nline2\r\n\ttabbed \"quoted\" \\ back",
        "a" * 1000 + "b" * 7 + "c",
        "".join(chr(i) for i in range(32, 400)),
        "\x00\x01",
    ],
)
def test_round_trip(text):
    assert huffman_decode(huffman_encode(text)) == text


def test_round_trip_byte_boundaries():
    for n in range(1, 40):
        text = ("ab" * n)[:n]
        assert huffman_decode(huffman_encode(text)) == text


def test_decode_non_canonical_json_accepted():
    packet = (
        '{ "data" : "QA==" ,\n "bit_length": 2, "codebook": {"a": "0", "b": "1"} }'
    )
    assert huffman_decode(packet) == "ab"


def test_decode_unicode_escapes_surrogate_pair_key():
    packet = make_packet({"\U0001F600": "0", "a": "1"}, "01")
    assert huffman_decode(packet) == "\U0001F600a"


def test_decode_empty_packet_valid():
    assert huffman_decode('{"bit_length":0,"codebook":{},"data":""}') == ""


def test_decode_non_canonical_prefix_free_codebook():
    packet = make_packet({"a": "00", "b": "01"}, "0001")
    assert huffman_decode(packet) == "ab"


def test_decode_three_codes():
    packet = make_packet({"a": "0", "b": "10", "c": "11"}, "01011")
    assert huffman_decode(packet) == "abc"


# ---------------------------------------------------------------- R2 length / padding boundaries

CB_AABBC = {"b": "0", "c": "10", "a": "11"}


def test_decode_bit_length_exactly_byte_aligned():
    assert huffman_decode(raw_packet(CB_AABBC, "8g==", 8)) == "aabbc"


def test_decode_bit_length_8_with_two_bytes_rejected():
    with pytest.raises(ValueError):
        huffman_decode(raw_packet(CB_AABBC, "8gA=", 8))


def test_decode_bit_length_9_with_one_byte_rejected():
    with pytest.raises(ValueError):
        huffman_decode(raw_packet(CB_AABBC, "8g==", 9))


def test_decode_bit_length_9_with_two_bytes_valid():
    assert huffman_decode(raw_packet(CB_AABBC, "8gA=", 9)) == "aabbcb"


def test_decode_bit_length_15_and_16_with_two_bytes():
    assert huffman_decode(raw_packet(CB_AABBC, "8gA=", 15)) == "aabbc" + "b" * 7
    assert huffman_decode(raw_packet(CB_AABBC, "8gA=", 16)) == "aabbc" + "b" * 8


def test_decode_bit_length_16_with_one_byte_rejected():
    with pytest.raises(ValueError):
        huffman_decode(raw_packet(CB_AABBC, "8g==", 16))


def test_decode_bit_length_7_with_one_byte_inconsistent_content():
    # 0xF2 = 11110010; first 7 bits 1111001 then padding bit 0: "aab" then "1" unfinished
    with pytest.raises(ValueError):
        huffman_decode(raw_packet(CB_AABBC, "8g==", 7))


def test_decode_padding_zero_ok_nonzero_rejected():
    cb = {"a": "0", "b": "1"}
    assert huffman_decode(raw_packet(cb, "QA==", 2)) == "ab"  # 01000000
    with pytest.raises(ValueError):
        huffman_decode(raw_packet(cb, "YA==", 2))  # 01100000
    with pytest.raises(ValueError):
        huffman_decode(raw_packet(cb, "QQ==", 2))  # 01000001


def test_decode_bit_length_zero_requires_empty_everything():
    with pytest.raises(ValueError):
        huffman_decode(raw_packet({"a": "0"}, "", 0))
    with pytest.raises(ValueError):
        huffman_decode(raw_packet({}, "AA==", 0))
    with pytest.raises(ValueError):
        huffman_decode(raw_packet({"a": "0"}, "AA==", 0))


def test_decode_positive_bit_length_requires_codebook():
    with pytest.raises(ValueError):
        huffman_decode(raw_packet({}, "AA==", 1))
    with pytest.raises(ValueError):
        huffman_decode(raw_packet({}, "", 1))


@pytest.mark.parametrize("bad", [True, False, -1, -8, 1.5, 2.0, "2", None, [2]])
def test_decode_bad_bit_length_types(bad):
    packet = (
        '{"bit_length":%s,"codebook":{"a":"0","b":"1"},"data":"QA=="}'
        % json.dumps(bad)
    )
    with pytest.raises(ValueError):
        huffman_decode(packet)


def test_decode_bit_length_false_with_empty_packet_rejected():
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":false,"codebook":{},"data":""}')


# ---------------------------------------------------------------- R2 malformed packets

@pytest.mark.parametrize("bad", [None, 1, b"{}", ["{}"], {"a": 1}])
def test_decode_non_string_packet(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


@pytest.mark.parametrize(
    "packet",
    [
        "",
        "not json",
        "{",
        '{"bit_length":0,"codebook":{},"data":""} trailing',
        "[]",
        "null",
        "0",
        '"str"',
        "[1,2,3]",
        "{}",
        '{"bit_length":2,"codebook":{"a":"0","b":"1"}}',
        '{"bit_length":2,"data":"QA=="}',
        '{"codebook":{"a":"0","b":"1"},"data":"QA=="}',
        '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA==","extra":1}',
        '{"bit_length":2,"codebook":[],"data":"QA=="}',
        '{"bit_length":2,"codebook":"x","data":"QA=="}',
        '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":5}',
        '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":null}',
        '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"!!!!"}',
        '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA"}',
        '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"Q"}',
        '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="'
        ',"data":"QA=="}',
        '{"bit_length":2,"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}',
        '{"bit_length":2,"codebook":{"a":"0","a":"1"},"data":"QA=="}',
    ],
)
def test_decode_malformed_packets(packet):
    with pytest.raises(ValueError):
        huffman_decode(packet)


@pytest.mark.parametrize(
    "codebook",
    [
        {"a": "0", "b": "01"},  # prefix collision
        {"a": "01", "b": "0"},  # prefix collision (reverse)
        {"a": "0", "b": "0"},  # duplicate code
        {"a": "", "b": "1"},  # empty code
        {"a": "2", "b": "1"},  # non-binary
        {"a": "0 ", "b": "1"},
        {"a": 0, "b": "1"},  # non-string code
        {"a": None, "b": "1"},
        {"ab": "0", "c": "1"},  # multi-char key
        {"": "0", "c": "1"},  # empty key
    ],
)
def test_decode_invalid_codebooks(codebook):
    with pytest.raises(ValueError):
        huffman_decode(raw_packet(codebook, "QA==", 2))


def test_decode_unknown_bit_path():
    cb = {"a": "00", "b": "01"}
    assert huffman_decode(make_packet(cb, "00")) == "a"
    with pytest.raises(ValueError):
        huffman_decode(make_packet(cb, "1"))
    with pytest.raises(ValueError):
        huffman_decode(make_packet(cb, "0010"))


def test_decode_incomplete_final_code():
    cb = {"a": "0", "b": "10", "c": "11"}
    with pytest.raises(ValueError):
        huffman_decode(make_packet(cb, "1"))
    with pytest.raises(ValueError):
        huffman_decode(make_packet(cb, "01"))
    with pytest.raises(ValueError):
        huffman_decode(make_packet(cb, "01011" + "1"))
    assert huffman_decode(make_packet(cb, "0")) == "a"


def test_decode_invalid_base64_alphabet():
    with pytest.raises(ValueError):
        huffman_decode(raw_packet({"a": "0", "b": "1"}, "Q*==", 2))


def test_decode_urlsafe_base64_not_standard():
    # 0xFB 0xEF -> standard "++8=" ; urlsafe "--8="
    cb = {"a": "1"}
    with pytest.raises(ValueError):
        huffman_decode(raw_packet(cb, "--8=", 16))


# ---------------------------------------------------------------- R3 shorten

def test_shorten_basic_example():
    p = "Use Python in order to parse JSON."
    r = shorten_prompt(p, len)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["original_tokens"] == len(p)
    assert r["candidate_tokens"] == len("Use Python to parse JSON.")
    assert r["saved_tokens"] == len(p) - len("Use Python to parse JSON.")
    assert set(r) == {
        "prompt",
        "original_tokens",
        "candidate_tokens",
        "saved_tokens",
        "candidate",
    }


@pytest.mark.parametrize(
    "src,expected",
    [
        ("Do it due to the fact that it is late.", "Do it because it is late."),
        ("Tool for the purpose of testing.", "Tool for testing."),
        ("in order to", "to"),
        ("(in order to)", "(to)"),
        ("a in order to b in order to c", "a to b to c"),
        ("in order to, in order to.", "to, to."),
        ("Step 1: in order to do 42 things, then 7.", "Step 1: to do 42 things, then 7."),
        ("in order to\nfor the purpose of\ndue to the fact that", "to\nfor\nbecause"),
        ("x\n\n  in order to\t\ty  ", "x\n\n  to\t\ty  "),
    ],
)
def test_shorten_replacements(src, expected):
    assert shorten_prompt(src, len)["candidate"] == expected


@pytest.mark.parametrize(
    "src",
    [
        "IN ORDER TO",
        "In order to",
        "in Order to",
        "Due to the fact that",
        "For the purpose of",
        "in order today",
        "in order to2",
        "in order to_",
        "within order to",
        "ain order to",
        "in order tomorrow",
        "in  order to",
        "in order  to",
        "in\norder to",
        "\u00e9in order to",
        "in order to\u00e9",
        "due to the fact thatx",
        "xfor the purpose of",
        "for the purpose off",
        "in order",
        "plain text with nothing",
        "",
    ],
)
def test_shorten_no_replacement(src):
    r = shorten_prompt(src, len)
    assert r["candidate"] == src
    assert r["prompt"] == src
    assert r["saved_tokens"] == 0


def test_shorten_unicode_boundary_punctuation_ok():
    assert shorten_prompt("\u2603 in order to \u2603", len)["candidate"] == "\u2603 to \u2603"


def test_shorten_fenced_backticks_protected():
    src = "in order to\n```\nin order to\n```\nin order to"
    assert shorten_prompt(src, len)["candidate"] == "to\n```\nin order to\n```\nto"


def test_shorten_fenced_tildes_protected():
    src = "~~~\nin order to\n~~~\nin order to"
    assert shorten_prompt(src, len)["candidate"] == "~~~\nin order to\n~~~\nto"


def test_shorten_fence_with_info_string():
    src = "```python\nin order to\n```\nin order to"
    assert shorten_prompt(src, len)["candidate"] == "```python\nin order to\n```\nto"


def test_shorten_fence_three_leading_spaces_is_fence():
    src = "   ~~~\nin order to\n~~~"
    assert shorten_prompt(src, len)["candidate"] == src


def test_shorten_fence_four_leading_spaces_not_fence():
    src = "    ~~~\nin order to\n~~~"
    assert shorten_prompt(src, len)["candidate"] == "    ~~~\nto\n~~~"


def test_shorten_fence_run_of_two_not_fence():
    src = "~~\nin order to\n~~"
    assert shorten_prompt(src, len)["candidate"] == "~~\nto\n~~"


def test_shorten_fence_run_of_three_is_fence_longer_run():
    src = "~~~~~\nin order to\n~~~~~\nin order to"
    assert shorten_prompt(src, len)["candidate"] == "~~~~~\nin order to\n~~~~~\nto"


def test_shorten_unclosed_fence_protects_to_end():
    src = "in order to\n```\nin order to\nin order to"
    assert shorten_prompt(src, len)["candidate"] == "to\n```\nin order to\nin order to"


def test_shorten_closing_fence_trailing_spaces_tabs():
    src = "```\nin order to\n```  \t\nin order to"
    assert shorten_prompt(src, len)["candidate"] == "```\nin order to\n```  \t\nto"


def test_shorten_closing_fence_with_trailing_text_does_not_close():
    src = "```\nin order to\n``` x\nin order to"
    assert shorten_prompt(src, len)["candidate"] == src


def test_shorten_closing_fence_shorter_than_opening_does_not_close():
    src = "````\nin order to\n```\nin order to"
    assert shorten_prompt(src, len)["candidate"] == src


def test_shorten_closing_fence_equal_length_closes():
    src = "````\nin order to\n````\nin order to"
    assert shorten_prompt(src, len)["candidate"] == "````\nin order to\n````\nto"


def test_shorten_closing_fence_longer_closes():
    src = "```\nin order to\n````\nin order to"
    assert shorten_prompt(src, len)["candidate"] == "```\nin order to\n````\nto"


def test_shorten_closing_fence_different_char_does_not_close():
    src = "```\nx\n~~~\nin order to\n```\nin order to"
    assert shorten_prompt(src, len)["candidate"] == "```\nx\n~~~\nin order to\n```\nto"


def test_shorten_inline_code_protected():
    src = "a `in order to` in order to `y`"
    assert shorten_prompt(src, len)["candidate"] == "a `in order to` to `y`"


def test_shorten_inline_double_backtick_run():
    src = "``a ` in order to`` in order to"
    assert shorten_prompt(src, len)["candidate"] == "``a ` in order to`` to"


def test_shorten_inline_unmatched_opening_protects_to_end():
    src = "in order to `in order to and more in order to"
    assert shorten_prompt(src, len)["candidate"] == "to `in order to and more in order to"


def test_shorten_inline_mismatched_run_lengths_unmatched():
    src = "in order to `` in order to ` in order to"
    assert shorten_prompt(src, len)["candidate"] == "to `` in order to ` in order to"


def test_shorten_inline_phrase_partly_overlapping_code():
    src = "in `order to`"
    assert shorten_prompt(src, len)["candidate"] == src
    src2 = "`in order` to"
    assert shorten_prompt(src2, len)["candidate"] == src2


def test_shorten_caller_protected_every_occurrence():
    src = "in order to a. in order to b. in order to c"
    r = shorten_prompt(src, len, protected=("in order to",))
    assert r["candidate"] == src
    assert r["prompt"] == src


def test_shorten_caller_protected_only_protects_given_text():
    src = "keep KEEP in order to, due to the fact that x"
    r = shorten_prompt(src, len, protected=("KEEP in order to",))
    assert r["candidate"] == "keep KEEP in order to, because x"


def test_shorten_protected_partial_overlap_not_replaced():
    assert shorten_prompt("in order to go", len, protected=("order to",))["candidate"] == "in order to go"
    assert shorten_prompt("in order to go", len, protected=("to go",))["candidate"] == "in order to go"
    assert shorten_prompt("in order to go", len, protected=("in o",))["candidate"] == "in order to go"
    assert shorten_prompt("in order to go", len, protected=("o",))["candidate"] == "in order to go"


def test_shorten_protected_adjacent_not_overlapping_still_replaced():
    r = shorten_prompt("in order to go", len, protected=("go",))
    assert r["candidate"] == "to go"
    r = shorten_prompt("go in order to", len, protected=("go",))
    assert r["candidate"] == "go to"
    r = shorten_prompt("go in order to", len, protected=("go ",))
    assert r["candidate"] == "go to"


def test_shorten_protected_overlapping_matches_all_found():
    src = "in order to in order to in order to"
    r = shorten_prompt(src, len, protected=("to in order to",))
    assert r["candidate"] == src


def test_shorten_protected_overlapping_simple_matches():
    src = "aaa in order to"
    r = shorten_prompt(src, len, protected=("aa", "a i"))
    assert r["candidate"] == "aaa to"


def test_shorten_multiple_protected_strings():
    src = "in order to x for the purpose of y due to the fact that z"
    r = shorten_prompt(src, len, protected=("for the purpose of", "due to the fact that"))
    assert r["candidate"] == "to x for the purpose of y due to the fact that z"


def test_shorten_matches_found_against_original_no_cascading():
    # replacement output must not create new matches
    src = "in order in order to to"
    r = shorten_prompt(src, len)
    assert r["candidate"] == "in order to to"


def test_shorten_no_replacements_calls_counter_twice_and_retains():
    calls = []

    def counter(s):
        calls.append(s)
        return 7

    r = shorten_prompt("nothing here", counter)
    assert calls == ["nothing here", "nothing here"]
    assert r == {
        "prompt": "nothing here",
        "original_tokens": 7,
        "candidate_tokens": 7,
        "saved_tokens": 0,
        "candidate": "nothing here",
    }


def test_shorten_counter_called_with_original_then_candidate():
    calls = []

    def counter(s):
        calls.append(s)
        return len(s)

    shorten_prompt("do in order to x", counter)
    assert calls == ["do in order to x", "do to x"]


def test_shorten_tie_returns_original_keeps_candidate():
    src = "Use Python in order to parse JSON."
    r = shorten_prompt(src, lambda s: 10)
    assert r["prompt"] == src
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["saved_tokens"] == 0
    assert r["original_tokens"] == 10 and r["candidate_tokens"] == 10


def test_shorten_expansion_returns_original_keeps_candidate():
    src = "Use Python in order to parse JSON."
    r = shorten_prompt(src, lambda s: 10 if s == src else 11)
    assert r["prompt"] == src
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["candidate_tokens"] == 11
    assert r["saved_tokens"] == 0


def test_shorten_one_token_saved_boundary():
    src = "in order to x"
    r = shorten_prompt(src, lambda s: 5 if s == src else 4)
    assert r["prompt"] == "to x"
    assert r["saved_tokens"] == 1


def test_shorten_empty_prompt_and_empty_protected_tuple():
    r = shorten_prompt("", len, protected=())
    assert r["candidate"] == ""
    assert r["prompt"] == ""
    assert r["original_tokens"] == 0


@pytest.mark.parametrize("bad", [None, 1, b"in order to", ["a"]])
def test_shorten_non_string_prompt(bad):
    calls = []

    def counter(s):
        calls.append(s)
        return 1

    with pytest.raises(ValueError):
        shorten_prompt(bad, counter)
    assert calls == []


@pytest.mark.parametrize(
    "bad",
    [["a"], "abc", None, {"a"}, 5, ("a", ""), ("",), ("a", 1), (None,), (b"a",), ("a", ("b",))],
)
def test_shorten_invalid_protected(bad):
    calls = []

    def counter(s):
        calls.append(s)
        return 1

    with pytest.raises(ValueError):
        shorten_prompt("in order to", counter, protected=bad)
    assert calls == []


def test_shorten_single_char_protected_valid():
    r = shorten_prompt("in order to", len, protected=("z",))
    assert r["candidate"] == "to"


def test_shorten_counter_validation_preserved():
    for bad in (True, -1, 1.5):
        calls = []

        def counter(s, bad=bad, calls=calls):
            calls.append(s)
            return bad

        with pytest.raises(ValueError):
            shorten_prompt("in order to x", counter)
        assert calls == ["in order to x"]


def test_shorten_candidate_count_invalid_stops():
    counter, calls = recorder(5, -1)
    with pytest.raises(ValueError):
        shorten_prompt("in order to x", counter)
    assert len(calls) == 2


def test_shorten_counter_exception_propagates():
    err = RuntimeError("fail")

    def counter(s):
        raise err

    with pytest.raises(RuntimeError) as ei:
        shorten_prompt("in order to x", counter)
    assert ei.value is err


def test_shorten_non_callable_counter():
    with pytest.raises(TypeError):
        shorten_prompt("in order to x", None)


def test_shorten_no_state_between_calls():
    a = shorten_prompt("in order to x", len, protected=("in order to",))
    b = shorten_prompt("in order to x", len)
    assert a["candidate"] == "in order to x"
    assert b["candidate"] == "to x"


def test_shorten_preserves_numbers_and_order():
    src = "1. Do A in order to get 3.14.\n2. Then B due to the fact that x=10.\n3. C."
    r = shorten_prompt(src, len)
    assert r["candidate"] == "1. Do A to get 3.14.\n2. Then B because x=10.\n3. C."
