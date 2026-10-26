import json
import base64
import pytest
from feature import (compare_prompt_tokens, huffman_encode, huffman_decode,
                     shorten_prompt)


def counter_map(m):
    calls = []

    def c(s):
        calls.append(s)
        return m[s]
    c.calls = calls
    return c


def test_compare_selects_candidate():
    c = counter_map({"o": 20, "c": 12})
    r = compare_prompt_tokens("o", "c", c)
    assert r == {"prompt": "c", "original_tokens": 20,
                 "candidate_tokens": 12, "saved_tokens": 8}
    assert c.calls == ["o", "c"]


@pytest.mark.parametrize("cc", [20, 25])
def test_compare_tie_or_expansion(cc):
    r = compare_prompt_tokens("o", "c", counter_map({"o": 20, "c": cc}))
    assert r == {"prompt": "o", "original_tokens": 20,
                 "candidate_tokens": cc, "saved_tokens": 0}


def test_compare_zero_and_empty():
    r = compare_prompt_tokens("", "", lambda s: 0)
    assert r["prompt"] == "" and r["saved_tokens"] == 0


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_bad_counts_stop_early(bad):
    calls = []

    def c(s):
        calls.append(s)
        return bad
    with pytest.raises(ValueError):
        compare_prompt_tokens("o", "c", c)
    assert calls == ["o"]


def test_compare_bad_candidate_count():
    def c(s):
        return 1 if s == "o" else -1
    with pytest.raises(ValueError):
        compare_prompt_tokens("o", "c", c)


@pytest.mark.parametrize("o,c", [(1, "a"), ("a", None)])
def test_compare_non_string_no_calls(o, c):
    calls = []
    with pytest.raises(ValueError):
        compare_prompt_tokens(o, c, lambda s: calls.append(s) or 1)
    assert calls == []


def test_compare_counter_exception_propagates():
    class Boom(Exception):
        pass

    def c(s):
        raise Boom()
    with pytest.raises(Boom):
        compare_prompt_tokens("a", "b", c)
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", None)


def test_huffman_empty():
    p = huffman_encode("")
    assert p == '{"bit_length":0,"codebook":{},"data":""}'
    assert huffman_decode(p) == ""


def test_huffman_single_char():
    p = huffman_encode("aaaa")
    d = json.loads(p)
    assert d["codebook"] == {"a": "0"} and d["bit_length"] == 4
    assert d["data"] == base64.b64encode(b"\x00").decode()
    assert huffman_decode(p) == "aaaa"


def test_huffman_ab_exact():
    p = huffman_encode("ab")
    assert p == ('{"bit_length":2,"codebook":{"a":"0","b":"1"},'
                 '"data":"' + base64.b64encode(b"\x40").decode() + '"}')
    assert huffman_decode(p) == "ab"


def test_huffman_tiebreak_and_unicode():
    d = json.loads(huffman_encode("aabc"))
    assert d["codebook"] == {"a": "1", "b": "00", "c": "01"}
    s = "snowman ☃ and café\n"
    p = huffman_encode(s)
    assert huffman_encode(s) == p
    assert "☃" not in p and "\\u2603" in p
    assert huffman_decode(p) == s


def pkt(**kw):
    d = {"codebook": {"a": "0", "b": "1"}, "data": "QA==", "bit_length": 2}
    d.update(kw)
    return json.dumps(d)


def test_decode_valid_noncanonical():
    assert huffman_decode(" " + pkt() + " ") == "ab"


@pytest.mark.parametrize("p", [
    "not json",
    "[]",
    '{"codebook":{"a":"0"},"codebook":{"a":"0"},"data":"AA==","bit_length":1}',
    json.dumps({"codebook": {}, "data": "", "bit_length": 0, "x": 1}),
    json.dumps({"codebook": {}, "data": ""}),
    pkt(data=5),
    pkt(bit_length="2"),
    pkt(bit_length=True),
    pkt(bit_length=-1),
    pkt(data="!!!!"),
    pkt(data="QQ=="),            # nonzero padding
    pkt(data="QAA="),            # length mismatch
    pkt(codebook={"a": "0", "b": "01"}),
    pkt(codebook={"a": "0", "b": "0"}),
    pkt(codebook={"ab": "0", "b": "1"}),
    pkt(codebook={"a": "", "b": "1"}),
    pkt(codebook={"a": "0", "b": "x"}),
    pkt(codebook={"a": "0", "b": 1}),
    pkt(codebook={"a": "00", "b": "01"}),   # unknown path 1
    pkt(codebook={"a": "00", "b": "1"}, data="gA==", bit_length=1),  # incomplete
    pkt(codebook={}, data="QA=="),
    json.dumps({"codebook": {"a": "0"}, "data": "", "bit_length": 0}),
    json.dumps({"codebook": {}, "data": "", "bit_length": 1}),
])
def test_decode_malformed(p):
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_non_string():
    with pytest.raises(ValueError):
        huffman_decode(None)


def test_encode_non_string():
    with pytest.raises(ValueError):
        huffman_encode(5)


def cnt(s):
    return len(s)


def test_shorten_basic():
    r = shorten_prompt("Use Python in order to parse JSON.", cnt)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == r["candidate"]
    assert r["saved_tokens"] == 9
    assert set(r) == {"prompt", "candidate", "original_tokens",
                      "candidate_tokens", "saved_tokens"}


def test_shorten_all_phrases():
    r = shorten_prompt(
        "due to the fact that x, for the purpose of y in order to z 42", cnt)
    assert r["candidate"] == "because x, for y to z 42"


@pytest.mark.parametrize("t", ["IN ORDER TO go", "in order today",
                               "xin order to go"])
def test_shorten_no_match(t):
    r = shorten_prompt(t, cnt)
    assert r["candidate"] == t and r["prompt"] == t
    assert r["saved_tokens"] == 0


def test_shorten_code_protected():
    t = ("a in order to `in order to` b\n```\nin order to\n```\n"
         "~~~~\nin order to\n~~~\nin order to\n~~~~\nin order to c")
    r = shorten_prompt(t, cnt)
    assert r["candidate"] == t.replace("a in order to", "a to").replace(
        "\nin order to c", "\nto c")


def test_shorten_unclosed_fence_and_inline():
    t = "in order to\n   ```py\nin order to"
    assert shorten_prompt(t, cnt)["candidate"] == "to\n   ```py\nin order to"
    t = "in order to ``a ` in order to"
    assert shorten_prompt(t, cnt)["candidate"] == "to ``a ` in order to"
    t = "in order to `x"
    assert shorten_prompt(t, cnt)["candidate"] == "to `x"


def test_shorten_user_protected_and_overlap():
    t = "in order to a; in order to b"
    r = shorten_prompt(t, cnt, protected=("in order to",))
    assert r["candidate"] == t
    t = "go in order to run"
    r = shorten_prompt(t, cnt, protected=("order to run",))
    assert r["candidate"] == t
    r = shorten_prompt("in order to in order to", cnt, protected=("to in",))
    assert r["candidate"] == "in order to in order to"[:0] + "in order to in order to" \
        if False else r["candidate"] == "in order to to"


def test_shorten_whitespace_preserved():
    t = "a\n\n  in order to   b\t1.50"
    assert shorten_prompt(t, cnt)["candidate"] == "a\n\n  to   b\t1.50"


def test_shorten_expansion_keeps_original():
    t = "in order to x"
    r = shorten_prompt(t, lambda s: 1 if s == t else 5)
    assert r["prompt"] == t and r["candidate"] == "to x"
    assert r["saved_tokens"] == 0


def test_shorten_validation():
    for p in ["x", ["a"], ("",), (1,)]:
        with pytest.raises(ValueError):
            shorten_prompt("x", cnt, protected=p)
    with pytest.raises(ValueError):
        shorten_prompt(None, cnt)


def test_shorten_counter_errors():
    with pytest.raises(ValueError):
        shorten_prompt("x", lambda s: True)
    with pytest.raises(TypeError):
        shorten_prompt("x", None)
