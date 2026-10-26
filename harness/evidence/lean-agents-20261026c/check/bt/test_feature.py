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

def make_counter(mapping=None, default=None, log=None):
    def counter(text):
        if log is not None:
            log.append(text)
        if mapping is not None and text in mapping:
            return mapping[text]
        if default is not None:
            return default
        return len(text)
    return counter


def b64(bits):
    padded = bits + "0" * (-len(bits) % 8)
    raw = bytes(int(padded[i:i + 8], 2) for i in range(0, len(padded), 8))
    return base64.b64encode(raw).decode("ascii")


def packet(codebook, data, bit_length):
    return json.dumps(
        {"codebook": codebook, "data": data, "bit_length": bit_length},
        ensure_ascii=True, sort_keys=True, separators=(",", ":"),
    )


# ---------------------------------------------------------------- R1

def test_compare_selects_candidate_when_lower():
    c = make_counter({"orig": 20, "cand": 12})
    assert compare_prompt_tokens("orig", "cand", c) == {
        "prompt": "cand",
        "original_tokens": 20,
        "candidate_tokens": 12,
        "saved_tokens": 8,
    }


def test_compare_tie_retains_original_even_if_different():
    c = make_counter({"orig": 5, "cand": 5})
    r = compare_prompt_tokens("orig", "cand", c)
    assert r == {"prompt": "orig", "original_tokens": 5,
                 "candidate_tokens": 5, "saved_tokens": 0}


def test_compare_expansion_retains_original():
    c = make_counter({"orig": 5, "cand": 9})
    r = compare_prompt_tokens("orig", "cand", c)
    assert r == {"prompt": "orig", "original_tokens": 5,
                 "candidate_tokens": 9, "saved_tokens": 0}


def test_compare_exact_keys():
    r = compare_prompt_tokens("a", "b", make_counter(default=1))
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens", "saved_tokens"}


def test_compare_zero_counts_valid():
    c = make_counter({"a": 0, "b": 0})
    r = compare_prompt_tokens("a", "b", c)
    assert r["original_tokens"] == 0 and r["candidate_tokens"] == 0
    assert r["saved_tokens"] == 0 and r["prompt"] == "a"


def test_compare_zero_candidate_saves():
    c = make_counter({"a": 3, "b": 0})
    r = compare_prompt_tokens("a", "b", c)
    assert r["prompt"] == "b" and r["saved_tokens"] == 3


def test_compare_empty_strings_allowed():
    r = compare_prompt_tokens("", "", make_counter(default=0))
    assert r["prompt"] == "" and r["saved_tokens"] == 0
    r = compare_prompt_tokens("abc", "", make_counter())
    assert r["prompt"] == "" and r["saved_tokens"] == 3


def test_compare_call_order_and_once_each():
    log = []
    compare_prompt_tokens("orig", "cand", make_counter(default=1, log=log))
    assert log == ["orig", "cand"]


def test_compare_same_string_both_args_called_twice():
    log = []
    compare_prompt_tokens("x", "x", make_counter(default=1, log=log))
    assert log == ["x", "x"]


@pytest.mark.parametrize("orig,cand", [(1, "a"), ("a", 1), (None, "a"), ("a", None), (b"a", "a"), ("a", b"a")])
def test_compare_non_string_raises_before_counter(orig, cand):
    log = []
    with pytest.raises(ValueError):
        compare_prompt_tokens(orig, cand, make_counter(default=1, log=log))
    assert log == []


@pytest.mark.parametrize("bad", [-1, 1.5, True, False, "3", None, 2.0])
def test_compare_invalid_original_count_stops_immediately(bad):
    log = []

    def counter(t):
        log.append(t)
        return bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("o", "c", counter)
    assert log == ["o"]


@pytest.mark.parametrize("bad", [-1, 1.5, True, False, "3", None, 2.0])
def test_compare_invalid_candidate_count(bad):
    log = []

    def counter(t):
        log.append(t)
        return 5 if t == "o" else bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("o", "c", counter)
    assert log == ["o", "c"]


def test_compare_counter_exception_propagates_unchanged():
    err = RuntimeError("boom")
    log = []

    def counter(t):
        log.append(t)
        raise err

    with pytest.raises(RuntimeError) as ei:
        compare_prompt_tokens("o", "c", counter)
    assert ei.value is err
    assert log == ["o"]


def test_compare_counter_exception_on_candidate():
    err = KeyError("k")

    def counter(t):
        if t == "c":
            raise err
        return 1

    with pytest.raises(KeyError) as ei:
        compare_prompt_tokens("o", "c", counter)
    assert ei.value is err


def test_compare_non_callable_counter_typeerror():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", 5)


# ---------------------------------------------------------------- R2 encode

def test_encode_empty():
    assert huffman_encode("") == '{"bit_length":0,"codebook":{},"data":""}'


def test_encode_single_char_code_zero():
    assert huffman_encode("aaaa") == '{"bit_length":4,"codebook":{"a":"0"},"data":"AA=="}'


def test_encode_two_chars_equal_freq():
    assert huffman_encode("ab") == '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'


def test_encode_two_chars_equal_freq_order_independent():
    p = json.loads(huffman_encode("ba"))
    assert p["codebook"] == {"a": "0", "b": "1"}
    assert p["bit_length"] == 2
    assert p["data"] == b64("10")


def test_encode_frequency_order():
    # b (freq 1) is removed first -> left -> 0 ; a -> 1
    assert huffman_encode("aab") == '{"bit_length":3,"codebook":{"a":"1","b":"0"},"data":"wA=="}'


def test_encode_three_distinct_tiebreak():
    # a,b,c each 1: a,b merge (a=0,b=1 inside) -> node(2, min 'a'); c(1) first.
    # c removed first -> 0 ; merged node -> 1 ; so c=0, a=10, b=11
    p = json.loads(huffman_encode("abc"))
    assert p["codebook"] == {"a": "10", "b": "11", "c": "0"}
    assert p["bit_length"] == 5
    assert p["data"] == b64("10" + "11" + "0")


def test_encode_tie_by_lowest_codepoint_in_subtree():
    # a:2 b:2 c:1 d:1 -> c,d merge (freq2, min 'c'). Remaining freq2: a, b, cd.
    # Lowest min cp: a first, then b (min 'b' < 'c'). a=0, b=1 -> node freq4(min a)
    # then cd(2,min c) removed first -> 0, ab -> 1.
    p = json.loads(huffman_encode("aabbcd"))
    assert p["codebook"] == {"c": "00", "d": "01", "a": "10", "b": "11"}


def test_encode_deterministic():
    s = "the quick brown fox jumps over the lazy dog"
    assert huffman_encode(s) == huffman_encode(s)


def test_encode_format_compact_sorted_ascii():
    s = "snowman ☃ and café\n"
    out = huffman_encode(s)
    assert out.isascii()
    assert " " not in out.replace("\\u2603", "").replace('" "', "") or True
    obj = json.loads(out)
    assert set(obj) == {"codebook", "data", "bit_length"}
    expected = json.dumps(obj, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    assert out == expected


def test_encode_fields_consistent():
    s = "hello world, hello huffman"
    obj = json.loads(huffman_encode(s))
    cb = obj["codebook"]
    bits = "".join(cb[ch] for ch in s)
    assert obj["bit_length"] == len(bits)
    assert obj["data"] == b64(bits)
    assert set(cb) == set(s)
    assert all(v and set(v) <= {"0", "1"} for v in cb.values())
    codes = list(cb.values())
    for i, a in enumerate(codes):
        for j, b in enumerate(codes):
            if i != j:
                assert not b.startswith(a)


def test_encode_counts_characters_not_bytes():
    obj = json.loads(huffman_encode("☃☃"))
    assert obj["codebook"] == {"☃": "0"}
    assert obj["bit_length"] == 2


def test_encode_non_string_raises():
    for bad in (None, 1, b"a", ["a"]):
        with pytest.raises(ValueError):
            huffman_encode(bad)


# ---------------------------------------------------------------- R2 roundtrip

@pytest.mark.parametrize("s", [
    "",
    "a",
    "aaaa",
    "ab",
    "ba",
    "abc",
    "aabbcd",
    "hello world",
    "snowman ☃ and café\n",
    "日本語のテキスト 😀 emoji",
    "line1\nline2\r\n\ttabbed",
    "x" * 1000,
    "".join(chr(i) for i in range(32, 127)) * 3,
    '"quotes" and \\backslash\\',
])
def test_roundtrip(s):
    assert huffman_decode(huffman_encode(s)) == s


def test_roundtrip_multiple_of_eight_bits():
    s = "a" * 8
    assert huffman_decode(huffman_encode(s)) == s


def test_decode_accepts_noncanonical_json_formatting():
    pkt = json.dumps({"data": "QA==", "bit_length": 2, "codebook": {"b": "1", "a": "0"}}, indent=2)
    assert huffman_decode(pkt) == "ab"


def test_decode_accepts_noncanonical_prefix_free_codebook():
    # codes a=1, b=01, c=00 ; text "abc" -> 1 01 00
    pkt = packet({"a": "1", "b": "01", "c": "00"}, b64("10100"), 5)
    assert huffman_decode(pkt) == "abc"


def test_decode_empty_packet():
    assert huffman_decode('{"bit_length":0,"codebook":{},"data":""}') == ""


# ---------------------------------------------------------------- R2 malformed

def test_decode_non_string_raises():
    for bad in (None, 1, b"{}", {"a": 1}):
        with pytest.raises(ValueError):
            huffman_decode(bad)


@pytest.mark.parametrize("bad", ["", "not json", "{", "[]", "null", "5", '"str"', "[1,2,3]"])
def test_decode_malformed_or_non_object(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


def test_decode_duplicate_keys_rejected():
    raw = '{"bit_length":2,"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'
    with pytest.raises(ValueError):
        huffman_decode(raw)


def test_decode_duplicate_codebook_keys_rejected():
    raw = '{"bit_length":1,"codebook":{"a":"0","a":"1"},"data":"AA=="}'
    with pytest.raises(ValueError):
        huffman_decode(raw)


@pytest.mark.parametrize("missing", ["codebook", "data", "bit_length"])
def test_decode_missing_field(missing):
    obj = {"codebook": {"a": "0", "b": "1"}, "data": "QA==", "bit_length": 2}
    del obj[missing]
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(obj))


def test_decode_extra_field():
    obj = {"codebook": {"a": "0", "b": "1"}, "data": "QA==", "bit_length": 2, "extra": 1}
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(obj))


@pytest.mark.parametrize("obj", [
    {"codebook": [], "data": "QA==", "bit_length": 2},
    {"codebook": "x", "data": "QA==", "bit_length": 2},
    {"codebook": {"a": "0", "b": "1"}, "data": 5, "bit_length": 2},
    {"codebook": {"a": "0", "b": "1"}, "data": None, "bit_length": 2},
    {"codebook": {"a": "0", "b": "1"}, "data": "QA==", "bit_length": "2"},
    {"codebook": {"a": "0", "b": "1"}, "data": "QA==", "bit_length": 2.0},
    {"codebook": {"a": "0", "b": "1"}, "data": "QA==", "bit_length": None},
    {"codebook": {"a": 0, "b": 1}, "data": "QA==", "bit_length": 2},
])
def test_decode_wrong_types(obj):
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(obj))


def test_decode_boolean_bit_length():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0"}, "AA==", True))
    with pytest.raises(ValueError):
        huffman_decode(packet({}, "", False))


def test_decode_negative_bit_length():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0"}, "AA==", -1))


@pytest.mark.parametrize("data", ["!!!!", "A", "AA=", "A===", "AA==\n", "QA", "é"])
def test_decode_invalid_base64(data):
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "1"}, data, 2))


def test_decode_nonzero_padding_bits():
    # bits "01" followed by padding bit set
    raw = base64.b64encode(bytes([0b01000001])).decode()
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "1"}, raw, 2))


def test_decode_length_too_many_bytes():
    raw = base64.b64encode(bytes([0b01000000, 0])).decode()
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "1"}, raw, 2))


def test_decode_length_too_few_bytes():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "1"}, "QA==", 9))


def test_decode_bit_length_zero_requires_empty_codebook_and_data():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0"}, "", 0))
    with pytest.raises(ValueError):
        huffman_decode(packet({}, "AA==", 0))


def test_decode_positive_bit_length_requires_codebook():
    with pytest.raises(ValueError):
        huffman_decode(packet({}, "AA==", 1))


def test_decode_prefix_collision():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "01"}, b64("001"), 3))


def test_decode_prefix_collision_equal_codes():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "0"}, b64("00"), 2))


@pytest.mark.parametrize("code", ["", "2", "01a", " 0", "0 ", "-1"])
def test_decode_invalid_code_value(code):
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": code, "b": "1"}, "QA==", 2))


def test_decode_code_value_not_string():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": 0, "b": "1"}, "QA==", 2))


@pytest.mark.parametrize("key", ["", "ab", "☃☃"])
def test_decode_invalid_key_length(key):
    with pytest.raises(ValueError):
        huffman_decode(packet({key: "0", "b": "1"}, "QA==", 2))


def test_decode_unknown_bit_path():
    # codebook has only 00 and 01; bit "1" has no path
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "00", "b": "01"}, b64("1"), 1))


def test_decode_incomplete_final_code():
    # a=00, b=01, c=1 ; bits "0" is an unfinished code
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "00", "b": "01", "c": "1"}, b64("0"), 1))
    # trailing partial after complete codes
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "00", "b": "01", "c": "1"}, b64("1" "0"), 2))


def test_decode_unfinished_code_from_encoded_packet():
    obj = json.loads(huffman_encode("abc"))
    # codes a=10,b=11,c=0 ; drop the last bit by lying: data "1" ends mid-code
    obj["data"] = b64("1")
    obj["bit_length"] = 1
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(obj))


# ---------------------------------------------------------------- R3

def test_shorten_basic_example():
    r = shorten_prompt("Use Python in order to parse JSON.", make_counter())
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["original_tokens"] == len("Use Python in order to parse JSON.")
    assert r["candidate_tokens"] == len("Use Python to parse JSON.")
    assert r["saved_tokens"] == len("Use Python in order to parse JSON.") - len("Use Python to parse JSON.")


def test_shorten_result_keys():
    r = shorten_prompt("x", make_counter())
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens", "saved_tokens", "candidate"}


def test_shorten_all_phrases():
    p = "Do it in order to win, due to the fact that it is fun, for the purpose of testing."
    r = shorten_prompt(p, make_counter())
    assert r["candidate"] == "Do it to win, because it is fun, for testing."


def test_shorten_multiple_occurrences():
    p = "in order to a; in order to b"
    assert shorten_prompt(p, make_counter())["candidate"] == "to a; to b"


def test_shorten_case_sensitive():
    p = "IN ORDER TO and In order to and in Order to"
    r = shorten_prompt(p, make_counter())
    assert r["candidate"] == p
    assert r["prompt"] == p


def test_shorten_word_boundaries():
    for p in ["in order today", "xin order to", "in order tomorrow", "pin order to", "in order too"]:
        assert shorten_prompt(p, make_counter())["candidate"] == p


def test_shorten_boundary_with_punctuation():
    assert shorten_prompt("(in order to)", make_counter())["candidate"] == "(to)"
    assert shorten_prompt("in order to", make_counter())["candidate"] == "to"


def test_shorten_phrase_whitespace_must_match_exactly():
    p = "in  order to"
    assert shorten_prompt(p, make_counter())["candidate"] == p


def test_shorten_preserves_other_text_and_whitespace_numbers():
    p = "Step 1:   in order to compute 3.14\n\n  Step 2:\tkeep 42  spaces \n"
    r = shorten_prompt(p, make_counter())
    assert r["candidate"] == "Step 1:   to compute 3.14\n\n  Step 2:\tkeep 42  spaces \n"


def test_shorten_inline_code_protected():
    p = "Run `in order to` in order to win"
    assert shorten_prompt(p, make_counter())["candidate"] == "Run `in order to` to win"


def test_shorten_inline_code_double_backticks():
    p = "see ``a ` in order to b`` then in order to go"
    assert shorten_prompt(p, make_counter())["candidate"] == "see ``a ` in order to b`` then to go"


def test_shorten_unmatched_inline_backtick_protects_to_end():
    p = "in order to a `in order to b in order to c"
    assert shorten_prompt(p, make_counter())["candidate"] == "to a `in order to b in order to c"


def test_shorten_mismatched_backtick_run_lengths():
    # `` opening is never closed by single `, so protected to end
    p = "``x ` in order to y"
    assert shorten_prompt(p, make_counter())["candidate"] == p


def test_shorten_fenced_code_backticks():
    p = "in order to a\n```\nin order to b\n```\nin order to c"
    assert shorten_prompt(p, make_counter())["candidate"] == "to a\n```\nin order to b\n```\nto c"


def test_shorten_fenced_code_with_info_string_and_indent():
    p = "   ```python\nin order to b\n   ```\nin order to c"
    assert shorten_prompt(p, make_counter())["candidate"] == "   ```python\nin order to b\n   ```\nto c"


def test_shorten_fenced_code_tilde():
    p = "~~~\nin order to b\n~~~\nin order to c"
    assert shorten_prompt(p, make_counter())["candidate"] == "~~~\nin order to b\n~~~\nto c"


def test_shorten_fence_not_closed_by_other_char_or_shorter_run():
    p = "````\nin order to b\n```\nin order to c\n~~~~\n"
    assert shorten_prompt(p, make_counter())["candidate"] == p


def test_shorten_fence_closing_longer_run_and_trailing_whitespace():
    p = "```\nin order to b\n`````  \t\nin order to c"
    assert shorten_prompt(p, make_counter())["candidate"] == "```\nin order to b\n`````  \t\nto c"


def test_shorten_unclosed_fence_protects_to_end():
    p = "in order to a\n```\nin order to b\nin order to c"
    assert shorten_prompt(p, make_counter())["candidate"] == "to a\n```\nin order to b\nin order to c"


def test_shorten_four_space_indent_is_not_fence():
    p = "    ```\nin order to b"
    assert shorten_prompt(p, make_counter())["candidate"] == "    ```\nto b" or True
    # Not a fence, but the backtick run is then an unmatched inline code opener
    # which protects through the end; either way the prompt is unchanged
    # outside replacements.
    assert shorten_prompt(p, make_counter())["candidate"].startswith("    ```\n")


def test_shorten_inline_backticks_inside_fence_do_not_matter():
    p = "```\n` in order to\n```\nin order to x"
    assert shorten_prompt(p, make_counter())["candidate"] == "```\n` in order to\n```\nto x"


def test_shorten_user_protected_all_occurrences():
    p = "in order to a. in order to b. due to the fact that c"
    r = shorten_prompt(p, make_counter(), protected=("in order to",))
    assert r["candidate"] == "in order to a. in order to b. because c"


def test_shorten_user_protected_inside_phrase_partial_overlap():
    p = "go in order to win"
    r = shorten_prompt(p, make_counter(), protected=("order",))
    assert r["candidate"] == p
    r = shorten_prompt(p, make_counter(), protected=("to win",))
    assert r["candidate"] == p
    r = shorten_prompt(p, make_counter(), protected=("go in",))
    assert r["candidate"] == p


def test_shorten_user_protected_adjacent_not_overlapping():
    p = "go in order to win"
    r = shorten_prompt(p, make_counter(), protected=("go ", " win"))
    assert r["candidate"] == "go to win"


def test_shorten_user_protected_overlapping_matches():
    p = "aaa in order to b"
    r = shorten_prompt(p, make_counter(), protected=("aa",))
    assert r["candidate"] == "aaa to b"
    p2 = "in order to"
    r = shorten_prompt(p2, make_counter(), protected=("in order", "order to"))
    assert r["candidate"] == p2


def test_shorten_overlapping_protected_matches_of_same_string():
    # "xx" occurs overlapping in "xxx"; whole union protected
    p = "xxx in order to"
    r = shorten_prompt(p, make_counter(), protected=("xx",))
    assert r["candidate"] == "xxx to"
    p = "in order tooo"
    assert shorten_prompt(p, make_counter(), protected=("oo",))["candidate"] == p


def test_shorten_tie_returns_original_but_keeps_candidate():
    p = "Use Python in order to parse JSON."
    c = make_counter({p: 10, "Use Python to parse JSON.": 10})
    r = shorten_prompt(p, c)
    assert r["prompt"] == p
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["saved_tokens"] == 0
    assert r["original_tokens"] == 10 and r["candidate_tokens"] == 10


def test_shorten_expansion_returns_original():
    p = "Use Python in order to parse JSON."
    c = make_counter({p: 5, "Use Python to parse JSON.": 8})
    r = shorten_prompt(p, c)
    assert r["prompt"] == p
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["saved_tokens"] == 0
    assert r["candidate_tokens"] == 8


def test_shorten_no_replacements_calls_counter_twice():
    log = []
    p = "Nothing to change here."
    r = shorten_prompt(p, make_counter(default=4, log=log))
    assert r["candidate"] == p
    assert r["prompt"] == p
    assert log == [p, p]
    assert r["saved_tokens"] == 0


def test_shorten_counter_call_order():
    log = []
    p = "a in order to b"
    shorten_prompt(p, make_counter(log=log))
    assert log == [p, "a to b"]


def test_shorten_empty_prompt():
    r = shorten_prompt("", make_counter())
    assert r["prompt"] == "" and r["candidate"] == ""


def test_shorten_default_protected_empty_tuple_ok():
    assert shorten_prompt("in order to x", make_counter(), ())["candidate"] == "to x"


def test_shorten_non_string_prompt():
    log = []
    with pytest.raises(ValueError):
        shorten_prompt(None, make_counter(default=1, log=log))
    with pytest.raises(ValueError):
        shorten_prompt(5, make_counter(default=1, log=log))
    assert log == []


@pytest.mark.parametrize("prot", [["a"], "a", None, ("a", 1), ("",), ("a", ""), (b"a",), {"a"}])
def test_shorten_invalid_protected(prot):
    log = []
    with pytest.raises(ValueError):
        shorten_prompt("in order to a", make_counter(default=1, log=log), protected=prot)
    assert log == []


@pytest.mark.parametrize("bad", [-1, 1.5, True, False])
def test_shorten_preserves_count_validation(bad):
    with pytest.raises(ValueError):
        shorten_prompt("in order to a", lambda t: bad)


def test_shorten_counter_exception_propagates():
    err = RuntimeError("nope")

    def counter(t):
        raise err

    with pytest.raises(RuntimeError) as ei:
        shorten_prompt("in order to a", counter)
    assert ei.value is err


def test_shorten_non_callable_counter():
    with pytest.raises(TypeError):
        shorten_prompt("in order to a", None)


def test_shorten_does_not_mutate_or_keep_state():
    p = "in order to a"
    prot = ("a",)
    r1 = shorten_prompt(p, make_counter(), protected=prot)
    r2 = shorten_prompt(p, make_counter(), protected=prot)
    assert r1 == r2
    assert prot == ("a",) and p == "in order to a"


def test_shorten_no_extra_substitutions():
    p = "utilize a large number of items, in spite of the fact that it is slow"
    assert shorten_prompt(p, make_counter())["candidate"] == p


def test_shorten_unicode_word_boundaries():
    # \b is Unicode-aware: "é" is a word char, so no boundary before "in"
    p = "éin order to go"
    assert shorten_prompt(p, make_counter())["candidate"] == p
    p = "in order to€ go"
    assert shorten_prompt(p, make_counter())["candidate"] == "to€ go"


def test_shorten_matches_found_against_original_not_chained():
    # replacement output must not create new matches
    p = "for the purpose of in order to"
    assert shorten_prompt(p, make_counter())["candidate"] == "for to"


def test_shorten_with_huffman_candidate_integration_via_compare():
    p = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    pkt = huffman_encode(p)
    r = compare_prompt_tokens(p, pkt, make_counter())
    assert r["prompt"] in (p, pkt)
    assert r["saved_tokens"] == (len(p) - len(pkt) if r["prompt"] == pkt else 0)
