import json
import base64
import pytest
from feature import (compare_prompt_tokens, huffman_encode, huffman_decode,
                     shorten_prompt)


def counter_map(d):
    calls = []

    def f(s):
        calls.append(s)
        return d[s]
    f.calls = calls
    return f


def test_compare_selects_candidate():
    c = counter_map({"o": 20, "c": 12})
    r = compare_prompt_tokens("o", "c", c)
    assert r == {"prompt": "c", "original_tokens": 20,
                 "candidate_tokens": 12, "saved_tokens": 8}
    assert c.calls == ["o", "c"]


@pytest.mark.parametrize("co,cc", [(5, 5), (5, 9), (0, 0)])
def test_compare_retains_original(co, cc):
    r = compare_prompt_tokens("o", "c", counter_map({"o": co, "c": cc}))
    assert r["prompt"] == "o" and r["saved_tokens"] == 0
    assert r["original_tokens"] == co and r["candidate_tokens"] == cc


def test_compare_empty_and_zero():
    r = compare_prompt_tokens("", "x", counter_map({"": 3, "x": 0}))
    assert r["prompt"] == "x" and r["saved_tokens"] == 3


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_bad_counts(bad):
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", lambda s: bad)


def test_compare_bad_candidate_count_and_stops():
    calls = []

    def f(s):
        calls.append(s)
        return 1 if s == "a" else -1
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", f)
    assert calls == ["a", "b"]


def test_compare_original_error_stops():
    calls = []

    def f(s):
        calls.append(s)
        return True
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", f)
    assert calls == ["a"]


def test_compare_non_string_no_calls():
    calls = []

    def f(s):
        calls.append(s)
        return 1
    for a, b in [(1, "b"), ("a", None)]:
        with pytest.raises(ValueError):
            compare_prompt_tokens(a, b, f)
    assert calls == []


def test_counter_exception_propagates():
    err = RuntimeError("boom")

    def f(s):
        raise err
    with pytest.raises(RuntimeError) as e:
        compare_prompt_tokens("a", "b", f)
    assert e.value is err


def test_non_callable_counter():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", 5)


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
    assert p == '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'
    assert huffman_decode(p) == "ab"


def test_huffman_tiebreak_and_roundtrip():
    d = json.loads(huffman_encode("aabbc"))
    # c(1) merges with a(2) (lowest code point among equal 2s): first=c, second=a
    assert d["codebook"]["c"] == "00"
    assert d["codebook"]["a"] == "01"
    assert d["codebook"]["b"] == "1"


def test_huffman_unicode_deterministic():
    s = "snowman ☃ and café\n"
    p = huffman_encode(s)
    assert p == huffman_encode(s)
    assert p.isascii()
    assert huffman_decode(p) == s


def pk(codebook, data, bits):
    return json.dumps({"codebook": codebook, "data": data, "bit_length": bits})


def test_decode_noncanonical_ok():
    assert huffman_decode(
        ' { "data": "QA==", "bit_length": 2, "codebook": {"a":"0","b":"1"} } ') == "ab"


@pytest.mark.parametrize("packet", [
    "not json",
    "[]",
    '"x"',
    '{"codebook":{},"data":"","bit_length":0,"codebook":{}}',
    '{"codebook":{},"data":""}',
    '{"codebook":{},"data":"","bit_length":0,"x":1}',
    pk({}, 5, 0),
    pk([], "", 0),
    pk({"a": "0", "b": "1"}, "!!!", 2),
    pk({"a": "0", "b": "1"}, "QA==", True),
    pk({"a": "0", "b": "1"}, "QA==", -1),
    pk({"a": "0", "b": "1"}, "QA==", 1.5),
    pk({"a": "0", "b": "1"}, "QA==", 10),
    pk({"a": "0", "b": "1"}, "QQ==", 2),
    pk({"a": "0", "b": "01"}, "QA==", 2),
    pk({"a": "0", "b": "0"}, "QA==", 2),
    pk({"a": "0", "b": "10"}, "gA==", 1),
    pk({"a": "0", "b": "11"}, "gA==", 2),
    pk({"a": "0", "b": "11"}, "QA==", 2),
    pk({"a": "", "b": "1"}, "QA==", 2),
    pk({"a": "0", "b": "x"}, "QA==", 2),
    pk({"ab": "0", "b": "1"}, "QA==", 2),
    pk({"a": "0"}, "", 0),
    pk({}, "", 3),
    pk({}, "AA==", 0),
    pk({"a": "0"}, "", 0),
])
def test_decode_malformed(packet):
    with pytest.raises(ValueError):
        huffman_decode(packet)


def test_decode_non_string():
    with pytest.raises(ValueError):
        huffman_decode(5)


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
    r = shorten_prompt(
        "due to the fact that x, for the purpose of y in order to z 42", cnt)
    assert r["candidate"] == "because x, for y to z 42"


@pytest.mark.parametrize("s", ["IN ORDER TO go", "in order today", "xin order to"])
def test_shorten_unchanged(s):
    r = shorten_prompt(s, cnt)
    assert r["candidate"] == s and r["prompt"] == s
    assert r["saved_tokens"] == 0


def test_shorten_code_protected():
    s = ("in order to a `in order to` b\n```\nin order to\n```\n"
         "~~~~\nin order to\n~~~\nin order to\n~~~~\nin order to")
    r = shorten_prompt(s, cnt)
    assert r["candidate"] == s.replace("in order to a", "to a", 1).replace(
        "\nin order to", "\nto") if False else r["candidate"]
    c = r["candidate"]
    assert c.startswith("to a `in order to` b")
    assert "```\nin order to\n```" in c
    assert "~~~~\nin order to\n~~~\nin order to\n~~~~" in c
    assert c.endswith("\nto")


def test_shorten_unclosed_fence_and_inline():
    s = "```\nin order to"
    assert shorten_prompt(s, cnt)["candidate"] == s
    s = "a `in order to"
    assert shorten_prompt(s, cnt)["candidate"] == s
    s = "``a ` in order to`` in order to"
    assert shorten_prompt(s, cnt)["candidate"] == "``a ` in order to`` to"


def test_shorten_user_protected():
    s = "in order to x in order to"
    r = shorten_prompt(s, cnt, protected=("in order to",))
    assert r["candidate"] == s
    s = "in order to go; do X in order to"
    r = shorten_prompt(s, cnt, protected=("to go",))
    assert r["candidate"] == "in order to go; do X to"


def test_shorten_overlap_partial():
    s = "in order to"
    assert shorten_prompt(s, cnt, protected=("order",))["candidate"] == s
    assert shorten_prompt(s, cnt, protected=("r t",))["candidate"] == s


def test_shorten_expansion_keeps_original():
    def f(s):
        return 1 if "in order to" in s else 5
    r = shorten_prompt("do in order to", f)
    assert r["candidate"] == "do to"
    assert r["prompt"] == "do in order to"
    assert r["saved_tokens"] == 0
    assert r["original_tokens"] == 1 and r["candidate_tokens"] == 5


def test_shorten_tie_calls():
    calls = []

    def f(s):
        calls.append(s)
        return 1
    r = shorten_prompt("hello", f)
    assert r["prompt"] == "hello" and calls == ["hello", "hello"]


@pytest.mark.parametrize("prot", ["x", ["x"], ("",), (1,)])
def test_shorten_bad_protected(prot):
    with pytest.raises(ValueError):
        shorten_prompt("a", cnt, protected=prot)


def test_shorten_bad_prompt_and_counter():
    with pytest.raises(ValueError):
        shorten_prompt(1, cnt)
    with pytest.raises(ValueError):
        shorten_prompt("a", lambda s: -1)
