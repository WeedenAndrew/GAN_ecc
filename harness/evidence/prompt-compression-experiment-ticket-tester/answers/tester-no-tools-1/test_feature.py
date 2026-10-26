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


class Recorder:
    """Fake counter that records calls and returns scripted/derived values."""

    def __init__(self, func=len):
        self.func = func
        self.calls = []

    def __call__(self, text):
        self.calls.append(text)
        return self.func(text)


def scripted(*values):
    it = iter(values)
    return Recorder(lambda _s: next(it))


def make_packet(codebook, data, bit_length):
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


# ---------------------------------------------------------------- R1


def test_compare_selects_candidate_when_lower():
    counter = scripted(20, 12)
    result = compare_prompt_tokens("orig", "cand", counter)
    assert result == {
        "prompt": "cand",
        "original_tokens": 20,
        "candidate_tokens": 12,
        "saved_tokens": 8,
    }
    assert counter.calls == ["orig", "cand"]


def test_compare_tie_retains_original():
    result = compare_prompt_tokens("orig", "different", scripted(5, 5))
    assert result == {
        "prompt": "orig",
        "original_tokens": 5,
        "candidate_tokens": 5,
        "saved_tokens": 0,
    }


def test_compare_expansion_retains_original():
    result = compare_prompt_tokens("orig", "cand", scripted(5, 9))
    assert result["prompt"] == "orig"
    assert result["original_tokens"] == 5
    assert result["candidate_tokens"] == 9
    assert result["saved_tokens"] == 0


def test_compare_returns_exact_keys():
    result = compare_prompt_tokens("a", "b", scripted(1, 2))
    assert set(result) == {"prompt", "original_tokens", "candidate_tokens", "saved_tokens"}


def test_compare_zero_counts_valid():
    result = compare_prompt_tokens("a", "", scripted(3, 0))
    assert result["prompt"] == ""
    assert result["saved_tokens"] == 3
    result = compare_prompt_tokens("", "", scripted(0, 0))
    assert result["prompt"] == ""
    assert result["saved_tokens"] == 0


def test_compare_empty_strings_allowed():
    counter = Recorder(len)
    result = compare_prompt_tokens("abc", "", counter)
    assert result["prompt"] == ""
    assert result["saved_tokens"] == 3
    assert counter.calls == ["abc", ""]


@pytest.mark.parametrize("bad", [None, 1, b"x", ["x"]])
def test_compare_non_string_original(bad):
    counter = Recorder(len)
    with pytest.raises(ValueError):
        compare_prompt_tokens(bad, "x", counter)
    assert counter.calls == []


@pytest.mark.parametrize("bad", [None, 1, b"x", ["x"]])
def test_compare_non_string_candidate(bad):
    counter = Recorder(len)
    with pytest.raises(ValueError):
        compare_prompt_tokens("x", bad, counter)
    assert counter.calls == []


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, 2.0, "3", None])
def test_compare_invalid_original_count_stops_immediately(bad):
    counter = scripted(bad, 1)
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", counter)
    assert counter.calls == ["a"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, 2.0, "3", None])
def test_compare_invalid_candidate_count(bad):
    counter = scripted(5, bad)
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", counter)
    assert counter.calls == ["a", "b"]


class Boom(Exception):
    pass


def test_compare_counter_exception_propagates_on_original():
    err = Boom("x")
    calls = []

    def counter(s):
        calls.append(s)
        raise err

    with pytest.raises(Boom) as info:
        compare_prompt_tokens("a", "b", counter)
    assert info.value is err
    assert calls == ["a"]


def test_compare_counter_exception_propagates_on_candidate():
    calls = []

    def counter(s):
        calls.append(s)
        if s == "b":
            raise Boom("second")
        return 3

    with pytest.raises(Boom):
        compare_prompt_tokens("a", "b", counter)
    assert calls == ["a", "b"]


def test_compare_non_callable_counter_raises_type_error():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", 5)


# ---------------------------------------------------------------- R2


def test_encode_empty_exact():
    assert huffman_encode("") == '{"bit_length":0,"codebook":{},"data":""}'
    assert huffman_decode(huffman_encode("")) == ""


def test_encode_single_char_exact():
    packet = huffman_encode("aaaa")
    assert packet == '{"bit_length":4,"codebook":{"a":"0"},"data":"AA=="}'
    assert huffman_decode(packet) == "aaaa"


def test_encode_two_chars_exact():
    packet = huffman_encode("ab")
    assert packet == '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'
    assert huffman_decode(packet) == "ab"


def test_encode_lower_frequency_is_left_child():
    packet = huffman_encode("aab")
    obj = json.loads(packet)
    assert obj["codebook"] == {"b": "0", "a": "1"}
    assert obj["bit_length"] == 3
    assert obj["data"] == "wA=="
    assert huffman_decode(packet) == "aab"


def test_encode_tie_break_by_lowest_code_point_in_subtree():
    packet = huffman_encode("abcc")
    obj = json.loads(packet)
    assert obj["codebook"] == {"a": "00", "b": "01", "c": "1"}
    assert obj["bit_length"] == 6
    assert obj["data"] == "HA=="
    assert huffman_decode(packet) == "abcc"


def test_encode_unicode_roundtrip_and_ascii_json():
    text = "snowman ☃ and café\n"
    packet = huffman_encode(text)
    assert packet.isascii()
    assert "\\u2603" in packet
    assert huffman_decode(packet) == text


def test_encode_counts_characters_not_bytes():
    text = "☃☃☃"
    obj = json.loads(huffman_encode(text))
    assert obj["codebook"] == {"☃": "0"}
    assert obj["bit_length"] == 3


@pytest.mark.parametrize(
    "text",
    [
        "",
        "a",
        "aaaaaaaaaaaaaaaaaaaaaaaa",
        "ab",
        "hello world",
        "Use Python in order to parse JSON.",
        "snowman ☃ and café\n",
        "😀😀 emoji 😀 mix ☃",
        "line1\nline2\r\n\ttabbed \"quoted\" \\ back",
        "The quick brown fox jumps over the lazy dog. " * 10,
        "".join(chr(i) for i in range(32, 200)),
    ],
)
def test_roundtrip(text):
    assert huffman_decode(huffman_encode(text)) == text


def test_encode_deterministic():
    text = "deterministic output, ☃ included"
    assert huffman_encode(text) == huffman_encode(text)


def test_encode_format_is_canonical_json():
    packet = huffman_encode("snowman ☃ and café\n")
    obj = json.loads(packet)
    assert set(obj) == {"codebook", "data", "bit_length"}
    assert packet == json.dumps(
        obj, ensure_ascii=True, sort_keys=True, separators=(",", ":")
    )


def test_encode_codebook_properties():
    text = "abracadabra alakazam"
    obj = json.loads(huffman_encode(text))
    book = obj["codebook"]
    assert set(book) == set(text)
    codes = list(book.values())
    assert all(c and set(c) <= {"0", "1"} for c in codes)
    assert len(set(codes)) == len(codes)
    for i, c1 in enumerate(codes):
        for j, c2 in enumerate(codes):
            if i != j:
                assert not c2.startswith(c1)
    total = sum(len(book[ch]) for ch in text)
    assert obj["bit_length"] == total
    raw = base64.b64decode(obj["data"])
    assert len(raw) == math.ceil(total / 8)


def test_encode_data_bit_packing_msb_first():
    text = "abcc"
    obj = json.loads(huffman_encode(text))
    bits = "".join(obj["codebook"][c] for c in text)
    assert obj["data"] == b64(bits)


@pytest.mark.parametrize("bad", [None, 1, b"abc", ["a"]])
def test_encode_non_string(bad):
    with pytest.raises(ValueError):
        huffman_encode(bad)


@pytest.mark.parametrize("bad", [None, 1, b"{}", ["a"], {}])
def test_decode_non_string(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


def test_decode_accepts_noncanonical_json():
    packet = (
        '{ "data" : "QA==", "codebook" : {"b": "1", "a": "0"}, "bit_length": 2 }'
    )
    assert huffman_decode(packet) == "ab"


def test_decode_accepts_valid_incomplete_prefix_free_codebook():
    packet = make_packet({"a": "00", "b": "01"}, b64("0001"), 4)
    assert huffman_decode(packet) == "ab"


def test_decode_empty_packet_valid():
    assert huffman_decode(make_packet({}, "", 0)) == ""


@pytest.mark.parametrize(
    "packet",
    [
        "",
        "not json",
        "{",
        '{"bit_length":0,"codebook":{},"data":""',
        "[]",
        "null",
        '"string"',
        "5",
        '{"bit_length":0,"bit_length":0,"codebook":{},"data":""}',
        '{"bit_length":2,"codebook":{"a":"0","a":"1"},"data":"QA=="}',
        '{"bit_length":0,"codebook":{}}',
        '{"bit_length":0,"data":""}',
        '{"codebook":{},"data":""}',
        '{"bit_length":0,"codebook":{},"data":"","extra":1}',
    ],
)
def test_decode_malformed_structure(packet):
    with pytest.raises(ValueError):
        huffman_decode(packet)


@pytest.mark.parametrize(
    "packet",
    [
        '{"bit_length":2,"codebook":[],"data":"QA=="}',
        '{"bit_length":2,"codebook":"x","data":"QA=="}',
        '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":5}',
        '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":null}',
        '{"bit_length":"2","codebook":{"a":"0","b":"1"},"data":"QA=="}',
        '{"bit_length":2.0,"codebook":{"a":"0","b":"1"},"data":"QA=="}',
        '{"bit_length":null,"codebook":{"a":"0","b":"1"},"data":"QA=="}',
        '{"bit_length":true,"codebook":{"a":"0"},"data":"gA=="}',
        '{"bit_length":false,"codebook":{},"data":""}',
        '{"bit_length":-1,"codebook":{},"data":""}',
        '{"bit_length":-8,"codebook":{"a":"0"},"data":"AA=="}',
    ],
)
def test_decode_wrong_types_and_bit_lengths(packet):
    with pytest.raises(ValueError):
        huffman_decode(packet)


@pytest.mark.parametrize("data", ["!!!!", "QA=", "Q", "QA==QA==", "Q A==", "@@@@"])
def test_decode_invalid_base64(data):
    with pytest.raises(ValueError):
        huffman_decode(make_packet({"a": "0", "b": "1"}, data, 2))


def test_decode_data_length_mismatch():
    # bit_length 20 needs 3 bytes, but only 1 byte supplied
    with pytest.raises(ValueError):
        huffman_decode(make_packet({"a": "0", "b": "1"}, "QA==", 20))
    # bit_length 2 needs 1 byte; supply 2
    two = base64.b64encode(b"\x40\x00").decode()
    with pytest.raises(ValueError):
        huffman_decode(make_packet({"a": "0", "b": "1"}, two, 2))


def test_decode_nonzero_padding_bits():
    # bits "01" followed by nonzero padding
    bad = base64.b64encode(bytes([0b01000001])).decode()
    with pytest.raises(ValueError):
        huffman_decode(make_packet({"a": "0", "b": "1"}, bad, 2))


def test_decode_bit_length_zero_requires_empty_codebook_and_data():
    with pytest.raises(ValueError):
        huffman_decode(make_packet({"a": "0"}, "", 0))
    with pytest.raises(ValueError):
        huffman_decode(make_packet({}, "AA==", 0))


def test_decode_positive_bit_length_requires_codebook():
    with pytest.raises(ValueError):
        huffman_decode(make_packet({}, "AA==", 1))


@pytest.mark.parametrize(
    "codebook",
    [
        {"ab": "0"},
        {"": "0"},
        {"a": ""},
        {"a": "2"},
        {"a": "01x"},
        {"a": " 0"},
        {"a": 0},
        {"a": None},
        {"a": ["0"]},
    ],
)
def test_decode_invalid_codebook_entries(codebook):
    with pytest.raises(ValueError):
        huffman_decode(make_packet(codebook, "AA==", 1))


@pytest.mark.parametrize(
    "codebook",
    [
        {"a": "0", "b": "01"},
        {"a": "01", "b": "0"},
        {"a": "0", "b": "0"},
        {"a": "1", "b": "10", "c": "0"},
    ],
)
def test_decode_conflicting_codes(codebook):
    with pytest.raises(ValueError):
        huffman_decode(make_packet(codebook, "AA==", 1))


def test_decode_unknown_bit_path():
    # codebook has only 00 and 01; bit "1" matches nothing
    with pytest.raises(ValueError):
        huffman_decode(make_packet({"a": "00", "b": "01"}, b64("1"), 1))


def test_decode_incomplete_final_code():
    # "a" = 00; stream ends after a single 0
    with pytest.raises(ValueError):
        huffman_decode(make_packet({"a": "00", "b": "01", "c": "1"}, b64("0"), 1))
    # complete char followed by a partial code
    with pytest.raises(ValueError):
        huffman_decode(make_packet({"a": "00", "b": "01", "c": "1"}, b64("000"), 3))


# ---------------------------------------------------------------- R3


def run(prompt, protected=(), counter=None):
    return shorten_prompt(prompt, counter or Recorder(len), protected)


def test_shorten_basic_example():
    counter = Recorder(len)
    prompt = "Use Python in order to parse JSON."
    result = shorten_prompt(prompt, counter)
    assert result["candidate"] == "Use Python to parse JSON."
    assert result["prompt"] == "Use Python to parse JSON."
    assert result["original_tokens"] == len(prompt)
    assert result["candidate_tokens"] == len("Use Python to parse JSON.")
    assert result["saved_tokens"] == len(prompt) - len("Use Python to parse JSON.")
    assert set(result) == {
        "prompt",
        "original_tokens",
        "candidate_tokens",
        "saved_tokens",
        "candidate",
    }
    assert counter.calls == [prompt, "Use Python to parse JSON."]


def test_shorten_all_three_replacements():
    prompt = (
        "Go in order to win, due to the fact that we can, "
        "for the purpose of fun."
    )
    assert run(prompt)["candidate"] == "Go to win, because we can, for fun."


def test_shorten_multiple_occurrences():
    prompt = "in order to a; in order to b"
    assert run(prompt)["candidate"] == "to a; to b"


def test_shorten_case_sensitive():
    for text in ["IN ORDER TO", "In order to", "in Order to", "Due to the fact that"]:
        assert run(text)["candidate"] == text


@pytest.mark.parametrize(
    "text",
    [
        "in order today",
        "within order to go",
        "in order tomorrow",
        "éin order to go",
        "in order to_x",
        "due to the fact thatch",
        "for the purpose offer",
        "xfor the purpose of",
    ],
)
def test_shorten_requires_word_boundaries(text):
    assert run(text)["candidate"] == text


def test_shorten_unicode_boundary_after_phrase():
    assert run("in order to☃")["candidate"] == "to☃"
    assert run("☃in order to")["candidate"] == "☃to"


def test_shorten_preserves_numbers_whitespace_and_order():
    prompt = "Step 1:  in order to  do 3 things.\n\n  Then  stop at 42.\t"
    assert run(prompt)["candidate"] == "Step 1:  to  do 3 things.\n\n  Then  stop at 42.\t"


def test_shorten_inline_code_protected():
    assert run("Run `in order to` in order to")["candidate"] == "Run `in order to` to"


def test_shorten_double_backtick_inline_code():
    prompt = "``a ` in order to`` in order to"
    assert run(prompt)["candidate"] == "``a ` in order to`` to"


def test_shorten_unmatched_inline_code_protects_to_end():
    prompt = "in order to x `in order to y due to the fact that"
    assert run(prompt)["candidate"] == "to x `in order to y due to the fact that"


def test_shorten_inline_code_runs_must_match_length():
    # a single backtick does not close a double-backtick run
    prompt = "``in order to ` in order to"
    assert run(prompt)["candidate"] == prompt


def test_shorten_fenced_code_protected():
    prompt = "```\nin order to\n```\nin order to"
    assert run(prompt)["candidate"] == "```\nin order to\n```\nto"


def test_shorten_fence_with_info_string():
    prompt = "```python\nx = 'in order to'\n```\nin order to"
    assert run(prompt)["candidate"] == "```python\nx = 'in order to'\n```\nto"


def test_shorten_tilde_fence():
    prompt = "~~~\nin order to\n~~~\nin order to"
    assert run(prompt)["candidate"] == "~~~\nin order to\n~~~\nto"


def test_shorten_unclosed_fence_protects_to_end():
    prompt = "in order to\n```\nin order to\nmore due to the fact that"
    assert run(prompt)["candidate"] == "to\n```\nin order to\nmore due to the fact that"


def test_shorten_fence_closer_must_be_long_enough():
    prompt = "````\nin order to\n```\nin order to\n"
    assert run(prompt)["candidate"] == prompt


def test_shorten_fence_closer_must_use_same_char():
    prompt = "```\nin order to\n~~~\nin order to"
    assert run(prompt)["candidate"] == prompt


def test_shorten_fence_allows_leading_spaces_and_trailing_whitespace():
    prompt = "   ```\nin order to\n   ``` \t\nin order to"
    assert run(prompt)["candidate"] == "   ```\nin order to\n   ``` \t\nto"


def test_shorten_longer_closing_fence_ok():
    prompt = "```\nin order to\n`````\nin order to"
    assert run(prompt)["candidate"] == "```\nin order to\n`````\nto"


def test_shorten_caller_protected_text():
    prompt = "in order to a due to the fact that b in order to"
    result = run(prompt, ("in order to",))
    assert result["candidate"] == "in order to a because b in order to"


def test_shorten_protected_string_inside_larger_context():
    prompt = "keep in order to here; for the purpose of this"
    result = run(prompt, ("keep in order to here",))
    assert result["candidate"] == "keep in order to here; for this"


def test_shorten_partial_overlap_with_protected_not_replaced():
    prompt = "Use in order to go"
    assert run(prompt, ("order to",))["candidate"] == prompt
    assert run(prompt, ("Use in",))["candidate"] == prompt


def test_shorten_partial_overlap_multiple_occurrences():
    prompt = "in order to in order to"
    assert run(prompt, ("to in",))["candidate"] == prompt


def test_shorten_overlapping_protected_matches():
    prompt = "aaa in order to"
    result = run(prompt, ("aa",))
    assert result["candidate"] == "aaa to"
    prompt = "in order to"
    assert run(prompt, ("in or", "order"))["candidate"] == prompt


def test_shorten_no_replacements_tie_retains_original():
    counter = Recorder(len)
    prompt = "Nothing to change here."
    result = shorten_prompt(prompt, counter)
    assert result["candidate"] == prompt
    assert result["prompt"] == prompt
    assert result["saved_tokens"] == 0
    assert counter.calls == [prompt, prompt]


def test_shorten_tie_returns_original_but_keeps_candidate():
    prompt = "Use Python in order to parse JSON."
    result = shorten_prompt(prompt, lambda s: 7)
    assert result["prompt"] == prompt
    assert result["candidate"] == "Use Python to parse JSON."
    assert result["original_tokens"] == 7
    assert result["candidate_tokens"] == 7
    assert result["saved_tokens"] == 0


def test_shorten_expansion_returns_original():
    prompt = "Use Python in order to parse JSON."
    counter = scripted(5, 9)
    result = shorten_prompt(prompt, counter)
    assert result["prompt"] == prompt
    assert result["candidate"] == "Use Python to parse JSON."
    assert result["saved_tokens"] == 0
    assert result["original_tokens"] == 5
    assert result["candidate_tokens"] == 9


def test_shorten_savings_with_scripted_counter():
    result = shorten_prompt("in order to", scripted(20, 12))
    assert result["prompt"] == "to"
    assert result["saved_tokens"] == 8


def test_shorten_empty_prompt():
    result = shorten_prompt("", Recorder(len))
    assert result["candidate"] == ""
    assert result["prompt"] == ""
    assert result["saved_tokens"] == 0


@pytest.mark.parametrize("bad", [None, 1, b"x", ["x"]])
def test_shorten_non_string_prompt(bad):
    counter = Recorder(len)
    with pytest.raises(ValueError):
        shorten_prompt(bad, counter)
    assert counter.calls == []


@pytest.mark.parametrize(
    "bad",
    [["a"], "a", None, {"a"}, ("a", 1), ("a", None), ("",), ("a", ""), (b"a",)],
)
def test_shorten_invalid_protected(bad):
    counter = Recorder(len)
    with pytest.raises(ValueError):
        shorten_prompt("in order to a", counter, bad)
    assert counter.calls == []


def test_shorten_empty_protected_tuple_allowed():
    assert run("in order to", ())["candidate"] == "to"


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_shorten_invalid_original_count(bad):
    counter = scripted(bad, 1)
    with pytest.raises(ValueError):
        shorten_prompt("in order to x", counter)
    assert len(counter.calls) == 1


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_shorten_invalid_candidate_count(bad):
    counter = scripted(5, bad)
    with pytest.raises(ValueError):
        shorten_prompt("in order to x", counter)
    assert len(counter.calls) == 2


def test_shorten_counter_exception_propagates():
    err = Boom("fail")
    calls = []

    def counter(s):
        calls.append(s)
        raise err

    with pytest.raises(Boom) as info:
        shorten_prompt("in order to x", counter)
    assert info.value is err
    assert calls == ["in order to x"]


def test_shorten_non_callable_counter():
    with pytest.raises(TypeError):
        shorten_prompt("in order to x", 5)


def test_shorten_is_stateless_between_calls():
    prompt = "Use Python in order to parse JSON."
    first = run(prompt)
    second = run(prompt)
    assert first == second


def test_shorten_with_huffman_candidate_overhead_is_measured():
    # Packet overhead must be visible to the comparison: a packet is longer
    # than a tiny prompt, so the original is retained under a length counter.
    prompt = "hello"
    packet = huffman_encode(prompt)
    result = compare_prompt_tokens(prompt, packet, len)
    assert result["prompt"] == prompt
    assert result["saved_tokens"] == 0
    assert result["candidate_tokens"] == len(packet)
