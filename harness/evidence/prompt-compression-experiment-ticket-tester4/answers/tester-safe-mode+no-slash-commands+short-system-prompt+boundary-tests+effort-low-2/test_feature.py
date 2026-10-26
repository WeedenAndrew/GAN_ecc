import json
import base64
import pytest

from feature import (
    compare_prompt_tokens,
    huffman_encode,
    huffman_decode,
    shorten_prompt,
)


def mk_counter(mapping=None, default=0, log=None):
    def c(s):
        if log is not None:
            log.append(s)
        if mapping is not None and s in mapping:
            return mapping[s]
        return default
    return c


def length_counter(s):
    return len(s)


# ---------- R1 ----------

def test_compare_selects_candidate():
    r = compare_prompt_tokens("o", "c", mk_counter({"o": 20, "c": 12}))
    assert r == {"prompt": "c", "original_tokens": 20,
                 "candidate_tokens": 12, "saved_tokens": 8}


def test_compare_one_lower_boundary():
    r = compare_prompt_tokens("o", "c", mk_counter({"o": 5, "c": 4}))
    assert r["prompt"] == "c" and r["saved_tokens"] == 1


def test_compare_tie_retains_original():
    r = compare_prompt_tokens("o", "c", mk_counter({"o": 5, "c": 5}))
    assert r == {"prompt": "o", "original_tokens": 5,
                 "candidate_tokens": 5, "saved_tokens": 0}


def test_compare_expansion_retains_original():
    r = compare_prompt_tokens("o", "c", mk_counter({"o": 5, "c": 6}))
    assert r == {"prompt": "o", "original_tokens": 5,
                 "candidate_tokens": 6, "saved_tokens": 0}


def test_compare_zero_counts():
    r = compare_prompt_tokens("", "", mk_counter(default=0))
    assert r == {"prompt": "", "original_tokens": 0,
                 "candidate_tokens": 0, "saved_tokens": 0}
    r = compare_prompt_tokens("o", "c", mk_counter({"o": 1, "c": 0}))
    assert r["prompt"] == "c" and r["saved_tokens"] == 1


def test_compare_call_order_and_once():
    log = []
    compare_prompt_tokens("o", "c", mk_counter(default=1, log=log))
    assert log == ["o", "c"]


@pytest.mark.parametrize("bad", [None, 1, b"x", ["a"]])
def test_compare_non_string_original(bad):
    log = []
    with pytest.raises(ValueError):
        compare_prompt_tokens(bad, "c", mk_counter(log=log))
    assert log == []


@pytest.mark.parametrize("bad", [None, 1, b"x", ["a"]])
def test_compare_non_string_candidate(bad):
    log = []
    with pytest.raises(ValueError):
        compare_prompt_tokens("o", bad, mk_counter(log=log))
    assert log == []


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None, 2.0])
def test_compare_invalid_original_count_stops(bad):
    log = []
    with pytest.raises(ValueError):
        compare_prompt_tokens("o", "c", mk_counter(default=bad, log=log))
    assert log == ["o"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5])
def test_compare_invalid_candidate_count(bad):
    with pytest.raises(ValueError):
        compare_prompt_tokens("o", "c", mk_counter({"o": 3, "c": bad}))


def test_compare_counter_exception_propagates():
    class Boom(Exception):
        pass

    def c(s):
        raise Boom("x")
    with pytest.raises(Boom):
        compare_prompt_tokens("o", "c", c)


def test_compare_candidate_counter_exception_propagates():
    class Boom(Exception):
        pass

    def c(s):
        if s == "c":
            raise Boom()
        return 1
    with pytest.raises(Boom):
        compare_prompt_tokens("o", "c", c)


def test_compare_non_callable():
    with pytest.raises(TypeError):
        compare_prompt_tokens("o", "c", 5)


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


def test_huffman_single_one_char():
    p = huffman_encode("a")
    assert json.loads(p)["bit_length"] == 1
    assert huffman_decode(p) == "a"


def test_huffman_ab():
    p = huffman_encode("ab")
    d = json.loads(p)
    assert d["codebook"] == {"a": "0", "b": "1"}
    assert d["bit_length"] == 2
    assert base64.b64decode(d["data"]) == bytes([0b01000000])
    assert p == '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'


def test_huffman_tiebreak_three():
    # a:1 b:1 c:2 -> merge a,b (a left) => ab(2); then c(2) vs ab(2):
    # tie by lowest code point: ab -> 'a' < 'c', so ab is first (left, 0)
    p = huffman_encode("abcc")
    cb = json.loads(p)["codebook"]
    assert cb == {"a": "00", "b": "01", "c": "1"}
    assert huffman_decode(p) == "abcc"


def test_huffman_frequency_order():
    p = huffman_encode("aaabbc")
    cb = json.loads(p)["codebook"]
    # c(1), b(2) merge: c left -> cb(3); a(3) vs cb(3): tie, c<... min('b','c')=b vs a: a first
    assert cb == {"a": "0", "c": "10", "b": "11"}


def test_huffman_roundtrip_unicode():
    s = "snowman ☃ and café\n"
    p = huffman_encode(s)
    assert p.isascii()
    assert huffman_decode(p) == s


def test_huffman_roundtrip_astral():
    s = "a😀b😀😀"
    assert huffman_decode(huffman_encode(s)) == s


def test_huffman_deterministic():
    s = "the quick brown fox jumps over the lazy dog"
    assert huffman_encode(s) == huffman_encode(s)
    assert huffman_decode(huffman_encode(s)) == s


def test_huffman_format_compact_sorted():
    s = "hello world"
    p = huffman_encode(s)
    d = json.loads(p)
    assert set(d) == {"codebook", "data", "bit_length"}
    assert p == json.dumps(d, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def test_huffman_bit_length_not_multiple_of_8():
    s = "abcde"
    d = json.loads(huffman_encode(s))
    assert len(base64.b64decode(d["data"])) == (d["bit_length"] + 7) // 8


def test_huffman_exact_byte_boundary():
    s = "a" * 8
    d = json.loads(huffman_encode(s))
    assert d["bit_length"] == 8
    assert base64.b64decode(d["data"]) == b"\x00"
    assert huffman_decode(huffman_encode(s)) == s
    s = "a" * 9
    d = json.loads(huffman_encode(s))
    assert len(base64.b64decode(d["data"])) == 2


@pytest.mark.parametrize("bad", [None, 1, b"x", ["{}"]])
def test_decode_non_string(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


def test_encode_non_string():
    with pytest.raises(ValueError):
        huffman_encode(None)


def pk(cb, data, bl, **extra):
    d = {"codebook": cb, "data": data, "bit_length": bl}
    d.update(extra)
    return json.dumps(d)


def b64(b):
    return base64.b64encode(b).decode()


def test_decode_accepts_noncanonical_json():
    p = ' { "data" : "QA==", "bit_length": 2, "codebook": {"b":"1","a":"0"} } '
    assert huffman_decode(p) == "ab"


def test_decode_accepts_noncanonical_valid_codebook():
    # a=1, b=0 (non-Huffman but prefix-free); bits 10 -> "ab"
    assert huffman_decode(pk({"a": "1", "b": "0"}, b64(b"\x80"), 2)) == "ab"


@pytest.mark.parametrize("p", [
    "", "not json", "{", "[]", "null", '"x"', "1",
    '{"codebook":{},"data":"","bit_length":0,"codebook":{}}',
])
def test_decode_malformed_json(p):
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_repeated_codebook_key():
    p = '{"codebook":{"a":"0","a":"1"},"data":"AA==","bit_length":1}'
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_missing_field():
    for k in ("codebook", "data", "bit_length"):
        d = {"codebook": {}, "data": "", "bit_length": 0}
        del d[k]
        with pytest.raises(ValueError):
            huffman_decode(json.dumps(d))


def test_decode_extra_field():
    with pytest.raises(ValueError):
        huffman_decode(pk({}, "", 0, extra=1))


@pytest.mark.parametrize("cb,data,bl", [
    ([], "", 0),
    ({}, 5, 0),
    ({}, None, 0),
    ({}, "", "0"),
    ({}, "", None),
    ({}, "", 0.0),
    ({}, "", True),
    ({}, "", False),
    ({}, "", -1),
    ("x", "", 0),
])
def test_decode_wrong_types(cb, data, bl):
    with pytest.raises(ValueError):
        huffman_decode(pk(cb, data, bl))


def test_decode_invalid_base64():
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "!!!!", 1))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "AA", 1))  # missing padding


def test_decode_zero_bits_requires_empty():
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "", 0))
    with pytest.raises(ValueError):
        huffman_decode(pk({}, "AA==", 0))


def test_decode_positive_bits_requires_codebook():
    with pytest.raises(ValueError):
        huffman_decode(pk({}, "AA==", 1))


def test_decode_length_mismatch():
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, b64(b"\x00\x00"), 8))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, b64(b"\x00"), 9))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, b64(b"\x00"), 17))


def test_decode_bad_padding():
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0", "b": "1"}, b64(b"\x41"), 2))
    # valid padding control
    assert huffman_decode(pk({"a": "0", "b": "1"}, b64(b"\x40"), 2)) == "ab"


def test_decode_prefix_collision():
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0", "b": "01"}, b64(b"\x00"), 1))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0", "b": "0"}, b64(b"\x00"), 1))


@pytest.mark.parametrize("code", ["", "2", "0a", " 0", "٠"])
def test_decode_bad_code_values(code):
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": code}, b64(b"\x00"), 1))


def test_decode_non_string_code():
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": 0}, b64(b"\x00"), 1))


def test_decode_multichar_key():
    with pytest.raises(ValueError):
        huffman_decode(pk({"ab": "0"}, b64(b"\x00"), 1))
    with pytest.raises(ValueError):
        huffman_decode(pk({"": "0"}, b64(b"\x00"), 1))


def test_decode_unfinished_final_code():
    # codes 00,01,1 ; bits "0" -> incomplete
    cb = {"a": "00", "b": "01", "c": "1"}
    with pytest.raises(ValueError):
        huffman_decode(pk(cb, b64(b"\x00"), 1))
    # bits 1,0 -> c then incomplete
    with pytest.raises(ValueError):
        huffman_decode(pk(cb, b64(b"\x80"), 2))
    # complete control: 1,00 -> "ca"
    assert huffman_decode(pk(cb, b64(b"\x80"), 3)) == "ca"


def test_decode_unknown_path():
    # only code "0"; bit 1 has no path
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, b64(b"\x80"), 1))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "00", "b": "01"}, b64(b"\x80"), 2))


# ---------- R3 ----------

def test_shorten_basic():
    r = shorten_prompt("Use Python in order to parse JSON.", length_counter)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["original_tokens"] == 34
    assert r["candidate_tokens"] == 25
    assert r["saved_tokens"] == 9
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens",
                      "saved_tokens", "candidate"}


def test_shorten_all_replacements():
    s = "A in order to b. B due to the fact that c. C for the purpose of d."
    r = shorten_prompt(s, length_counter)
    assert r["candidate"] == "A to b. B because c. C for d."


def test_shorten_multiple_occurrences():
    r = shorten_prompt("in order to x, in order to y", length_counter)
    assert r["candidate"] == "to x, to y"


def test_shorten_case_sensitive():
    s = "IN ORDER TO and In order to"
    r = shorten_prompt(s, length_counter)
    assert r["candidate"] == s
    assert r["prompt"] == s
    assert r["saved_tokens"] == 0


def test_shorten_word_boundary():
    for s in ["in order today", "xin order to", "in order tomorrow",
              "in order too", "ain order to"]:
        assert shorten_prompt(s, length_counter)["candidate"] == s


def test_shorten_boundary_with_punctuation_and_edges():
    assert shorten_prompt("in order to", length_counter)["candidate"] == "to"
    assert shorten_prompt("(in order to)", length_counter)["candidate"] == "(to)"
    assert shorten_prompt("é in order to", length_counter)["candidate"] == "é to"
    assert shorten_prompt("éin order to", length_counter)["candidate"] == "éin order to"


def test_shorten_whitespace_must_match_exactly():
    s = "in  order to"
    assert shorten_prompt(s, length_counter)["candidate"] == s


def test_shorten_preserves_whitespace_numbers_lines():
    s = "Step 1:  do 42 things\n\tin order to win  \nStep 2: 3.14"
    r = shorten_prompt(s, length_counter)
    assert r["candidate"] == "Step 1:  do 42 things\n\tto win  \nStep 2: 3.14"


def test_shorten_inline_code_protected():
    s = "run `in order to` in order to go"
    r = shorten_prompt(s, length_counter)
    assert r["candidate"] == "run `in order to` to go"


def test_shorten_double_backtick_inline():
    s = "x ``a ` in order to`` in order to y"
    r = shorten_prompt(s, length_counter)
    assert r["candidate"] == "x ``a ` in order to`` to y"


def test_shorten_unmatched_inline_runs_to_end():
    s = "in order to `in order to and in order to"
    r = shorten_prompt(s, length_counter)
    assert r["candidate"] == "to `in order to and in order to"


def test_shorten_inline_mismatched_run_lengths():
    s = "`` in order to ` in order to"
    r = shorten_prompt(s, length_counter)
    assert r["candidate"] == s


def test_shorten_fenced_backticks():
    s = "in order to\n```\nin order to\n```\nin order to"
    r = shorten_prompt(s, length_counter)
    assert r["candidate"] == "to\n```\nin order to\n```\nto"


def test_shorten_fenced_tildes():
    s = "~~~py\nin order to\n~~~\nin order to"
    r = shorten_prompt(s, length_counter)
    assert r["candidate"] == "~~~py\nin order to\n~~~\nto"


def test_shorten_fence_three_spaces_indent_ok():
    s = "   ```\nin order to\n   ```\nin order to"
    r = shorten_prompt(s, length_counter)
    assert r["candidate"] == "   ```\nin order to\n   ```\nto"


def test_shorten_fence_four_spaces_not_fence():
    s = "    ```\nin order to\n    ```\n"
    r = shorten_prompt(s, length_counter)
    assert r["candidate"] == "    ```\nto\n    ```\n"


def test_shorten_fence_two_backticks_not_fence():
    s = "``\nin order to\n``"
    # not a fence; also double backtick inline spans the text
    r = shorten_prompt("a\n~~\nin order to\n~~", length_counter)
    assert r["candidate"] == "a\n~~\nto\n~~"


def test_shorten_fence_close_needs_same_char_and_length():
    s = "````\nin order to\n```\nin order to\n~~~~\nin order to\n````\nin order to"
    r = shorten_prompt(s, length_counter)
    assert r["candidate"] == ("````\nin order to\n```\nin order to\n~~~~\n"
                              "in order to\n````\nto")


def test_shorten_fence_close_longer_run_ok():
    s = "```\nin order to\n`````\nin order to"
    r = shorten_prompt(s, length_counter)
    assert r["candidate"] == "```\nin order to\n`````\nto"


def test_shorten_fence_close_trailing_spaces_tabs_ok():
    s = "```\nin order to\n``` \t\nin order to"
    r = shorten_prompt(s, length_counter)
    assert r["candidate"] == "```\nin order to\n``` \t\nto"


def test_shorten_fence_close_with_text_not_closing():
    s = "```\nin order to\n``` x\nin order to"
    r = shorten_prompt(s, length_counter)
    assert r["candidate"] == s


def test_shorten_unclosed_fence_to_end():
    s = "in order to\n```\nin order to\nin order to"
    r = shorten_prompt(s, length_counter)
    assert r["candidate"] == "to\n```\nin order to\nin order to"


def test_shorten_user_protected_all_occurrences():
    s = "in order to x in order to y"
    r = shorten_prompt(s, length_counter, protected=("in order to",))
    assert r["candidate"] == s
    assert r["prompt"] == s
    assert r["saved_tokens"] == 0


def test_shorten_user_protected_other_text_still_replaced():
    s = "KEEP in order to; in order to"
    r = shorten_prompt(s, length_counter, protected=("KEEP in order to",))
    assert r["candidate"] == "KEEP in order to; to"


def test_shorten_protected_partial_overlap():
    s = "in order to go"
    r = shorten_prompt(s, length_counter, protected=("to go",))
    assert r["candidate"] == s
    r = shorten_prompt(s, length_counter, protected=("in o",))
    assert r["candidate"] == s


def test_shorten_protected_adjacent_not_overlapping():
    s = "in order to go"
    r = shorten_prompt(s, length_counter, protected=(" go",))
    assert r["candidate"] == "to go"
    r = shorten_prompt(s, length_counter, protected=("zzz",))
    assert r["candidate"] == "to go"


def test_shorten_protected_overlapping_matches():
    s = "aaa in order to"
    r = shorten_prompt(s, length_counter, protected=("aa", "r to"))
    assert r["candidate"] == s
    s = "xx in order to"
    # overlapping matches of "xx" in "xxx"
    r = shorten_prompt("xxx in order to", length_counter, protected=("xx",))
    assert r["candidate"] == "xxx to"
    r = shorten_prompt("in order toto", length_counter, protected=("toto", "orde"))
    assert r["candidate"] == "in order toto"


def test_shorten_protected_overlapping_self_matches():
    # "aa" in "aaa" overlaps at 0-2 and 1-3; protecting must cover all 3 chars
    s = "in order to aaa"
    r = shorten_prompt(s, length_counter, protected=("aa",))
    assert r["candidate"] == "to aaa"


def test_shorten_tie_returns_original_with_candidate():
    s = "Use Python in order to parse JSON."
    r = shorten_prompt(s, lambda x: 7)
    assert r["prompt"] == s
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["saved_tokens"] == 0
    assert r["original_tokens"] == 7 and r["candidate_tokens"] == 7


def test_shorten_expansion_returns_original():
    s = "Use Python in order to parse JSON."
    r = shorten_prompt(s, lambda x: 100 - len(x) + 50 if False else (10 if x == s else 11))
    assert r["prompt"] == s
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["saved_tokens"] == 0
    assert r["candidate_tokens"] == 11


def test_shorten_no_replacements_calls_counter_twice():
    log = []
    s = "nothing here"
    r = shorten_prompt(s, mk_counter(default=3, log=log))
    assert r["candidate"] == s
    assert r["prompt"] == s
    assert r["saved_tokens"] == 0
    assert log == [s, s]


def test_shorten_counter_calls_order():
    log = []
    s = "go in order to x"
    shorten_prompt(s, mk_counter(default=3, log=log))
    assert log == [s, "go to x"]


def test_shorten_empty_prompt():
    r = shorten_prompt("", length_counter)
    assert r == {"prompt": "", "original_tokens": 0, "candidate_tokens": 0,
                 "saved_tokens": 0, "candidate": ""}


def test_shorten_no_chained_rewrites():
    s = "due to the fact that in order to"
    assert shorten_prompt(s, length_counter)["candidate"] == "because to"


@pytest.mark.parametrize("bad", [None, 1, b"x"])
def test_shorten_bad_prompt(bad):
    log = []
    with pytest.raises(ValueError):
        shorten_prompt(bad, mk_counter(log=log))
    assert log == []


@pytest.mark.parametrize("prot", [["a"], "a", None, ("a", 1), ("",), ("a", ""), (None,), {"a"}])
def test_shorten_bad_protected(prot):
    log = []
    with pytest.raises(ValueError):
        shorten_prompt("x", mk_counter(log=log), protected=prot)
    assert log == []


def test_shorten_empty_protected_tuple_ok():
    r = shorten_prompt("in order to", length_counter, protected=())
    assert r["candidate"] == "to"


def test_shorten_bad_count_propagates():
    with pytest.raises(ValueError):
        shorten_prompt("in order to", lambda s: True)
    with pytest.raises(ValueError):
        shorten_prompt("in order to", lambda s: -1)
    with pytest.raises(ValueError):
        shorten_prompt("in order to", lambda s: 1.5)


def test_shorten_counter_exception_propagates():
    class Boom(Exception):
        pass

    def c(s):
        raise Boom()
    with pytest.raises(Boom):
        shorten_prompt("in order to", c)


def test_shorten_non_callable_counter():
    with pytest.raises(TypeError):
        shorten_prompt("in order to", None)


def test_inputs_not_mutated_protected_tuple():
    prot = ("a",)
    shorten_prompt("in order to a", length_counter, protected=prot)
    assert prot == ("a",)


def test_no_state_between_calls():
    a = shorten_prompt("in order to", length_counter)
    b = shorten_prompt("in order to", length_counter)
    assert a == b
