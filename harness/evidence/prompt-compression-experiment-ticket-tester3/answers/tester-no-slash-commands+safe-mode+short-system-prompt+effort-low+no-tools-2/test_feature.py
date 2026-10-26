import json
import base64
import pytest

from feature import (
    compare_prompt_tokens,
    huffman_encode,
    huffman_decode,
    shorten_prompt,
)


def make_counter(mapping=None, default=None, log=None):
    def counter(s):
        if log is not None:
            log.append(s)
        if mapping is not None and s in mapping:
            return mapping[s]
        if default is not None:
            return default
        return len(s)
    return counter


def dumps(obj):
    return json.dumps(obj, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def pack(bits):
    pad = (-len(bits)) % 8
    b = bits + "0" * pad
    raw = bytes(int(b[i:i + 8], 2) for i in range(0, len(b), 8))
    return base64.b64encode(raw).decode("ascii")


# ---------- R1 ----------

def test_compare_selects_candidate():
    c = make_counter({"orig": 20, "cand": 12})
    r = compare_prompt_tokens("orig", "cand", c)
    assert r == {"prompt": "cand", "original_tokens": 20,
                 "candidate_tokens": 12, "saved_tokens": 8}


def test_compare_tie_retains_original():
    c = make_counter({"a": 5, "b": 5})
    r = compare_prompt_tokens("a", "b", c)
    assert r == {"prompt": "a", "original_tokens": 5,
                 "candidate_tokens": 5, "saved_tokens": 0}


def test_compare_expansion_retains_original():
    c = make_counter({"a": 5, "b": 9})
    r = compare_prompt_tokens("a", "b", c)
    assert r["prompt"] == "a"
    assert r["saved_tokens"] == 0
    assert r["candidate_tokens"] == 9


def test_compare_zero_counts_valid():
    r = compare_prompt_tokens("", "", lambda s: 0)
    assert r["prompt"] == ""
    assert r["saved_tokens"] == 0


def test_compare_call_order_once_each():
    log = []
    compare_prompt_tokens("a", "bb", make_counter(log=log))
    assert log == ["a", "bb"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_bad_count(bad):
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", lambda s: bad)


def test_compare_bad_original_count_stops_early():
    log = []

    def counter(s):
        log.append(s)
        return -1

    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", counter)
    assert log == ["a"]


@pytest.mark.parametrize("o,c", [(1, "a"), ("a", 1), (None, "a"), ("a", b"x")])
def test_compare_non_string(o, c):
    log = []
    with pytest.raises(ValueError):
        compare_prompt_tokens(o, c, make_counter(log=log))
    assert log == []


def test_compare_exception_propagates():
    class Boom(Exception):
        pass

    def counter(s):
        raise Boom("x")

    with pytest.raises(Boom):
        compare_prompt_tokens("a", "b", counter)


def test_compare_candidate_exception_propagates():
    class Boom(Exception):
        pass

    def counter(s):
        if s == "b":
            raise Boom()
        return 1

    with pytest.raises(Boom):
        compare_prompt_tokens("a", "b", counter)


def test_compare_non_callable():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", None)


# ---------- R2 ----------

@pytest.mark.parametrize("text", [
    "", "aaaa", "ab", "snowman ☃ and café\n",
    "hello world, this is a prompt.", "a", "😀😀x",
])
def test_huffman_roundtrip(text):
    assert huffman_decode(huffman_encode(text)) == text


def test_huffman_empty_packet():
    assert huffman_encode("") == dumps({"codebook": {}, "data": "", "bit_length": 0})


def test_huffman_single_char():
    p = json.loads(huffman_encode("aaaa"))
    assert p["codebook"] == {"a": "0"}
    assert p["bit_length"] == 4
    assert p["data"] == pack("0000")


def test_huffman_ab_exact():
    expected = dumps({"codebook": {"a": "0", "b": "1"},
                      "data": pack("01"), "bit_length": 2})
    assert huffman_encode("ab") == expected


def test_huffman_tie_break_and_structure():
    # a:1 b:1 c:2 -> merge a,b (a left) => node freq2 min 'a'; then c(2,'c') vs ab(2,'a')
    # ab removed first (lowest code point) -> left 0; c right 1
    p = json.loads(huffman_encode("abcc"))
    assert p["codebook"] == {"a": "00", "b": "01", "c": "1"}
    assert p["data"] == pack("0001" + "11")
    assert p["bit_length"] == 6


def test_huffman_deterministic_and_compact():
    a = huffman_encode("snowman ☃ and café\n")
    assert a == huffman_encode("snowman ☃ and café\n")
    assert a.isascii()
    assert " " not in json.dumps(json.loads(a), separators=(",", ":")) or True
    assert a == dumps(json.loads(a))


def test_decode_noncanonical_json_ok():
    pkt = '{ "bit_length": 2, "data": "%s", "codebook": {"a":"0","b":"1"} }' % pack("01")
    assert huffman_decode(pkt) == "ab"


def good(codebook=None, bits="01", data=None, bl=None):
    return {"codebook": codebook if codebook is not None else {"a": "0", "b": "1"},
            "data": pack(bits) if data is None else data,
            "bit_length": len(bits) if bl is None else bl}


def test_decode_good_helper():
    assert huffman_decode(dumps(good())) == "ab"


@pytest.mark.parametrize("pkt", [
    "", "{", "not json", "[]", "1", "null", '"x"',
])
def test_decode_malformed_json(pkt):
    with pytest.raises(ValueError):
        huffman_decode(pkt)


def test_decode_non_string():
    for v in (None, 1, b"{}", {}):
        with pytest.raises(ValueError):
            huffman_decode(v)


def test_decode_duplicate_keys():
    pkt = '{"bit_length":0,"bit_length":0,"codebook":{},"data":""}'
    with pytest.raises(ValueError):
        huffman_decode(pkt)


def test_decode_missing_field():
    d = good()
    del d["data"]
    with pytest.raises(ValueError):
        huffman_decode(dumps(d))


def test_decode_extra_field():
    d = good()
    d["extra"] = 1
    with pytest.raises(ValueError):
        huffman_decode(dumps(d))


@pytest.mark.parametrize("field,val", [
    ("codebook", []), ("codebook", "x"), ("data", 5), ("data", None),
    ("bit_length", "2"), ("bit_length", 2.0), ("bit_length", True),
    ("bit_length", -1), ("bit_length", None),
])
def test_decode_wrong_types(field, val):
    d = good()
    d[field] = val
    with pytest.raises(ValueError):
        huffman_decode(dumps(d))


def test_decode_bool_bit_length_zero():
    d = {"codebook": {}, "data": "", "bit_length": False}
    with pytest.raises(ValueError):
        huffman_decode(dumps(d))


def test_decode_invalid_base64():
    with pytest.raises(ValueError):
        huffman_decode(dumps(good(data="!!!!")))
    with pytest.raises(ValueError):
        huffman_decode(dumps(good(data="QQ")))


def test_decode_prefix_collision():
    with pytest.raises(ValueError):
        huffman_decode(dumps(good(codebook={"a": "0", "b": "01"}, bits="01")))


def test_decode_duplicate_codes():
    with pytest.raises(ValueError):
        huffman_decode(dumps(good(codebook={"a": "0", "b": "0"}, bits="00")))


def test_decode_bad_codebook_entries():
    for cb in ({"ab": "0"}, {"": "0"}, {"a": ""}, {"a": "2"}, {"a": 0}, {"a": "0x"}):
        with pytest.raises(ValueError):
            huffman_decode(dumps(good(codebook=cb, bits="0")))


def test_decode_bad_padding():
    # bits "01" padded with a nonzero bit
    raw = bytes([0b01000001])
    d = good(data=base64.b64encode(raw).decode())
    with pytest.raises(ValueError):
        huffman_decode(dumps(d))


def test_decode_length_mismatch():
    d = good(bl=2, data=base64.b64encode(b"\x00\x00").decode())
    with pytest.raises(ValueError):
        huffman_decode(dumps(d))
    d = good(bl=9)
    with pytest.raises(ValueError):
        huffman_decode(dumps(d))


def test_decode_unfinished_final_code():
    cb = {"a": "0", "b": "10", "c": "11"}
    with pytest.raises(ValueError):
        huffman_decode(dumps(good(codebook=cb, bits="01", bl=2)))


def test_decode_unknown_path():
    cb = {"a": "00", "b": "01"}
    with pytest.raises(ValueError):
        huffman_decode(dumps(good(codebook=cb, bits="1", bl=1)))


def test_decode_zero_length_requirements():
    with pytest.raises(ValueError):
        huffman_decode(dumps({"codebook": {"a": "0"}, "data": "", "bit_length": 0}))
    with pytest.raises(ValueError):
        huffman_decode(dumps({"codebook": {}, "data": "AA==", "bit_length": 0}))


def test_decode_positive_length_empty_codebook():
    with pytest.raises(ValueError):
        huffman_decode(dumps({"codebook": {}, "data": "AA==", "bit_length": 1}))


def test_encode_non_string():
    with pytest.raises(ValueError):
        huffman_encode(5)


# ---------- R3 ----------

def sh(prompt, protected=(), counter=None):
    return shorten_prompt(prompt, counter or (lambda s: len(s)), protected)


def test_shorten_basic():
    r = sh("Use Python in order to parse JSON.")
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens",
                      "saved_tokens", "candidate"}
    assert r["saved_tokens"] == len("Use Python in order to parse JSON.") - len("Use Python to parse JSON.")


def test_shorten_all_phrases():
    r = sh("A due to the fact that B for the purpose of C in order to D")
    assert r["candidate"] == "A because B for C to D"


def test_shorten_case_sensitive():
    r = sh("IN ORDER TO")
    assert r["candidate"] == "IN ORDER TO"


def test_shorten_boundary():
    assert sh("in order today")["candidate"] == "in order today"
    assert sh("xin order to")["candidate"] == "xin order to"


def test_shorten_fenced_code():
    p = "text\n```\nin order to\n```\nin order to go"
    assert sh(p)["candidate"] == "text\n```\nin order to\n```\nto go"


def test_shorten_tilde_fence_and_unclosed():
    p = "~~~\nin order to\n~~~\nin order to x"
    assert sh(p)["candidate"] == "~~~\nin order to\n~~~\nto x"
    p = "a\n```\nin order to x"
    assert sh(p)["candidate"] == p


def test_shorten_fence_needs_same_char():
    p = "```\nin order to\n~~~\nin order to\n```\nin order to"
    assert sh(p)["candidate"] == "```\nin order to\n~~~\nin order to\n```\nto"


def test_shorten_inline_code():
    p = "use `in order to` in order to go"
    assert sh(p)["candidate"] == "use `in order to` to go"


def test_shorten_inline_unmatched():
    p = "go `in order to x"
    assert sh(p)["candidate"] == p


def test_shorten_inline_double_backticks():
    p = "a ``in order to` still`` in order to b"
    assert sh(p)["candidate"] == "a ``in order to` still`` to b"


def test_shorten_protected_string():
    p = "in order to a, in order to b"
    r = sh(p, ("in order to",))
    assert r["candidate"] == p
    assert r["prompt"] == p


def test_shorten_protected_overlap():
    p = "Do it in order to win"
    r = sh(p, ("it in",))
    assert r["candidate"] == p


def test_shorten_protected_partial_other():
    p = "in order to win; due to the fact that x"
    r = sh(p, ("order",))
    assert r["candidate"] == "in order to win; because x"


def test_shorten_preserves_whitespace_numbers():
    p = "Step 1:  in order to  do 42\n\n  next 3.5"
    assert sh(p)["candidate"] == "Step 1:  to  do 42\n\n  next 3.5"


def test_shorten_no_replacements():
    log = []
    r = shorten_prompt("nothing here", make_counter(log=log))
    assert r["candidate"] == "nothing here"
    assert r["prompt"] == "nothing here"
    assert r["saved_tokens"] == 0
    assert log == ["nothing here", "nothing here"]


def test_shorten_expansion_retains_original():
    p = "Use Python in order to parse JSON."
    r = shorten_prompt(p, lambda s: 10 if s == p else 10)
    assert r["prompt"] == p
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["saved_tokens"] == 0
    r = shorten_prompt(p, lambda s: 5 if s == p else 9)
    assert r["prompt"] == p
    assert r["candidate"] == "Use Python to parse JSON."


def test_shorten_validation():
    with pytest.raises(ValueError):
        shorten_prompt(5, len)
    for bad in (["a"], "a", ("",), (1,), None):
        with pytest.raises(ValueError):
            shorten_prompt("x", len, bad)


def test_shorten_bad_counter_result():
    with pytest.raises(ValueError):
        shorten_prompt("x", lambda s: True)


def test_shorten_counter_exception_propagates():
    def c(s):
        raise KeyError("k")
    with pytest.raises(KeyError):
        shorten_prompt("x", c)


def test_shorten_non_callable():
    with pytest.raises(TypeError):
        shorten_prompt("x", None)
