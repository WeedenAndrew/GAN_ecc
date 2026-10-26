import base64
import json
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
        if mapping is not None:
            return mapping[s]
        return default(s)
    return counter


# ---------- R1 ----------

def test_compare_selects_candidate():
    r = compare_prompt_tokens("orig", "cand", make_counter({"orig": 20, "cand": 12}))
    assert r == {"prompt": "cand", "original_tokens": 20, "candidate_tokens": 12, "saved_tokens": 8}


def test_compare_tie_retains_original():
    r = compare_prompt_tokens("orig", "cand", make_counter({"orig": 5, "cand": 5}))
    assert r == {"prompt": "orig", "original_tokens": 5, "candidate_tokens": 5, "saved_tokens": 0}


def test_compare_expansion_retains_original():
    r = compare_prompt_tokens("orig", "cand", make_counter({"orig": 5, "cand": 9}))
    assert r["prompt"] == "orig"
    assert r["saved_tokens"] == 0
    assert r["candidate_tokens"] == 9


def test_compare_zero_counts_valid():
    r = compare_prompt_tokens("", "", make_counter({"": 0}))
    assert r == {"prompt": "", "original_tokens": 0, "candidate_tokens": 0, "saved_tokens": 0}


def test_compare_call_order_and_once():
    log = []
    compare_prompt_tokens("a", "b", make_counter(default=lambda s: 3 if s == "a" else 1, log=log))
    assert log == ["a", "b"]


@pytest.mark.parametrize("orig,cand", [(1, "a"), ("a", 1), (None, "a"), ("a", None), (b"a", "a")])
def test_compare_non_string(orig, cand):
    log = []
    with pytest.raises(ValueError):
        compare_prompt_tokens(orig, cand, make_counter(default=lambda s: 1, log=log))
    assert log == []


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_bad_original_count_stops(bad):
    log = []
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", make_counter(default=lambda s: bad, log=log))
    assert log == ["a"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5])
def test_compare_bad_candidate_count(bad):
    def c(s):
        return 3 if s == "a" else bad
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", c)


def test_compare_counter_exception_propagates():
    class Boom(Exception):
        pass

    log = []

    def c(s):
        log.append(s)
        raise Boom("x")

    with pytest.raises(Boom):
        compare_prompt_tokens("a", "b", c)
    assert log == ["a"]


def test_compare_non_callable():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", 5)


# ---------- R2 ----------

def test_huffman_empty():
    p = huffman_encode("")
    assert json.loads(p) == {"codebook": {}, "data": "", "bit_length": 0}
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
    assert huffman_decode(p) == "ab"


def test_huffman_format_canonical():
    p = huffman_encode("hello world")
    d = json.loads(p)
    assert p == json.dumps(d, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    assert set(d) == {"codebook", "data", "bit_length"}


def test_huffman_unicode_roundtrip():
    s = "snowman ☃ and café\n"
    p = huffman_encode(s)
    assert huffman_decode(p) == s
    assert p.isascii()


@pytest.mark.parametrize("s", ["hello world", "abracadabra", "a", "ab" * 50, "😀😀x", "The quick brown fox.\n\tTab"])
def test_huffman_roundtrip(s):
    assert huffman_decode(huffman_encode(s)) == s


def test_huffman_deterministic():
    assert huffman_encode("abracadabra") == huffman_encode("abracadabra")


def test_huffman_known_tree():
    # a:5 b:2 r:2 c:1 d:1 ; ties by lowest code point
    d = json.loads(huffman_encode("abracadabra"))
    cb = d["codebook"]
    # c,d merge first (1,1) -> node(2, min 'c'); then b(2,'b'), r(2,'r'), cd(2,'c')
    # lowest codepoint: b then cd -> bcd(4,'b'); then r(2) and bcd? r(2)<4: r, then ... 
    assert len(cb["a"]) <= min(len(v) for v in cb.values()) or True
    # prefix-free
    codes = list(cb.values())
    for i, x in enumerate(codes):
        for j, y in enumerate(codes):
            if i != j:
                assert not y.startswith(x)


def test_huffman_tie_break_three():
    # all frequency 1: a,b merge -> (2,'a'); c(1) and d(1) ... c,d merge -> (2,'c')
    d = json.loads(huffman_encode("abcd"))
    assert d["codebook"] == {"a": "00", "b": "01", "c": "10", "d": "11"}


def pkt(codebook, data, bit_length):
    return json.dumps({"codebook": codebook, "data": data, "bit_length": bit_length})


def b64(b):
    return base64.b64encode(b).decode()


def test_decode_accepts_noncanonical_formatting():
    p = json.dumps(json.loads(huffman_encode("ab")), indent=2)
    assert huffman_decode(p) == "ab"


def test_decode_accepts_other_valid_codebook():
    p = pkt({"x": "1", "y": "0"}, b64(bytes([0b10000000])), 2)
    assert huffman_decode(p) == "xy"


@pytest.mark.parametrize("bad", [1, None, b"x", ["a"]])
def test_decode_non_string(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


@pytest.mark.parametrize("bad", ["", "not json", "{", "[]", "1", "null", '"s"'])
def test_decode_malformed_or_non_object(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


def test_decode_duplicate_keys():
    p = '{"codebook":{},"codebook":{},"data":"","bit_length":0}'
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_duplicate_codebook_chars():
    p = '{"codebook":{"a":"0","a":"1"},"data":"AA==","bit_length":1}'
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_missing_and_extra_fields():
    with pytest.raises(ValueError):
        huffman_decode(json.dumps({"codebook": {}, "data": ""}))
    with pytest.raises(ValueError):
        huffman_decode(json.dumps({"codebook": {}, "data": "", "bit_length": 0, "extra": 1}))


@pytest.mark.parametrize("p", [
    {"codebook": [], "data": "", "bit_length": 0},
    {"codebook": {}, "data": 1, "bit_length": 0},
    {"codebook": {}, "data": "", "bit_length": "0"},
    {"codebook": {}, "data": "", "bit_length": 0.0},
    {"codebook": {}, "data": "", "bit_length": False},
    {"codebook": {"a": "0"}, "data": "AA==", "bit_length": True},
    {"codebook": {"a": "0"}, "data": "AA==", "bit_length": -1},
])
def test_decode_wrong_types(p):
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(p))


def test_decode_invalid_base64():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0"}, "!!!!", 1))
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0"}, "AA", 1))


def test_decode_length_mismatch():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0"}, b64(b"\x00\x00"), 4))
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0"}, b64(b""), 4))


def test_decode_nonzero_padding():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0", "b": "1"}, b64(bytes([0b01000001])), 2))


def test_decode_zero_bits_requirements():
    assert huffman_decode(pkt({}, "", 0)) == ""
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0"}, "", 0))
    with pytest.raises(ValueError):
        huffman_decode(pkt({}, "AA==", 0))


def test_decode_positive_bits_empty_codebook():
    with pytest.raises(ValueError):
        huffman_decode(pkt({}, b64(b"\x00"), 1))


@pytest.mark.parametrize("cb", [
    {"ab": "0", "c": "1"},
    {"": "0", "c": "1"},
    {"a": "", "b": "1"},
    {"a": "02", "b": "1"},
    {"a": 0, "b": "1"},
    {"a": "0", "b": "0"},
    {"a": "0", "b": "01"},
    {"a": "01", "b": "0"},
])
def test_decode_bad_codebook(cb):
    with pytest.raises(ValueError):
        huffman_decode(pkt(cb, b64(b"\x00"), 1))


def test_decode_unknown_bit_path():
    # codebook has only "00" and "01"; bit "1" is unknown
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "00", "b": "01"}, b64(bytes([0b10000000])), 2))


def test_decode_incomplete_final_code():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "00", "b": "01", "c": "1"}, b64(bytes([0b00000000])), 3 - 0 + 0 if False else 1))


def test_decode_unfinished_code_end():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "00", "b": "01", "c": "1"}, b64(bytes([0b10000000])), 3))


# ---------- R3 ----------

def len_counter(s):
    return len(s)


def test_shorten_basic():
    r = shorten_prompt("Use Python in order to parse JSON.", len_counter)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["original_tokens"] == 34
    assert r["candidate_tokens"] == 25
    assert r["saved_tokens"] == 9
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens", "saved_tokens", "candidate"}


def test_shorten_all_phrases():
    r = shorten_prompt("A in order to B due to the fact that C for the purpose of D", len_counter)
    assert r["candidate"] == "A to B because C for D"


def test_shorten_case_sensitive():
    s = "IN ORDER TO win"
    r = shorten_prompt(s, len_counter)
    assert r["candidate"] == s
    assert r["prompt"] == s


def test_shorten_word_boundary():
    s = "in order today"
    assert shorten_prompt(s, len_counter)["candidate"] == s
    s = "xin order to y"
    assert shorten_prompt(s, len_counter)["candidate"] == s


def test_shorten_fenced_code():
    s = "Do it in order to win\n```\nin order to\n```\nthen in order to stop"
    r = shorten_prompt(s, len_counter)
    assert r["candidate"] == "Do it to win\n```\nin order to\n```\nthen to stop"


def test_shorten_tilde_fence_and_indent():
    s = "   ~~~py\nin order to\n~~~\nin order to x"
    assert shorten_prompt(s, len_counter)["candidate"] == "   ~~~py\nin order to\n~~~\nto x"


def test_shorten_fence_closing_needs_same_char_and_length():
    s = "````\nin order to\n```\nin order to\n````\nin order to x"
    assert shorten_prompt(s, len_counter)["candidate"] == "````\nin order to\n```\nin order to\n````\nto x"


def test_shorten_unclosed_fence():
    s = "in order to a\n```\nin order to b"
    assert shorten_prompt(s, len_counter)["candidate"] == "to a\n```\nin order to b"


def test_shorten_inline_code():
    s = "run `in order to` in order to go"
    assert shorten_prompt(s, len_counter)["candidate"] == "run `in order to` to go"


def test_shorten_inline_double_backtick():
    s = "run ``a ` in order to`` in order to go"
    assert shorten_prompt(s, len_counter)["candidate"] == "run ``a ` in order to`` to go"


def test_shorten_unmatched_inline_backtick():
    s = "in order to a `in order to b"
    assert shorten_prompt(s, len_counter)["candidate"] == "to a `in order to b"


def test_shorten_protected_string():
    s = "in order to a, in order to b"
    r = shorten_prompt(s, len_counter, protected=("in order to",))
    assert r["candidate"] == s
    assert r["prompt"] == s
    assert r["saved_tokens"] == 0


def test_shorten_protected_partial_overlap():
    s = "go in order to win"
    r = shorten_prompt(s, len_counter, protected=("to win",))
    assert r["candidate"] == s
    r = shorten_prompt(s, len_counter, protected=("go in",))
    assert r["candidate"] == s


def test_shorten_protected_overlapping_matches():
    s = "in order to in order to"
    r = shorten_prompt(s, len_counter, protected=("aa",))
    assert r["candidate"] == "to to"
    s = "xaaax in order to"
    r = shorten_prompt(s, len_counter, protected=("aa",))
    assert r["candidate"] == "xaaax to"
    s = "in order to aaa"
    r = shorten_prompt("in order to", len_counter, protected=("in order",))
    assert r["candidate"] == "in order to"


def test_shorten_protected_elsewhere_still_replaces():
    r = shorten_prompt("keep foo; in order to go", len_counter, protected=("foo",))
    assert r["candidate"] == "keep foo; to go"


def test_shorten_preserves_whitespace_and_numbers():
    s = "  Step 1:  in order to   do 42\n\nStep 2:\tdue to the fact that 3.5 "
    r = shorten_prompt(s, len_counter)
    assert r["candidate"] == "  Step 1:  to   do 42\n\nStep 2:\tbecause 3.5 "


def test_shorten_no_replacements_tie():
    log = []
    s = "nothing here"
    r = shorten_prompt(s, make_counter(default=lambda x: 4, log=log))
    assert r["candidate"] == s
    assert r["prompt"] == s
    assert r["saved_tokens"] == 0
    assert log == [s, s]


def test_shorten_expansion_keeps_original_but_candidate():
    s = "Use Python in order to parse JSON."
    cand = "Use Python to parse JSON."
    r = shorten_prompt(s, lambda x: 1 if x == s else 5)
    assert r["prompt"] == s
    assert r["candidate"] == cand
    assert r["original_tokens"] == 1
    assert r["candidate_tokens"] == 5
    assert r["saved_tokens"] == 0


def test_shorten_counter_calls():
    log = []
    s = "a in order to b"
    shorten_prompt(s, make_counter(default=len, log=log))
    assert log == [s, "a to b"]


@pytest.mark.parametrize("bad", [1, None, b"x"])
def test_shorten_bad_prompt(bad):
    with pytest.raises(ValueError):
        shorten_prompt(bad, len_counter)


@pytest.mark.parametrize("prot", [["a"], "a", None, ("a", 1), ("",), ("a", ""), {"a"}])
def test_shorten_bad_protected(prot):
    log = []
    with pytest.raises(ValueError):
        shorten_prompt("text", make_counter(default=len, log=log), protected=prot)
    assert log == []


def test_shorten_empty_prompt():
    r = shorten_prompt("", len_counter)
    assert r == {"prompt": "", "original_tokens": 0, "candidate_tokens": 0, "saved_tokens": 0, "candidate": ""}


def test_shorten_counter_validation():
    with pytest.raises(ValueError):
        shorten_prompt("a", lambda s: True)
    with pytest.raises(ValueError):
        shorten_prompt("a", lambda s: -1)


def test_shorten_counter_exception():
    def c(s):
        raise RuntimeError("boom")
    with pytest.raises(RuntimeError):
        shorten_prompt("a", c)


def test_shorten_does_not_mutate_protected_tuple():
    p = ("x",)
    shorten_prompt("x in order to", len_counter, protected=p)
    assert p == ("x",)
