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


def make_counter(mapping=None, default=None, log=None):
    def counter(s):
        if log is not None:
            log.append(s)
        if mapping is not None and s in mapping:
            return mapping[s]
        return default if default is not None else len(s)

    return counter


def pack(bits):
    padded = bits + "0" * (-len(bits) % 8)
    raw = bytes(int(padded[i:i + 8], 2) for i in range(0, len(padded), 8))
    return base64.b64encode(raw).decode("ascii")


def packet(codebook, bits, bit_length=None, data=None):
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


# ---------------- R1 ----------------

def test_compare_selects_candidate_when_lower():
    r = compare_prompt_tokens("orig", "cand", make_counter({"orig": 20, "cand": 12}))
    assert r == {
        "prompt": "cand",
        "original_tokens": 20,
        "candidate_tokens": 12,
        "saved_tokens": 8,
    }


def test_compare_tie_retains_original():
    r = compare_prompt_tokens("orig", "cand", make_counter({"orig": 5, "cand": 5}))
    assert r == {
        "prompt": "orig",
        "original_tokens": 5,
        "candidate_tokens": 5,
        "saved_tokens": 0,
    }


def test_compare_expansion_retains_original():
    r = compare_prompt_tokens("orig", "cand", make_counter({"orig": 5, "cand": 9}))
    assert r["prompt"] == "orig"
    assert r["original_tokens"] == 5
    assert r["candidate_tokens"] == 9
    assert r["saved_tokens"] == 0


def test_compare_exact_keys():
    r = compare_prompt_tokens("a", "b", make_counter())
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens", "saved_tokens"}


def test_compare_zero_counts_valid():
    r = compare_prompt_tokens("a", "b", make_counter({"a": 0, "b": 0}))
    assert r["saved_tokens"] == 0 and r["prompt"] == "a"
    r = compare_prompt_tokens("a", "b", make_counter({"a": 3, "b": 0}))
    assert r["prompt"] == "b" and r["saved_tokens"] == 3


def test_compare_empty_strings_allowed():
    r = compare_prompt_tokens("", "", make_counter())
    assert r["prompt"] == "" and r["saved_tokens"] == 0
    r = compare_prompt_tokens("abc", "", make_counter())
    assert r["prompt"] == "" and r["saved_tokens"] == 3


def test_compare_calls_once_each_original_first():
    log = []
    compare_prompt_tokens("orig", "cand", make_counter(log=log))
    assert log == ["orig", "cand"]


def test_compare_equal_strings_still_two_calls():
    log = []
    compare_prompt_tokens("same", "same", make_counter(log=log))
    assert log == ["same", "same"]


@pytest.mark.parametrize("orig,cand", [(1, "x"), ("x", 1), (None, "x"), ("x", None), (b"x", "x"), ("x", ["x"])])
def test_compare_non_string_raises_before_counter(orig, cand):
    log = []
    with pytest.raises(ValueError):
        compare_prompt_tokens(orig, cand, make_counter(log=log))
    assert log == []


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None, 2.0])
def test_compare_invalid_original_count_stops_immediately(bad):
    log = []
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", make_counter({"a": bad}, log=log))
    assert log == ["a"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_invalid_candidate_count(bad):
    log = []
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", make_counter({"a": 3, "b": bad}, log=log))
    assert log == ["a", "b"]


def test_compare_counter_exception_propagates_unchanged():
    class Boom(Exception):
        pass

    err = Boom("x")
    log = []

    def counter(s):
        log.append(s)
        raise err

    with pytest.raises(Boom) as ei:
        compare_prompt_tokens("a", "b", counter)
    assert ei.value is err
    assert log == ["a"]


def test_compare_counter_exception_on_candidate_propagates():
    def counter(s):
        if s == "b":
            raise KeyError("nope")
        return 1

    with pytest.raises(KeyError):
        compare_prompt_tokens("a", "b", counter)


def test_compare_non_callable_counter_type_error():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", 5)


# ---------------- R2 ----------------

def test_encode_empty():
    p = huffman_encode("")
    assert p == '{"bit_length":0,"codebook":{},"data":""}'
    assert huffman_decode(p) == ""


def test_encode_single_char_repeated():
    p = huffman_encode("aaaa")
    assert json.loads(p) == {"codebook": {"a": "0"}, "data": "AA==", "bit_length": 4}
    assert huffman_decode(p) == "aaaa"


def test_encode_ab_exact_packet():
    p = huffman_encode("ab")
    assert p == '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'
    assert huffman_decode(p) == "ab"


def test_encode_tie_breaking_abc():
    p = huffman_encode("abc")
    d = json.loads(p)
    assert d["codebook"] == {"c": "0", "a": "10", "b": "11"}
    assert d["bit_length"] == 5
    assert d["data"] == "sA=="
    assert huffman_decode(p) == "abc"


def test_encode_frequency_ordering_aabbc():
    d = json.loads(huffman_encode("aabbc"))
    assert d["codebook"] == {"b": "0", "c": "10", "a": "11"}


def test_encode_format_is_compact_sorted_ascii():
    text = "snowman ☃ and café\n"
    p = huffman_encode(text)
    d = json.loads(p)
    assert p == json.dumps(d, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    assert p.isascii()
    assert set(d) == {"codebook", "data", "bit_length"}


def test_roundtrip_unicode():
    text = "snowman ☃ and café\n"
    assert huffman_decode(huffman_encode(text)) == text


@pytest.mark.parametrize(
    "text",
    ["", "a", "aaaa", "ab", "hello world", "  \t\n", "日本語のテキスト", "emoji 😀😀 ok", "The quick brown fox jumps over the lazy dog. " * 5, '"quoted" \\ back'],
)
def test_roundtrip_various(text):
    assert huffman_decode(huffman_encode(text)) == text


def test_encode_deterministic():
    t = "determinism matters: ééé ☃☃ abcabc"
    assert huffman_encode(t) == huffman_encode(t)


def test_encode_prefix_free_and_nonempty_codes():
    d = json.loads(huffman_encode("the rain in spain stays mainly"))
    codes = list(d["codebook"].values())
    assert all(c and set(c) <= {"0", "1"} for c in codes)
    for i, a in enumerate(codes):
        for j, b in enumerate(codes):
            if i != j:
                assert not b.startswith(a)


def test_encode_bit_length_matches_codes():
    t = "mississippi"
    d = json.loads(huffman_encode(t))
    total = sum(len(d["codebook"][c]) for c in t)
    assert d["bit_length"] == total
    assert len(base64.b64decode(d["data"])) == math.ceil(total / 8)


def test_encode_non_string():
    for bad in (None, 1, b"a", ["a"]):
        with pytest.raises(ValueError):
            huffman_encode(bad)


def test_decode_non_string():
    for bad in (None, 1, b"{}", {}):
        with pytest.raises(ValueError):
            huffman_decode(bad)


def test_decode_valid_noncanonical_formatting_and_codebook():
    cb = {"x": "0", "y": "10", "z": "11"}
    bits = "0" + "10" + "11" + "0"
    d = {"bit_length": len(bits), "data": pack(bits), "codebook": cb}
    p = json.dumps(d, indent=2)
    assert huffman_decode(p) == "xyzx"


def test_decode_nonoptimal_codebook_accepted():
    cb = {"a": "00", "b": "01"}
    assert huffman_decode(packet(cb, "0001")) == "ab"


def test_decode_empty_codebook_packet_only_with_zero_length():
    assert huffman_decode('{"bit_length":0,"codebook":{},"data":""}') == ""


@pytest.mark.parametrize(
    "p",
    [
        "",
        "not json",
        "{",
        "[]",
        "null",
        '"str"',
        "1",
        '{"bit_length":0,"codebook":{},"data":"","bit_length":0}',
        '{"bit_length":2,"codebook":{"a":"0","a":"1"},"data":"QA=="}',
        '{"codebook":{},"data":""}',
        '{"bit_length":0,"data":""}',
        '{"bit_length":0,"codebook":{}}',
        '{"bit_length":0,"codebook":{},"data":"","extra":1}',
        '{"bit_length":0,"codebook":[],"data":""}',
        '{"bit_length":0,"codebook":{},"data":5}',
        '{"bit_length":"0","codebook":{},"data":""}',
        '{"bit_length":0.0,"codebook":{},"data":""}',
        '{"bit_length":false,"codebook":{},"data":""}',
        '{"bit_length":true,"codebook":{"a":"0"},"data":"gA=="}',
        '{"bit_length":-1,"codebook":{},"data":""}',
    ],
)
def test_decode_malformed_structure(p):
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_invalid_base64():
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"!!!!"}')
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA="}')


def test_decode_prefix_collision():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "01"}, "01"))


def test_decode_duplicate_codes():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "0"}, "00"))


def test_decode_invalid_code_values():
    for bad in ("", "2", "01x", 0, None, ["0"]):
        with pytest.raises(ValueError):
            huffman_decode(
                json.dumps({"bit_length": 1, "codebook": {"a": bad}, "data": "AA=="})
            )


def test_decode_multichar_or_empty_key():
    for key in ("ab", ""):
        with pytest.raises(ValueError):
            huffman_decode(
                json.dumps({"bit_length": 1, "codebook": {key: "0"}, "data": "AA=="})
            )


def test_decode_bad_padding():
    # bits "0" with nonzero trailing padding bit
    raw = base64.b64encode(bytes([0b01000000])).decode()
    p = json.dumps({"bit_length": 1, "codebook": {"a": "0"}, "data": raw})
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_length_inconsistent():
    p = json.dumps({"bit_length": 9, "codebook": {"a": "0"}, "data": "AA=="})
    with pytest.raises(ValueError):
        huffman_decode(p)
    p = json.dumps({"bit_length": 1, "codebook": {"a": "0"}, "data": "AAA="})
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_zero_length_requires_empty():
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":0,"codebook":{"a":"0"},"data":""}')
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":0,"codebook":{},"data":"AA=="}')


def test_decode_positive_length_requires_codebook():
    with pytest.raises(ValueError):
        huffman_decode('{"bit_length":1,"codebook":{},"data":"AA=="}')


def test_decode_unfinished_final_code():
    cb = {"a": "00", "b": "01", "c": "1"}
    with pytest.raises(ValueError):
        huffman_decode(packet(cb, "000"))


def test_decode_unknown_bit_path():
    cb = {"a": "00", "b": "01"}
    with pytest.raises(ValueError):
        huffman_decode(packet(cb, "10"))


# ---------------- R3 ----------------

def test_shorten_basic_example():
    r = shorten_prompt("Use Python in order to parse JSON.", len)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["original_tokens"] == len("Use Python in order to parse JSON.")
    assert r["candidate_tokens"] == len("Use Python to parse JSON.")
    assert r["saved_tokens"] == 9
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens", "saved_tokens", "candidate"}


def test_shorten_all_replacements():
    text = "Do it in order to win, due to the fact that it is good, for the purpose of fun."
    r = shorten_prompt(text, len)
    assert r["candidate"] == "Do it to win, because it is good, for fun."


def test_shorten_multiple_occurrences():
    r = shorten_prompt("in order to a, in order to b", len)
    assert r["candidate"] == "to a, to b"


def test_shorten_case_sensitive():
    r = shorten_prompt("IN ORDER TO act. In order to act.", len)
    assert r["candidate"] == "IN ORDER TO act. In order to act."
    assert r["prompt"] == "IN ORDER TO act. In order to act."
    assert r["saved_tokens"] == 0


def test_shorten_word_boundary():
    for text in ["in order today", "xin order to", "in order tomorrow", "in order to_x"]:
        r = shorten_prompt(text, len)
        assert r["candidate"] == text


def test_shorten_boundary_with_punctuation_and_edges():
    assert shorten_prompt("in order to", len)["candidate"] == "to"
    assert shorten_prompt("(in order to)", len)["candidate"] == "(to)"


def test_shorten_whitespace_and_numbers_preserved():
    text = "Step 1:  in order to  go\n\n  Step 2:\t300 items in order to stop"
    r = shorten_prompt(text, len)
    assert r["candidate"] == "Step 1:  to  go\n\n  Step 2:\t300 items to stop"


def test_shorten_fenced_code_protected():
    text = "```\nin order to\n```\nin order to go"
    r = shorten_prompt(text, len)
    assert r["candidate"] == "```\nin order to\n```\nto go"


def test_shorten_fenced_code_with_language_and_indent():
    text = "  ```python\nin order to x\n  ```  \nin order to y"
    r = shorten_prompt(text, len)
    assert r["candidate"] == "  ```python\nin order to x\n  ```  \nto y"


def test_shorten_tilde_fence_not_closed_by_backticks():
    text = "~~~\nin order to\n```\nin order to\n~~~\nin order to z"
    r = shorten_prompt(text, len)
    assert r["candidate"] == "~~~\nin order to\n```\nin order to\n~~~\nto z"


def test_shorten_fence_close_needs_length():
    text = "````\nin order to\n```\nin order to\n````\nin order to z"
    r = shorten_prompt(text, len)
    assert r["candidate"] == "````\nin order to\n```\nin order to\n````\nto z"


def test_shorten_unclosed_fence_protects_to_end():
    text = "in order to a\n```\nin order to b\nin order to c"
    r = shorten_prompt(text, len)
    assert r["candidate"] == "to a\n```\nin order to b\nin order to c"


def test_shorten_inline_code_protected():
    r = shorten_prompt("`in order to` in order to", len)
    assert r["candidate"] == "`in order to` to"


def test_shorten_double_backtick_inline():
    r = shorten_prompt("``a ` in order to`` in order to", len)
    assert r["candidate"] == "``a ` in order to`` to"


def test_shorten_unmatched_inline_protects_to_end():
    r = shorten_prompt("in order to `in order to and more", len)
    assert r["candidate"] == "to `in order to and more"


def test_shorten_protected_strings():
    text = "in order to a; in order to b"
    r = shorten_prompt(text, len, protected=("in order to",))
    assert r["candidate"] == text
    assert r["prompt"] == text


def test_shorten_protected_only_specific_text():
    text = "KEEP in order to; in order to go"
    r = shorten_prompt(text, len, protected=("KEEP in order to",))
    assert r["candidate"] == "KEEP in order to; to go"


def test_shorten_protected_partial_overlap_not_replaced():
    text = "in order to go"
    r = shorten_prompt(text, len, protected=("order to go",))
    assert r["candidate"] == text


def test_shorten_protected_overlapping_matches():
    text = "aaa in order to"
    r = shorten_prompt(text, len, protected=("aa", "aaa", "r to"))
    assert r["candidate"] == text


def test_shorten_overlapping_protected_occurrences():
    text = "xx in order to xx"
    r = shorten_prompt(text, len, protected=("o xx", "to x"))
    assert r["candidate"] == text


def test_shorten_no_replacements_candidate_equals_original():
    log = []
    r = shorten_prompt("nothing to change here", make_counter(log=log))
    assert r["candidate"] == "nothing to change here"
    assert r["prompt"] == "nothing to change here"
    assert r["saved_tokens"] == 0
    assert log == ["nothing to change here", "nothing to change here"]


def test_shorten_counter_call_order():
    log = []
    shorten_prompt("a in order to b", make_counter(log=log))
    assert log == ["a in order to b", "a to b"]


def test_shorten_tie_returns_original_but_keeps_candidate():
    text = "go in order to stop"
    r = shorten_prompt(text, lambda s: 7)
    assert r["prompt"] == text
    assert r["candidate"] == "go to stop"
    assert r["saved_tokens"] == 0
    assert r["original_tokens"] == 7 and r["candidate_tokens"] == 7


def test_shorten_expansion_returns_original():
    text = "go in order to stop"
    counts = {text: 3, "go to stop": 10}
    r = shorten_prompt(text, make_counter(counts))
    assert r["prompt"] == text
    assert r["candidate"] == "go to stop"
    assert r["saved_tokens"] == 0
    assert r["candidate_tokens"] == 10


def test_shorten_empty_prompt():
    r = shorten_prompt("", len)
    assert r["prompt"] == "" and r["candidate"] == ""


@pytest.mark.parametrize("bad", [None, 1, b"x", ["x"]])
def test_shorten_non_string_prompt(bad):
    log = []
    with pytest.raises(ValueError):
        shorten_prompt(bad, make_counter(log=log))
    assert log == []


@pytest.mark.parametrize("bad", [["a"], "a", None, {"a"}, ("a", 1), ("",), ("a", ""), (None,)])
def test_shorten_invalid_protected(bad):
    log = []
    with pytest.raises(ValueError):
        shorten_prompt("text", make_counter(log=log), protected=bad)
    assert log == []


def test_shorten_empty_protected_tuple_ok():
    assert shorten_prompt("in order to x", len, protected=())["candidate"] == "to x"


def test_shorten_invalid_count_propagates_value_error():
    with pytest.raises(ValueError):
        shorten_prompt("in order to x", lambda s: True)
    with pytest.raises(ValueError):
        shorten_prompt("in order to x", lambda s: -1)
    with pytest.raises(ValueError):
        shorten_prompt("in order to x", lambda s: 1.5)


def test_shorten_counter_exception_propagates():
    class Boom(Exception):
        pass

    def counter(s):
        raise Boom()

    with pytest.raises(Boom):
        shorten_prompt("in order to x", counter)


def test_shorten_non_callable_counter():
    with pytest.raises(TypeError):
        shorten_prompt("in order to x", None)


def test_shorten_does_not_mutate_or_keep_state():
    protected = ("abc",)
    r1 = shorten_prompt("in order to abc", len, protected=protected)
    r2 = shorten_prompt("in order to abc", len, protected=protected)
    assert r1 == r2
    assert protected == ("abc",)


def test_shorten_unicode_word_boundary():
    # 'é' is a word character, so no boundary between it and 'in'
    text = "éin order to go"
    assert shorten_prompt(text, len)["candidate"] == text
    assert shorten_prompt("café in order to go", len)["candidate"] == "café to go"
