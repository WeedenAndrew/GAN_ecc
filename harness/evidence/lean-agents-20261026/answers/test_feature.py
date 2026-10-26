import json
import base64
import pytest
from feature import (
    compare_prompt_tokens,
    huffman_encode,
    huffman_decode,
    shorten_prompt,
)


def mk(d):
    def c(s):
        return d[s]
    return c


def packet(codebook, data, bl):
    return json.dumps({"codebook": codebook, "data": data, "bit_length": bl})


def b64(b):
    return base64.b64encode(b).decode()


# ---------- R1 ----------
def test_compare_selects_candidate():
    r = compare_prompt_tokens("o", "c", mk({"o": 20, "c": 12}))
    assert r == {"prompt": "c", "original_tokens": 20,
                 "candidate_tokens": 12, "saved_tokens": 8}


def test_compare_one_less():
    r = compare_prompt_tokens("o", "c", mk({"o": 13, "c": 12}))
    assert r["prompt"] == "c" and r["saved_tokens"] == 1


def test_compare_tie_and_expansion():
    r = compare_prompt_tokens("o", "c", mk({"o": 12, "c": 12}))
    assert r == {"prompt": "o", "original_tokens": 12,
                 "candidate_tokens": 12, "saved_tokens": 0}
    r = compare_prompt_tokens("o", "c", mk({"o": 12, "c": 13}))
    assert r["prompt"] == "o" and r["saved_tokens"] == 0
    assert r["candidate_tokens"] == 13


def test_compare_zero_counts_and_empty():
    r = compare_prompt_tokens("", "", lambda s: 0)
    assert r["prompt"] == "" and r["saved_tokens"] == 0
    r = compare_prompt_tokens("a", "", mk({"a": 1, "": 0}))
    assert r["prompt"] == "" and r["saved_tokens"] == 1


def test_compare_call_order_once():
    calls = []

    def c(s):
        calls.append(s)
        return 5
    compare_prompt_tokens("o", "c", c)
    assert calls == ["o", "c"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_bad_count_original_stops(bad):
    calls = []

    def c(s):
        calls.append(s)
        return bad
    with pytest.raises(ValueError):
        compare_prompt_tokens("o", "c", c)
    assert calls == ["o"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5])
def test_compare_bad_count_candidate(bad):
    def c(s):
        return 3 if s == "o" else bad
    with pytest.raises(ValueError):
        compare_prompt_tokens("o", "c", c)


@pytest.mark.parametrize("o,c", [(1, "a"), ("a", 1), (None, "a"), ("a", b"a")])
def test_compare_non_string(o, c):
    calls = []

    def f(s):
        calls.append(s)
        return 1
    with pytest.raises(ValueError):
        compare_prompt_tokens(o, c, f)
    assert calls == []


def test_compare_counter_exception_propagates():
    class Boom(Exception):
        pass
    calls = []

    def c(s):
        calls.append(s)
        raise Boom("x")
    with pytest.raises(Boom):
        compare_prompt_tokens("o", "c", c)
    assert calls == ["o"]


def test_compare_noncallable():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", 5)


# ---------- R2 ----------
def test_huffman_empty():
    p = huffman_encode("")
    assert p == '{"bit_length":0,"codebook":{},"data":""}'
    assert huffman_decode(p) == ""


def test_huffman_single_char():
    p = huffman_encode("aaaa")
    d = json.loads(p)
    assert d["codebook"] == {"a": "0"}
    assert d["bit_length"] == 4
    assert d["data"] == b64(bytes([0]))
    assert huffman_decode(p) == "aaaa"


def test_huffman_one_char():
    p = huffman_encode("a")
    assert json.loads(p)["bit_length"] == 1
    assert huffman_decode(p) == "a"


def test_huffman_ab():
    p = huffman_encode("ab")
    d = json.loads(p)
    assert d["codebook"] == {"a": "0", "b": "1"}
    assert d["bit_length"] == 2
    assert d["data"] == b64(bytes([0b01000000]))
    assert p == ('{"bit_length":2,"codebook":{"a":"0","b":"1"},'
                 '"data":"QA=="}')
    assert huffman_decode(p) == "ab"


def test_huffman_tiebreak_tree():
    # a:1 b:1 c:2 -> merge a,b (a left) ->(2, min a); then c(2,min c) vs ab(2,min a): ab first
    p = huffman_encode("abcc")
    cb = json.loads(p)["codebook"]
    # ab node removed first -> left (0); c right (1)
    assert cb == {"a": "00", "b": "01", "c": "1"}
    assert huffman_decode(p) == "abcc"


def test_huffman_unicode_roundtrip():
    s = "snowman ☃ and café\n"
    p = huffman_encode(s)
    assert p.isascii()
    assert huffman_decode(p) == s


def test_huffman_astral_and_misc():
    for s in ["😀😀a", "hello world " * 5, "x\ty\r\n", "abcdefghij" * 3]:
        assert huffman_decode(huffman_encode(s)) == s


def test_huffman_deterministic_and_format():
    s = "the quick brown fox"
    p = huffman_encode(s)
    assert p == huffman_encode(s)
    d = json.loads(p)
    assert set(d) == {"codebook", "data", "bit_length"}
    assert p == json.dumps(d, ensure_ascii=True, sort_keys=True,
                           separators=(",", ":"))


def test_decode_noncanonical_ok():
    p = ' { "data" : "QA==", "bit_length": 2, "codebook": {"a":"0","b":"1"} } '
    assert huffman_decode(p) == "ab"


def test_decode_non_string():
    for x in [None, 1, b"{}"]:
        with pytest.raises(ValueError):
            huffman_decode(x)


@pytest.mark.parametrize("p", [
    "", "{", "not json", "[]", "null", '"x"', "1",
    '{"codebook":{},"data":"","bit_length":0,"x":1}',
    '{"codebook":{},"data":""}',
    '{"codebook":{},"bit_length":0}',
    '{"data":"","bit_length":0}',
    '{"codebook":{},"data":"","bit_length":0,"bit_length":0}',
    '{"codebook":[],"data":"","bit_length":0}',
    '{"codebook":{},"data":0,"bit_length":0}',
    '{"codebook":{},"data":"","bit_length":false}',
    '{"codebook":{},"data":"","bit_length":0.0}',
    '{"codebook":{},"data":"","bit_length":"0"}',
    '{"codebook":{},"data":"","bit_length":-1}',
    '{"codebook":{},"data":"AA==","bit_length":0}',
    '{"codebook":{"a":"0"},"data":"","bit_length":0}',
    '{"codebook":{},"data":"AA==","bit_length":1}',
    '{"codebook":{"a":"0"},"data":"","bit_length":1}',
])
def test_decode_malformed(p):
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_duplicate_key_in_codebook():
    p = '{"codebook":{"a":"0","a":"1"},"data":"AA==","bit_length":1}'
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_invalid_base64():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0"}, "!!!!", 1))
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0"}, "A", 1))


def test_decode_prefix_collision_and_duplicates():
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "01"}, "AA==", 1))
    with pytest.raises(ValueError):
        huffman_decode(packet({"a": "0", "b": "0"}, "AA==", 1))


def test_decode_bad_codebook_entries():
    for cb in [{"a": ""}, {"ab": "0"}, {"": "0"}, {"a": "2"},
               {"a": 0}, {"a": "0 "}]:
        with pytest.raises(ValueError):
            huffman_decode(packet(cb, "AA==", 1))


def test_decode_length_and_padding():
    cb = {"a": "0", "b": "1"}
    # bit_length 2 -> 1 byte; two bytes is wrong
    with pytest.raises(ValueError):
        huffman_decode(packet(cb, b64(b"\x40\x00"), 2))
    # bit_length 9 -> 2 bytes; one byte is wrong
    with pytest.raises(ValueError):
        huffman_decode(packet(cb, b64(b"\x00"), 9))
    # nonzero padding
    with pytest.raises(ValueError):
        huffman_decode(packet(cb, b64(b"\x41"), 2))
    # exact byte boundary valid: 8 bits
    assert huffman_decode(packet(cb, b64(b"\xaa"), 8)) == "babababa"
    # 9 bits valid with zero padding
    assert huffman_decode(packet(cb, b64(b"\xaa\x00"), 9)) == "bababababa"[:9]
    # 9 bits with nonzero padding bit
    with pytest.raises(ValueError):
        huffman_decode(packet(cb, b64(b"\xaa\x40"), 9))


def test_decode_incomplete_final_code():
    cb = {"a": "00", "b": "01", "c": "1"}
    # bits "0" only -> incomplete
    with pytest.raises(ValueError):
        huffman_decode(packet(cb, b64(b"\x00"), 1))
    assert huffman_decode(packet(cb, b64(b"\x00"), 2)) == "a"


def test_decode_unknown_path():
    cb = {"a": "00", "b": "01"}
    with pytest.raises(ValueError):
        huffman_decode(packet(cb, b64(b"\x80"), 1))


# ---------- R3 ----------
def cnt(s):
    return len(s)


def test_shorten_basic():
    r = shorten_prompt("Use Python in order to parse JSON.", cnt)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens",
                      "saved_tokens", "candidate"}
    assert r["original_tokens"] == 34
    assert r["candidate_tokens"] == 25
    assert r["saved_tokens"] == 9


def test_shorten_all_phrases():
    r = shorten_prompt(
        "A due to the fact that B for the purpose of C in order to D", cnt)
    assert r["candidate"] == "A because B for C to D"


def test_shorten_case_and_boundaries():
    for s in ["IN ORDER TO go", "in order today", "xin order to go",
              "in order tomorrow", "In order to go"]:
        r = shorten_prompt(s, cnt)
        assert r["candidate"] == s
        assert r["prompt"] == s and r["saved_tokens"] == 0


def test_shorten_boundary_punctuation():
    assert shorten_prompt("(in order to)", cnt)["candidate"] == "(to)"
    assert shorten_prompt("in order to", cnt)["candidate"] == "to"


def test_shorten_whitespace_must_be_exact():
    s = "in  order to go"
    assert shorten_prompt(s, cnt)["candidate"] == s


def test_shorten_inline_code():
    s = "run `in order to` now in order to win"
    assert shorten_prompt(s, cnt)["candidate"] == "run `in order to` now to win"
    s = "``a ` in order to`` x"
    assert shorten_prompt(s, cnt)["candidate"] == s


def test_shorten_inline_unmatched_to_end():
    s = "in order to ` in order to go in order to"
    assert shorten_prompt(s, cnt)["candidate"] == "to ` in order to go in order to"
    s = "`` in order to ` in order to"
    assert shorten_prompt(s, cnt)["candidate"] == s


def test_shorten_fenced():
    s = "in order to\n```\nin order to\n```\nin order to"
    assert shorten_prompt(s, cnt)["candidate"] == "to\n```\nin order to\n```\nto"
    s = "~~~\nin order to\n~~~\nin order to"
    assert shorten_prompt(s, cnt)["candidate"] == "~~~\nin order to\n~~~\nto"


def test_shorten_fence_unclosed_and_rules():
    s = "x\n```\nin order to\nin order to"
    assert shorten_prompt(s, cnt)["candidate"] == s
    # closing must be same char and at least as long
    s = "````\nin order to\n```\nin order to\n````\nin order to"
    assert shorten_prompt(s, cnt)["candidate"] == \
        "````\nin order to\n```\nin order to\n````\nto"
    s = "```\nin order to\n~~~\nin order to"
    assert shorten_prompt(s, cnt)["candidate"] == s
    # closing with trailing spaces/tabs ok
    s = "```\nin order to\n``` \t\nin order to"
    assert shorten_prompt(s, cnt)["candidate"] == "```\nin order to\n``` \t\nto"
    # closing with other text is not a close
    s = "```\nin order to\n```x\nin order to"
    assert shorten_prompt(s, cnt)["candidate"] == s


def test_shorten_fence_indent_limit():
    # 3 spaces is a fence
    s = "   ```\nin order to\n```\nin order to"
    assert shorten_prompt(s, cnt)["candidate"] == "   ```\nin order to\n```\nto"
    # 4 spaces is not a fence
    s = "    ```\nin order to\n```\nin order to"
    r = shorten_prompt(s, cnt)["candidate"]
    assert r.startswith("    ```\nto\n")


def test_shorten_fence_needs_three():
    s = "``\nin order to\n``\nx"
    # not a fence; may be inline code, but text between is protected only if
    # backtick runs match; here runs of 2 match across lines
    assert shorten_prompt(s, cnt)["candidate"] == s


def test_shorten_protected_strings():
    s = "in order to a in order to"
    r = shorten_prompt(s, cnt, protected=("in order to",))
    assert r["candidate"] == s
    assert r["prompt"] == s


def test_shorten_protected_partial_overlap():
    s = "go in order to win"
    assert shorten_prompt(s, cnt, ("to win",))["candidate"] == s
    assert shorten_prompt(s, cnt, ("go in",))["candidate"] == s
    assert shorten_prompt(s, cnt, ("order",))["candidate"] == s
    # adjacent but not overlapping
    assert shorten_prompt(s, cnt, ("go ",))["candidate"] == "go to win"
    assert shorten_prompt(s, cnt, (" win",))["candidate"] == "go to win"


def test_shorten_protected_overlapping_matches():
    s = "abab in order to"
    r = shorten_prompt("aaa in order to", cnt, ("aa",))
    assert r["candidate"] == "aaa to"
    r = shorten_prompt("xaaay in order to xaay", cnt, ("aaa", "aay"))
    assert r["candidate"] == "xaaay to xaay"
    r = shorten_prompt("in order to in order to", cnt, ("to in",))
    assert r["candidate"] == "in order to in order to"
    assert s


def test_shorten_unrelated_protected():
    r = shorten_prompt("in order to", cnt, ("zzz",))
    assert r["candidate"] == "to"


def test_shorten_numbers_whitespace_preserved():
    s = "Step 1:  in order to  do 42\n\n\tin order to  3.14 "
    assert shorten_prompt(s, cnt)["candidate"] == \
        "Step 1:  to  do 42\n\n\tto  3.14 "


def test_shorten_unicode_word_boundary():
    s = "éin order to"
    assert shorten_prompt(s, cnt)["candidate"] == s
    s = "in order toé"
    assert shorten_prompt(s, cnt)["candidate"] == s
    s = "café in order to go"
    assert shorten_prompt(s, cnt)["candidate"] == "café to go"


def test_shorten_no_replacements_calls_counter():
    calls = []

    def c(s):
        calls.append(s)
        return 3
    r = shorten_prompt("hello", c)
    assert calls == ["hello", "hello"]
    assert r == {"prompt": "hello", "original_tokens": 3,
                 "candidate_tokens": 3, "saved_tokens": 0,
                 "candidate": "hello"}


def test_shorten_tie_and_expansion_keep_original():
    s = "Use in order to go"
    r = shorten_prompt(s, lambda x: 5)
    assert r["prompt"] == s and r["candidate"] == "Use to go"
    assert r["saved_tokens"] == 0
    r = shorten_prompt(s, lambda x: 10 if x == s else 11)
    assert r["prompt"] == s and r["candidate"] == "Use to go"
    assert r["original_tokens"] == 10 and r["candidate_tokens"] == 11
    assert r["saved_tokens"] == 0


def test_shorten_empty_prompt():
    r = shorten_prompt("", lambda s: 0)
    assert r["prompt"] == "" and r["candidate"] == ""


@pytest.mark.parametrize("p", [None, 1, b"x"])
def test_shorten_bad_prompt(p):
    calls = []
    with pytest.raises(ValueError):
        shorten_prompt(p, lambda s: calls.append(s) or 1)
    assert calls == []


@pytest.mark.parametrize("prot", [["a"], "a", (1,), ("a", ""), ("",), None,
                                  ("a", None)])
def test_shorten_bad_protected(prot):
    calls = []
    with pytest.raises(ValueError):
        shorten_prompt("x", lambda s: calls.append(s) or 1, prot)
    assert calls == []


def test_shorten_empty_protected_ok():
    assert shorten_prompt("x", lambda s: 1, ())["prompt"] == "x"


@pytest.mark.parametrize("bad", [True, -1, 1.5])
def test_shorten_bad_counts(bad):
    calls = []

    def c(s):
        calls.append(s)
        return bad
    with pytest.raises(ValueError):
        shorten_prompt("in order to x", c)
    assert len(calls) == 1


def test_shorten_counter_exception():
    def c(s):
        raise RuntimeError("boom")
    with pytest.raises(RuntimeError):
        shorten_prompt("x", c)


def test_shorten_noncallable():
    with pytest.raises(TypeError):
        shorten_prompt("x", None)


def test_shorten_does_not_mutate_or_keep_state():
    prot = ("in order to",)
    shorten_prompt("in order to", cnt, prot)
    assert prot == ("in order to",)
    assert shorten_prompt("in order to", cnt)["candidate"] == "to"


def test_shorten_candidate_huffman_flow():
    s = "aab"
    p = huffman_encode(s)
    r = compare_prompt_tokens(s, p, len)
    assert r["prompt"] == s and r["saved_tokens"] == 0
