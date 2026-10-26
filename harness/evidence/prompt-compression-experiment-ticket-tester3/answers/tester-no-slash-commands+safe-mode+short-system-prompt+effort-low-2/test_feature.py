import json
import base64
import pytest
from feature import (
    compare_prompt_tokens,
    huffman_encode,
    huffman_decode,
    shorten_prompt,
)


def counter_from(d):
    calls = []

    def c(s):
        calls.append(s)
        return d[s]

    c.calls = calls
    return c


# ---- R1 ----
def test_compare_selects_candidate():
    c = counter_from({"orig": 20, "cand": 12})
    r = compare_prompt_tokens("orig", "cand", c)
    assert r == {"prompt": "cand", "original_tokens": 20,
                 "candidate_tokens": 12, "saved_tokens": 8}
    assert c.calls == ["orig", "cand"]


def test_compare_tie_and_expansion():
    r = compare_prompt_tokens("a", "b", lambda s: 5)
    assert r["prompt"] == "a" and r["saved_tokens"] == 0
    r = compare_prompt_tokens("a", "bb", lambda s: len(s))
    assert r["prompt"] == "a" and r["saved_tokens"] == 0
    assert r["candidate_tokens"] == 2


def test_compare_zero_and_empty():
    r = compare_prompt_tokens("", "", lambda s: 0)
    assert r == {"prompt": "", "original_tokens": 0,
                 "candidate_tokens": 0, "saved_tokens": 0}


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_bad_counts(bad):
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", lambda s: bad)


def test_compare_stops_after_bad_original():
    calls = []

    def c(s):
        calls.append(s)
        return -1

    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", c)
    assert calls == ["a"]


def test_compare_bad_candidate_count():
    c = lambda s: 3 if s == "a" else True
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", c)


def test_compare_non_string_no_calls():
    calls = []

    def c(s):
        calls.append(s)
        return 1

    for a, b in [(1, "b"), ("a", None), (b"a", "b")]:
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


def test_compare_noncallable():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", 5)


# ---- R2 ----
def test_huffman_empty():
    p = huffman_encode("")
    assert json.loads(p) == {"codebook": {}, "data": "", "bit_length": 0}
    assert p == '{"bit_length":0,"codebook":{},"data":""}'
    assert huffman_decode(p) == ""


def test_huffman_single_char():
    p = huffman_encode("aaaa")
    d = json.loads(p)
    assert d["codebook"] == {"a": "0"}
    assert d["bit_length"] == 4
    assert base64.b64decode(d["data"]) == b"\x00"
    assert huffman_decode(p) == "aaaa"


def test_huffman_ab():
    p = huffman_encode("ab")
    d = json.loads(p)
    assert d["codebook"] == {"a": "0", "b": "1"}
    assert d["bit_length"] == 2
    assert base64.b64decode(d["data"]) == bytes([0b01000000])
    assert p == json.dumps(d, ensure_ascii=True, sort_keys=True,
                           separators=(",", ":"))


def test_huffman_roundtrip_and_determinism():
    for s in ["snowman ☃ and café\n", "hello world hello", "x", "abracadabra",
              "😀😀a"]:
        p = huffman_encode(s)
        assert huffman_decode(p) == s
        assert huffman_encode(s) == p
        assert p.isascii()


def test_huffman_tiebreak():
    # a:1 b:1 c:2 -> merge a,b => (a,b)=2 ; then tie with c(2): lowest cp a < c
    d = json.loads(huffman_encode("abcc"))
    assert d["codebook"] == {"a": "00", "b": "01", "c": "1"}


def mk(codebook, data, bits):
    return json.dumps({"codebook": codebook, "data": data, "bit_length": bits})


def b64(b):
    return base64.b64encode(bytes(b)).decode()


def test_decode_noncanonical_ok():
    assert huffman_decode(mk({"a": "0", "b": "1"}, b64([0b01000000]), 2)) == "ab"


@pytest.mark.parametrize("packet", [
    "not json",
    "[]",
    '"x"',
    '{"codebook":{"a":"0"},"codebook":{"a":"0"},"data":"AA==","bit_length":1}',
    mk({"a": "0"}, "AA==", 1).replace(', "bit_length": 1', ""),
    json.dumps({"codebook": {"a": "0"}, "data": "AA==", "bit_length": 1,
                "extra": 1}),
    mk({"a": "0"}, "!!!!", 1),
    mk({"a": "0"}, "AA==", True),
    mk({"a": "0"}, "AA==", -1),
    mk({"a": "0"}, "AA==", 1.0),
    mk({"a": "0"}, 5, 1),
    mk([], "AA==", 1),
    mk({"a": "0"}, "AA==", 9),          # length mismatch
    mk({"a": "0"}, b64([0b00000001]), 1),  # bad padding
    mk({"a": "0", "b": "01"}, b64([0]), 2),  # prefix collision
    mk({"a": "0", "b": "0"}, b64([0]), 1),  # duplicate code
    mk({"a": "00", "b": "01"}, b64([0b10000000]), 1),  # unfinished
    mk({"a": "0", "b": "1"}, b64([0b10000000]), 0),  # bits 0 but data
    mk({"a": "0"}, "", 0).replace('"a": "0"', '"a": "0"'),  # codebook nonempty w/ 0 bits
    mk({}, "AA==", 1),                   # empty codebook with bits
    mk({"ab": "0"}, "AA==", 1),          # key not one char
    mk({"a": ""}, "AA==", 1),            # empty code
    mk({"a": "2"}, "AA==", 1),           # non-binary
    mk({"a": "0", "b": "10"}, b64([0b11000000]), 2),  # unknown path / incomplete
])
def test_decode_invalid(packet):
    with pytest.raises(ValueError):
        huffman_decode(packet)


def test_decode_non_string():
    for x in [None, 1, b"{}"]:
        with pytest.raises(ValueError):
            huffman_decode(x)


def test_encode_non_string():
    with pytest.raises(ValueError):
        huffman_encode(1)


# ---- R3 ----
def length(s):
    return len(s)


def test_shorten_basic():
    r = shorten_prompt("Use Python in order to parse JSON.", length)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["saved_tokens"] == len("Use Python in order to parse JSON.") - len(r["candidate"])
    assert set(r) == {"prompt", "candidate", "original_tokens",
                      "candidate_tokens", "saved_tokens"}


def test_shorten_other_phrases():
    r = shorten_prompt("A due to the fact that B for the purpose of C", length)
    assert r["candidate"] == "A because B for C"


def test_shorten_case_and_boundary():
    for s in ["IN ORDER TO", "in order today"]:
        assert shorten_prompt(s, length)["candidate"] == s


def test_shorten_code_protected():
    s = "in order to `in order to` x\n```\nin order to\n```\nin order to"
    r = shorten_prompt(s, length)
    assert r["candidate"] == "to `in order to` x\n```\nin order to\n```\nto"


def test_shorten_tilde_and_unclosed():
    s = "~~~\nin order to\n~~~\nin order to"
    assert shorten_prompt(s, length)["candidate"] == "~~~\nin order to\n~~~\nto"
    s = "a in order to\n```\nin order to"
    assert shorten_prompt(s, length)["candidate"] == "a to\n```\nin order to"
    s = "a `in order to"
    assert shorten_prompt(s, length)["candidate"] == s


def test_shorten_user_protected():
    s = "in order to and in order to"
    r = shorten_prompt(s, length, protected=("in order to",))
    assert r["candidate"] == s and r["prompt"] == s


def test_shorten_partial_overlap():
    s = "go in order to win"
    r = shorten_prompt(s, length, protected=("order to win",))
    assert r["candidate"] == s


def test_shorten_whitespace_numbers():
    s = "Step 1:  in order to  do 42\n\nthen   2"
    assert shorten_prompt(s, length)["candidate"] == "Step 1:  to  do 42\n\nthen   2"


def test_shorten_tie_returns_original():
    s = "in order to x"
    r = shorten_prompt(s, lambda t: 1)
    assert r["prompt"] == s and r["candidate"] == "to x"
    assert r["saved_tokens"] == 0


def test_shorten_no_replacements_calls_counter_twice():
    calls = []

    def c(t):
        calls.append(t)
        return 3

    r = shorten_prompt("nothing here", c)
    assert calls == ["nothing here", "nothing here"]
    assert r["prompt"] == "nothing here" and r["candidate"] == "nothing here"


def test_shorten_validation():
    with pytest.raises(ValueError):
        shorten_prompt(1, length)
    for bad in [["a"], "a", ("",), (1,), None]:
        with pytest.raises(ValueError):
            shorten_prompt("x", length, protected=bad)
    assert shorten_prompt("x", length, protected=())["prompt"] == "x"


def test_shorten_bad_count_propagates():
    with pytest.raises(ValueError):
        shorten_prompt("x", lambda s: True)
