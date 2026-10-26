import json
import base64
import pytest

from feature import (
    compare_prompt_tokens,
    huffman_encode,
    huffman_decode,
    shorten_prompt,
)


def make_counter(mapping=None, default=0, log=None):
    def counter(s):
        if log is not None:
            log.append(s)
        if mapping is not None and s in mapping:
            return mapping[s]
        return default
    return counter


def length_counter(s):
    return len(s)


# ---------- R1 ----------

def test_compare_selects_candidate():
    r = compare_prompt_tokens("orig", "cand", make_counter({"orig": 20, "cand": 12}))
    assert r == {"prompt": "cand", "original_tokens": 20,
                 "candidate_tokens": 12, "saved_tokens": 8}


def test_compare_tie_retains_original():
    r = compare_prompt_tokens("a", "b", make_counter({"a": 5, "b": 5}))
    assert r == {"prompt": "a", "original_tokens": 5,
                 "candidate_tokens": 5, "saved_tokens": 0}


def test_compare_expansion_retains_original():
    r = compare_prompt_tokens("a", "b", make_counter({"a": 5, "b": 9}))
    assert r["prompt"] == "a"
    assert r["saved_tokens"] == 0
    assert r["candidate_tokens"] == 9


def test_compare_zero_counts_valid():
    r = compare_prompt_tokens("", "", make_counter(default=0))
    assert r == {"prompt": "", "original_tokens": 0,
                 "candidate_tokens": 0, "saved_tokens": 0}


def test_compare_call_order_and_count():
    log = []
    compare_prompt_tokens("o", "c", make_counter({"o": 3, "c": 2}, log=log))
    assert log == ["o", "c"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_invalid_original_count(bad):
    log = []
    with pytest.raises(ValueError):
        compare_prompt_tokens("o", "c", make_counter({"o": bad, "c": 1}, log=log))
    assert log == ["o"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5])
def test_compare_invalid_candidate_count(bad):
    with pytest.raises(ValueError):
        compare_prompt_tokens("o", "c", make_counter({"o": 3, "c": bad}))


@pytest.mark.parametrize("o,c", [(1, "c"), ("o", 1), (None, "c"), ("o", b"c")])
def test_compare_non_string(o, c):
    log = []
    with pytest.raises(ValueError):
        compare_prompt_tokens(o, c, make_counter(log=log))
    assert log == []


def test_compare_counter_exception_propagates():
    class Boom(Exception):
        pass
    log = []

    def counter(s):
        log.append(s)
        raise Boom("x")
    with pytest.raises(Boom):
        compare_prompt_tokens("o", "c", counter)
    assert log == ["o"]


def test_compare_noncallable_counter():
    with pytest.raises(TypeError):
        compare_prompt_tokens("o", "c", None)


# ---------- R2 ----------

@pytest.mark.parametrize("text", [
    "", "aaaa", "ab", "snowman ☃ and café\n",
    "hello world, this is a prompt", "x", "😀😀a",
])
def test_huffman_roundtrip(text):
    assert huffman_decode(huffman_encode(text)) == text


def test_huffman_empty_packet():
    p = huffman_encode("")
    assert p == '{"bit_length":0,"codebook":{},"data":""}'


def test_huffman_single_char():
    p = json.loads(huffman_encode("aaaa"))
    assert p["codebook"] == {"a": "0"}
    assert p["bit_length"] == 4
    assert base64.b64decode(p["data"]) == b"\x00"


def test_huffman_ab_codes():
    s = huffman_encode("ab")
    p = json.loads(s)
    assert p["codebook"] == {"a": "0", "b": "1"}
    assert p["bit_length"] == 2
    assert base64.b64decode(p["data"]) == bytes([0b01000000])
    assert s == json.dumps(p, ensure_ascii=True, sort_keys=True,
                           separators=(",", ":"))


def test_huffman_tiebreak_and_structure():
    # a:1 b:1 c:2 -> merge a,b (a left) => ab(2); then c(2) vs ab(2): tie by min code point: ab has 'a' < 'c'
    p = json.loads(huffman_encode("abcc"))
    assert p["codebook"] == {"a": "00", "b": "01", "c": "1"}


def test_huffman_frequency_codes():
    p = json.loads(huffman_encode("aaabbc"))
    cb = p["codebook"]
    assert len(cb["a"]) == 1
    assert len(cb["b"]) == 2 and len(cb["c"]) == 2


def test_huffman_deterministic_and_ascii():
    t = "snowman ☃ and café\n"
    a = huffman_encode(t)
    assert a == huffman_encode(t)
    assert a.isascii()


def _packet(codebook, data, bit_length):
    return json.dumps({"codebook": codebook, "data": data, "bit_length": bit_length})


def b64(b):
    return base64.b64encode(b).decode()


def test_decode_noncanonical_whitespace_ok():
    pkt = '{ "data": "QA==", "bit_length": 2, "codebook": {"a": "0", "b": "1"} }'
    assert huffman_decode(pkt) == "ab"


def test_decode_valid_custom_codebook():
    # a=0, b=10, c=11 ; "abc" -> 0 10 11 -> 01011 => 01011000
    pkt = _packet({"a": "0", "b": "10", "c": "11"}, b64(bytes([0b01011000])), 5)
    assert huffman_decode(pkt) == "abc"


@pytest.mark.parametrize("bad", [None, 1, b"{}", ["x"]])
def test_decode_non_string(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


@pytest.mark.parametrize("pkt", [
    "", "not json", "[]", "1", "null", '"x"',
    '{"codebook":{},"data":"","bit_length":0,"extra":1}',
    '{"codebook":{},"data":""}',
    '{"codebook":{},"bit_length":0}',
    '{"codebook":{},"data":"","bit_length":0,"bit_length":0}',
    '{"codebook":[],"data":"","bit_length":0}',
    '{"codebook":{},"data":5,"bit_length":0}',
    '{"codebook":{},"data":"","bit_length":false}',
    '{"codebook":{},"data":"","bit_length":0.0}',
    '{"codebook":{},"data":"","bit_length":-1}',
    '{"codebook":{"a":"0"},"data":"","bit_length":0}',
    '{"codebook":{},"data":"AA==","bit_length":0}',
    '{"codebook":{},"data":"AA==","bit_length":1}',
])
def test_decode_malformed(pkt):
    with pytest.raises(ValueError):
        huffman_decode(pkt)


def test_decode_invalid_base64():
    with pytest.raises(ValueError):
        huffman_decode(_packet({"a": "0"}, "!!!!", 4))


def test_decode_prefix_collision():
    with pytest.raises(ValueError):
        huffman_decode(_packet({"a": "0", "b": "01"}, b64(b"\x00"), 2))


def test_decode_duplicate_codes():
    with pytest.raises(ValueError):
        huffman_decode(_packet({"a": "0", "b": "0"}, b64(b"\x00"), 2))


@pytest.mark.parametrize("cb", [
    {"ab": "0"}, {"": "0"}, {"a": ""}, {"a": "2"}, {"a": 0}, {"a": "0 "},
])
def test_decode_bad_codebook_entries(cb):
    with pytest.raises(ValueError):
        huffman_decode(_packet(cb, b64(b"\x00"), 1))


def test_decode_bad_padding():
    # ab -> 01 then padding must be zero
    with pytest.raises(ValueError):
        huffman_decode(_packet({"a": "0", "b": "1"}, b64(bytes([0b01000001])), 2))


def test_decode_length_mismatch():
    with pytest.raises(ValueError):
        huffman_decode(_packet({"a": "0", "b": "1"}, b64(b"\x00\x00"), 2))
    with pytest.raises(ValueError):
        huffman_decode(_packet({"a": "0", "b": "1"}, b64(b"\x00"), 9))


def test_decode_unfinished_final_code():
    # codes a=0,b=10,c=11; bits "01" -> a then incomplete '1'
    with pytest.raises(ValueError):
        huffman_decode(_packet({"a": "0", "b": "10", "c": "11"},
                               b64(bytes([0b01000000])), 2))


def test_decode_unknown_bit_path():
    # incomplete code tree: only a=00; bit '1' leads nowhere
    with pytest.raises(ValueError):
        huffman_decode(_packet({"a": "00"}, b64(bytes([0b10000000])), 2))


def test_decode_positive_bits_empty_codebook():
    with pytest.raises(ValueError):
        huffman_decode(_packet({}, b64(b"\x00"), 1))


# ---------- R3 ----------

def test_shorten_basic():
    r = shorten_prompt("Use Python in order to parse JSON.", length_counter)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["original_tokens"] == len("Use Python in order to parse JSON.")
    assert r["saved_tokens"] == 9
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens",
                      "saved_tokens", "candidate"}


def test_shorten_other_phrases():
    r = shorten_prompt("Do it due to the fact that X. Tool for the purpose of Y.",
                       length_counter)
    assert r["candidate"] == "Do it because X. Tool for Y."


@pytest.mark.parametrize("t", [
    "IN ORDER TO go", "in order today", "In order to go" if False else "xin order to go",
    "in order tomorrow",
])
def test_shorten_unchanged(t):
    r = shorten_prompt(t, length_counter)
    assert r["candidate"] == t
    assert r["prompt"] == t
    assert r["saved_tokens"] == 0


def test_shorten_fenced_code():
    t = "Run:\n```\nin order to\n```\nthen in order to stop"
    r = shorten_prompt(t, length_counter)
    assert r["candidate"] == "Run:\n```\nin order to\n```\nthen to stop"


def test_shorten_tilde_fence_and_unclosed():
    t = "~~~\nin order to\n~~~\nok"
    assert shorten_prompt(t, length_counter)["candidate"] == t
    t2 = "a in order to b\n```\nin order to c"
    assert shorten_prompt(t2, length_counter)["candidate"] == \
        "a to b\n```\nin order to c"


def test_shorten_inline_code():
    t = "use `in order to` and in order to"
    assert shorten_prompt(t, length_counter)["candidate"] == "use `in order to` and to"


def test_shorten_unmatched_inline_protects_to_end():
    t = "in order to `x in order to y"
    assert shorten_prompt(t, length_counter)["candidate"] == "to `x in order to y"


def test_shorten_protected_strings():
    t = "in order to a, in order to b"
    r = shorten_prompt(t, length_counter, protected=("in order to",))
    assert r["candidate"] == t
    assert r["saved_tokens"] == 0


def test_shorten_partial_overlap_protected():
    t = "go in order to win"
    r = shorten_prompt(t, length_counter, protected=("order to win",))
    assert r["candidate"] == t


def test_shorten_overlapping_protected_matches():
    t = "aaa in order to b"
    r = shorten_prompt(t, length_counter, protected=("aa", "r to"))
    assert r["candidate"] == t


def test_shorten_preserves_whitespace_and_numbers():
    t = "Step 1:  in order to  go\n\n  Step 2: 42 items"
    assert shorten_prompt(t, length_counter)["candidate"] == \
        "Step 1:  to  go\n\n  Step 2: 42 items"


def test_shorten_tie_retains_original_keeps_candidate():
    t = "Use Python in order to parse JSON."
    r = shorten_prompt(t, lambda s: 5)
    assert r["prompt"] == t
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["saved_tokens"] == 0


def test_shorten_expansion_retains_original():
    t = "Use Python in order to parse JSON."
    r = shorten_prompt(t, lambda s: 1 if s == t else 9)
    assert r["prompt"] == t
    assert r["candidate"] != t
    assert r["saved_tokens"] == 0


def test_shorten_no_replacements_calls_counter_twice():
    log = []
    t = "Nothing here."
    r = shorten_prompt(t, make_counter(log=log))
    assert log == [t, t]
    assert r["candidate"] == t
    assert r["prompt"] == t


def test_shorten_counter_calls_original_first():
    log = []
    t = "x in order to y"
    shorten_prompt(t, make_counter(log=log))
    assert log == [t, "x to y"]


def test_shorten_invalid_args():
    with pytest.raises(ValueError):
        shorten_prompt(5, length_counter)
    with pytest.raises(ValueError):
        shorten_prompt("a", length_counter, protected=["a"])
    with pytest.raises(ValueError):
        shorten_prompt("a", length_counter, protected=("a", 1))
    with pytest.raises(ValueError):
        shorten_prompt("a", length_counter, protected=("",))
    with pytest.raises(ValueError):
        shorten_prompt("a", length_counter, protected="a")


def test_shorten_invalid_args_no_counter_call():
    log = []
    with pytest.raises(ValueError):
        shorten_prompt("a", make_counter(log=log), protected=("",))
    assert log == []


def test_shorten_counter_validation():
    with pytest.raises(ValueError):
        shorten_prompt("a", lambda s: True)
    with pytest.raises(ValueError):
        shorten_prompt("a", lambda s: -1)


def test_shorten_noncallable_counter():
    with pytest.raises(TypeError):
        shorten_prompt("a in order to b", None)


def test_shorten_counter_exception_propagates():
    def boom(s):
        raise RuntimeError("bad")
    with pytest.raises(RuntimeError):
        shorten_prompt("a", boom)
