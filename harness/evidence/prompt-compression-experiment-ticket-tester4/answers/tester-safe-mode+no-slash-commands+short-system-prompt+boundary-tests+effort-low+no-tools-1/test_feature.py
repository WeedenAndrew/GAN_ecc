import json
import base64
import random

import pytest

from feature import (
    compare_prompt_tokens,
    huffman_encode,
    huffman_decode,
    shorten_prompt,
)


# ---------------------------------------------------------------- helpers

class Recorder:
    def __init__(self, fn):
        self.fn = fn
        self.calls = []

    def __call__(self, s):
        self.calls.append(s)
        return self.fn(s)


def table_counter(mapping):
    return Recorder(lambda s: mapping[s])


def pk(codebook, data, bit_length):
    return json.dumps(
        {"codebook": codebook, "data": data, "bit_length": bit_length},
        ensure_ascii=True, sort_keys=True, separators=(",", ":"),
    )


class Boom(Exception):
    pass


# ---------------------------------------------------------------- R1

def test_compare_selects_candidate_20_vs_12():
    c = table_counter({"orig": 20, "cand": 12})
    r = compare_prompt_tokens("orig", "cand", c)
    assert r == {"prompt": "cand", "original_tokens": 20,
                 "candidate_tokens": 12, "saved_tokens": 8}
    assert c.calls == ["orig", "cand"]


@pytest.mark.parametrize("o,c,selected,saved", [
    (13, 12, True, 1),
    (12, 12, False, 0),
    (12, 13, False, 0),
    (1, 0, True, 1),
    (0, 0, False, 0),
    (0, 1, False, 0),
    (20, 100, False, 0),
])
def test_compare_boundaries(o, c, selected, saved):
    counter = table_counter({"A": o, "B": c})
    r = compare_prompt_tokens("A", "B", counter)
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens", "saved_tokens"}
    assert r["prompt"] == ("B" if selected else "A")
    assert r["original_tokens"] == o
    assert r["candidate_tokens"] == c
    assert r["saved_tokens"] == saved
    assert counter.calls == ["A", "B"]


def test_compare_empty_strings_allowed():
    c = Recorder(len)
    r = compare_prompt_tokens("", "", c)
    assert r == {"prompt": "", "original_tokens": 0,
                 "candidate_tokens": 0, "saved_tokens": 0}
    assert c.calls == ["", ""]
    r = compare_prompt_tokens("abc", "", c)
    assert r["prompt"] == "" and r["saved_tokens"] == 3


@pytest.mark.parametrize("bad", [1, None, b"x", ["a"], 1.5])
def test_compare_non_string_original(bad):
    c = Recorder(len)
    with pytest.raises(ValueError):
        compare_prompt_tokens(bad, "x", c)
    assert c.calls == []


@pytest.mark.parametrize("bad", [1, None, b"x", ["a"], 1.5])
def test_compare_non_string_candidate(bad):
    c = Recorder(len)
    with pytest.raises(ValueError):
        compare_prompt_tokens("x", bad, c)
    assert c.calls == []


BAD_COUNTS = [True, False, -1, 1.5, 2.0, "3", None]


@pytest.mark.parametrize("bad", BAD_COUNTS)
def test_compare_invalid_original_count_stops(bad):
    c = Recorder(lambda s: bad)
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", c)
    assert c.calls == ["a"]


@pytest.mark.parametrize("bad", BAD_COUNTS)
def test_compare_invalid_candidate_count(bad):
    c = Recorder(lambda s: 5 if s == "a" else bad)
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", c)
    assert c.calls == ["a", "b"]


def test_compare_counter_exception_propagates_unchanged():
    err = Boom("x")

    def first(s):
        raise err

    with pytest.raises(Boom) as ei:
        compare_prompt_tokens("a", "b", first)
    assert ei.value is err

    calls = []

    def second(s):
        calls.append(s)
        if s == "b":
            raise err
        return 3

    with pytest.raises(Boom) as ei:
        compare_prompt_tokens("a", "b", second)
    assert ei.value is err
    assert calls == ["a", "b"]


def test_compare_non_callable_counter():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", 5)


# ---------------------------------------------------------------- R2 encode

def test_encode_empty():
    p = huffman_encode("")
    assert p == '{"bit_length":0,"codebook":{},"data":""}'
    assert huffman_decode(p) == ""


def test_encode_single_char_repeated():
    p = huffman_encode("aaaa")
    assert p == '{"bit_length":4,"codebook":{"a":"0"},"data":"AA=="}'
    assert huffman_decode(p) == "aaaa"


def test_encode_single_char_once():
    p = huffman_encode("a")
    assert p == '{"bit_length":1,"codebook":{"a":"0"},"data":"AA=="}'


def test_encode_two_equal_freq():
    p = huffman_encode("ab")
    assert p == '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'
    assert huffman_decode(p) == "ab"


def test_encode_lowest_frequency_is_left():
    p = huffman_encode("aab")
    assert p == '{"bit_length":3,"codebook":{"a":"1","b":"0"},"data":"wA=="}'


def test_encode_tie_break_by_lowest_codepoint():
    p = huffman_encode("abc")
    assert p == '{"bit_length":5,"codebook":{"a":"10","b":"11","c":"0"},"data":"sA=="}'


def test_encode_tie_break_uses_subtree_min_codepoint():
    p = huffman_encode("abcc")
    assert p == '{"bit_length":6,"codebook":{"a":"00","b":"01","c":"1"},"data":"HA=="}'


def test_encode_byte_boundary_padding():
    # 8 bits exactly -> one byte; 9 bits -> two bytes
    p8 = json.loads(huffman_encode("ab" * 4))
    assert p8["bit_length"] == 8
    assert len(base64.b64decode(p8["data"])) == 1
    p9 = json.loads(huffman_encode("ab" * 4 + "a"))
    assert p9["bit_length"] == 9
    assert len(base64.b64decode(p9["data"])) == 2


def test_encode_format_matches_json_dumps():
    p = huffman_encode("snowman ☃ and café\n")
    obj = json.loads(p)
    assert set(obj) == {"codebook", "data", "bit_length"}
    assert p == json.dumps(obj, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    assert p.isascii()
    assert "\\u2603" in p


def test_encode_nonbmp_escaped_and_roundtrip():
    s = "😀😀a"
    p = huffman_encode(s)
    assert p.isascii()
    assert huffman_decode(p) == s
    assert all(len(k) == 1 for k in json.loads(p)["codebook"])


def test_encode_deterministic():
    s = "the quick brown fox jumps over the lazy dog"
    assert huffman_encode(s) == huffman_encode(s)


def test_encode_codes_prefix_free_and_bitlength():
    s = "hello world, hello huffman"
    obj = json.loads(huffman_encode(s))
    cb = obj["codebook"]
    codes = list(cb.values())
    assert len(set(codes)) == len(codes)
    for a in codes:
        for b in codes:
            if a != b:
                assert not b.startswith(a)
    assert obj["bit_length"] == sum(len(cb[ch]) for ch in s)


@pytest.mark.parametrize("bad", [None, 1, b"abc", ["a"]])
def test_encode_non_string(bad):
    with pytest.raises(ValueError):
        huffman_encode(bad)


@pytest.mark.parametrize("s", [
    "", "a", "aaaa", "ab", "hello world", "snowman ☃ and café\n",
    "line1\nline2\r\n\ttabbed", "日本語のテキスト", "😀 emoji 😀", "\x00\x01",
])
def test_roundtrip_examples(s):
    assert huffman_decode(huffman_encode(s)) == s


def test_roundtrip_random():
    rnd = random.Random(1234)
    alphabet = "abcdefgh ☃é日😀\n"
    for _ in range(50):
        s = "".join(rnd.choice(alphabet) for _ in range(rnd.randint(0, 120)))
        assert huffman_decode(huffman_encode(s)) == s


# ---------------------------------------------------------------- R2 decode

def test_decode_accepts_noncanonical_formatting():
    p = ' { "data" : "QA==" , "codebook" : { "b":"1", "a":"0" }, "bit_length" : 2 } '
    assert huffman_decode(p) == "ab"


def test_decode_custom_valid_codebook():
    cb = {"a": "00", "b": "01", "c": "1"}
    # "abc" bits: 00 01 1 -> 00011000
    assert huffman_decode(pk(cb, "GA==", 5)) == "abc"


def test_decode_byte_boundaries_valid():
    cb = {"a": "0", "b": "1"}
    assert huffman_decode(pk(cb, "VQ==", 8)) == "ab" * 4
    assert huffman_decode(pk(cb, "VQA=", 9)) == "ab" * 4 + "a"
    assert huffman_decode(pk(cb, "VA==", 7)) == "ab" * 3 + "a"


@pytest.mark.parametrize("bad", [None, 1, b"{}", ["x"]])
def test_decode_non_string(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


AB = {"a": "0", "b": "1"}

BAD_PACKETS = {
    "empty_string": "",
    "malformed_json": "{not json",
    "truncated_json": '{"bit_length":0,"codebook":{},"data":""',
    "dup_top_key": '{"bit_length":0,"bit_length":0,"codebook":{},"data":""}',
    "dup_codebook_key": '{"bit_length":1,"codebook":{"a":"0","a":"1"},"data":"AA=="}',
    "list_packet": "[]",
    "null_packet": "null",
    "string_packet": '"x"',
    "number_packet": "5",
    "missing_data": '{"bit_length":0,"codebook":{}}',
    "missing_codebook": '{"bit_length":0,"data":""}',
    "missing_bit_length": '{"codebook":{},"data":""}',
    "extra_field": '{"bit_length":0,"codebook":{},"data":"","x":1}',
    "data_not_string": pk({}, 0, 0),
    "bit_length_string": pk({}, "", "0"),
    "bit_length_float": '{"bit_length":1.5,"codebook":{"a":"0"},"data":"AA=="}',
    "bit_length_true": '{"bit_length":true,"codebook":{"a":"0"},"data":"AA=="}',
    "bit_length_false": '{"bit_length":false,"codebook":{},"data":""}',
    "bit_length_negative": '{"bit_length":-1,"codebook":{},"data":""}',
    "codebook_list": '{"bit_length":0,"codebook":[],"data":""}',
    "invalid_base64_chars": pk(AB, "!!!!", 2),
    "base64_unpadded": pk(AB, "QA", 2),
    "too_many_bytes_for_8": pk(AB, "VQA=", 8),
    "too_few_bytes_for_9": pk(AB, "VQ==", 9),
    "too_many_bytes_for_7": pk(AB, "VAA=", 7),
    "nonzero_padding": pk(AB, "VQ==", 7),
    "nonzero_padding_2": pk(AB, "YA==", 2),
    "zero_len_nonempty_codebook": pk(AB, "", 0),
    "zero_len_nonempty_data": pk({}, "AA==", 0),
    "positive_len_empty_codebook": pk({}, "AA==", 1),
    "key_multichar": pk({"ab": "0"}, "AA==", 1),
    "key_empty": pk({"": "0"}, "AA==", 1),
    "value_empty": pk({"a": "", "b": "1"}, "AA==", 1),
    "value_nonbinary": pk({"a": "2", "b": "1"}, "AA==", 1),
    "value_text": pk({"a": "0x", "b": "1"}, "AA==", 1),
    "value_not_string": '{"bit_length":1,"codebook":{"a":0},"data":"AA=="}',
    "duplicate_codes": pk({"a": "0", "b": "0"}, "AA==", 1),
    "prefix_collision": pk({"a": "0", "b": "01"}, "AA==", 2),
    "prefix_collision_reverse": pk({"a": "01", "b": "0"}, "AA==", 2),
    "unknown_path": pk({"a": "00", "b": "01"}, "gA==", 1),
    "incomplete_final_code": pk({"a": "00", "b": "01", "c": "1"}, "AA==", 1),
    "incomplete_final_code_2": pk({"a": "000", "b": "1"}, "QA==", 2),
}


@pytest.mark.parametrize("packet", list(BAD_PACKETS.values()), ids=list(BAD_PACKETS))
def test_decode_rejects(packet):
    with pytest.raises(ValueError):
        huffman_decode(packet)


# ---------------------------------------------------------------- R3

def run(prompt, protected=(), counter=len):
    return shorten_prompt(prompt, counter, protected)


def cand(prompt, protected=()):
    return run(prompt, protected)["candidate"]


def test_shorten_basic_example():
    c = Recorder(len)
    r = shorten_prompt("Use Python in order to parse JSON.", c)
    assert r == {
        "prompt": "Use Python to parse JSON.",
        "candidate": "Use Python to parse JSON.",
        "original_tokens": 34,
        "candidate_tokens": 26,
        "saved_tokens": 8,
    }
    assert c.calls == ["Use Python in order to parse JSON.", "Use Python to parse JSON."]


def test_shorten_all_phrases():
    assert cand("a due to the fact that b") == "a because b"
    assert cand("a for the purpose of b") == "a for b"
    assert cand("in order to, due to the fact that, for the purpose of") == \
        "to, because, for"


def test_shorten_multiple_occurrences_and_whitespace_preserved():
    p = "  Do 3 things\tin order to win.\n\nThen in order to lose;  42 \n"
    assert cand(p) == "  Do 3 things\tto win.\n\nThen to lose;  42 \n"


def test_shorten_start_and_end_boundaries():
    assert cand("in order to") == "to"
    assert cand("in order to go") == "to go"
    assert cand("go in order to") == "go to"


@pytest.mark.parametrize("p", [
    "IN ORDER TO", "In order to go", "in Order to go",
    "in order today", "xin order to go", "in order to_x", "in order toé",
    "in  order to", "in order  to",
    "Due to the fact that", "For the purpose of",
    "due to the fact thatx", "for the purpose offer",
    "nothing to see",
])
def test_shorten_non_matches_unchanged(p):
    r = run(p)
    assert r["candidate"] == p
    assert r["prompt"] == p
    assert r["saved_tokens"] == 0


def test_shorten_adjacent_punctuation_is_boundary():
    assert cand("(in order to)") == "(to)"
    assert cand("in order to`x`") == "to`x`"


def test_shorten_fenced_backticks():
    p = "Run in order to x\n```\nin order to y\n```\nthen in order to z"
    assert cand(p) == "Run to x\n```\nin order to y\n```\nthen to z"


def test_shorten_fenced_tildes_and_info_string():
    p = "~~~\nin order to y\n~~~\nin order to z"
    assert cand(p) == "~~~\nin order to y\n~~~\nto z"
    p = "```python\nin order to y\n```\nin order to z"
    assert cand(p) == "```python\nin order to y\n```\nto z"


def test_shorten_fence_leading_spaces():
    p = "   ```\nin order to y\n```\nin order to z"
    assert cand(p) == "   ```\nin order to y\n```\nto z"
    p = "  ~~~\nin order to y\n~~~\nin order to z"
    assert cand(p) == "  ~~~\nin order to y\n~~~\nto z"


def test_shorten_fence_longer_closing_closes():
    p = "```\nin order to y\n`````\nin order to z"
    assert cand(p) == "```\nin order to y\n`````\nto z"


def test_shorten_fence_longer_opening_needs_long_close():
    p = "````\nin order to y\n```\nin order to z\n````\nin order to w"
    assert cand(p) == "````\nin order to y\n```\nin order to z\n````\nto w"


def test_shorten_fence_different_char_does_not_close():
    p = "```\nin order to y\n~~~\nin order to z\n```\nin order to w"
    assert cand(p) == "```\nin order to y\n~~~\nin order to z\n```\nto w"


def test_shorten_fence_closing_trailing_whitespace():
    p = "```\nin order to y\n``` \t\nin order to z"
    assert cand(p) == "```\nin order to y\n``` \t\nto z"


def test_shorten_fence_closing_with_text_does_not_close():
    p = "```\nin order to y\n``` x\nin order to z\n```\nin order to w"
    assert cand(p) == "```\nin order to y\n``` x\nin order to z\n```\nto w"


def test_shorten_unclosed_fence_protected_to_end():
    p = "in order to a\n```\nin order to b\nin order to c"
    assert cand(p) == "to a\n```\nin order to b\nin order to c"


def test_shorten_inline_code():
    p = "Use `in order to` in order to go"
    assert cand(p) == "Use `in order to` to go"


def test_shorten_inline_double_backtick():
    p = "Use ``a ` in order to`` and in order to go"
    assert cand(p) == "Use ``a ` in order to`` and to go"


def test_shorten_inline_unmatched_protected_to_end():
    p = "in order to a ` in order to x in order to y"
    assert cand(p) == "to a ` in order to x in order to y"


def test_shorten_inline_mismatched_run_lengths():
    p = "go `` in order to ` x in order to"
    assert cand(p) == p


def test_shorten_protected_string_all_occurrences():
    p = "in order to a. in order to b. due to the fact that c"
    r = run(p, ("in order to",))
    assert r["candidate"] == "in order to a. in order to b. because c"


def test_shorten_protected_only_exact_occurrences():
    p = "Use in order to run, parse in order to x"
    assert cand(p, ("parse in order to",)) == "Use to run, parse in order to x"


def test_shorten_protected_partial_overlap_not_replaced():
    assert cand("in order to go", ("order",)) == "in order to go"
    assert cand("in order to go", ("in order",)) == "in order to go"
    assert cand("in order to go", ("r to",)) == "in order to go"
    assert cand("in order to go", ("in",)) == "in order to go"
    assert cand("in order to go", ("to",)) == "in order to go"


def test_shorten_protected_adjacent_not_overlapping():
    # protected text touching but not overlapping the phrase
    assert cand("in order to go", (" go",)) == "to go"
    assert cand("x in order to", ("x ",)) == "x to"


def test_shorten_protected_overlapping_matches():
    p = "f f for the purpose of x"
    assert cand(p, ("f f",)) == p
    assert cand("in order to", ("in order", "order to")) == "in order to"


def test_shorten_protected_case_sensitive():
    assert cand("in order to", ("IN ORDER TO",)) == "to"


def test_shorten_protected_empty_tuple_ok():
    assert cand("in order to x", ()) == "to x"


@pytest.mark.parametrize("bad", [["a"], "a", None, ("a", 1), ("a", ""), ("",), ("a", None), {"a"}, ("a", b"b")])
def test_shorten_invalid_protected(bad):
    c = Recorder(len)
    with pytest.raises(ValueError):
        shorten_prompt("in order to", c, bad)
    assert c.calls == []


@pytest.mark.parametrize("bad", [None, 1, b"x", ["a"]])
def test_shorten_invalid_prompt(bad):
    c = Recorder(len)
    with pytest.raises(ValueError):
        shorten_prompt(bad, c)
    assert c.calls == []


def test_shorten_empty_prompt():
    c = Recorder(len)
    r = shorten_prompt("", c)
    assert r == {"prompt": "", "candidate": "", "original_tokens": 0,
                 "candidate_tokens": 0, "saved_tokens": 0}
    assert c.calls == ["", ""]


def test_shorten_no_replacements_ties_and_counts_twice():
    c = Recorder(len)
    r = shorten_prompt("nothing here", c)
    assert r["candidate"] == "nothing here"
    assert r["prompt"] == "nothing here"
    assert r["saved_tokens"] == 0
    assert c.calls == ["nothing here", "nothing here"]


def test_shorten_tie_retains_original_keeps_candidate():
    p = "Use Python in order to parse JSON."
    r = shorten_prompt(p, lambda s: 7)
    assert r["prompt"] == p
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["original_tokens"] == 7 and r["candidate_tokens"] == 7
    assert r["saved_tokens"] == 0


def test_shorten_expansion_retains_original():
    p = "Use Python in order to parse JSON."
    r = shorten_prompt(p, lambda s: 5 if s == p else 9)
    assert r["prompt"] == p
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["candidate_tokens"] == 9
    assert r["saved_tokens"] == 0


def test_shorten_key_set():
    r = run("in order to")
    assert set(r) == {"prompt", "candidate", "original_tokens",
                      "candidate_tokens", "saved_tokens"}


@pytest.mark.parametrize("bad", BAD_COUNTS)
def test_shorten_invalid_counts(bad):
    c = Recorder(lambda s: bad)
    with pytest.raises(ValueError):
        shorten_prompt("in order to x", c)
    assert len(c.calls) == 1

    c2 = Recorder(lambda s: 4 if s == "in order to x" else bad)
    with pytest.raises(ValueError):
        shorten_prompt("in order to x", c2)
    assert len(c2.calls) == 2


def test_shorten_counter_exception_propagates():
    err = Boom("nope")

    def counter(s):
        raise err

    with pytest.raises(Boom) as ei:
        shorten_prompt("in order to x", counter)
    assert ei.value is err


def test_shorten_non_callable_counter():
    with pytest.raises(TypeError):
        shorten_prompt("in order to x", None)


def test_shorten_repeatable_no_state():
    p = "Use Python in order to parse JSON. Keep 3 items."
    prot = ("JSON",)
    assert run(p, prot) == run(p, prot)
    assert run(p) == run(p)


def test_shorten_numbers_and_order_preserved():
    p = "1. Read 10 files in order to count.\n2. Write 2 reports for the purpose of review.\n"
    assert cand(p) == "1. Read 10 files to count.\n2. Write 2 reports for review.\n"
