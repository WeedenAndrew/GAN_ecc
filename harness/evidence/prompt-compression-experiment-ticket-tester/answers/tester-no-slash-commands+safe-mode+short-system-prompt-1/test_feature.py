import json
import base64
import pytest

from feature import (
    compare_prompt_tokens,
    huffman_encode,
    huffman_decode,
    shorten_prompt,
)


def counter_map(m):
    calls = []

    def f(s):
        calls.append(s)
        return m[s]

    f.calls = calls
    return f


# ---------- R1 ----------

def test_compare_selects_candidate():
    c = counter_map({"orig": 20, "cand": 12})
    r = compare_prompt_tokens("orig", "cand", c)
    assert r == {"prompt": "cand", "original_tokens": 20,
                 "candidate_tokens": 12, "saved_tokens": 8}
    assert c.calls == ["orig", "cand"]


def test_compare_tie_retains_original():
    c = counter_map({"a": 5, "b": 5})
    r = compare_prompt_tokens("a", "b", c)
    assert r["prompt"] == "a" and r["saved_tokens"] == 0


def test_compare_expansion_retains_original():
    c = counter_map({"a": 5, "b": 9})
    r = compare_prompt_tokens("a", "b", c)
    assert r == {"prompt": "a", "original_tokens": 5,
                 "candidate_tokens": 9, "saved_tokens": 0}


def test_compare_zero_and_empty_valid():
    r = compare_prompt_tokens("", "", lambda s: 0)
    assert r == {"prompt": "", "original_tokens": 0,
                 "candidate_tokens": 0, "saved_tokens": 0}


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_invalid_counts(bad):
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", lambda s: bad)


def test_compare_invalid_second_count():
    n = []

    def f(s):
        n.append(s)
        return 1 if s == "a" else -1

    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", f)
    assert n == ["a", "b"]


def test_compare_first_error_stops():
    n = []

    def f(s):
        n.append(s)
        return True

    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", f)
    assert n == ["a"]


def test_compare_non_string():
    n = []

    def f(s):
        n.append(s)
        return 1

    with pytest.raises(ValueError):
        compare_prompt_tokens(1, "b", f)
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", None, f)
    assert n == []


def test_compare_exception_propagates():
    class Boom(Exception):
        pass

    def f(s):
        raise Boom("x")

    with pytest.raises(Boom):
        compare_prompt_tokens("a", "b", f)


def test_compare_non_callable():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", 5)


# ---------- R2 ----------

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


def test_huffman_two_chars():
    p = huffman_encode("ab")
    d = json.loads(p)
    assert d["codebook"] == {"a": "0", "b": "1"}
    assert d["bit_length"] == 2
    assert base64.b64decode(d["data"]) == bytes([0b01000000])
    assert p == '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'
    assert huffman_decode(p) == "ab"


def test_huffman_tiebreak_and_merge():
    # a:1 b:1 c:2 -> merge a,b (node a:2) ; then c(2,'c') vs ab(2,'a'): ab first
    p = huffman_encode("abcc")
    d = json.loads(p)
    assert d["codebook"] == {"a": "00", "b": "01", "c": "1"}


def test_huffman_unicode_roundtrip():
    s = "snowman ☃ and café\n"
    p = huffman_encode(s)
    assert p.isascii()
    assert huffman_decode(p) == s


def test_huffman_deterministic_and_compact():
    s = "hello world, hello huffman"
    assert huffman_encode(s) == huffman_encode(s)
    d = json.loads(huffman_encode(s))
    assert huffman_encode(s) == json.dumps(
        d, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    assert set(d) == {"codebook", "data", "bit_length"}


def test_huffman_roundtrip_various():
    for s in ["a", "abracadabra", "x" * 100, "日本語テキスト", "a b\tc\n", "😀😀a"]:
        assert huffman_decode(huffman_encode(s)) == s


def pkt(codebook, data, bits):
    return json.dumps({"codebook": codebook, "data": data, "bit_length": bits})


def b64(b):
    return base64.b64encode(b).decode()


def test_decode_noncanonical_ok():
    assert huffman_decode(
        ' { "bit_length" : 2, "codebook": {"a":"0","b":"1"}, "data":"QA==" } ') == "ab"


def test_decode_valid_alternate_codebook():
    assert huffman_decode(pkt({"a": "1", "b": "0"}, b64(b"\x40"), 2)) == "ba"


@pytest.mark.parametrize("bad", [
    5, None, "not json", "[]", '"x"', "{",
    '{"codebook":{},"data":"","bit_length":0,"bit_length":0}',
])
def test_decode_malformed_json(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


def test_decode_extra_missing_fields():
    with pytest.raises(ValueError):
        huffman_decode(json.dumps({"codebook": {}, "data": "", "bit_length": 0, "x": 1}))
    with pytest.raises(ValueError):
        huffman_decode(json.dumps({"codebook": {}, "data": ""}))


def test_decode_wrong_types():
    with pytest.raises(ValueError):
        huffman_decode(pkt([], "", 0))
    with pytest.raises(ValueError):
        huffman_decode(pkt({}, 5, 0))
    with pytest.raises(ValueError):
        huffman_decode(pkt({}, "", "0"))
    with pytest.raises(ValueError):
        huffman_decode(pkt({}, "", False))
    with pytest.raises(ValueError):
        huffman_decode(pkt({}, "", 0.0))


def test_decode_bad_bit_length():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0"}, "AA==", True))
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0"}, "AA==", -1))


def test_decode_invalid_base64():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0"}, "!!!!", 1))
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0"}, "AA", 1))


def test_decode_length_mismatch():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0"}, b64(b"\x00\x00"), 4))
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0"}, "", 4))


def test_decode_bad_padding():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0"}, b64(b"\x01"), 4))


def test_decode_zero_length_requirements():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0"}, "", 0))
    with pytest.raises(ValueError):
        huffman_decode(pkt({}, "AA==", 0))
    with pytest.raises(ValueError):
        huffman_decode(pkt({}, "AA==", 1))


def test_decode_codebook_invalid():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"ab": "0"}, b64(b"\x00"), 1))
    with pytest.raises(ValueError):
        huffman_decode(pkt({"": "0"}, b64(b"\x00"), 1))
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": ""}, b64(b"\x00"), 1))
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "2"}, b64(b"\x00"), 1))
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": 0}, b64(b"\x00"), 1))


def test_decode_prefix_collision():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0", "b": "01"}, b64(b"\x00"), 1))


def test_decode_duplicate_codes():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0", "b": "0"}, b64(b"\x00"), 1))


def test_decode_unknown_path():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0"}, b64(b"\x80"), 1))


def test_decode_unfinished_final_code():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "00", "b": "01"}, b64(b"\x00"), 3))


# ---------- R3 ----------

def count_len(s):
    return len(s)


def test_shorten_basic():
    r = shorten_prompt("Use Python in order to parse JSON.", count_len)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["original_tokens"] == 34
    assert r["candidate_tokens"] == 25
    assert r["saved_tokens"] == 9
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens",
                      "saved_tokens", "candidate"}


def test_shorten_other_phrases():
    r = shorten_prompt("Stop due to the fact that it is bad, for the purpose of testing.",
                       count_len)
    assert r["candidate"] == "Stop because it is bad, for testing."


def test_shorten_case_and_boundary():
    for s in ["IN ORDER TO", "in order today", "In order to"]:
        r = shorten_prompt(s, count_len)
        assert r["candidate"] == s


def test_shorten_code_protected():
    s = "Do `in order to` and\n```\nin order to\n```\nthen in order to go"
    r = shorten_prompt(s, count_len)
    assert r["candidate"] == "Do `in order to` and\n```\nin order to\n```\nthen to go"


def test_shorten_tilde_and_unclosed_fence():
    s = "~~~\nin order to\n~~~\nin order to x"
    assert shorten_prompt(s, count_len)["candidate"] == "~~~\nin order to\n~~~\nto x"
    s = "a in order to b\n```py\nin order to c"
    assert shorten_prompt(s, count_len)["candidate"] == "a to b\n```py\nin order to c"


def test_shorten_unmatched_inline_protects_rest():
    s = "x `in order to y in order to"
    assert shorten_prompt(s, count_len)["candidate"] == s


def test_shorten_double_backtick_inline():
    s = "``a ` in order to`` in order to"
    assert shorten_prompt(s, count_len)["candidate"] == "``a ` in order to`` to"


def test_shorten_user_protected():
    s = "in order to a, in order to b"
    r = shorten_prompt(s, count_len, protected=("in order to",))
    assert r["candidate"] == s
    assert r["saved_tokens"] == 0 and r["prompt"] == s


def test_shorten_partial_overlap_not_replaced():
    s = "go in order to win"
    r = shorten_prompt(s, count_len, protected=("order to win",))
    assert r["candidate"] == s
    r = shorten_prompt(s, count_len, protected=("go in",))
    assert r["candidate"] == s


def test_shorten_overlapping_protected():
    s = "aaa in order to"
    r = shorten_prompt(s, count_len, protected=("aa", "a i"))
    assert r["candidate"] == s


def test_shorten_whitespace_and_numbers_kept():
    s = "  Step 1:  in order to  do 42\n\n  things\t"
    assert shorten_prompt(s, count_len)["candidate"] == "  Step 1:  to  do 42\n\n  things\t"


def test_shorten_no_replacements_calls_counter_twice():
    calls = []

    def f(x):
        calls.append(x)
        return 3

    r = shorten_prompt("nothing here", f)
    assert calls == ["nothing here", "nothing here"]
    assert r["candidate"] == "nothing here"
    assert r["saved_tokens"] == 0 and r["prompt"] == "nothing here"


def test_shorten_expansion_keeps_original_and_candidate():
    def f(x):
        return 1 if "in order to" in x else 5

    s = "go in order to win"
    r = shorten_prompt(s, f)
    assert r["prompt"] == s
    assert r["candidate"] == "go to win"
    assert r["saved_tokens"] == 0
    assert r["original_tokens"] == 1 and r["candidate_tokens"] == 5


def test_shorten_validation():
    with pytest.raises(ValueError):
        shorten_prompt(5, count_len)
    with pytest.raises(ValueError):
        shorten_prompt("a", count_len, protected=["x"])
    with pytest.raises(ValueError):
        shorten_prompt("a", count_len, protected=("",))
    with pytest.raises(ValueError):
        shorten_prompt("a", count_len, protected=(1,))
    with pytest.raises(ValueError):
        shorten_prompt("a", count_len, protected="x")


def test_shorten_counter_validation_and_exceptions():
    with pytest.raises(ValueError):
        shorten_prompt("a", lambda s: True)

    class Boom(Exception):
        pass

    def f(s):
        raise Boom()

    with pytest.raises(Boom):
        shorten_prompt("a", f)
    with pytest.raises(TypeError):
        shorten_prompt("a", None)


def test_shorten_word_boundary_prefix():
    s = "x in order to, (in order to) in order tomorrow"
    assert shorten_prompt(s, count_len)["candidate"] == "x to, (to) in order tomorrow"
