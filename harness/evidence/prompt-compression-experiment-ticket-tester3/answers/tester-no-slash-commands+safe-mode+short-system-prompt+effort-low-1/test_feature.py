import json
import base64
import pytest
from feature import (
    compare_prompt_tokens,
    huffman_encode,
    huffman_decode,
    shorten_prompt,
)


def counter_map(d):
    calls = []

    def c(s):
        calls.append(s)
        return d[s]

    c.calls = calls
    return c


# ---------- R1 ----------
def test_compare_select_candidate():
    c = counter_map({"o": 20, "c": 12})
    r = compare_prompt_tokens("o", "c", c)
    assert r == {"prompt": "c", "original_tokens": 20,
                 "candidate_tokens": 12, "saved_tokens": 8}
    assert c.calls == ["o", "c"]


def test_compare_tie_and_expansion():
    r = compare_prompt_tokens("o", "c", counter_map({"o": 5, "c": 5}))
    assert r["prompt"] == "o" and r["saved_tokens"] == 0
    r = compare_prompt_tokens("o", "c", counter_map({"o": 5, "c": 9}))
    assert r["prompt"] == "o" and r["saved_tokens"] == 0
    assert r["candidate_tokens"] == 9


def test_compare_zero_and_empty():
    r = compare_prompt_tokens("", "", lambda s: 0)
    assert r == {"prompt": "", "original_tokens": 0,
                 "candidate_tokens": 0, "saved_tokens": 0}


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_bad_counts(bad):
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", lambda s: bad)


def test_compare_bad_candidate_count_and_stops():
    calls = []

    def c(s):
        calls.append(s)
        return 1 if s == "a" else -1

    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", c)
    assert calls == ["a", "b"]


def test_compare_bad_original_stops_early():
    calls = []

    def c(s):
        calls.append(s)
        return True

    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", c)
    assert calls == ["a"]


def test_compare_non_string_no_calls():
    calls = []

    def c(s):
        calls.append(s)
        return 1

    for a, b in [(1, "x"), ("x", None), (b"x", "x")]:
        with pytest.raises(ValueError):
            compare_prompt_tokens(a, b, c)
    assert calls == []


def test_compare_exception_propagates():
    class Boom(Exception):
        pass

    def c(s):
        raise Boom()

    with pytest.raises(Boom):
        compare_prompt_tokens("a", "b", c)


def test_compare_non_callable():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", None)


# ---------- Huffman ----------
def test_empty():
    p = huffman_encode("")
    assert json.loads(p) == {"codebook": {}, "data": "", "bit_length": 0}
    assert huffman_decode(p) == ""


def test_single_char():
    p = huffman_encode("aaaa")
    d = json.loads(p)
    assert d["codebook"] == {"a": "0"}
    assert d["bit_length"] == 4
    assert d["data"] == base64.b64encode(b"\x00").decode()
    assert huffman_decode(p) == "aaaa"


def test_two_chars():
    p = huffman_encode("ab")
    d = json.loads(p)
    assert d["codebook"] == {"a": "0", "b": "1"}
    assert d["bit_length"] == 2
    assert base64.b64decode(d["data"]) == bytes([0b01000000])
    assert p == json.dumps(d, ensure_ascii=True, sort_keys=True,
                           separators=(",", ":"))


def test_tie_break_three():
    # a:1 b:1 c:2 -> merge a,b (a left) => node min 'a' freq2; tie with c (min 'c'); a-node first
    d = json.loads(huffman_encode("abcc"))
    assert d["codebook"] == {"c": "1", "a": "00", "b": "01"}


def test_roundtrip_various():
    for s in ["snowman ☃ and café\n", "hello world", "x" * 50,
              "The quick brown fox 😀 jumps", "ab" * 7 + "c"]:
        p = huffman_encode(s)
        assert huffman_decode(p) == s
        assert huffman_encode(s) == p
        assert "☃" not in p and "é" not in p


def _pkt(**kw):
    d = {"codebook": {"a": "0", "b": "1"}, "data": "QA==", "bit_length": 2}
    d.update(kw)
    return json.dumps(d)


def test_decode_valid_noncanonical():
    assert huffman_decode(_pkt()) == "ab"
    assert huffman_decode(
        '{ "bit_length": 2, "data": "QA==", "codebook": {"b":"1","a":"0"} }'
    ) == "ab"


@pytest.mark.parametrize("pkt", [
    "not json",
    "[]",
    "5",
    '{"codebook":{"a":"0"},"data":"AA==","bit_length":1,"x":1}',
    '{"codebook":{"a":"0"},"data":"AA=="}',
    _pkt(data="!!!"),
    _pkt(data="QB=="),            # nonzero padding / invalid
    _pkt(data="QMA="),            # length mismatch
    _pkt(bit_length=True),
    _pkt(bit_length=-2),
    _pkt(bit_length="2"),
    _pkt(bit_length=1.0),
    _pkt(data=5),
    _pkt(codebook=[]),
    _pkt(codebook={"a": "0", "b": "01"}),   # prefix collision
    _pkt(codebook={"a": "0", "b": "0"}),    # duplicate code
    _pkt(codebook={"a": "", "b": "1"}),
    _pkt(codebook={"a": "0", "b": "2"}),
    _pkt(codebook={"ab": "0", "b": "1"}),
    _pkt(codebook={"a": 0, "b": "1"}),
    _pkt(codebook={}, bit_length=2),
    '{"codebook":{"a":"0"},"codebook":{"a":"0"},"data":"AA==","bit_length":1}',
    '{"codebook":{"a":"00","b":"01"},"data":"QA==","bit_length":3}',  # unfinished
    '{"codebook":{"a":"0","b":"10"},"data":"gA==","bit_length":1}',  # unknown/incomplete
    '{"codebook":{"a":"0"},"data":"AA==","bit_length":0}',
    '{"codebook":{},"data":"AA==","bit_length":0}',
])
def test_decode_invalid(pkt):
    with pytest.raises(ValueError):
        huffman_decode(pkt)


def test_decode_unknown_path():
    # codes 00, 01 only; bit '1' is unknown path
    pkt = '{"codebook":{"a":"00","b":"01"},"data":"gA==","bit_length":2}'
    with pytest.raises(ValueError):
        huffman_decode(pkt)


def test_decode_non_string():
    for x in [None, 5, b"{}"]:
        with pytest.raises(ValueError):
            huffman_decode(x)


def test_encode_non_string():
    with pytest.raises(ValueError):
        huffman_encode(5)


# ---------- Shorten ----------
def cnt(s):
    return len(s)


def test_shorten_basic():
    r = shorten_prompt("Use Python in order to parse JSON.", cnt)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["saved_tokens"] == 9
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens",
                      "saved_tokens", "candidate"}


def test_shorten_all_phrases():
    r = shorten_prompt(
        "due to the fact that x, for the purpose of y, in order to z", cnt)
    assert r["candidate"] == "because x, for y, to z"


def test_shorten_case_and_boundary():
    for s in ["IN ORDER TO", "in order today", "xin order to"]:
        r = shorten_prompt(s, cnt)
        assert r["candidate"] == s
        assert r["prompt"] == s
        assert r["saved_tokens"] == 0


def test_shorten_inline_code():
    s = "run `in order to` and in order to go"
    assert shorten_prompt(s, cnt)["candidate"] == "run `in order to` and to go"


def test_shorten_double_backtick():
    s = "``a ` in order to`` in order to"
    assert shorten_prompt(s, cnt)["candidate"] == "``a ` in order to`` to"


def test_shorten_fenced():
    s = "in order to a\n```\nin order to b\n```\nin order to c\n"
    assert shorten_prompt(s, cnt)["candidate"] == \
        "to a\n```\nin order to b\n```\nto c\n"


def test_shorten_tilde_fence_and_unclosed():
    s = "~~~\nin order to\n~~~\nin order to"
    assert shorten_prompt(s, cnt)["candidate"] == "~~~\nin order to\n~~~\nto"
    s = "in order to x\n```\nin order to y"
    assert shorten_prompt(s, cnt)["candidate"] == "to x\n```\nin order to y"


def test_shorten_unmatched_inline():
    s = "in order to `in order to"
    assert shorten_prompt(s, cnt)["candidate"] == "to `in order to"


def test_shorten_protected():
    s = "in order to a; in order to b"
    r = shorten_prompt(s, cnt, protected=("in order to",))
    assert r["candidate"] == s
    r = shorten_prompt("in order to X and Y", cnt, protected=("order to X",))
    assert r["candidate"] == "in order to X and Y"


def test_shorten_overlapping_protected():
    r = shorten_prompt("in order to go", cnt, protected=("to go",))
    assert r["candidate"] == "in order to go"
    r = shorten_prompt("in order to go in order to", cnt, protected=("der",))
    assert r["candidate"] == "in order to go in order to"


def test_shorten_whitespace_numbers():
    s = "  Step 1:  in order to  do 42\n\n  Step 2 "
    assert shorten_prompt(s, cnt)["candidate"] == "  Step 1:  to  do 42\n\n  Step 2 "


def test_shorten_tie_keeps_original_with_candidate():
    s = "in order to go"
    r = shorten_prompt(s, lambda x: 1)
    assert r["prompt"] == s
    assert r["candidate"] == "to go"
    assert r["saved_tokens"] == 0


def test_shorten_expansion():
    s = "in order to go"
    r = shorten_prompt(s, lambda x: 10 if x == s else 20)
    assert r["prompt"] == s and r["candidate"] == "to go"


def test_shorten_no_replacements_calls_twice():
    calls = []

    def c(x):
        calls.append(x)
        return 3

    r = shorten_prompt("hello", c)
    assert calls == ["hello", "hello"]
    assert r["prompt"] == "hello" and r["candidate"] == "hello"


def test_shorten_validation():
    with pytest.raises(ValueError):
        shorten_prompt(5, cnt)
    with pytest.raises(ValueError):
        shorten_prompt("a", cnt, protected=["a"])
    with pytest.raises(ValueError):
        shorten_prompt("a", cnt, protected=(1,))
    with pytest.raises(ValueError):
        shorten_prompt("a", cnt, protected=("",))


def test_shorten_counter_errors():
    with pytest.raises(ValueError):
        shorten_prompt("in order to", lambda s: True)

    class Boom(Exception):
        pass

    def c(s):
        raise Boom()

    with pytest.raises(Boom):
        shorten_prompt("in order to", c)
