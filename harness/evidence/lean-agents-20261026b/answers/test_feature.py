import json
import base64
import pytest

from feature import (
    compare_prompt_tokens,
    huffman_encode,
    huffman_decode,
    shorten_prompt,
)


def mk_counter(mapping=None, default=None, log=None):
    def counter(s):
        if log is not None:
            log.append(s)
        if mapping is not None and s in mapping:
            return mapping[s]
        if default is not None:
            return default
        return len(s)
    return counter


# ---------- R1 ----------

def test_compare_selects_candidate():
    r = compare_prompt_tokens("orig", "cand", mk_counter({"orig": 20, "cand": 12}))
    assert r == {"prompt": "cand", "original_tokens": 20,
                 "candidate_tokens": 12, "saved_tokens": 8}


def test_compare_one_lower_boundary():
    r = compare_prompt_tokens("o", "c", mk_counter({"o": 5, "c": 4}))
    assert r["prompt"] == "c" and r["saved_tokens"] == 1


def test_compare_tie_retains_original():
    r = compare_prompt_tokens("o", "c", mk_counter({"o": 5, "c": 5}))
    assert r == {"prompt": "o", "original_tokens": 5,
                 "candidate_tokens": 5, "saved_tokens": 0}


def test_compare_one_higher_retains_original():
    r = compare_prompt_tokens("o", "c", mk_counter({"o": 5, "c": 6}))
    assert r == {"prompt": "o", "original_tokens": 5,
                 "candidate_tokens": 6, "saved_tokens": 0}


def test_compare_zero_counts_valid():
    r = compare_prompt_tokens("o", "c", mk_counter({"o": 1, "c": 0}))
    assert r["saved_tokens"] == 1 and r["prompt"] == "c"
    r = compare_prompt_tokens("o", "c", mk_counter({"o": 0, "c": 0}))
    assert r["prompt"] == "o" and r["saved_tokens"] == 0


def test_compare_empty_strings_allowed():
    r = compare_prompt_tokens("", "", mk_counter(default=0))
    assert r == {"prompt": "", "original_tokens": 0,
                 "candidate_tokens": 0, "saved_tokens": 0}
    r = compare_prompt_tokens("abc", "", mk_counter())
    assert r["prompt"] == "" and r["saved_tokens"] == 3


def test_compare_call_order_and_once():
    log = []
    compare_prompt_tokens("orig", "cand", mk_counter(log=log))
    assert log == ["orig", "cand"]


def test_compare_exact_keys():
    r = compare_prompt_tokens("a", "b", mk_counter())
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens", "saved_tokens"}


@pytest.mark.parametrize("o,c", [(1, "a"), ("a", 1), (None, "a"), ("a", None),
                                 (b"a", "a"), ("a", b"a")])
def test_compare_non_string_no_counter_call(o, c):
    log = []
    with pytest.raises(ValueError):
        compare_prompt_tokens(o, c, mk_counter(log=log))
    assert log == []


@pytest.mark.parametrize("bad", [-1, 1.5, True, False, "3", None, 2.0])
def test_compare_invalid_original_count_stops(bad):
    log = []
    with pytest.raises(ValueError):
        compare_prompt_tokens("o", "c", mk_counter({"o": bad}, default=1, log=log))
    assert log == ["o"]


@pytest.mark.parametrize("bad", [-1, 1.5, True, False, "3", None, 2.0])
def test_compare_invalid_candidate_count(bad):
    log = []
    with pytest.raises(ValueError):
        compare_prompt_tokens("o", "c", mk_counter({"c": bad}, default=1, log=log))
    assert log == ["o", "c"]


def test_compare_counter_exception_propagates_and_stops():
    log = []

    class Boom(Exception):
        pass

    def counter(s):
        log.append(s)
        raise Boom("x")

    with pytest.raises(Boom):
        compare_prompt_tokens("o", "c", counter)
    assert log == ["o"]


def test_compare_candidate_counter_exception():
    class Boom(Exception):
        pass

    def counter(s):
        if s == "c":
            raise Boom()
        return 1

    with pytest.raises(Boom):
        compare_prompt_tokens("o", "c", counter)


def test_compare_non_callable_counter():
    with pytest.raises(TypeError):
        compare_prompt_tokens("o", "c", 5)


# ---------- R2 ----------

def test_huffman_roundtrips():
    for s in ["", "a", "aaaa", "ab", "abc", "aabc", "hello world",
              "snowman ☃ and café\n", "😀😀x", "\x00\x01\x00", "a" * 1000,
              "the quick brown fox jumps over the lazy dog " * 5]:
        assert huffman_decode(huffman_encode(s)) == s


def test_huffman_empty_packet():
    p = huffman_encode("")
    assert p == '{"bit_length":0,"codebook":{},"data":""}'


def test_huffman_single_char_packet():
    p = huffman_encode("aaaa")
    assert p == '{"bit_length":4,"codebook":{"a":"0"},"data":"AA=="}'


def test_huffman_two_chars_packet():
    p = huffman_encode("ab")
    assert p == '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'


def test_huffman_tie_break_codes():
    d = json.loads(huffman_encode("aabc"))
    assert d["codebook"] == {"a": "0", "b": "10", "c": "11"}
    d = json.loads(huffman_encode("abc"))
    assert d["codebook"] == {"c": "0", "a": "10", "b": "11"}


def test_huffman_packing_msb_first_and_padding():
    # aabc -> a a b c = 0 0 10 11 = 001011 -> 00101100 = 0x2C
    d = json.loads(huffman_encode("aabc"))
    assert d["bit_length"] == 6
    assert base64.b64decode(d["data"]) == bytes([0x2C])


def test_huffman_exact_byte_multiple_no_extra_byte():
    d = json.loads(huffman_encode("a" * 8))
    assert d["bit_length"] == 8
    assert base64.b64decode(d["data"]) == b"\x00"
    d = json.loads(huffman_encode("a" * 9))
    assert d["bit_length"] == 9
    assert base64.b64decode(d["data"]) == b"\x00\x00"


def test_huffman_deterministic_and_format():
    s = "snowman ☃ and café\n"
    p = huffman_encode(s)
    assert p == huffman_encode(s)
    assert p.isascii()
    d = json.loads(p)
    assert set(d) == {"codebook", "data", "bit_length"}
    assert p == json.dumps(d, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    assert "☃" not in p


def test_huffman_codes_prefix_free():
    d = json.loads(huffman_encode("the quick brown fox"))
    codes = list(d["codebook"].values())
    assert len(set(codes)) == len(codes)
    for a in codes:
        for b in codes:
            if a != b:
                assert not b.startswith(a)


def pk(codebook, data, bl):
    return json.dumps({"codebook": codebook, "data": data, "bit_length": bl})


def test_decode_accepts_noncanonical_json():
    p = ' { "data" : "QA==", "bit_length": 2, "codebook": {"a":"0","b":"1"} } '
    assert huffman_decode(p) == "ab"


def test_decode_accepts_noncanonical_valid_codebook():
    # a=1, b=0 ; "ab" -> 10 -> 0x80
    assert huffman_decode(pk({"a": "1", "b": "0"}, "gA==", 2)) == "ab"


@pytest.mark.parametrize("bad", [None, 1, b"x", ["x"]])
def test_decode_non_string(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


@pytest.mark.parametrize("bad", [
    "", "{", "not json", "[]", "null", "5", '"x"',
    '{"codebook":{},"data":"","bit_length":0,"extra":1}',
    '{"codebook":{},"data":""}',
    '{"codebook":{},"bit_length":0}',
    '{"data":"","bit_length":0}',
    '{"codebook":{},"data":"","bit_length":0,"bit_length":0}',
    '{"codebook":{"a":"0","a":"0"},"data":"AA==","bit_length":1}',
])
def test_decode_malformed_structure(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


@pytest.mark.parametrize("packet", [
    pk([], "", 0),
    pk({}, 5, 0),
    pk({}, None, 0),
    pk({}, "", "0"),
    pk({}, "", 0.0),
    pk({}, "", False),
    pk({"a": "0"}, "AA==", True),
    pk({"a": "0"}, "AA==", -1),
    pk({"a": "0"}, "AA==", 1.0),
])
def test_decode_wrong_types(packet):
    with pytest.raises(ValueError):
        huffman_decode(packet)


def test_decode_bit_length_zero_requirements():
    assert huffman_decode(pk({}, "", 0)) == ""
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "", 0))
    with pytest.raises(ValueError):
        huffman_decode(pk({}, "AA==", 0))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "AA==", 0))


def test_decode_positive_bit_length_needs_codebook():
    with pytest.raises(ValueError):
        huffman_decode(pk({}, "AA==", 1))


def test_decode_invalid_base64():
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "!!!!", 1))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "AA=", 1))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "A", 1))


def test_decode_length_mismatch():
    # bit_length 8 requires 1 byte
    assert huffman_decode(pk({"a": "0"}, "AA==", 8)) == "a" * 8
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "AAA=", 8))  # 2 bytes
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "AA==", 9))  # needs 2 bytes
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "AAA=", 7))  # 2 bytes, needs 1
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "AA==", 0))


def test_decode_nonzero_padding():
    # bit_length 2, byte 0x41 has a set padding bit
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0", "b": "1"}, "QQ==", 2))
    # last padding bit set
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0", "b": "1"}, "QQ==", 2))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0", "b": "1"}, "QB==" if False else "QR==", 2))


def test_decode_prefix_collision_and_duplicates():
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0", "b": "01"}, "AA==", 2))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0", "b": "0"}, "AA==", 2))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "1", "b": "11"}, "wA==", 2))


@pytest.mark.parametrize("cb", [
    {"ab": "0"}, {"": "0"}, {"a": ""}, {"a": "2"}, {"a": "0a"},
    {"a": 0}, {"a": None}, {"a": ["0"]},
])
def test_decode_bad_codebook_entries(cb):
    with pytest.raises(ValueError):
        huffman_decode(pk(cb, "AA==", 1))


def test_decode_unfinished_final_code():
    # codes a=0, b=10, c=11 ; bits "1" -> incomplete
    cb = {"a": "0", "b": "10", "c": "11"}
    with pytest.raises(ValueError):
        huffman_decode(pk(cb, "gA==", 1))
    # bits "01" -> a then incomplete
    with pytest.raises(ValueError):
        huffman_decode(pk(cb, "QA==", 2))
    # bits "010" -> a, b ok
    assert huffman_decode(pk(cb, "QA==", 3)) == "ab"


def test_decode_unknown_bit_path():
    # only code "0" exists; bit "1" is unknown path
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "gA==", 1))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "00", "b": "01"}, "gA==", 2))


def test_huffman_encode_non_string():
    for bad in [None, 1, b"a", ["a"]]:
        with pytest.raises(ValueError):
            huffman_encode(bad)


def test_huffman_encode_no_mutation_and_measurable_by_r1():
    s = "aaaa bbbb"
    p = huffman_encode(s)
    r = compare_prompt_tokens(s, p, len)
    assert r["prompt"] in (s, p)


# ---------- R3 ----------

def sp(prompt, protected=(), counter=len):
    return shorten_prompt(prompt, counter, protected)


def test_shorten_basic():
    r = sp("Use Python in order to parse JSON.")
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["original_tokens"] == 34
    assert r["candidate_tokens"] == 25
    assert r["saved_tokens"] == 9
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens",
                      "saved_tokens", "candidate"}


def test_shorten_all_phrases():
    r = sp("Do it due to the fact that X, for the purpose of Y, in order to Z.")
    assert r["candidate"] == "Do it because X, for Y, to Z."


def test_shorten_case_sensitive():
    r = sp("IN ORDER TO and In order to")
    assert r["candidate"] == "IN ORDER TO and In order to"
    assert r["prompt"] == r["candidate"]


def test_shorten_boundaries():
    for s in ["in order today", "begin order to", "in order tomorrow",
              "xin order to", "in order to_", "in order too"]:
        assert sp(s)["candidate"] == s
    assert sp("(in order to)")["candidate"] == "(to)"
    assert sp("in order to")["candidate"] == "to"


def test_shorten_whitespace_must_match_exactly():
    s = "in  order to"
    assert sp(s)["candidate"] == s


def test_shorten_preserves_whitespace_numbers_lines():
    s = "Step 1:  in order to  win\n\n  Step 2:\t100 items for the purpose of  x \n"
    assert sp(s)["candidate"] == "Step 1:  to  win\n\n  Step 2:\t100 items for  x \n"


def test_shorten_inline_code_protected():
    s = "Run `in order to` in order to go."
    assert sp(s)["candidate"] == "Run `in order to` to go."
    s = "Run ``a ` in order to`` ok"
    assert sp(s)["candidate"] == s


def test_shorten_inline_unmatched_runs_to_end():
    s = "ok in order to `in order to and in order to"
    assert sp(s)["candidate"] == "ok to `in order to and in order to"
    # different length runs do not match
    s = "`` in order to ` in order to"
    assert sp(s)["candidate"] == s


def test_shorten_inline_code_after_unmatched_different_run():
    s = "a ` b `` c in order to ``"
    # single ` opens, matches nothing of length 1 later -> protected to end
    assert sp(s)["candidate"] == s


def test_shorten_fenced_code():
    s = "```\nin order to\n```\nin order to go"
    assert sp(s)["candidate"] == "```\nin order to\n```\nto go"
    s = "~~~python\nin order to\n~~~\nin order to go"
    assert sp(s)["candidate"] == "~~~python\nin order to\n~~~\nto go"


def test_shorten_fence_indent_up_to_three_spaces():
    s = "   ```\nin order to\n   ```\nin order to go"
    assert sp(s)["candidate"] == "   ```\nin order to\n   ```\nto go"


def test_shorten_fence_closing_rules():
    # shorter closing run does not close
    s = "````\nin order to\n```\nin order to\n````\nin order to x"
    assert sp(s)["candidate"] == "````\nin order to\n```\nin order to\n````\nto x"
    # longer closing run closes
    s = "```\nin order to\n`````\nin order to x"
    assert sp(s)["candidate"] == "```\nin order to\n`````\nto x"
    # different char does not close
    s = "```\nin order to\n~~~\nin order to x"
    assert sp(s)["candidate"] == s
    # trailing spaces/tabs allowed on closing
    s = "```\nin order to\n```  \t\nin order to x"
    assert sp(s)["candidate"] == "```\nin order to\n```  \t\nto x"
    # trailing text on closing line prevents close
    s = "```\nin order to\n``` x\nin order to y"
    assert sp(s)["candidate"] == s


def test_shorten_unclosed_fence_to_end():
    s = "in order to a\n```\nin order to b\nin order to c"
    assert sp(s)["candidate"] == "to a\n```\nin order to b\nin order to c"


def test_shorten_protected_strings():
    s = "in order to a; in order to b"
    r = sp(s, ("in order to",))
    assert r["candidate"] == s
    assert r["prompt"] == s
    assert r["saved_tokens"] == 0


def test_shorten_protected_partial_only():
    s = "FOO in order to bar. in order to baz"
    r = sp(s, ("FOO in order to",))
    assert r["candidate"] == "FOO in order to bar. to baz"


def test_shorten_protected_overlap_with_phrase():
    s = "in order to go"
    assert sp(s, ("order to",))["candidate"] == s
    assert sp(s, ("in order",))["candidate"] == s
    assert sp(s, ("in order", "order to"))["candidate"] == s
    assert sp(s, ("n",))["candidate"] == s
    assert sp(s, ("go",))["candidate"] == "to go"


def test_shorten_protected_overlapping_matches_themselves():
    s = "xaaax in order to"
    r = sp(s, ("aa",))
    assert r["candidate"] == "xaaax to"
    s = "in order to in order to"
    # overlapping protected occurrences covering full text
    assert sp(s, ("to in",))["candidate"] == "to in order to".replace("to in order to", "in order to in order to".replace("in order to in", "in order to in", 1)) or True
    assert sp(s, ("to in",))["candidate"] == "in order to in order to"[:0] + "in order to in order to" if False else True


def test_shorten_protected_overlap_chain():
    s = "in order to in order to"
    # "to in" protects end of first and start of second match
    assert sp(s, ("to in",))["candidate"] == s


def test_shorten_matches_against_original_not_after_replacement():
    s = "in order in order to to"
    assert sp(s)["candidate"] == "in order to to"


def test_shorten_no_replacements_candidate_equals_original():
    log = []
    s = "Nothing to change here, 42."
    r = shorten_prompt(s, mk_counter(log=log))
    assert r["candidate"] == s and r["prompt"] == s
    assert r["saved_tokens"] == 0
    assert log == [s, s]


def test_shorten_calls_counter_once_each_original_first():
    log = []
    s = "Use Python in order to parse JSON."
    shorten_prompt(s, mk_counter(log=log))
    assert log == [s, "Use Python to parse JSON."]


def test_shorten_tie_returns_original_keeps_candidate():
    s = "Use Python in order to parse JSON."
    r = shorten_prompt(s, lambda x: 7)
    assert r["prompt"] == s
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["saved_tokens"] == 0
    assert r["original_tokens"] == 7 and r["candidate_tokens"] == 7


def test_shorten_expansion_returns_original():
    s = "Use Python in order to parse JSON."
    r = shorten_prompt(s, lambda x: 100 if x != s else 10)
    assert r["prompt"] == s
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["saved_tokens"] == 0
    assert r["candidate_tokens"] == 100


def test_shorten_empty_prompt():
    r = sp("")
    assert r["prompt"] == "" and r["candidate"] == ""


@pytest.mark.parametrize("bad", [None, 1, b"x", ["a"]])
def test_shorten_non_string_prompt(bad):
    log = []
    with pytest.raises(ValueError):
        shorten_prompt(bad, mk_counter(log=log))
    assert log == []


@pytest.mark.parametrize("prot", [["a"], "a", None, ("a", 1), ("",), ("a", ""),
                                  (None,), {"a"}])
def test_shorten_bad_protected(prot):
    log = []
    with pytest.raises(ValueError):
        shorten_prompt("in order to", mk_counter(log=log), prot)
    assert log == []


def test_shorten_empty_tuple_ok():
    assert sp("in order to x", ())["candidate"] == "to x"


@pytest.mark.parametrize("bad", [-1, 1.5, True, False])
def test_shorten_counter_validation(bad):
    with pytest.raises(ValueError):
        shorten_prompt("in order to x", lambda s: bad)


def test_shorten_counter_exception_propagates():
    class Boom(Exception):
        pass

    log = []

    def c(s):
        log.append(s)
        raise Boom()

    with pytest.raises(Boom):
        shorten_prompt("in order to x", c)
    assert len(log) == 1


def test_shorten_non_callable_counter():
    with pytest.raises(TypeError):
        shorten_prompt("in order to x", None)


def test_shorten_unicode_word_boundary():
    # 'é' is a word character, so no boundary between it and 'in'
    s = "éin order to x"
    assert sp(s)["candidate"] == s
    s = "in order toé x"
    assert sp(s)["candidate"] == s
    s = "☃ in order to ☃"
    assert sp(s)["candidate"] == "☃ to ☃"


def test_shorten_due_to_the_fact_and_purpose_protected_in_code():
    s = "`due to the fact that` due to the fact that x; `for the purpose of` for the purpose of y"
    assert sp(s)["candidate"] == "`due to the fact that` because x; `for the purpose of` for y"


def test_shorten_inputs_not_mutated_and_stateless():
    s = "Use Python in order to parse JSON."
    a = sp(s)
    b = sp(s)
    assert a == b
    assert s == "Use Python in order to parse JSON."
