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
    return lambda s: d[s]


def test_compare_selects_candidate():
    r = compare_prompt_tokens("a", "b", mk({"a": 20, "b": 12}))
    assert r == {"prompt": "b", "original_tokens": 20,
                 "candidate_tokens": 12, "saved_tokens": 8}


@pytest.mark.parametrize("o,c", [(5, 5), (5, 9)])
def test_compare_retains_original(o, c):
    r = compare_prompt_tokens("a", "b", mk({"a": o, "b": c}))
    assert r == {"prompt": "a", "original_tokens": o,
                 "candidate_tokens": c, "saved_tokens": 0}


def test_compare_zero_and_empty():
    r = compare_prompt_tokens("", "", lambda s: 0)
    assert r["prompt"] == "" and r["saved_tokens"] == 0


def test_compare_call_order_once():
    calls = []

    def c(s):
        calls.append(s)
        return 1
    compare_prompt_tokens("a", "b", c)
    assert calls == ["a", "b"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_bad_counts(bad):
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", lambda s: bad)


def test_bad_second_count_after_first_ok():
    n = []

    def c(s):
        n.append(s)
        return 1 if len(n) == 1 else -1
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", c)


def test_bad_first_count_stops():
    n = []

    def c(s):
        n.append(s)
        return -1
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", c)
    assert len(n) == 1


@pytest.mark.parametrize("o,c", [(1, "b"), ("a", 2), (None, "b")])
def test_non_string_no_counter_call(o, c):
    n = []
    with pytest.raises(ValueError):
        compare_prompt_tokens(o, c, lambda s: n.append(s) or 1)
    assert n == []


def test_counter_exception_propagates():
    class E(Exception):
        pass

    def c(s):
        raise E("x")
    with pytest.raises(E):
        compare_prompt_tokens("a", "b", c)


def test_non_callable_counter():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", 5)


def test_huffman_empty():
    p = huffman_encode("")
    assert json.loads(p) == {"codebook": {}, "data": "", "bit_length": 0}
    assert p == '{"bit_length":0,"codebook":{},"data":""}'
    assert huffman_decode(p) == ""


def test_huffman_single_char():
    p = json.loads(huffman_encode("aaaa"))
    assert p["codebook"] == {"a": "0"}
    assert p["bit_length"] == 4
    assert huffman_decode(huffman_encode("aaaa")) == "aaaa"


def test_huffman_ab_exact():
    p = huffman_encode("ab")
    assert p == json.dumps(
        {"codebook": {"a": "0", "b": "1"},
         "data": base64.b64encode(bytes([0b01000000])).decode(),
         "bit_length": 2},
        ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    assert huffman_decode(p) == "ab"


def test_huffman_tie_break_three():
    # a:1 b:1 c:2 -> merge a,b (ab) ; then c(2) vs ab(2): tie by min code point a<c
    cb = json.loads(huffman_encode("abcc"))["codebook"]
    assert cb == {"a": "00", "b": "01", "c": "1"} or cb == {"a": "10", "b": "11", "c": "0"}
    assert cb == {"a": "00", "b": "01", "c": "1"}


def test_huffman_roundtrip_unicode_deterministic():
    s = "snowman ☃ and café\n"
    assert huffman_decode(huffman_encode(s)) == s
    assert huffman_encode(s) == huffman_encode(s)
    assert huffman_encode(s).isascii()


def test_huffman_ordinary_roundtrip():
    s = "Use Python in order to parse JSON. " * 5
    assert huffman_decode(huffman_encode(s)) == s


def test_decode_noncanonical_ok():
    p = ' { "data" : "QA==", "codebook": {"a":"0","b":"1"}, "bit_length": 2 } '
    assert huffman_decode(p) == "ab"


def pk(cb=None, data="QA==", bl=2, **extra):
    d = {"codebook": {"a": "0", "b": "1"} if cb is None else cb,
         "data": data, "bit_length": bl}
    d.update(extra)
    return json.dumps(d)


@pytest.mark.parametrize("packet", [
    "not json",
    '{"codebook":{"a":"0"},"codebook":{"a":"0"},"data":"","bit_length":0}',
    "[]",
    '{"codebook":{},"data":""}',
    pk(extra=1),
    pk(x=1),
    pk(data=5),
    pk(cb=[]),
    pk(data="!!!"),
    pk(bl=True),
    pk(bl=-1),
    pk(bl=1.5),
    pk(bl="2"),
    pk(data="QA==", bl=9),          # length mismatch
    pk(data="QQ==", bl=2),          # nonzero padding
    pk(cb={"a": "0", "b": "01"}),   # prefix collision
    pk(cb={"a": "0", "b": "0"}),    # duplicate code
    pk(cb={"ab": "0", "b": "1"}),   # multi-char key
    pk(cb={"a": "", "b": "1"}),     # empty code
    pk(cb={"a": "0", "b": "12"}),   # bad chars
    pk(cb={"a": 0, "b": "1"}),      # non-string code
    pk(cb={"a": "00", "b": "01"}, data="gA==", bl=1),  # unfinished code
    pk(cb={"a": "0", "b": "10"}, data="gA==", bl=1),   # unknown/incomplete path
    pk(cb={"a": "00", "b": "01"}, data="wA==", bl=2),  # unknown path 11
    pk(cb={}, data="QA==", bl=2),   # positive bits, empty codebook
    pk(cb={}, data="", bl=0, ) if False else pk(cb={"a": "0"}, data="", bl=0),
    pk(cb={}, data="AA==", bl=0),
])
def test_decode_invalid(packet):
    with pytest.raises(ValueError):
        huffman_decode(packet)


@pytest.mark.parametrize("p", [None, 5, b"x"])
def test_decode_non_string(p):
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_encode_non_string():
    with pytest.raises(ValueError):
        huffman_encode(5)


def cnt(s):
    return len(s)


def test_shorten_basic():
    r = shorten_prompt("Use Python in order to parse JSON.", cnt)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == r["candidate"]
    assert r["saved_tokens"] == 8
    assert set(r) == {"prompt", "candidate", "original_tokens",
                      "candidate_tokens", "saved_tokens"}


def test_shorten_all_phrases():
    r = shorten_prompt("due to the fact that x for the purpose of y", cnt)
    assert r["candidate"] == "because x for y"


@pytest.mark.parametrize("s", ["IN ORDER TO go", "in order today", "xin order to"])
def test_shorten_unchanged(s):
    r = shorten_prompt(s, cnt)
    assert r["candidate"] == s and r["saved_tokens"] == 0


def test_shorten_code_protected():
    s = "a `in order to` b\n```\nin order to\n```\nin order to c"
    r = shorten_prompt(s, cnt)
    assert r["candidate"] == "a `in order to` b\n```\nin order to\n```\nto c"


def test_shorten_tilde_and_unclosed_fence():
    s = "~~~~\nin order to\n~~~\nin order to\n~~~~\nin order to"
    assert shorten_prompt(s, cnt)["candidate"] == "~~~~\nin order to\n~~~\nin order to\n~~~~\nto"
    s2 = "x\n```\nin order to"
    assert shorten_prompt(s2, cnt)["candidate"] == s2


def test_shorten_inline_runs_and_unmatched():
    s = "``a ` in order to`` in order to"
    assert shorten_prompt(s, cnt)["candidate"] == "``a ` in order to`` to"
    s2 = "x `in order to in order to"
    assert shorten_prompt(s2, cnt)["candidate"] == s2


def test_shorten_user_protected_and_overlap():
    s = "in order to; in order to"
    r = shorten_prompt(s, cnt, protected=("in order to",))
    assert r["candidate"] == s
    r = shorten_prompt("in order to go", cnt, protected=("to go",))
    assert r["candidate"] == "in order to go"
    r = shorten_prompt("in order to", cnt, protected=("order",))
    assert r["candidate"] == "in order to"


def test_shorten_overlapping_protected():
    r = shorten_prompt("aaa in order to", cnt, protected=("aa", "r t"))
    assert r["candidate"] == "aaa in order to"


def test_shorten_whitespace_numbers_preserved():
    s = "  Step 1:\n\tin order to  do 42\n"
    assert shorten_prompt(s, cnt)["candidate"] == "  Step 1:\n\tto  do 42\n"


def test_shorten_tie_keeps_original_with_candidate():
    s = "in order to"
    r = shorten_prompt(s, lambda x: 5)
    assert r["prompt"] == s and r["candidate"] == "to" and r["saved_tokens"] == 0


def test_shorten_no_replacements_calls_twice():
    n = []
    r = shorten_prompt("hello", lambda x: n.append(x) or 3)
    assert n == ["hello", "hello"] and r["prompt"] == "hello"


@pytest.mark.parametrize("prompt,prot", [
    (5, ()), ("a", ["x"]), ("a", ("",)), ("a", (1,)), ("a", "x"),
])
def test_shorten_invalid_args(prompt, prot):
    n = []
    with pytest.raises(ValueError):
        shorten_prompt(prompt, lambda s: n.append(s) or 1, prot)
    assert n == []


def test_shorten_bad_count():
    with pytest.raises(ValueError):
        shorten_prompt("a", lambda s: True)
