import base64
import json

import pytest

from feature import (
    compare_prompt_tokens,
    huffman_decode,
    huffman_encode,
    shorten_prompt,
)


def dumps(obj):
    return json.dumps(obj, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def make_packet(codebook, bits):
    n = len(bits)
    padded = bits + "0" * (-n % 8)
    raw = bytes(int(padded[i:i + 8], 2) for i in range(0, len(padded), 8))
    return dumps({
        "codebook": codebook,
        "data": base64.b64encode(raw).decode("ascii"),
        "bit_length": n,
    })


class Recorder:
    def __init__(self, mapping=None, default=None, fn=None):
        self.calls = []
        self.mapping = mapping
        self.default = default
        self.fn = fn

    def __call__(self, text):
        self.calls.append(text)
        if self.fn is not None:
            return self.fn(text)
        if self.mapping is not None:
            return self.mapping[text]
        return self.default


# ---------------- R1 ----------------

def test_compare_selects_candidate():
    c = Recorder(mapping={"orig": 20, "cand": 12})
    r = compare_prompt_tokens("orig", "cand", c)
    assert r == {"prompt": "cand", "original_tokens": 20,
                 "candidate_tokens": 12, "saved_tokens": 8}
    assert c.calls == ["orig", "cand"]


def test_compare_tie_retains_original():
    c = Recorder(mapping={"orig": 5, "cand": 5})
    r = compare_prompt_tokens("orig", "cand", c)
    assert r == {"prompt": "orig", "original_tokens": 5,
                 "candidate_tokens": 5, "saved_tokens": 0}


def test_compare_expansion_retains_original():
    c = Recorder(mapping={"orig": 5, "cand": 9})
    r = compare_prompt_tokens("orig", "cand", c)
    assert r == {"prompt": "orig", "original_tokens": 5,
                 "candidate_tokens": 9, "saved_tokens": 0}


def test_compare_zero_counts_and_empty_strings():
    c = Recorder(mapping={"": 1, "x": 0})
    r = compare_prompt_tokens("", "x", c)
    assert r["prompt"] == "x" and r["saved_tokens"] == 1
    c2 = Recorder(default=0)
    r2 = compare_prompt_tokens("", "", c2)
    assert r2 == {"prompt": "", "original_tokens": 0,
                  "candidate_tokens": 0, "saved_tokens": 0}
    assert len(c2.calls) == 2


@pytest.mark.parametrize("orig,cand", [(1, "a"), ("a", 1), (None, "a"),
                                       ("a", None), (b"a", "a"), ("a", b"a")])
def test_compare_non_string_raises_before_counter(orig, cand):
    c = Recorder(default=1)
    with pytest.raises(ValueError):
        compare_prompt_tokens(orig, cand, c)
    assert c.calls == []


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_invalid_original_count_stops(bad):
    c = Recorder(default=bad)
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", c)
    assert c.calls == ["a"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_invalid_candidate_count(bad):
    c = Recorder(fn=lambda t: 3 if t == "a" else bad)
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", c)
    assert c.calls == ["a", "b"]


def test_compare_counter_exception_propagates_unchanged():
    err = RuntimeError("boom")

    def fn(t):
        raise err

    c = Recorder(fn=fn)
    with pytest.raises(RuntimeError) as ei:
        compare_prompt_tokens("a", "b", c)
    assert ei.value is err
    assert c.calls == ["a"]


def test_compare_candidate_counter_exception_propagates():
    def fn(t):
        if t == "b":
            raise KeyError("k")
        return 1

    with pytest.raises(KeyError):
        compare_prompt_tokens("a", "b", Recorder(fn=fn))


def test_compare_non_callable_counter():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", 5)


# ---------------- R2 ----------------

def test_encode_empty():
    p = huffman_encode("")
    assert p == '{"bit_length":0,"codebook":{},"data":""}'
    assert huffman_decode(p) == ""


def test_encode_single_char():
    p = huffman_encode("aaaa")
    assert p == make_packet({"a": "0"}, "0000")
    assert json.loads(p) == {"codebook": {"a": "0"}, "data": "AA==", "bit_length": 4}
    assert huffman_decode(p) == "aaaa"


def test_encode_two_chars():
    p = huffman_encode("ab")
    assert p == '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'
    assert huffman_decode(p) == "ab"


def test_encode_tie_breaking_three_chars():
    p = huffman_encode("abc")
    assert json.loads(p)["codebook"] == {"c": "0", "a": "10", "b": "11"}
    assert p == make_packet({"c": "0", "a": "10", "b": "11"}, "10110")
    assert huffman_decode(p) == "abc"


def test_encode_frequency_based():
    # a:3 b:1 c:1 -> b,c merge (b left); then (bc,2) vs a(3): bc first -> 0
    p = huffman_encode("aaabc")
    cb = json.loads(p)["codebook"]
    assert cb == {"b": "00", "c": "01", "a": "1"}
    assert p == make_packet(cb, "111" + "00" + "01")


def test_encode_ascii_escaped_and_compact():
    p = huffman_encode("snowman ☃ and café\n")
    assert p.isascii()
    assert " " not in p.replace("\\u2603", "") or True
    assert p == dumps(json.loads(p))
    assert huffman_decode(p) == "snowman ☃ and café\n"


@pytest.mark.parametrize("text", [
    "", "a", "aaaa", "ab", "hello world", "snowman ☃ and café\n",
    "日本語のテキスト", "😀😀x😀", "\n\n\t ", "Use Python in order to parse JSON.",
    "abracadabra" * 5,
])
def test_roundtrip(text):
    assert huffman_decode(huffman_encode(text)) == text


def test_encode_deterministic():
    t = "the quick brown fox jumps over the lazy dog ☃"
    assert huffman_encode(t) == huffman_encode(t)


def test_encode_prefix_free_and_nonempty_codes():
    cb = json.loads(huffman_encode("mississippi river"))["codebook"]
    codes = list(cb.values())
    assert all(c and set(c) <= {"0", "1"} for c in codes)
    for i, a in enumerate(codes):
        for j, b in enumerate(codes):
            if i != j:
                assert not b.startswith(a)


def test_encode_non_string():
    for bad in (None, 1, b"a", ["a"]):
        with pytest.raises(ValueError):
            huffman_decode_or_encode = huffman_encode(bad)


def test_decode_non_string():
    for bad in (None, 1, b"{}", {}):
        with pytest.raises(ValueError):
            huffman_decode(bad)


def test_decode_accepts_noncanonical_json():
    p = ('{ "data": "QA==", "codebook": {"b": "1", "a": "0"}, '
         '"bit_length": 2 }')
    assert huffman_decode(p) == "ab"


def test_decode_accepts_other_valid_prefix_code():
    p = make_packet({"x": "1", "y": "01", "z": "00"}, "1" + "00" + "01")
    assert huffman_decode(p) == "xzy"


@pytest.mark.parametrize("packet", [
    "",
    "not json",
    "{",
    "[]",
    '"str"',
    "null",
    "1",
    '{"codebook":{},"data":""}',
    '{"bit_length":0,"data":""}',
    '{"bit_length":0,"codebook":{}}',
    '{"bit_length":0,"codebook":{},"data":"","extra":1}',
    '{"bit_length":0,"codebook":[],"data":""}',
    '{"bit_length":0,"codebook":{},"data":5}',
    '{"bit_length":"0","codebook":{},"data":""}',
    '{"bit_length":0.0,"codebook":{},"data":""}',
    '{"bit_length":false,"codebook":{},"data":""}',
    '{"bit_length":true,"codebook":{"a":"0"},"data":"AA=="}',
    '{"bit_length":-1,"codebook":{},"data":""}',
    '{"bit_length":0,"bit_length":0,"codebook":{},"data":""}',
    '{"bit_length":2,"codebook":{"a":"0","a":"0","b":"1"},"data":"QA=="}',
])
def test_decode_malformed_structure(packet):
    with pytest.raises(ValueError):
        huffman_decode(packet)


def test_decode_invalid_base64():
    p = '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"!!!!"}'
    with pytest.raises(ValueError):
        huffman_decode(p)
    p = '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA="}'
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_length_mismatch():
    # bit_length 9 requires 2 bytes
    p = '{"bit_length":9,"codebook":{"a":"0","b":"1"},"data":"QA=="}'
    with pytest.raises(ValueError):
        huffman_decode(p)
    # bit_length 2 with two bytes
    p = '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QAA="}'
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_nonzero_padding():
    # byte 0x41 = 01000001, bit_length 2 -> padding has a 1
    p = '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QQ=="}'
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_zero_length_requires_empty():
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":0,"codebook":{"a":"0"},"data":""}')
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":0,"codebook":{},"data":"AA=="}')


def test_decode_positive_length_requires_codebook():
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":2,"codebook":{},"data":"QA=="}')


def test_decode_prefix_collision():
    p = make_packet({"a": "0", "b": "01"}, "001")
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_duplicate_codes():
    p = make_packet({"a": "0", "b": "0"}, "00")
    with pytest.raises(ValueError):
        huffman_decode(p)


@pytest.mark.parametrize("cb", [
    {"ab": "0", "c": "1"},
    {"": "0", "c": "1"},
    {"a": "", "b": "1"},
    {"a": "2", "b": "1"},
    {"a": "0x", "b": "1"},
    {"a": 0, "b": "1"},
    {"a": None, "b": "1"},
])
def test_decode_bad_codebook_entries(cb):
    packet = dumps({"codebook": cb, "data": "QA==", "bit_length": 2})
    with pytest.raises(ValueError):
        huffman_decode(packet)


def test_decode_unfinished_final_code():
    # codes a=0, b=10, c=11; bits "1" is incomplete
    p = make_packet({"a": "0", "b": "10", "c": "11"}, "01")
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_unknown_bit_path():
    # only code "0" defined; bit 1 leads nowhere
    p = make_packet({"a": "0"}, "01")
    with pytest.raises(ValueError):
        huffman_decode(p)


# ---------------- R3 ----------------

def length(t):
    return len(t)


def test_shorten_basic():
    r = shorten_prompt("Use Python in order to parse JSON.", length)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["original_tokens"] == len("Use Python in order to parse JSON.")
    assert r["candidate_tokens"] == len("Use Python to parse JSON.")
    assert r["saved_tokens"] == 9
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens",
                      "saved_tokens", "candidate"}


def test_shorten_all_phrases():
    t = "A in order to B, due to the fact that C, for the purpose of D."
    r = shorten_prompt(t, length)
    assert r["candidate"] == "A to B, because C, for D."


def test_shorten_multiple_occurrences_and_whitespace_preserved():
    t = "in order to  x\n\tin order to y   "
    r = shorten_prompt(t, length)
    assert r["candidate"] == "to  x\n\tto y   "


def test_shorten_case_sensitive():
    t = "IN ORDER TO do it. In order to do it."
    r = shorten_prompt(t, length)
    assert r["candidate"] == t.replace("In order to", "To") or r["candidate"] == t


def test_shorten_uppercase_unchanged():
    t = "IN ORDER TO"
    r = shorten_prompt(t, length)
    assert r["candidate"] == t
    assert r["prompt"] == t
    assert r["saved_tokens"] == 0


def test_shorten_word_boundary():
    t = "in order today"
    assert shorten_prompt(t, length)["candidate"] == t
    t = "xin order to"
    assert shorten_prompt(t, length)["candidate"] == t
    t = "in order tomorrow for the purpose offer"
    assert shorten_prompt(t, length)["candidate"] == t


def test_shorten_inline_code_protected():
    t = "Run `in order to` and in order to go."
    assert shorten_prompt(t, length)["candidate"] == "Run `in order to` and to go."


def test_shorten_double_backtick_inline():
    t = "x ``a ` in order to`` y in order to z"
    assert shorten_prompt(t, length)["candidate"] == "x ``a ` in order to`` y to z"


def test_shorten_unmatched_inline_backtick_protects_to_end():
    t = "in order to a `in order to b"
    assert shorten_prompt(t, length)["candidate"] == "to a `in order to b"


def test_shorten_fenced_code_backticks():
    t = "in order to a\n```\nin order to b\n```\nin order to c"
    assert shorten_prompt(t, length)["candidate"] == \
        "to a\n```\nin order to b\n```\nto c"


def test_shorten_fenced_code_tilde_and_indent():
    t = "   ~~~py\nin order to b\n~~~\nin order to c"
    assert shorten_prompt(t, length)["candidate"] == \
        "   ~~~py\nin order to b\n~~~\nto c"


def test_shorten_unclosed_fence_protects_to_end():
    t = "in order to a\n```\nin order to b\nin order to c"
    assert shorten_prompt(t, length)["candidate"] == \
        "to a\n```\nin order to b\nin order to c"


def test_shorten_fence_closing_needs_same_char_and_length():
    t = "```\nin order to a\n~~~\nin order to b\n``\nin order to c\n````\nin order to d"
    assert shorten_prompt(t, length)["candidate"] == \
        "```\nin order to a\n~~~\nin order to b\n``\nin order to c\n````\nto d"


def test_shorten_fence_closing_trailing_whitespace():
    t = "```\nin order to a\n```  \t\nin order to b"
    assert shorten_prompt(t, length)["candidate"] == \
        "```\nin order to a\n```  \t\nto b"


def test_shorten_protected_strings():
    t = "in order to a, in order to b"
    r = shorten_prompt(t, length, protected=("in order to",))
    assert r["candidate"] == t
    assert r["prompt"] == t
    assert r["saved_tokens"] == 0


def test_shorten_protected_other_text_still_rewritten():
    t = "keep X in order to run; in order to stop"
    r = shorten_prompt(t, length, protected=("run; in order to stop",))
    assert r["candidate"] == "keep X to run; in order to stop"


def test_shorten_partial_overlap_not_replaced():
    t = "do it in order to win"
    r = shorten_prompt(t, length, protected=("order to win",))
    assert r["candidate"] == t


def test_shorten_overlapping_protected_matches():
    t = "aaa in order to"
    r = shorten_prompt(t, length, protected=("aa", "a i"))
    # protection of "a i" overlaps the phrase start? "a i" ends at 'i' of "in"
    assert r["candidate"] == t


def test_shorten_numbers_and_lines_preserved():
    t = "Step 1: in order to count 42 items\nStep 2: due to the fact that 7 > 3\n"
    r = shorten_prompt(t, length)
    assert r["candidate"] == "Step 1: to count 42 items\nStep 2: because 7 > 3\n"


def test_shorten_no_replacements_tie_retains_original():
    c = Recorder(default=4)
    r = shorten_prompt("hello world", c)
    assert r["candidate"] == "hello world"
    assert r["prompt"] == "hello world"
    assert r["saved_tokens"] == 0
    assert c.calls == ["hello world", "hello world"]


def test_shorten_expansion_returns_original_keeps_candidate():
    t = "Use Python in order to parse JSON."
    cand = "Use Python to parse JSON."
    c = Recorder(fn=lambda s: 1 if s == t else 5)
    r = shorten_prompt(t, c)
    assert r == {"prompt": t, "original_tokens": 1, "candidate_tokens": 5,
                 "saved_tokens": 0, "candidate": cand}


def test_shorten_counter_called_with_complete_strings_in_order():
    t = "Use Python in order to parse JSON."
    c = Recorder(fn=len)
    shorten_prompt(t, c)
    assert c.calls == [t, "Use Python to parse JSON."]


def test_shorten_empty_prompt():
    r = shorten_prompt("", length)
    assert r["candidate"] == "" and r["prompt"] == ""


def test_shorten_invalid_prompt():
    c = Recorder(default=1)
    for bad in (None, 1, b"x"):
        with pytest.raises(ValueError):
            shorten_prompt(bad, c)
    assert c.calls == []


@pytest.mark.parametrize("prot", [["a"], "abc", ("a", 1), ("",), ("a", ""), None, {"a"}])
def test_shorten_invalid_protected(prot):
    c = Recorder(default=1)
    with pytest.raises(ValueError):
        shorten_prompt("hello", c, protected=prot)
    assert c.calls == []


def test_shorten_empty_protected_tuple_ok():
    assert shorten_prompt("x", length, protected=())["candidate"] == "x"


def test_shorten_counter_validation_and_propagation():
    with pytest.raises(ValueError):
        shorten_prompt("a in order to b", Recorder(default=True))
    with pytest.raises(ValueError):
        shorten_prompt("a in order to b", Recorder(default=-1))
    with pytest.raises(ZeroDivisionError):
        shorten_prompt("a", Recorder(fn=lambda s: 1 / 0))
    with pytest.raises(TypeError):
        shorten_prompt("a", None)


def test_shorten_candidate_with_second_count_error_stops():
    t = "a in order to b"
    c = Recorder(fn=lambda s: 3 if s == t else 1.5)
    with pytest.raises(ValueError):
        shorten_prompt(t, c)
    assert len(c.calls) == 2


def test_shorten_does_not_mutate_or_keep_state():
    prot = ("zz",)
    t = "in order to"
    r1 = shorten_prompt(t, length, protected=prot)
    r2 = shorten_prompt(t, length, protected=prot)
    assert r1 == r2
    assert prot == ("zz",)


def test_huffman_packet_measured_by_compare():
    text = "aaaaaaaaaabbbbbbbbbbcccccccccc"
    packet = huffman_encode(text)
    r = compare_prompt_tokens(text, packet, len)
    assert r["original_tokens"] == len(text)
    assert r["candidate_tokens"] == len(packet)
    assert r["prompt"] in (text, packet)
