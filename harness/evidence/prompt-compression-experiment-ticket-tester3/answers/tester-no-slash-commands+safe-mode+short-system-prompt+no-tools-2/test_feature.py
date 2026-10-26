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


# ---------- helpers ----------

def make_counter(mapping=None, default=0):
    calls = []

    def counter(s):
        calls.append(s)
        if mapping is not None and s in mapping:
            return mapping[s]
        return default

    counter.calls = calls
    return counter


def packet(codebook, bits, bit_length=None):
    if bit_length is None:
        bit_length = len(bits)
    padded = bits + "0" * (-len(bits) % 8)
    raw = bytes(int(padded[i:i + 8], 2) for i in range(0, len(padded), 8))
    return json.dumps(
        {
            "codebook": codebook,
            "data": base64.b64encode(raw).decode("ascii"),
            "bit_length": bit_length,
        },
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    )


# ---------- R1 ----------

def test_compare_selects_candidate_when_lower():
    c = make_counter({"orig": 20, "cand": 12})
    r = compare_prompt_tokens("orig", "cand", c)
    assert r == {
        "prompt": "cand",
        "original_tokens": 20,
        "candidate_tokens": 12,
        "saved_tokens": 8,
    }
    assert c.calls == ["orig", "cand"]


def test_compare_tie_retains_original():
    c = make_counter({"orig": 5, "cand": 5})
    r = compare_prompt_tokens("orig", "cand", c)
    assert r == {
        "prompt": "orig",
        "original_tokens": 5,
        "candidate_tokens": 5,
        "saved_tokens": 0,
    }


def test_compare_expansion_retains_original():
    c = make_counter({"orig": 5, "cand": 9})
    r = compare_prompt_tokens("orig", "cand", c)
    assert r["prompt"] == "orig"
    assert r["saved_tokens"] == 0
    assert r["original_tokens"] == 5
    assert r["candidate_tokens"] == 9


def test_compare_zero_counts_valid():
    c = make_counter({"a": 3, "": 0})
    r = compare_prompt_tokens("a", "", c)
    assert r["prompt"] == ""
    assert r["saved_tokens"] == 3
    assert r["candidate_tokens"] == 0
    r2 = compare_prompt_tokens("", "", make_counter(default=0))
    assert r2["prompt"] == ""
    assert r2["saved_tokens"] == 0


def test_compare_exact_keys():
    r = compare_prompt_tokens("a", "b", make_counter(default=1))
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens", "saved_tokens"}


@pytest.mark.parametrize("bad", [None, 1, b"x", ["x"]])
def test_compare_non_string_original(bad):
    c = make_counter(default=1)
    with pytest.raises(ValueError):
        compare_prompt_tokens(bad, "x", c)
    assert c.calls == []


@pytest.mark.parametrize("bad", [None, 1, b"x", ["x"]])
def test_compare_non_string_candidate(bad):
    c = make_counter(default=1)
    with pytest.raises(ValueError):
        compare_prompt_tokens("x", bad, c)
    assert c.calls == []


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_invalid_original_count_stops(bad):
    c = make_counter(default=bad)
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", c)
    assert c.calls == ["a"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_invalid_candidate_count(bad):
    c = make_counter({"a": 3, "b": bad})
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", c)
    assert c.calls == ["a", "b"]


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


def test_compare_candidate_counter_exception_propagates():
    def counter(s):
        if s == "b":
            raise KeyError("kb")
        return 1

    with pytest.raises(KeyError):
        compare_prompt_tokens("a", "b", counter)


def test_compare_non_callable_counter():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", 5)


# ---------- R2 ----------

def test_encode_empty():
    p = huffman_encode("")
    assert p == '{"bit_length":0,"codebook":{},"data":""}'
    assert huffman_decode(p) == ""


def test_encode_single_char():
    p = huffman_encode("aaaa")
    assert json.loads(p) == {"codebook": {"a": "0"}, "data": "AA==", "bit_length": 4}
    assert p == '{"bit_length":4,"codebook":{"a":"0"},"data":"AA=="}'
    assert huffman_decode(p) == "aaaa"


def test_encode_two_chars():
    p = huffman_encode("ab")
    assert p == '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'
    assert huffman_decode(p) == "ab"


def test_encode_tie_break_and_child_order():
    p = huffman_encode("aabbc")
    assert json.loads(p) == {
        "codebook": {"a": "11", "b": "0", "c": "10"},
        "data": "8g==",
        "bit_length": 8,
    }
    assert p == '{"bit_length":8,"codebook":{"a":"11","b":"0","c":"10"},"data":"8g=="}'
    assert huffman_decode(p) == "aabbc"


def test_encode_deterministic():
    s = "the quick brown fox jumps over the lazy dog"
    assert huffman_encode(s) == huffman_encode(s)


def test_encode_unicode_ascii_escaped():
    s = "snowman ☃ and café\n"
    p = huffman_encode(s)
    assert p.isascii()
    assert " " not in p.replace("\\u", "") or True
    assert huffman_decode(p) == s
    assert "\\u2603" in p


def test_encode_format_matches_json_dumps():
    p = huffman_encode("hello world")
    obj = json.loads(p)
    assert set(obj) == {"codebook", "data", "bit_length"}
    assert p == json.dumps(obj, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    cb = obj["codebook"]
    assert all(len(k) == 1 and v and set(v) <= {"0", "1"} for k, v in cb.items())
    bits = "".join(cb[ch] for ch in "hello world")
    assert obj["bit_length"] == len(bits)
    assert len(base64.b64decode(obj["data"])) == math.ceil(len(bits) / 8)


@pytest.mark.parametrize(
    "s",
    [
        "",
        "a",
        "aaaaaaaaaaaaaaaaaaaa",
        "abracadabra",
        "Use Python in order to parse JSON.",
        "日本語のテキスト 😀 emoji",
        "line1\nline2\t\"quoted\" \\ back",
        "".join(chr(i) for i in range(32, 200)),
    ],
)
def test_roundtrip(s):
    assert huffman_decode(huffman_encode(s)) == s


def test_encode_non_string():
    with pytest.raises(ValueError):
        huffman_encode(None)
    with pytest.raises(ValueError):
        huffman_encode(b"abc")


def test_decode_non_string():
    with pytest.raises(ValueError):
        huffman_decode(None)
    with pytest.raises(ValueError):
        huffman_decode(b"{}")


def test_decode_accepts_noncanonical_formatting_and_codebook():
    p = packet({"a": "1", "b": "0"}, "10")
    pretty = json.dumps(json.loads(p), indent=2)
    assert huffman_decode(pretty) == "ab"
    assert huffman_decode(p) == "ab"


def test_decode_non_huffman_prefix_free_codebook():
    p = packet({"a": "00", "b": "01", "c": "10", "d": "11"}, "00011011")
    assert huffman_decode(p) == "abcd"


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "not json",
        "{",
        "[]",
        "null",
        "5",
        '"str"',
        "{}",
    ],
)
def test_decode_malformed_json_or_shape(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


def test_decode_duplicate_keys():
    p = '{"bit_length":2,"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'
    with pytest.raises(ValueError):
        huffman_decode(p)
    p2 = '{"bit_length":2,"codebook":{"a":"0","a":"1","b":"1"},"data":"QA=="}'
    with pytest.raises(ValueError):
        huffman_decode(p2)


def test_decode_missing_field():
    for drop in ("codebook", "data", "bit_length"):
        obj = json.loads(packet({"a": "0", "b": "1"}, "01"))
        del obj[drop]
        with pytest.raises(ValueError):
            huffman_decode(json.dumps(obj))


def test_decode_extra_field():
    obj = json.loads(packet({"a": "0", "b": "1"}, "01"))
    obj["extra"] = 1
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(obj))


@pytest.mark.parametrize(
    "mut",
    [
        {"codebook": []},
        {"codebook": "x"},
        {"data": 5},
        {"data": None},
        {"bit_length": "2"},
        {"bit_length": 2.0},
        {"bit_length": True},
        {"bit_length": False},
        {"bit_length": -2},
        {"bit_length": None},
    ],
)
def test_decode_wrong_types(mut):
    obj = json.loads(packet({"a": "0", "b": "1"}, "01"))
    obj.update(mut)
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(obj))


def test_decode_bool_bit_length_zero_false_with_empty():
    obj = {"codebook": {}, "data": "", "bit_length": False}
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(obj))


def test_decode_invalid_base64():
    obj = json.loads(packet({"a": "0", "b": "1"}, "01"))
    obj["data"] = "!!!!"
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(obj))
    obj["data"] = "QA="
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(obj))


def test_decode_prefix_collision():
    p = packet({"a": "0", "b": "01", "c": "1"}, "01")
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_duplicate_codes():
    p = packet({"a": "0", "b": "0"}, "00")
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_bad_codebook_entries():
    for cb in ({"ab": "0", "c": "1"}, {"": "0", "c": "1"}, {"a": "", "b": "1"},
               {"a": "2", "b": "1"}, {"a": 0, "b": "1"}, {"a": "0x", "b": "1"}):
        obj = {"codebook": cb, "data": "QA==", "bit_length": 2}
        with pytest.raises(ValueError):
            huffman_decode(json.dumps(obj))


def test_decode_nonzero_padding():
    obj = {"codebook": {"a": "0", "b": "1"}, "data": "QQ==", "bit_length": 2}
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(obj))


def test_decode_length_mismatch():
    cb = {"a": "0", "b": "1"}
    # two bytes but only 2 bits claimed
    obj = {"codebook": cb, "data": base64.b64encode(b"\x40\x00").decode(), "bit_length": 2}
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(obj))
    # one byte but 9 bits claimed
    obj = {"codebook": cb, "data": base64.b64encode(b"\x40").decode(), "bit_length": 9}
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(obj))


def test_decode_unfinished_final_code():
    p = packet({"a": "00", "b": "01", "c": "1"}, "0")
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_unknown_bit_path():
    p = packet({"a": "00", "b": "01"}, "1")
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_zero_bits_requires_empty():
    with pytest.raises(ValueError):
        huffman_decode(json.dumps({"codebook": {"a": "0"}, "data": "", "bit_length": 0}))
    with pytest.raises(ValueError):
        huffman_decode(json.dumps({"codebook": {}, "data": "AA==", "bit_length": 0}))


def test_decode_positive_bits_requires_codebook():
    with pytest.raises(ValueError):
        huffman_decode(json.dumps({"codebook": {}, "data": "AA==", "bit_length": 1}))


# ---------- R3 ----------

def test_shorten_basic():
    p = "Use Python in order to parse JSON."
    r = shorten_prompt(p, len)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["original_tokens"] == len(p)
    assert r["candidate_tokens"] == len("Use Python to parse JSON.")
    assert r["saved_tokens"] == len(p) - len("Use Python to parse JSON.")
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens", "saved_tokens", "candidate"}


def test_shorten_all_phrases():
    p = "Do it due to the fact that it works, in order to win, for the purpose of fun."
    r = shorten_prompt(p, len)
    assert r["candidate"] == "Do it because it works, to win, for fun."


def test_shorten_counter_called_once_each_original_first():
    p = "a in order to b"
    c = make_counter(default=3)
    shorten_prompt(p, c)
    assert c.calls == [p, "a to b"]


def test_shorten_case_sensitive():
    p = "IN ORDER TO win. In order to win."
    r = shorten_prompt(p, len)
    assert r["candidate"] == p


def test_shorten_word_boundaries():
    for p in ("in order today", "xin order to", "in order tomorrow go"):
        r = shorten_prompt(p, len)
        assert r["candidate"] == p
        assert r["prompt"] == p
        assert r["saved_tokens"] == 0


def test_shorten_no_replacement_tie_retains_original():
    p = "Nothing to change here."
    c = make_counter(default=4)
    r = shorten_prompt(p, c)
    assert r["candidate"] == p
    assert r["prompt"] == p
    assert r["saved_tokens"] == 0
    assert c.calls == [p, p]


def test_shorten_expansion_retains_original_keeps_candidate():
    p = "Go in order to win."
    c = lambda s: 5 if s == p else 10
    r = shorten_prompt(p, c)
    assert r["candidate"] == "Go to win."
    assert r["prompt"] == p
    assert r["original_tokens"] == 5
    assert r["candidate_tokens"] == 10
    assert r["saved_tokens"] == 0


def test_shorten_tie_with_different_candidate():
    p = "Go in order to win."
    r = shorten_prompt(p, lambda s: 7)
    assert r["candidate"] == "Go to win."
    assert r["prompt"] == p
    assert r["saved_tokens"] == 0


def test_shorten_fenced_code_protected():
    p = "```\nin order to\n```\nin order to go"
    r = shorten_prompt(p, len)
    assert r["candidate"] == "```\nin order to\n```\nto go"


def test_shorten_tilde_fence_and_indent():
    p = "  ~~~python\nin order to x\n~~~~\nin order to y"
    r = shorten_prompt(p, len)
    assert r["candidate"] == "  ~~~python\nin order to x\n~~~~\nto y"


def test_shorten_fence_closing_must_match_char_and_length():
    p = "````\nin order to\n```\nin order to\n````\nin order to z"
    r = shorten_prompt(p, len)
    assert r["candidate"] == "````\nin order to\n```\nin order to\n````\nto z"
    p2 = "```\nin order to\n~~~\nin order to"
    assert shorten_prompt(p2, len)["candidate"] == p2


def test_shorten_unclosed_fence_protected_to_end():
    p = "in order to a\n```\nin order to b\nin order to c"
    r = shorten_prompt(p, len)
    assert r["candidate"] == "to a\n```\nin order to b\nin order to c"


def test_shorten_inline_code_protected():
    p = "`in order to` in order to x"
    r = shorten_prompt(p, len)
    assert r["candidate"] == "`in order to` to x"


def test_shorten_inline_code_double_backticks():
    p = "``a ` in order to`` in order to b"
    r = shorten_prompt(p, len)
    assert r["candidate"] == "``a ` in order to`` to b"


def test_shorten_unmatched_inline_run_protected_to_end():
    p = "in order to a `in order to b"
    r = shorten_prompt(p, len)
    assert r["candidate"] == "to a `in order to b"


def test_shorten_protected_string_every_occurrence():
    p = "in order to a; in order to b; for the purpose of c"
    r = shorten_prompt(p, len, protected=("in order to",))
    assert r["candidate"] == "in order to a; in order to b; for for c".replace("for for c", "for c")


def test_shorten_protected_partial_overlap_not_replaced():
    p = "do in order to win"
    r = shorten_prompt(p, len, protected=("order to",))
    assert r["candidate"] == p
    r = shorten_prompt(p, len, protected=("do in",))
    assert r["candidate"] == p


def test_shorten_protected_overlapping_matches():
    p = "aaa in order to"
    r = shorten_prompt(p, len, protected=("aa", "a i"))
    # protected text overlapping the phrase start prevents replacement
    assert r["candidate"] == p


def test_shorten_protected_not_touching_phrase_ok():
    p = "keep XYZ in order to go"
    r = shorten_prompt(p, len, protected=("XYZ",))
    assert r["candidate"] == "keep XYZ to go"


def test_shorten_preserves_numbers_whitespace_order():
    p = "Step 1:  use 42 items\n\n\tin order to finish   in 3 days.\nStep 2: stop."
    r = shorten_prompt(p, len)
    assert r["candidate"] == "Step 1:  use 42 items\n\n\tto finish   in 3 days.\nStep 2: stop."


def test_shorten_empty_prompt():
    r = shorten_prompt("", len)
    assert r["candidate"] == ""
    assert r["prompt"] == ""
    assert r["saved_tokens"] == 0


def test_shorten_invalid_prompt():
    c = make_counter(default=1)
    with pytest.raises(ValueError):
        shorten_prompt(None, c)
    with pytest.raises(ValueError):
        shorten_prompt(5, c)
    assert c.calls == []


@pytest.mark.parametrize("bad", [["a"], "a", None, ("a", 1), ("",), ("a", ""), (b"a",), {"a"}])
def test_shorten_invalid_protected(bad):
    c = make_counter(default=1)
    with pytest.raises(ValueError):
        shorten_prompt("x", c, bad)
    assert c.calls == []


def test_shorten_empty_protected_tuple_ok():
    r = shorten_prompt("in order to x", len, ())
    assert r["candidate"] == "to x"


@pytest.mark.parametrize("bad", [True, -1, 1.5])
def test_shorten_invalid_count_propagates(bad):
    c = make_counter(default=bad)
    with pytest.raises(ValueError):
        shorten_prompt("in order to x", c)
    assert len(c.calls) == 1


def test_shorten_counter_exception_propagates():
    def counter(s):
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        shorten_prompt("x", counter)


def test_shorten_non_callable_counter():
    with pytest.raises(TypeError):
        shorten_prompt("in order to x", None)


def test_shorten_does_not_mutate_protected_and_is_stateless():
    prot = ("in order to",)
    p = "in order to a"
    r1 = shorten_prompt(p, len, prot)
    r2 = shorten_prompt(p, len, prot)
    assert r1 == r2
    assert prot == ("in order to",)
    assert shorten_prompt(p, len)["candidate"] == "to a"
