import base64
import json
import math
import random

import pytest

from feature import (
    compare_prompt_tokens,
    huffman_decode,
    huffman_encode,
    shorten_prompt,
)


# ---------------------------------------------------------------- helpers


def table_counter(table, calls=None):
    def counter(text):
        if calls is not None:
            calls.append(text)
        return table[text]

    return counter


def words(text):
    return len(text.split())


def pack(bits):
    padded = bits + "0" * (-len(bits) % 8)
    raw = bytes(int(padded[i:i + 8], 2) for i in range(0, len(padded), 8))
    return base64.b64encode(raw).decode("ascii")


def make_packet(codebook, bits, bit_length=None, data=None):
    return json.dumps(
        {
            "codebook": codebook,
            "data": pack(bits) if data is None else data,
            "bit_length": len(bits) if bit_length is None else bit_length,
        },
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    )


# ---------------------------------------------------------------- R1


def test_compare_selects_candidate_when_lower():
    calls = []
    counter = table_counter({"orig": 20, "cand": 12}, calls)
    result = compare_prompt_tokens("orig", "cand", counter)
    assert result == {
        "prompt": "cand",
        "original_tokens": 20,
        "candidate_tokens": 12,
        "saved_tokens": 8,
    }
    assert calls == ["orig", "cand"]


def test_compare_exact_keys():
    result = compare_prompt_tokens("a", "b", table_counter({"a": 2, "b": 1}))
    assert set(result) == {"prompt", "original_tokens", "candidate_tokens", "saved_tokens"}


def test_compare_tie_retains_original_even_if_strings_differ():
    result = compare_prompt_tokens("aaa", "b", table_counter({"aaa": 5, "b": 5}))
    assert result == {
        "prompt": "aaa",
        "original_tokens": 5,
        "candidate_tokens": 5,
        "saved_tokens": 0,
    }


def test_compare_expansion_retains_original_with_zero_savings():
    result = compare_prompt_tokens("a", "b", table_counter({"a": 3, "b": 9}))
    assert result == {
        "prompt": "a",
        "original_tokens": 3,
        "candidate_tokens": 9,
        "saved_tokens": 0,
    }


def test_compare_zero_counts_valid():
    result = compare_prompt_tokens("", "", lambda s: 0)
    assert result == {
        "prompt": "",
        "original_tokens": 0,
        "candidate_tokens": 0,
        "saved_tokens": 0,
    }


def test_compare_candidate_zero_saves_all():
    result = compare_prompt_tokens("abc", "", table_counter({"abc": 5, "": 0}))
    assert result["prompt"] == ""
    assert result["saved_tokens"] == 5


def test_compare_empty_strings_allowed():
    result = compare_prompt_tokens("", "x", len)
    assert result["prompt"] == ""
    assert result["original_tokens"] == 0
    assert result["candidate_tokens"] == 1


def test_compare_counter_called_once_each_original_first():
    calls = []

    def counter(text):
        calls.append(text)
        return len(text)

    compare_prompt_tokens("longer text", "short", counter)
    assert calls == ["longer text", "short"]


@pytest.mark.parametrize(
    "original,candidate",
    [(1, "a"), ("a", 1), (None, "a"), ("a", None), (b"a", "a"), ("a", b"a"), (["a"], "a")],
)
def test_compare_non_string_prompts_raise_before_counter(original, candidate):
    calls = []

    def counter(text):
        calls.append(text)
        return 1

    with pytest.raises(ValueError):
        compare_prompt_tokens(original, candidate, counter)
    assert calls == []


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None, [1]])
def test_compare_invalid_original_count_stops_immediately(bad):
    calls = []

    def counter(text):
        calls.append(text)
        return bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", counter)
    assert calls == ["a"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_invalid_candidate_count_raises(bad):
    calls = []

    def counter(text):
        calls.append(text)
        return 4 if text == "a" else bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", counter)
    assert calls == ["a", "b"]


def test_compare_counter_exception_propagates_unchanged_and_stops():
    err = RuntimeError("boom")
    calls = []

    def counter(text):
        calls.append(text)
        raise err

    with pytest.raises(RuntimeError) as info:
        compare_prompt_tokens("a", "b", counter)
    assert info.value is err
    assert calls == ["a"]


def test_compare_counter_exception_on_candidate_propagates():
    err = KeyError("cand")

    def counter(text):
        if text == "b":
            raise err
        return 3

    with pytest.raises(KeyError) as info:
        compare_prompt_tokens("a", "b", counter)
    assert info.value is err


def test_compare_non_callable_counter_raises_type_error():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", None)
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", 5)


# ---------------------------------------------------------------- R2 encode


def test_encode_empty():
    assert huffman_encode("") == '{"bit_length":0,"codebook":{},"data":""}'


def test_encode_single_character_repeated():
    packet = huffman_encode("aaaa")
    assert json.loads(packet) == {"bit_length": 4, "codebook": {"a": "0"}, "data": "AA=="}
    assert packet == '{"bit_length":4,"codebook":{"a":"0"},"data":"AA=="}'


def test_encode_single_character_once():
    obj = json.loads(huffman_encode("z"))
    assert obj["codebook"] == {"z": "0"}
    assert obj["bit_length"] == 1


def test_encode_two_equal_frequency_characters():
    packet = huffman_encode("ab")
    assert packet == '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'


def test_encode_tie_break_independent_of_input_order():
    obj = json.loads(huffman_encode("ba"))
    assert obj["codebook"] == {"a": "0", "b": "1"}
    assert obj["data"] == pack("10")


def test_encode_lowest_frequency_is_left():
    obj = json.loads(huffman_encode("aab"))
    assert obj["codebook"] == {"b": "0", "a": "1"}
    assert obj["bit_length"] == 3
    assert obj["data"] == "wA=="


def test_encode_three_symbol_tie_break_by_lowest_codepoint():
    # a:2 b:2 c:1 -> c(left)+a(right), then b(left) + (c,a)(right)
    obj = json.loads(huffman_encode("aabbc"))
    assert obj["codebook"] == {"b": "0", "c": "10", "a": "11"}
    assert obj["bit_length"] == 8
    assert obj["data"] == "8g=="


def test_encode_output_is_canonical_ascii_json():
    text = "snowman ☃ and café\n"
    packet = huffman_encode(text)
    assert packet.isascii()
    assert packet == json.dumps(
        json.loads(packet), ensure_ascii=True, sort_keys=True, separators=(",", ":")
    )
    assert "\\u2603" in packet


def test_encode_fields_and_consistency():
    text = "the quick brown fox jumps over the lazy dog"
    obj = json.loads(huffman_encode(text))
    assert set(obj) == {"codebook", "data", "bit_length"}
    codebook = obj["codebook"]
    assert set(codebook) == set(text)
    assert all(code and set(code) <= {"0", "1"} for code in codebook.values())
    assert obj["bit_length"] == sum(len(codebook[c]) for c in text)
    assert len(base64.b64decode(obj["data"], validate=True)) == math.ceil(obj["bit_length"] / 8)


def test_encode_prefix_free():
    obj = json.loads(huffman_encode("mississippi river banks of the delta"))
    codes = list(obj["codebook"].values())
    assert len(set(codes)) == len(codes)
    for i, a in enumerate(codes):
        for j, b in enumerate(codes):
            if i != j:
                assert not b.startswith(a)


def test_encode_is_optimal_length():
    # a:5 b:2 c:1 d:1 -> optimal total bits = 5*1 + 2*2 + 1*3 + 1*3 = 15
    obj = json.loads(huffman_encode("aaaaabbcd"))
    assert obj["bit_length"] == 15


def test_encode_deterministic():
    text = "repeat me, repeat me ☃"
    assert huffman_encode(text) == huffman_encode(text)


def test_encode_final_byte_padded_with_zeros():
    obj = json.loads(huffman_encode("aab"))
    raw = base64.b64decode(obj["data"])
    assert raw == bytes([0b11000000])


@pytest.mark.parametrize("bad", [None, 1, b"abc", ["a"], 1.5])
def test_encode_non_string_raises(bad):
    with pytest.raises(ValueError):
        huffman_encode(bad)


def test_encode_does_not_count_utf8_bytes():
    obj = json.loads(huffman_encode("☃☃☃"))
    assert obj["codebook"] == {"☃": "0"}
    assert obj["bit_length"] == 3


# ---------------------------------------------------------------- R2 round trip


@pytest.mark.parametrize(
    "text",
    [
        "",
        "a",
        "aaaa",
        "ab",
        "ba",
        "abc",
        "snowman ☃ and café\n",
        "Use Python in order to parse JSON.",
        "line1\nline2\r\n\ttabbed",
        "日本語のテキスト",
        "emoji 😀😀 mixed 😎",
        '"quotes" and \\backslashes\\',
        "\x00\x01 control",
        " " * 50,
    ],
)
def test_round_trip(text):
    assert huffman_decode(huffman_encode(text)) == text


def test_round_trip_random_texts():
    rng = random.Random(1234)
    alphabet = "abcde fgh☃é日\n😀"
    for _ in range(60):
        n = rng.randint(0, 120)
        text = "".join(rng.choice(alphabet) for _ in range(n))
        assert huffman_decode(huffman_encode(text)) == text


def test_round_trip_skewed_distribution():
    text = "a" * 500 + "b" * 100 + "c" * 20 + "d" * 3 + "e"
    assert huffman_decode(huffman_encode(text)) == text


def test_packet_measurable_by_compare():
    text = "hello world " * 10
    packet = huffman_encode(text)
    result = compare_prompt_tokens(text, packet, len)
    assert result["original_tokens"] == len(text)
    assert result["candidate_tokens"] == len(packet)


# ---------------------------------------------------------------- R2 decode accept


def test_decode_accepts_noncanonical_formatting():
    packet = (
        '{ "data" : "QA==" , "codebook" : { "b" : "1", "a" : "0" } , "bit_length" : 2 }'
    )
    assert huffman_decode(packet) == "ab"


def test_decode_accepts_incomplete_prefix_free_codebook():
    packet = make_packet({"a": "00", "b": "01"}, "0001")
    assert huffman_decode(packet) == "ab"


def test_decode_accepts_escaped_and_raw_unicode_keys():
    bits = "01"
    escaped = make_packet({"☃": "0", "é": "1"}, bits)
    assert huffman_decode(escaped) == "☃é"
    raw = json.dumps(
        {"codebook": {"☃": "0", "é": "1"}, "data": pack(bits), "bit_length": 2},
        ensure_ascii=False,
    )
    assert huffman_decode(raw) == "☃é"


def test_decode_multibyte_stream():
    codebook = {"a": "0", "b": "10", "c": "11"}
    text = "abcabcabcab"
    bits = "".join(codebook[c] for c in text)
    assert huffman_decode(make_packet(codebook, bits)) == text


def test_decode_empty_packet():
    assert huffman_decode('{"bit_length":0,"codebook":{},"data":""}') == ""


# ---------------------------------------------------------------- R2 decode reject


@pytest.mark.parametrize("bad", [None, 1, b"{}", {"a": 1}, ["x"]])
def test_decode_non_string_packet_raises(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


@pytest.mark.parametrize(
    "packet",
    [
        "",
        "not json",
        "{",
        '{"bit_length":0,"codebook":{},"data":""',
        "[]",
        "null",
        "5",
        '"text"',
        "true",
        "[1,2,3]",
    ],
)
def test_decode_malformed_or_non_object_raises(packet):
    with pytest.raises(ValueError):
        huffman_decode(packet)


def test_decode_duplicate_top_level_keys_raises():
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":0,"bit_length":0,"codebook":{},"data":""}')


def test_decode_duplicate_codebook_keys_raises():
    with pytest.raises(ValueError):
        huffman_decode(
            '{"bit_length":1,"codebook":{"a":"0","a":"1"},"data":"AA=="}'
        )


@pytest.mark.parametrize("missing", ["codebook", "data", "bit_length"])
def test_decode_missing_field_raises(missing):
    obj = {"codebook": {"a": "0", "b": "1"}, "data": "QA==", "bit_length": 2}
    del obj[missing]
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(obj))


def test_decode_extra_field_raises():
    obj = {"codebook": {"a": "0", "b": "1"}, "data": "QA==", "bit_length": 2, "extra": 1}
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(obj))


@pytest.mark.parametrize(
    "obj",
    [
        {"codebook": [], "data": "QA==", "bit_length": 2},
        {"codebook": "x", "data": "QA==", "bit_length": 2},
        {"codebook": {"a": "0", "b": "1"}, "data": 5, "bit_length": 2},
        {"codebook": {"a": "0", "b": "1"}, "data": None, "bit_length": 2},
        {"codebook": {"a": "0", "b": "1"}, "data": "QA==", "bit_length": "2"},
        {"codebook": {"a": "0", "b": "1"}, "data": "QA==", "bit_length": 1.5},
        {"codebook": {"a": "0", "b": "1"}, "data": "QA==", "bit_length": None},
        {"codebook": {"a": 0, "b": 1}, "data": "QA==", "bit_length": 2},
    ],
)
def test_decode_wrong_field_types_raise(obj):
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(obj))


@pytest.mark.parametrize("bad", ["true", "false", "-1", "-8"])
def test_decode_boolean_or_negative_bit_length_raises(bad):
    packet = '{"bit_length":%s,"codebook":{"a":"0"},"data":"AA=="}' % bad
    with pytest.raises(ValueError):
        huffman_decode(packet)


def test_decode_boolean_bit_length_with_empty_payload_raises():
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":false,"codebook":{},"data":""}')


@pytest.mark.parametrize("data", ["@@@@", "!!!!", "A", "QA=", "Q A=="])
def test_decode_invalid_base64_raises(data):
    packet = '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"%s"}' % data
    with pytest.raises(ValueError):
        huffman_decode(packet)


def test_decode_length_too_many_bytes_raises():
    packet = make_packet({"a": "0", "b": "1"}, "01", data=pack("01") + "AA==")
    with pytest.raises(ValueError):
        huffman_decode(packet)


def test_decode_bit_length_exceeds_data_raises():
    packet = make_packet({"a": "0", "b": "1"}, "01", bit_length=9)
    with pytest.raises(ValueError):
        huffman_decode(packet)


def test_decode_bit_length_too_small_for_data_raises():
    packet = make_packet({"a": "0", "b": "1"}, "01" * 8, bit_length=2)
    with pytest.raises(ValueError):
        huffman_decode(packet)


def test_decode_nonzero_padding_raises():
    # bits "01" but padding bit set: 0b01000001
    packet = '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QQ=="}'
    with pytest.raises(ValueError):
        huffman_decode(packet)


def test_decode_code_prefix_collision_raises():
    packet = make_packet({"a": "0", "b": "01"}, "001")
    with pytest.raises(ValueError):
        huffman_decode(packet)


def test_decode_duplicate_codes_raises():
    packet = make_packet({"a": "0", "b": "0"}, "00")
    with pytest.raises(ValueError):
        huffman_decode(packet)


def test_decode_unknown_bit_path_raises():
    packet = make_packet({"a": "00", "b": "01"}, "10")
    with pytest.raises(ValueError):
        huffman_decode(packet)


def test_decode_incomplete_final_code_raises():
    packet = make_packet({"a": "0", "b": "10", "c": "11"}, "01"[:1] + "1")
    with pytest.raises(ValueError):
        huffman_decode(packet)


def test_decode_unfinished_final_code_after_valid_symbols_raises():
    packet = make_packet({"a": "0", "b": "10", "c": "11"}, "0" + "0" + "1")
    with pytest.raises(ValueError):
        huffman_decode(packet)


@pytest.mark.parametrize(
    "codebook",
    [
        {"ab": "0", "c": "1"},
        {"": "0", "c": "1"},
        {"a": "", "b": "1"},
        {"a": "2", "b": "1"},
        {"a": "0x", "b": "1"},
        {"a": " 0", "b": "1"},
    ],
)
def test_decode_invalid_codebook_entries_raise(codebook):
    packet = json.dumps({"codebook": codebook, "data": "QA==", "bit_length": 2})
    with pytest.raises(ValueError):
        huffman_decode(packet)


def test_decode_zero_bits_requires_empty_codebook():
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":0,"codebook":{"a":"0"},"data":""}')


def test_decode_zero_bits_requires_empty_data():
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":0,"codebook":{},"data":"AA=="}')


def test_decode_positive_bits_requires_nonempty_codebook():
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":8,"codebook":{},"data":"AA=="}')


# ---------------------------------------------------------------- R3


def test_shorten_basic_example():
    result = shorten_prompt("Use Python in order to parse JSON.", words)
    assert result == {
        "prompt": "Use Python to parse JSON.",
        "original_tokens": 7,
        "candidate_tokens": 6,
        "saved_tokens": 1,
        "candidate": "Use Python to parse JSON.",
    }


def test_shorten_exact_keys():
    result = shorten_prompt("hello", words)
    assert set(result) == {
        "prompt",
        "original_tokens",
        "candidate_tokens",
        "saved_tokens",
        "candidate",
    }


@pytest.mark.parametrize(
    "prompt,expected",
    [
        ("Do it in order to win.", "Do it to win."),
        ("We stopped due to the fact that it rained.", "We stopped because it rained."),
        ("A tool for the purpose of testing.", "A tool for testing."),
        (
            "in order to a, due to the fact that b, for the purpose of c",
            "to a, because b, for c",
        ),
        ("in order to in order to", "to to"),
        ("in order to", "to"),
        ("(in order to)", "(to)"),
    ],
)
def test_shorten_replacements(prompt, expected):
    assert shorten_prompt(prompt, words)["candidate"] == expected


@pytest.mark.parametrize(
    "prompt",
    [
        "IN ORDER TO",
        "In order to",
        "in Order to",
        "Due to the fact that",
        "For the purpose of",
        "in order today",
        "sin order to go",
        "in order tomorrow",
        "bin order to",
        "in order top",
        "in  order to",
    ],
)
def test_shorten_case_and_boundary_unchanged(prompt):
    assert shorten_prompt(prompt, words)["candidate"] == prompt


def test_shorten_preserves_whitespace_numbers_and_order():
    prompt = "Step 1:  in order to  run\n\n  Step 2: 42 items,\tdue to the fact that 3.14 > 3\n"
    expected = "Step 1:  to  run\n\n  Step 2: 42 items,\tbecause 3.14 > 3\n"
    assert shorten_prompt(prompt, words)["candidate"] == expected


def test_shorten_unicode_word_boundaries():
    assert shorten_prompt("é in order to x", words)["candidate"] == "é to x"
    assert shorten_prompt("éin order to x", words)["candidate"] == "éin order to x"


def test_shorten_fenced_code_backticks_protected():
    prompt = "```\nin order to\n```\nin order to"
    assert shorten_prompt(prompt, words)["candidate"] == "```\nin order to\n```\nto"


def test_shorten_fenced_code_with_info_string():
    prompt = "```python\ndue to the fact that x\n```\nin order to"
    assert (
        shorten_prompt(prompt, words)["candidate"]
        == "```python\ndue to the fact that x\n```\nto"
    )


def test_shorten_fenced_code_tilde():
    prompt = "~~~\nin order to\n~~~\nin order to"
    assert shorten_prompt(prompt, words)["candidate"] == "~~~\nin order to\n~~~\nto"


def test_shorten_fence_with_up_to_three_leading_spaces():
    prompt = "   ```\nin order to\n```\nin order to"
    assert shorten_prompt(prompt, words)["candidate"] == "   ```\nin order to\n```\nto"


def test_shorten_unclosed_fence_protects_to_end():
    prompt = "in order to a\n```\nin order to b\nin order to c"
    assert (
        shorten_prompt(prompt, words)["candidate"]
        == "to a\n```\nin order to b\nin order to c"
    )


def test_shorten_fence_requires_matching_char_to_close():
    prompt = "```\nin order to\n~~~\nin order to\n```\nin order to"
    assert (
        shorten_prompt(prompt, words)["candidate"]
        == "```\nin order to\n~~~\nin order to\n```\nto"
    )


def test_shorten_fence_requires_closing_run_at_least_as_long():
    prompt = "````\nin order to\n```\nin order to\n````\nin order to"
    assert (
        shorten_prompt(prompt, words)["candidate"]
        == "````\nin order to\n```\nin order to\n````\nto"
    )


def test_shorten_closing_fence_allows_trailing_spaces_and_tabs():
    prompt = "```\nin order to\n```  \t\nin order to"
    assert shorten_prompt(prompt, words)["candidate"] == "```\nin order to\n```  \t\nto"


def test_shorten_closing_fence_longer_run_closes():
    prompt = "```\nin order to\n`````\nin order to"
    assert shorten_prompt(prompt, words)["candidate"] == "```\nin order to\n`````\nto"


def test_shorten_inline_code_protected():
    prompt = "Run `in order to` in order to go"
    assert shorten_prompt(prompt, words)["candidate"] == "Run `in order to` to go"


def test_shorten_inline_code_double_backtick_run():
    prompt = "``a ` in order to`` then in order to"
    assert shorten_prompt(prompt, words)["candidate"] == "``a ` in order to`` then to"


def test_shorten_inline_code_unmatched_run_protects_to_end():
    prompt = "x in order to `y in order to z"
    assert shorten_prompt(prompt, words)["candidate"] == "x to `y in order to z"


def test_shorten_inline_code_runs_must_match_length():
    prompt = "`` in order to ` in order to"
    # no matching double-backtick closer, so everything from the opener is protected
    assert shorten_prompt(prompt, words)["candidate"] == prompt


def test_shorten_inline_backticks_inside_fence_are_not_inline_code():
    prompt = "```\n`\n```\nin order to ` end"
    assert shorten_prompt(prompt, words)["candidate"] == "```\n`\n```\nto ` end"


def test_shorten_protected_string_every_occurrence():
    prompt = "in order to a. in order to b. due to the fact that c. in order to d."
    result = shorten_prompt(prompt, words, protected=("in order to",))
    assert result["candidate"] == "in order to a. in order to b. because c. in order to d."


def test_shorten_protected_partial_overlap_not_replaced():
    prompt = "go in order to win"
    assert shorten_prompt(prompt, words, protected=("order",))["candidate"] == prompt
    assert shorten_prompt(prompt, words, protected=("in order",))["candidate"] == prompt
    assert shorten_prompt(prompt, words, protected=("er to",))["candidate"] == prompt


def test_shorten_protected_overlapping_matches():
    prompt = "aaa in order to"
    result = shorten_prompt(prompt, words, protected=("aa",))
    assert result["candidate"] == "aaa to"


def test_shorten_protected_overlapping_occurrences_cover_phrase():
    prompt = "in order to go"
    result = shorten_prompt(prompt, words, protected=("in order", "order to"))
    assert result["candidate"] == prompt


def test_shorten_protected_unrelated_text_does_not_block():
    prompt = "keep SECRET and in order to go"
    result = shorten_prompt(prompt, words, protected=("SECRET",))
    assert result["candidate"] == "keep SECRET and to go"


def test_shorten_protected_adjacent_to_phrase_does_not_block():
    prompt = "XX in order to YY"
    result = shorten_prompt(prompt, words, protected=("XX", "YY"))
    assert result["candidate"] == "XX to YY"


def test_shorten_protected_empty_tuple_ok():
    assert shorten_prompt("in order to", words, protected=())["candidate"] == "to"


def test_shorten_matches_found_in_original_not_after_replacement():
    # replacing must not create new matches: "in order in order to to"
    prompt = "in order in order to to"
    assert shorten_prompt(prompt, words)["candidate"] == "in order to to"


def test_shorten_no_replacements_calls_counter_and_retains_original():
    calls = []

    def counter(text):
        calls.append(text)
        return 3

    prompt = "Nothing to change here."
    result = shorten_prompt(prompt, counter)
    assert result["candidate"] == prompt
    assert result["prompt"] == prompt
    assert result["saved_tokens"] == 0
    assert calls == [prompt, prompt]


def test_shorten_tie_returns_original_keeps_candidate():
    prompt = "Use Python in order to parse JSON."
    result = shorten_prompt(prompt, lambda s: 5)
    assert result == {
        "prompt": prompt,
        "original_tokens": 5,
        "candidate_tokens": 5,
        "saved_tokens": 0,
        "candidate": "Use Python to parse JSON.",
    }


def test_shorten_expansion_returns_original_keeps_candidate():
    prompt = "stop due to the fact that rain"
    counter = lambda s: 10 if "because" in s else 5  # noqa: E731
    result = shorten_prompt(prompt, counter)
    assert result["prompt"] == prompt
    assert result["candidate"] == "stop because rain"
    assert result["original_tokens"] == 5
    assert result["candidate_tokens"] == 10
    assert result["saved_tokens"] == 0


def test_shorten_counter_called_once_per_argument_original_first():
    calls = []

    def counter(text):
        calls.append(text)
        return len(text)

    prompt = "in order to x"
    shorten_prompt(prompt, counter)
    assert calls == [prompt, "to x"]


def test_shorten_empty_prompt():
    result = shorten_prompt("", words)
    assert result["prompt"] == ""
    assert result["candidate"] == ""
    assert result["saved_tokens"] == 0


@pytest.mark.parametrize("bad", [None, 1, b"x", ["x"]])
def test_shorten_non_string_prompt_raises_before_counter(bad):
    calls = []

    def counter(text):
        calls.append(text)
        return 1

    with pytest.raises(ValueError):
        shorten_prompt(bad, counter)
    assert calls == []


@pytest.mark.parametrize(
    "protected",
    [["in order to"], "in order to", None, ("ok", 1), ("ok", None), ("",), ("a", ""), {"a"}, (b"a",)],
)
def test_shorten_invalid_protected_raises_before_counter(protected):
    calls = []

    def counter(text):
        calls.append(text)
        return 1

    with pytest.raises(ValueError):
        shorten_prompt("in order to", counter, protected=protected)
    assert calls == []


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "2", None])
def test_shorten_invalid_counter_result_raises(bad):
    calls = []

    def counter(text):
        calls.append(text)
        return bad

    with pytest.raises(ValueError):
        shorten_prompt("in order to go", counter)
    assert len(calls) == 1


def test_shorten_counter_exception_propagates_unchanged():
    err = RuntimeError("counter failed")

    def counter(text):
        raise err

    with pytest.raises(RuntimeError) as info:
        shorten_prompt("in order to go", counter)
    assert info.value is err


def test_shorten_non_callable_counter_raises_type_error():
    with pytest.raises(TypeError):
        shorten_prompt("in order to go", None)


def test_shorten_does_not_keep_state_between_calls():
    first = shorten_prompt("in order to go", words, protected=("in order to",))
    second = shorten_prompt("in order to go", words)
    assert first["candidate"] == "in order to go"
    assert second["candidate"] == "to go"
