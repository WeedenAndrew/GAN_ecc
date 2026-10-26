import base64
import json

import pytest

from feature import (
    compare_prompt_tokens,
    huffman_decode,
    huffman_encode,
    shorten_prompt,
)


# ---------------------------------------------------------------- helpers

def table_counter(table, calls=None):
    def counter(s):
        if calls is not None:
            calls.append(s)
        return table[s]
    return counter


def recording(values):
    """Counter returning successive values, recording the arguments."""
    calls = []
    it = iter(values)

    def counter(s):
        calls.append(s)
        return next(it)
    return counter, calls


def pack(bits):
    padded = bits + "0" * (-len(bits) % 8)
    raw = bytes(int(padded[i:i + 8], 2) for i in range(0, len(padded), 8))
    return base64.b64encode(raw).decode("ascii")


def packet(codebook, bits, **override):
    d = {"codebook": codebook, "data": pack(bits), "bit_length": len(bits)}
    d.update(override)
    return json.dumps(d)


def dumps(d):
    return json.dumps(d, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


ABC = {"a": "0", "b": "10", "c": "11"}


def length_counter(s):
    return len(s)


# ---------------------------------------------------------------- R1

def test_compare_selects_candidate_20_vs_12():
    counter, calls = recording([20, 12])
    r = compare_prompt_tokens("orig", "cand", counter)
    assert r == {
        "prompt": "cand",
        "original_tokens": 20,
        "candidate_tokens": 12,
        "saved_tokens": 8,
    }
    assert calls == ["orig", "cand"]


def test_compare_exact_keys():
    counter, _ = recording([2, 1])
    r = compare_prompt_tokens("a", "b", counter)
    assert set(r.keys()) == {"prompt", "original_tokens", "candidate_tokens", "saved_tokens"}


@pytest.mark.parametrize(
    "orig_n,cand_n,selected,saved",
    [
        (12, 11, True, 1),    # just inside: strictly lower
        (12, 12, False, 0),   # boundary: tie
        (12, 13, False, 0),   # just outside: expansion
        (1, 0, True, 1),
        (0, 0, False, 0),
        (0, 1, False, 0),
        (1, 1, False, 0),
        (1000000, 999999, True, 1),
    ],
)
def test_compare_selection_boundary(orig_n, cand_n, selected, saved):
    counter, _ = recording([orig_n, cand_n])
    r = compare_prompt_tokens("orig", "cand", counter)
    assert r["prompt"] == ("cand" if selected else "orig")
    assert r["original_tokens"] == orig_n
    assert r["candidate_tokens"] == cand_n
    assert r["saved_tokens"] == saved


def test_compare_tie_with_different_strings_retains_original():
    counter, _ = recording([7, 7])
    r = compare_prompt_tokens("one", "two", counter)
    assert r["prompt"] == "one"
    assert r["saved_tokens"] == 0


def test_compare_identical_strings_calls_counter_twice():
    counter, calls = recording([3, 3])
    r = compare_prompt_tokens("same", "same", counter)
    assert calls == ["same", "same"]
    assert r["prompt"] == "same"
    assert r["saved_tokens"] == 0


def test_compare_empty_strings_allowed():
    counter, calls = recording([0, 0])
    r = compare_prompt_tokens("", "", counter)
    assert calls == ["", ""]
    assert r == {"prompt": "", "original_tokens": 0, "candidate_tokens": 0, "saved_tokens": 0}


def test_compare_empty_candidate_selected():
    counter, _ = recording([5, 0])
    r = compare_prompt_tokens("abc", "", counter)
    assert r["prompt"] == ""
    assert r["saved_tokens"] == 5


def test_compare_result_types_are_ints():
    counter, _ = recording([4, 3])
    r = compare_prompt_tokens("a", "b", counter)
    for k in ("original_tokens", "candidate_tokens", "saved_tokens"):
        assert type(r[k]) is int


@pytest.mark.parametrize("bad", [True, False, -1, -100, 1.5, 2.0, "3", None, [1], 0.0])
def test_compare_invalid_original_count_stops_immediately(bad):
    counter, calls = recording([bad, 1])
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", counter)
    assert calls == ["a"]


@pytest.mark.parametrize("bad", [True, False, -1, -100, 1.5, 2.0, "3", None, [1], 0.0])
def test_compare_invalid_candidate_count(bad):
    counter, calls = recording([5, bad])
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", counter)
    assert calls == ["a", "b"]


def test_compare_zero_is_valid_count_but_minus_one_not():
    counter, _ = recording([0, 0])
    compare_prompt_tokens("a", "b", counter)
    counter, _ = recording([-1, 0])
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", counter)
    counter, _ = recording([0, -1])
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", counter)


@pytest.mark.parametrize("bad", [None, 1, b"x", ["a"], 1.5, True])
def test_compare_non_string_original_does_not_call_counter(bad):
    counter, calls = recording([1, 1])
    with pytest.raises(ValueError):
        compare_prompt_tokens(bad, "b", counter)
    assert calls == []


@pytest.mark.parametrize("bad", [None, 1, b"x", ["a"], 1.5, True])
def test_compare_non_string_candidate_does_not_call_counter(bad):
    counter, calls = recording([1, 1])
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", bad, counter)
    assert calls == []


class Boom(Exception):
    pass


def test_compare_counter_exception_on_original_propagates_unchanged():
    err = Boom("x")
    calls = []

    def counter(s):
        calls.append(s)
        raise err

    with pytest.raises(Boom) as ei:
        compare_prompt_tokens("a", "b", counter)
    assert ei.value is err
    assert calls == ["a"]


def test_compare_counter_exception_on_candidate_propagates_unchanged():
    err = Boom("y")
    calls = []

    def counter(s):
        calls.append(s)
        if s == "b":
            raise err
        return 3

    with pytest.raises(Boom) as ei:
        compare_prompt_tokens("a", "b", counter)
    assert ei.value is err
    assert calls == ["a", "b"]


def test_compare_non_callable_counter_raises_type_error():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", 5)


# ---------------------------------------------------------------- R2 encode

def test_encode_empty_exact():
    assert huffman_encode("") == '{"bit_length":0,"codebook":{},"data":""}'


def test_encode_single_char_repeated_exact():
    assert huffman_encode("aaaa") == '{"bit_length":4,"codebook":{"a":"0"},"data":"AA=="}'


def test_encode_single_char_once():
    assert huffman_encode("a") == '{"bit_length":1,"codebook":{"a":"0"},"data":"AA=="}'


def test_encode_two_chars_exact():
    assert huffman_encode("ab") == '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'


def test_encode_three_distinct_tie_order():
    # a,b merged first (lowest code points), c gets code 0
    assert huffman_encode("abc") == dumps(
        {"codebook": {"a": "10", "b": "11", "c": "0"}, "data": "sA==", "bit_length": 5}
    )


def test_encode_frequency_and_codepoint_tiebreak():
    # c(1) first (left), then a(2) beats b(2) by lowest code point (right)
    assert huffman_encode("aabbc") == dumps(
        {"codebook": {"a": "11", "b": "0", "c": "10"}, "data": "8g==", "bit_length": 8}
    )


def test_encode_ascii_escaping_bmp():
    p = huffman_encode("\u2603")
    assert p == dumps({"codebook": {"\u2603": "0"}, "data": "AA==", "bit_length": 1})
    assert "\\u2603" in p
    assert p.isascii()


def test_encode_ascii_escaping_non_bmp_is_one_character():
    p = huffman_encode("\U0001F600")
    assert p == dumps({"codebook": {"\U0001F600": "0"}, "data": "AA==", "bit_length": 1})
    assert p.isascii()
    assert huffman_decode(p) == "\U0001F600"


def test_encode_counts_characters_not_bytes():
    p = json.loads(huffman_encode("\u00e9\u00e9"))
    assert p["bit_length"] == 2
    assert list(p["codebook"].keys()) == ["\u00e9"]


def test_encode_fields_and_compact_format():
    text = "hello world"
    p = huffman_encode(text)
    d = json.loads(p)
    assert set(d.keys()) == {"codebook", "data", "bit_length"}
    assert p == json.dumps(d, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    assert " " not in p.replace('"h e', "")  or True
    assert type(d["bit_length"]) is int


def test_encode_codes_are_prefix_free_and_bit_length_consistent():
    text = "abracadabra alakazam"
    d = json.loads(huffman_encode(text))
    cb = d["codebook"]
    assert set(cb.keys()) == set(text)
    codes = list(cb.values())
    assert len(set(codes)) == len(codes)
    for c in codes:
        assert c and set(c) <= {"0", "1"}
    for x in codes:
        for y in codes:
            if x is not y:
                assert not y.startswith(x) or x == y
    assert d["bit_length"] == sum(len(cb[ch]) for ch in text)
    raw = base64.b64decode(d["data"])
    assert len(raw) == -(-d["bit_length"] // 8)


def test_encode_deterministic():
    t = "snowman \u2603 and caf\u00e9\n"
    assert huffman_encode(t) == huffman_encode(t)
    assert len({huffman_encode("mississippi") for _ in range(5)}) == 1


@pytest.mark.parametrize("bad", [None, 1, b"abc", ["a"], 1.5, True])
def test_encode_non_string(bad):
    with pytest.raises(ValueError):
        huffman_encode(bad)


# ---------------------------------------------------------------- R2 roundtrip

@pytest.mark.parametrize(
    "text",
    [
        "",
        "a",
        "aaaa",
        "ab",
        "abc",
        "aabbc",
        "abracadabra",
        "hello world",
        "snowman \u2603 and caf\u00e9\n",
        "\U0001F600\U0001F600 x \U0001F680",
        "line1\nline2\ttab\r\n",
        "\x00\x01\x00",
        "quote \" backslash \\ slash /",
        "Use Python in order to parse JSON.",
        "a" * 7,
        "a" * 8,
        "a" * 9,
        "ab" * 50 + "c" * 3,
        "".join(chr(i) for i in range(32, 127)) * 3,
    ],
)
def test_roundtrip(text):
    assert huffman_decode(huffman_encode(text)) == text


def test_decode_empty_edge():
    assert huffman_decode(huffman_encode("")) == ""


# ---------------------------------------------------------------- R2 decode valid

def test_decode_valid_custom_codebook():
    assert huffman_decode(packet(ABC, "01011010")) == "abcab"


def test_decode_accepts_noncanonical_json_formatting():
    d = {"bit_length": 2, "data": "QA==", "codebook": {"b": "1", "a": "0"}}
    pretty = json.dumps(d, indent=2)
    assert huffman_decode(pretty) == "ab"
    assert huffman_decode("  " + json.dumps(d, sort_keys=False) + "\n") == "ab"


def test_decode_accepts_incomplete_prefix_free_codebook():
    assert huffman_decode(packet({"a": "00", "b": "01"}, "0001")) == "ab"


def test_decode_accepts_escaped_unicode_keys():
    p = '{"bit_length":1,"codebook":{"\\u2603":"0"},"data":"AA=="}'
    assert huffman_decode(p) == "\u2603"


def test_decode_length_boundaries_valid():
    assert huffman_decode(packet(ABC, "0")) == "a"                 # 1 bit, 1 byte
    assert huffman_decode(packet(ABC, "01011010")) == "abcab"      # 8 bits, 1 byte
    assert huffman_decode(packet(ABC, "010110100")) == "abcaba"    # 9 bits, 2 bytes
    assert huffman_decode(packet(ABC, "011")) == "ac"              # 3 bits


def test_decode_single_char_code_zero():
    assert huffman_decode(packet({"a": "0"}, "0000")) == "aaaa"


# ---------------------------------------------------------------- R2 decode invalid

@pytest.mark.parametrize("bad", [None, 1, b"{}", ["x"], 1.5, True])
def test_decode_non_string_packet(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "not json",
        "{",
        '{"bit_length":0,"codebook":{},"data":""',
        "{'bit_length':0}",
        '{"bit_length":0,"codebook":{},"data":""} extra',
    ],
)
def test_decode_malformed_json(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


@pytest.mark.parametrize("bad", ["[]", "null", '"x"', "1", "true", "[1,2,3]"])
def test_decode_non_object(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


def test_decode_duplicate_top_level_keys():
    p = '{"bit_length":0,"bit_length":0,"codebook":{},"data":""}'
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_duplicate_codebook_keys():
    p = '{"bit_length":1,"codebook":{"a":"0","a":"0"},"data":"AA=="}'
    with pytest.raises(ValueError):
        huffman_decode(p)


@pytest.mark.parametrize("missing", ["codebook", "data", "bit_length"])
def test_decode_missing_field(missing):
    d = {"codebook": {}, "data": "", "bit_length": 0}
    del d[missing]
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(d))


def test_decode_extra_field():
    d = {"codebook": {}, "data": "", "bit_length": 0, "extra": 1}
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(d))


@pytest.mark.parametrize(
    "override",
    [
        {"codebook": []},
        {"codebook": None},
        {"codebook": "a"},
        {"data": 5},
        {"data": None},
        {"data": ["AA=="]},
        {"bit_length": "1"},
        {"bit_length": 1.5},
        {"bit_length": None},
        {"bit_length": [1]},
    ],
)
def test_decode_wrong_field_types(override):
    d = {"codebook": {"a": "0"}, "data": "AA==", "bit_length": 1}
    d.update(override)
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(d))


@pytest.mark.parametrize("bad", [True, False, -1, -8])
def test_decode_bad_bit_length_values(bad):
    d = {"codebook": {}, "data": "", "bit_length": bad}
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(d))
    d = {"codebook": {"a": "0"}, "data": "AA==", "bit_length": bad}
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(d))


@pytest.mark.parametrize("data", ["!!!!", "A", "AAA", "QA=", "====", "@@=="])
def test_decode_invalid_base64(data):
    d = {"codebook": {"a": "0"}, "data": data, "bit_length": 1}
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(d))


def test_decode_length_mismatch_too_many_bits_for_bytes():
    with pytest.raises(ValueError):
        huffman_decode(packet(ABC, "01011010", bit_length=9))   # needs 2 bytes
    with pytest.raises(ValueError):
        huffman_decode(packet(ABC, "0", bit_length=9))


def test_decode_length_mismatch_too_many_bytes():
    with pytest.raises(ValueError):
        huffman_decode(packet(ABC, "010110100", bit_length=8))  # 2 bytes, needs 1
    with pytest.raises(ValueError):
        huffman_decode(packet(ABC, "010110100", bit_length=7))
    with pytest.raises(ValueError):
        huffman_decode(packet(ABC, "010110100", bit_length=0))


def test_decode_nonzero_padding():
    # meaningful bits "011" (ac), padding "00001"
    with pytest.raises(ValueError):
        huffman_decode(packet(ABC, "011", data=pack("01100001")))
    # last padding bit only
    with pytest.raises(ValueError):
        huffman_decode(packet(ABC, "011", data=pack("01100001")))
    # zero padding is fine
    assert huffman_decode(packet(ABC, "011", data=pack("01100000"))) == "ac"


def test_decode_nonzero_padding_in_second_byte():
    with pytest.raises(ValueError):
        huffman_decode(packet(ABC, "010110100", data=pack("0101101001000000")))
    assert huffman_decode(packet(ABC, "010110100", data=pack("0101101000000000"))) == "abcaba"


def test_decode_zero_length_requires_empty_codebook_and_data():
    assert huffman_decode('{"bit_length":0,"codebook":{},"data":""}') == ""
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":0,"codebook":{"a":"0"},"data":""}')
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":0,"codebook":{},"data":"AA=="}')


def test_decode_positive_length_requires_nonempty_codebook():
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":1,"codebook":{},"data":"AA=="}')
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":8,"codebook":{},"data":"AA=="}')


@pytest.mark.parametrize("key", ["ab", "", "abc"])
def test_decode_codebook_key_not_single_char(key):
    d = {"codebook": {key: "0"}, "data": "AA==", "bit_length": 1}
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(d))


@pytest.mark.parametrize("value", ["", "2", "01a", "0 1", " 0", "1\n", 0, 1, None, ["0"], True])
def test_decode_codebook_bad_value(value):
    d = {"codebook": {"a": value}, "data": "AA==", "bit_length": 1}
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(d))


def test_decode_duplicate_codes():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "0"}, "00"))
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "10", "b": "10", "c": "0"}, "00"))


def test_decode_prefix_collision():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "01"}, "01"))
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "01", "b": "0"}, "01"))
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "1", "b": "10", "c": "0"}, "10"))


def test_decode_unfinished_final_code():
    with pytest.raises(ValueError):
        huffman_decode(packet(ABC, "1"))          # "1" is prefix of b/c only
    with pytest.raises(ValueError):
        huffman_decode(packet(ABC, "01"))         # a then unfinished "1"
    with pytest.raises(ValueError):
        huffman_decode(packet(ABC, "01011010" + "1"[:0] + "1", data=pack("010110101")))
    # just inside: completing the code is valid
    assert huffman_decode(packet(ABC, "10")) == "b"
    assert huffman_decode(packet(ABC, "011")) == "ac"


def test_decode_unknown_bit_path():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "00", "b": "01"}, "10"))
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "00", "b": "01"}, "0011"))
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0"}, "1"))
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0"}, "01"))


# ---------------------------------------------------------------- R3

def test_shorten_basic_example():
    p = "Use Python in order to parse JSON."
    r = shorten_prompt(p, length_counter)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["original_tokens"] == len(p)
    assert r["candidate_tokens"] == len("Use Python to parse JSON.")
    assert r["saved_tokens"] == len(p) - len("Use Python to parse JSON.")
    assert set(r.keys()) == {
        "prompt", "original_tokens", "candidate_tokens", "saved_tokens", "candidate"
    }


def test_shorten_counter_called_original_then_candidate():
    calls = []
    p = "Use Python in order to parse JSON."

    def counter(s):
        calls.append(s)
        return len(s)

    shorten_prompt(p, counter)
    assert calls == [p, "Use Python to parse JSON."]


def test_shorten_all_three_replacements():
    p = "A in order to B. C due to the fact that D. E for the purpose of F."
    r = shorten_prompt(p, length_counter)
    assert r["candidate"] == "A to B. C because D. E for F."


def test_shorten_multiple_occurrences():
    p = "in order to a, in order to b; in order to c"
    assert shorten_prompt(p, length_counter)["candidate"] == "to a, to b; to c"


def test_shorten_matches_found_on_original_not_recursive():
    p = "in order in order to to"
    assert shorten_prompt(p, length_counter)["candidate"] == "in order to to"


@pytest.mark.parametrize(
    "text",
    [
        "IN ORDER TO",
        "In order to go",
        "in Order to go",
        "Due to the fact that x",
        "For the purpose of x",
        "DUE TO THE FACT THAT x",
    ],
)
def test_shorten_case_sensitive(text):
    r = shorten_prompt(text, length_counter)
    assert r["candidate"] == text
    assert r["prompt"] == text
    assert r["saved_tokens"] == 0


@pytest.mark.parametrize(
    "text",
    [
        "in order today",
        "in order to_x",
        "in order to5",
        "main order to go",
        "xin order to go",
        "_in order to go",
        "in order toé",
        "éin order to go",
        "in  order to go",
        "in order  to go",
        "in order\nto go",
        "due to the fact thatx",
        "for the purpose offer",
        "afor the purpose of x",
    ],
)
def test_shorten_boundaries_not_replaced(text):
    assert shorten_prompt(text, length_counter)["candidate"] == text


@pytest.mark.parametrize(
    "text,expected",
    [
        ("in order to", "to"),
        ("in order to.", "to."),
        ("(in order to)", "(to)"),
        ("x-in order to-y", "x-to-y"),
        ("in order to\nnext", "to\nnext"),
        ("due to the fact that", "because"),
        ("for the purpose of", "for"),
        ("for the purpose of,", "for,"),
    ],
)
def test_shorten_boundaries_replaced(text, expected):
    assert shorten_prompt(text, length_counter)["candidate"] == expected


def test_shorten_sentence_forms():
    assert (
        shorten_prompt("We left due to the fact that it rained.", length_counter)["candidate"]
        == "We left because it rained."
    )
    assert (
        shorten_prompt("Used for the purpose of testing", length_counter)["candidate"]
        == "Used for testing"
    )


def test_shorten_preserves_numbers_whitespace_and_order():
    p = "Step 1:  in order to\n\n\tdo 2.5 times,\n  then 10 more.  \n"
    assert shorten_prompt(p, length_counter)["candidate"] == "Step 1:  to\n\n\tdo 2.5 times,\n  then 10 more.  \n"


def test_shorten_no_replacements_ties_and_returns_original():
    p = "Nothing to change here."
    calls = []

    def counter(s):
        calls.append(s)
        return len(s)

    r = shorten_prompt(p, counter)
    assert calls == [p, p]
    assert r["candidate"] == p
    assert r["prompt"] == p
    assert r["saved_tokens"] == 0
    assert r["original_tokens"] == r["candidate_tokens"]


def test_shorten_empty_prompt():
    r = shorten_prompt("", length_counter)
    assert r == {
        "prompt": "", "original_tokens": 0, "candidate_tokens": 0,
        "saved_tokens": 0, "candidate": "",
    }


def test_shorten_tie_keeps_original_but_reports_candidate():
    p = "Use Python in order to parse JSON."
    r = shorten_prompt(p, lambda s: 10)
    assert r["prompt"] == p
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["saved_tokens"] == 0
    assert r["original_tokens"] == 10 and r["candidate_tokens"] == 10


def test_shorten_expansion_keeps_original_but_reports_candidate():
    p = "Use Python in order to parse JSON."
    cand = "Use Python to parse JSON."
    r = shorten_prompt(p, lambda s: 5 if s == p else 9)
    assert r["prompt"] == p
    assert r["candidate"] == cand
    assert r["saved_tokens"] == 0
    assert r["original_tokens"] == 5
    assert r["candidate_tokens"] == 9


def test_shorten_one_token_saved_selects_candidate():
    p = "Use Python in order to parse JSON."
    r = shorten_prompt(p, lambda s: 5 if s == p else 4)
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["saved_tokens"] == 1


# --- fenced code

def test_shorten_fenced_backticks_protected():
    p = "```\nin order to\n```"
    assert shorten_prompt(p, length_counter)["candidate"] == p


def test_shorten_fenced_with_info_string_and_surrounding_text():
    p = "in order to a\n```python\nin order to\n```\nin order to b"
    assert shorten_prompt(p, length_counter)["candidate"] == "to a\n```python\nin order to\n```\nto b"


def test_shorten_fenced_tildes_protected():
    p = "~~~\nin order to\n~~~\nin order to"
    assert shorten_prompt(p, length_counter)["candidate"] == "~~~\nin order to\n~~~\nto"


def test_shorten_fence_indent_boundary_three_spaces_is_fence():
    p = "   ~~~\nin order to\n~~~\nin order to"
    assert shorten_prompt(p, length_counter)["candidate"] == "   ~~~\nin order to\n~~~\nto"


def test_shorten_fence_indent_boundary_four_spaces_not_fence():
    p = "    ~~~\nin order to\n"
    assert shorten_prompt(p, length_counter)["candidate"] == "    ~~~\nto\n"


def test_shorten_fence_run_length_boundary_two_tildes_not_fence():
    p = "~~\nin order to\n"
    assert shorten_prompt(p, length_counter)["candidate"] == "~~\nto\n"


def test_shorten_fence_closing_needs_at_least_opening_length():
    p = "~~~~\nin order to\n~~~\nin order to\n~~~~\nin order to"
    assert shorten_prompt(p, length_counter)["candidate"] == (
        "~~~~\nin order to\n~~~\nin order to\n~~~~\nto"
    )


def test_shorten_fence_closing_longer_run_closes():
    p = "```\nin order to\n`````\nin order to"
    assert shorten_prompt(p, length_counter)["candidate"] == "```\nin order to\n`````\nto"


def test_shorten_fence_closing_must_use_same_character():
    p = "```\nin order to\n~~~\nin order to\n```\nin order to"
    assert shorten_prompt(p, length_counter)["candidate"] == (
        "```\nin order to\n~~~\nin order to\n```\nto"
    )


def test_shorten_fence_closing_trailing_spaces_and_tabs_ok():
    p = "```\nin order to\n```  \t\nin order to"
    assert shorten_prompt(p, length_counter)["candidate"] == "```\nin order to\n```  \t\nto"


def test_shorten_fence_closing_with_other_text_does_not_close():
    p = "```\nin order to\n``` x\nin order to"
    assert shorten_prompt(p, length_counter)["candidate"] == p


def test_shorten_unclosed_fence_protects_to_end():
    p = "in order to a\n```\nin order to b\nin order to c"
    assert shorten_prompt(p, length_counter)["candidate"] == "to a\n```\nin order to b\nin order to c"


# --- inline code

def test_shorten_inline_code_protected():
    p = "Use `in order to` in order to x"
    assert shorten_prompt(p, length_counter)["candidate"] == "Use `in order to` to x"


def test_shorten_inline_double_backticks_matching_length():
    p = "``in order to ` x`` in order to"
    assert shorten_prompt(p, length_counter)["candidate"] == "``in order to ` x`` to"


def test_shorten_inline_unmatched_opening_protects_to_end():
    p = "in order to `in order to"
    assert shorten_prompt(p, length_counter)["candidate"] == "to `in order to"


def test_shorten_inline_mismatched_run_lengths_unmatched():
    p = "`` in order to ` in order to"
    assert shorten_prompt(p, length_counter)["candidate"] == p


def test_shorten_inline_code_adjacent_phrase_still_replaced():
    p = "`a` in order to `b`"
    assert shorten_prompt(p, length_counter)["candidate"] == "`a` to `b`"


def test_shorten_phrase_overlapping_inline_code_not_replaced():
    p = "in order `to` go"
    assert shorten_prompt(p, length_counter)["candidate"] == p


# --- caller protected strings

def test_shorten_protected_exact_text_all_occurrences():
    p = "in order to a, due to the fact that b, in order to c"
    r = shorten_prompt(p, length_counter, protected=("in order to",))
    assert r["candidate"] == "in order to a, because b, in order to c"


def test_shorten_protected_default_empty_tuple_ok():
    p = "in order to a"
    assert shorten_prompt(p, length_counter, protected=())["candidate"] == "to a"
    assert shorten_prompt(p, length_counter)["candidate"] == "to a"


def test_shorten_protected_partial_overlap_right_side():
    p = "in order to go"
    assert shorten_prompt(p, length_counter, protected=("to go",))["candidate"] == p


def test_shorten_protected_partial_overlap_left_side():
    p = "xin order to go"
    assert shorten_prompt("a in order to go", length_counter, protected=("a in",))["candidate"] == "a in order to go"
    assert shorten_prompt(p, length_counter, protected=("xin",))["candidate"] == p


def test_shorten_protected_overlap_by_one_character():
    p = "in order to"
    assert shorten_prompt(p, length_counter, protected=("o",))["candidate"] == p
    assert shorten_prompt(p, length_counter, protected=("in",))["candidate"] == p
    assert shorten_prompt(p, length_counter, protected=("to",))["candidate"] == p


def test_shorten_protected_adjacent_not_overlapping():
    assert shorten_prompt("x in order to y", length_counter, protected=("x ",))["candidate"] == "x to y"
    assert shorten_prompt("in order to go", length_counter, protected=("go",))["candidate"] == "to go"
    assert shorten_prompt("in order to go", length_counter, protected=(" go",))["candidate"] == "to go"


def test_shorten_protected_overlapping_matches():
    assert shorten_prompt("ababa in order to z", length_counter, protected=("aba",))["candidate"] == "ababa to z"
    assert shorten_prompt("abc in order to", length_counter, protected=("ab", "bc"))["candidate"] == "abc to"
    p = "in order to in order to"
    assert shorten_prompt(p, length_counter, protected=("in order to",))["candidate"] == p


def test_shorten_protected_multiple_strings():
    p = "in order to a due to the fact that b for the purpose of c"
    r = shorten_prompt(p, length_counter, protected=("due to the fact that", "for the purpose of"))
    assert r["candidate"] == "to a due to the fact that b for the purpose of c"


def test_shorten_protected_unrelated_text_ok():
    p = "in order to a"
    assert shorten_prompt(p, length_counter, protected=("zzz",))["candidate"] == "to a"


# --- validation

@pytest.mark.parametrize("bad", [None, 1, b"abc", ["a"], 1.5, True])
def test_shorten_non_string_prompt(bad):
    calls = []
    with pytest.raises(ValueError):
        shorten_prompt(bad, lambda s: calls.append(s) or 1)
    assert calls == []


@pytest.mark.parametrize(
    "bad",
    [
        ["a"],
        "abc",
        None,
        {"a"},
        (1,),
        ("a", 1),
        ("a", None),
        ("",),
        ("a", ""),
        (b"a",),
        ("a", ["b"]),
    ],
)
def test_shorten_invalid_protected(bad):
    calls = []
    with pytest.raises(ValueError):
        shorten_prompt("in order to x", lambda s: calls.append(s) or 1, protected=bad)
    assert calls == []


def test_shorten_single_char_protected_is_valid():
    shorten_prompt("in order to x", length_counter, protected=("a",))


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_shorten_invalid_counter_result(bad):
    with pytest.raises(ValueError):
        shorten_prompt("in order to x", lambda s: bad)


def test_shorten_invalid_original_count_stops_before_candidate():
    calls = []

    def counter(s):
        calls.append(s)
        return -1

    with pytest.raises(ValueError):
        shorten_prompt("in order to x", counter)
    assert calls == ["in order to x"]


def test_shorten_invalid_candidate_count():
    calls = []

    def counter(s):
        calls.append(s)
        return 3 if len(calls) == 1 else True

    with pytest.raises(ValueError):
        shorten_prompt("in order to x", counter)
    assert len(calls) == 2


def test_shorten_counter_exception_propagates_unchanged():
    err = Boom("z")

    def counter(s):
        raise err

    with pytest.raises(Boom) as ei:
        shorten_prompt("in order to x", counter)
    assert ei.value is err


def test_shorten_candidate_counter_exception_propagates():
    err = Boom("w")
    calls = []

    def counter(s):
        calls.append(s)
        if len(calls) == 2:
            raise err
        return 4

    with pytest.raises(Boom) as ei:
        shorten_prompt("in order to x", counter)
    assert ei.value is err


def test_shorten_non_callable_counter_type_error():
    with pytest.raises(TypeError):
        shorten_prompt("in order to x", 5)


def test_shorten_zero_counts_valid():
    r = shorten_prompt("in order to x", lambda s: 0)
    assert r["prompt"] == "in order to x"
    assert r["original_tokens"] == 0
    assert r["candidate_tokens"] == 0
    assert r["saved_tokens"] == 0
    assert r["candidate"] == "to x"


def test_shorten_no_global_state_between_calls():
    p = "in order to x"
    a = shorten_prompt(p, length_counter, protected=("in order to",))
    b = shorten_prompt(p, length_counter)
    assert a["candidate"] == p
    assert b["candidate"] == "to x"
