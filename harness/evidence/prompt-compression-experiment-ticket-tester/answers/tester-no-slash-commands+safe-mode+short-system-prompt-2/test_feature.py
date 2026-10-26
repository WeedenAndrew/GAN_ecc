import json
import base64
import pytest

from feature import (
    compare_prompt_tokens,
    huffman_encode,
    huffman_decode,
    shorten_prompt,
)


# ---------- R1 ----------

def test_compare_selects_candidate():
    counts = {"orig": 20, "cand": 12}
    r = compare_prompt_tokens("orig", "cand", lambda s: counts[s])
    assert r == {"prompt": "cand", "original_tokens": 20,
                 "candidate_tokens": 12, "saved_tokens": 8}


def test_compare_tie_retains_original():
    counts = {"a": 5, "b": 5}
    r = compare_prompt_tokens("a", "b", lambda s: counts[s])
    assert r == {"prompt": "a", "original_tokens": 5,
                 "candidate_tokens": 5, "saved_tokens": 0}


def test_compare_expansion_retains_original():
    counts = {"a": 5, "b": 9}
    r = compare_prompt_tokens("a", "b", lambda s: counts[s])
    assert r["prompt"] == "a"
    assert r["saved_tokens"] == 0
    assert r["candidate_tokens"] == 9


def test_compare_zero_counts_valid():
    r = compare_prompt_tokens("", "", lambda s: 0)
    assert r == {"prompt": "", "original_tokens": 0,
                 "candidate_tokens": 0, "saved_tokens": 0}


def test_compare_call_order_and_once():
    calls = []

    def c(s):
        calls.append(s)
        return 3

    compare_prompt_tokens("o", "c", c)
    assert calls == ["o", "c"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_invalid_count_original(bad):
    calls = []

    def c(s):
        calls.append(s)
        return bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("o", "c", c)
    assert calls == ["o"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5])
def test_compare_invalid_count_candidate(bad):
    def c(s):
        return 3 if s == "o" else bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("o", "c", c)


@pytest.mark.parametrize("o,c", [(1, "a"), ("a", 1), (None, "a"), ("a", b"a")])
def test_compare_non_string_no_counter_call(o, c):
    calls = []

    def counter(s):
        calls.append(s)
        return 1

    with pytest.raises(ValueError):
        compare_prompt_tokens(o, c, counter)
    assert calls == []


def test_compare_counter_exception_propagates():
    calls = []

    class Boom(Exception):
        pass

    def c(s):
        calls.append(s)
        raise Boom("x")

    with pytest.raises(Boom):
        compare_prompt_tokens("a", "b", c)
    assert calls == ["a"]


def test_compare_non_callable():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", None)


# ---------- R2 ----------

@pytest.mark.parametrize("text", [
    "", "aaaa", "ab", "snowman ☃ and café\n",
    "hello world, this is an ordinary prompt.", "x", "😀😀a😀",
])
def test_huffman_roundtrip(text):
    assert huffman_decode(huffman_encode(text)) == text


def test_huffman_empty_packet():
    p = huffman_encode("")
    assert json.loads(p) == {"codebook": {}, "data": "", "bit_length": 0}
    assert p == '{"bit_length":0,"codebook":{},"data":""}'


def test_huffman_single_char_packet():
    p = huffman_encode("aaaa")
    assert p == '{"bit_length":4,"codebook":{"a":"0"},"data":"AA=="}'


def test_huffman_ab_packet():
    p = huffman_encode("ab")
    assert p == '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'


def test_huffman_deterministic():
    t = "the quick brown fox ☃"
    assert huffman_encode(t) == huffman_encode(t)


def test_huffman_ascii_escaped_compact():
    p = huffman_encode("☃")
    assert p.isascii()
    assert " " not in p
    assert p == json.dumps(json.loads(p), ensure_ascii=True, sort_keys=True,
                           separators=(",", ":"))


def test_huffman_tie_breaking():
    # a:1 b:1 c:2 -> merge a,b (a left) -> node(2, min 'a'); tie with c ('c')
    # node 'a' lower code point => first removed => left (0); c right (1)
    p = json.loads(huffman_encode("abcc"))
    assert p["codebook"] == {"a": "00", "b": "01", "c": "1"}


def test_huffman_prefix_free_and_bits():
    p = json.loads(huffman_encode("abracadabra"))
    codes = list(p["codebook"].values())
    for x in codes:
        assert x and set(x) <= {"0", "1"}
        for y in codes:
            if x is not y:
                assert not y.startswith(x)
    assert len(base64.b64decode(p["data"])) == (p["bit_length"] + 7) // 8


def _pkt(codebook, data, bits):
    return json.dumps({"codebook": codebook, "data": data, "bit_length": bits})


def test_decode_noncanonical_formatting_ok():
    assert huffman_decode(
        '{ "data": "QA==", "codebook": {"a": "0", "b": "1"}, "bit_length": 2 }'
    ) == "ab"


@pytest.mark.parametrize("bad", [1, None, b"x", []])
def test_decode_non_string(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


@pytest.mark.parametrize("packet", [
    "not json",
    "",
    "[]",
    '"x"',
    "null",
    '{"codebook":{},"data":"","bit_length":0,"extra":1}',
    '{"codebook":{},"data":""}',
    '{"codebook":{},"data":"","bit_length":0,"bit_length":0}',
    '{"codebook":[],"data":"","bit_length":0}',
    '{"codebook":{},"data":5,"bit_length":0}',
    '{"codebook":{},"data":"","bit_length":false}',
    '{"codebook":{},"data":"","bit_length":0.0}',
    '{"codebook":{"a":"0"},"data":"AA==","bit_length":true}',
    '{"codebook":{"a":"0"},"data":"AA==","bit_length":-4}',
    # invalid base64
    '{"codebook":{"a":"0"},"data":"!!!!","bit_length":4}',
    # bad padding bits (nonzero)
    '{"codebook":{"a":"0"},"data":"AQ==","bit_length":4}',
    # length mismatch
    '{"codebook":{"a":"0"},"data":"AAA=","bit_length":4}',
    '{"codebook":{"a":"0"},"data":"","bit_length":4}',
    # prefix collision
    '{"codebook":{"a":"0","b":"01"},"data":"AA==","bit_length":2}',
    # duplicate codes
    '{"codebook":{"a":"0","b":"0"},"data":"AA==","bit_length":2}',
    # empty code
    '{"codebook":{"a":""},"data":"AA==","bit_length":2}',
    # bad code chars
    '{"codebook":{"a":"2"},"data":"AA==","bit_length":2}',
    # multi-char key
    '{"codebook":{"ab":"0"},"data":"AA==","bit_length":2}',
    # zero bits with nonempty codebook / data
    '{"codebook":{"a":"0"},"data":"","bit_length":0}',
    '{"codebook":{},"data":"AA==","bit_length":0}',
    # positive bits with empty codebook
    '{"codebook":{},"data":"gA==","bit_length":1}',
    # unknown bit path: only code 0 exists, bits are 1
    '{"codebook":{"a":"0"},"data":"gA==","bit_length":1}',
    # incomplete final code
    '{"codebook":{"a":"00","b":"01","c":"1"},"data":"AA==","bit_length":3}'
    .replace('"AA==","bit_length":3', '"gA==","bit_length":1')
    .replace('"gA=="', '"AA=="').replace('"bit_length":1', '"bit_length":1'),
])
def test_decode_rejects(packet):
    with pytest.raises(ValueError):
        huffman_decode(packet)


def test_decode_unfinished_code():
    # codes a=00,b=01,c=1; bits "0" ends mid-code
    with pytest.raises(ValueError):
        huffman_decode(_pkt({"a": "00", "b": "01", "c": "1"}, "AA==", 1))


def test_decode_valid_custom_codebook():
    # a=0,b=10,c=11 ; bits 0 10 11 -> 01011 -> 0b01011000 = 0x58 -> "WA=="
    assert huffman_decode(_pkt({"a": "0", "b": "10", "c": "11"}, "WA==", 5)) == "abc"


# ---------- R3 ----------

def L(s):
    return len(s)


def test_shorten_basic():
    r = shorten_prompt("Use Python in order to parse JSON.", L)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["original_tokens"] == len("Use Python in order to parse JSON.")
    assert r["candidate_tokens"] == len("Use Python to parse JSON.")
    assert r["saved_tokens"] == 9
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens",
                      "saved_tokens", "candidate"}


def test_shorten_all_phrases():
    s = "due to the fact that x, for the purpose of y, in order to z"
    assert shorten_prompt(s, L)["candidate"] == "because x, for y, to z"


def test_shorten_case_sensitive():
    r = shorten_prompt("IN ORDER TO", L)
    assert r["candidate"] == "IN ORDER TO"
    assert r["prompt"] == "IN ORDER TO"


def test_shorten_word_boundary():
    r = shorten_prompt("in order today", L)
    assert r["candidate"] == "in order today"
    r = shorten_prompt("xin order to go", L)
    assert r["candidate"] == "xin order to go"


def test_shorten_inline_code_protected():
    s = "Run `in order to` in order to win"
    assert shorten_prompt(s, L)["candidate"] == "Run `in order to` to win"


def test_shorten_double_backtick_inline():
    s = "a ``x ` in order to`` in order to b"
    assert shorten_prompt(s, L)["candidate"] == "a ``x ` in order to`` to b"


def test_shorten_unmatched_inline_to_end():
    s = "in order to a `in order to b"
    assert shorten_prompt(s, L)["candidate"] == "to a `in order to b"


def test_shorten_fenced_code_protected():
    s = "in order to\n```\nin order to\n```\nin order to"
    assert shorten_prompt(s, L)["candidate"] == "to\n```\nin order to\n```\nto"


def test_shorten_tilde_fence_and_unclosed():
    s = "~~~py\nin order to\n~~~\nin order to\n```\nin order to"
    assert shorten_prompt(s, L)["candidate"] == \
        "~~~py\nin order to\n~~~\nto\n```\nin order to"


def test_shorten_fence_needs_same_char_and_length():
    s = "````\nin order to\n```\nin order to\n````\nin order to"
    assert shorten_prompt(s, L)["candidate"] == \
        "````\nin order to\n```\nin order to\n````\nto"


def test_shorten_custom_protected():
    s = "in order to win in order to"
    r = shorten_prompt(s, L, protected=("in order to",))
    assert r["candidate"] == s
    assert r["prompt"] == s
    assert r["saved_tokens"] == 0


def test_shorten_partial_overlap_not_replaced():
    s = "go in order to win"
    r = shorten_prompt(s, L, protected=("order to win",))
    assert r["candidate"] == s


def test_shorten_overlapping_protected():
    s = "aa in order to bb"
    r = shorten_prompt(s, L, protected=("in order", "order to"))
    assert r["candidate"] == s


def test_shorten_preserves_whitespace_and_numbers():
    s = "Step 1:  in order to  add 42\n\n  items  "
    assert shorten_prompt(s, L)["candidate"] == "Step 1:  to  add 42\n\n  items  "


def test_shorten_no_replacements_tie():
    calls = []

    def c(x):
        calls.append(x)
        return 4

    r = shorten_prompt("nothing here", c)
    assert r["candidate"] == "nothing here"
    assert r["prompt"] == "nothing here"
    assert r["saved_tokens"] == 0
    assert calls == ["nothing here", "nothing here"]


def test_shorten_expansion_keeps_original_with_candidate():
    s = "Use Python in order to parse JSON."
    r = shorten_prompt(s, lambda x: 1 if x == s else 5)
    assert r["prompt"] == s
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["saved_tokens"] == 0
    assert r["original_tokens"] == 1
    assert r["candidate_tokens"] == 5


@pytest.mark.parametrize("prot", [["a"], "a", ("a", 1), ("",), ("a", ""), None])
def test_shorten_invalid_protected(prot):
    calls = []

    def c(x):
        calls.append(x)
        return 1

    with pytest.raises(ValueError):
        shorten_prompt("abc", c, prot)
    assert calls == []


def test_shorten_invalid_prompt():
    with pytest.raises(ValueError):
        shorten_prompt(5, L)


def test_shorten_counter_validation():
    with pytest.raises(ValueError):
        shorten_prompt("abc", lambda s: True)
    with pytest.raises(ValueError):
        shorten_prompt("abc", lambda s: -1)


def test_shorten_counter_exception_propagates():
    def c(s):
        raise KeyError("k")

    with pytest.raises(KeyError):
        shorten_prompt("abc", c)


def test_shorten_non_callable():
    with pytest.raises(TypeError):
        shorten_prompt("abc", None)
