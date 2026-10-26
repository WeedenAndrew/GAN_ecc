import base64
import json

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


def len_counter(s):
    return len(s)


# ---------- R1 ----------

def test_compare_selects_candidate():
    r = compare_prompt_tokens("orig", "cand", make_counter({"orig": 20, "cand": 12}))
    assert r == {"prompt": "cand", "original_tokens": 20,
                 "candidate_tokens": 12, "saved_tokens": 8}


def test_compare_one_lower_boundary():
    r = compare_prompt_tokens("o", "c", make_counter({"o": 5, "c": 4}))
    assert r["prompt"] == "c" and r["saved_tokens"] == 1


def test_compare_tie_retains_original():
    r = compare_prompt_tokens("o", "c", make_counter({"o": 5, "c": 5}))
    assert r == {"prompt": "o", "original_tokens": 5,
                 "candidate_tokens": 5, "saved_tokens": 0}


def test_compare_one_higher_retains_original():
    r = compare_prompt_tokens("o", "c", make_counter({"o": 5, "c": 6}))
    assert r["prompt"] == "o" and r["saved_tokens"] == 0
    assert r["candidate_tokens"] == 6


def test_compare_zero_counts():
    r = compare_prompt_tokens("o", "c", make_counter({"o": 0, "c": 0}))
    assert r["prompt"] == "o" and r["saved_tokens"] == 0
    r = compare_prompt_tokens("o", "c", make_counter({"o": 1, "c": 0}))
    assert r["prompt"] == "c" and r["saved_tokens"] == 1


def test_compare_empty_strings():
    r = compare_prompt_tokens("", "", make_counter(default=0))
    assert r["prompt"] == ""
    r = compare_prompt_tokens("", "x", len_counter)
    assert r["prompt"] == ""
    r = compare_prompt_tokens("x", "", len_counter)
    assert r["prompt"] == "" and r["saved_tokens"] == 1


def test_compare_call_order_and_count():
    log = []
    compare_prompt_tokens("o", "c", make_counter(default=1, log=log))
    assert log == ["o", "c"]


def test_compare_exact_keys():
    r = compare_prompt_tokens("o", "c", make_counter(default=1))
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens", "saved_tokens"}


@pytest.mark.parametrize("bad", [(1, "c"), ("o", 1), (None, "c"), ("o", None), (b"o", "c"), ("o", b"c")])
def test_compare_non_string_no_counter_call(bad):
    log = []
    with pytest.raises(ValueError):
        compare_prompt_tokens(bad[0], bad[1], make_counter(default=1, log=log))
    assert log == []


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, 1.0, "1", None])
def test_compare_invalid_original_count_stops(bad):
    log = []
    with pytest.raises(ValueError):
        compare_prompt_tokens("o", "c", make_counter({"o": bad}, log=log))
    assert log == ["o"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, 1.0, "1", None])
def test_compare_invalid_candidate_count(bad):
    log = []
    with pytest.raises(ValueError):
        compare_prompt_tokens("o", "c", make_counter({"o": 3, "c": bad}, log=log))
    assert log == ["o", "c"]


def test_compare_counter_exception_propagates():
    class Boom(Exception):
        pass

    def c(s):
        raise Boom("x")

    with pytest.raises(Boom):
        compare_prompt_tokens("o", "c", c)


def test_compare_counter_exception_on_candidate():
    class Boom(Exception):
        pass

    def c(s):
        if s == "c":
            raise Boom()
        return 1

    with pytest.raises(Boom):
        compare_prompt_tokens("o", "c", c)


def test_compare_non_callable_counter():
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


def test_huffman_one_char_string():
    p = huffman_encode("a")
    d = json.loads(p)
    assert d["codebook"] == {"a": "0"} and d["bit_length"] == 1
    assert huffman_decode(p) == "a"


def test_huffman_ab():
    p = huffman_encode("ab")
    d = json.loads(p)
    assert d["codebook"] == {"a": "0", "b": "1"}
    assert d["bit_length"] == 2
    assert base64.b64decode(d["data"]) == bytes([0b01000000])
    assert p == '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'
    assert huffman_decode(p) == "ab"


def test_huffman_eight_bit_boundary():
    s = "ab" * 4
    p = huffman_encode(s)
    d = json.loads(p)
    assert d["bit_length"] == 8
    assert base64.b64decode(d["data"]) == bytes([0b01010101])
    assert huffman_decode(p) == s


def test_huffman_nine_bits():
    s = "ab" * 4 + "a"
    p = huffman_encode(s)
    d = json.loads(p)
    assert d["bit_length"] == 9
    assert len(base64.b64decode(d["data"])) == 2
    assert huffman_decode(p) == s


def test_huffman_seven_bits():
    s = "abababa"
    d = json.loads(huffman_encode(s))
    assert d["bit_length"] == 7
    assert len(base64.b64decode(d["data"])) == 1
    assert huffman_decode(huffman_encode(s)) == s


def test_huffman_tiebreak_three_chars():
    # a:1 b:1 c:1 -> merge a,b (node min 'a', freq 2); then c(1) left, ab(2) right
    d = json.loads(huffman_encode("abc"))
    assert d["codebook"] == {"c": "0", "a": "10", "b": "11"}


def test_huffman_frequency_order():
    d = json.loads(huffman_encode("aaabbc"))
    # c1,b2,a3: merge c(1) left,b(2) right ->3(min c); tie with a(3): a lowest cp 'a'<'c' -> a left
    assert d["codebook"] == {"a": "0", "c": "10", "b": "11"}


def test_huffman_unicode_roundtrip():
    s = "snowman ☃ and café\n"
    p = huffman_encode(s)
    assert huffman_decode(p) == s
    assert p.isascii()


def test_huffman_astral_char():
    s = "a😀😀b"
    p = huffman_encode(s)
    assert p.isascii()
    assert huffman_decode(p) == s
    assert "😀" in json.loads(p)["codebook"]


def test_huffman_deterministic():
    s = "the quick brown fox jumps over the lazy dog"
    assert huffman_encode(s) == huffman_encode(s)
    assert huffman_decode(huffman_encode(s)) == s


def test_huffman_compact_format():
    p = huffman_encode("hello world")
    d = json.loads(p)
    assert p == json.dumps(d, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    assert set(d) == {"codebook", "data", "bit_length"}


def pkt(cb, data, bl):
    return json.dumps({"codebook": cb, "data": data, "bit_length": bl})


def b64(b):
    return base64.b64encode(bytes(b)).decode()


def test_decode_accepts_noncanonical_format():
    p = '{ "data": "QA==", "bit_length": 2, "codebook": {"a": "0", "b": "1"} }'
    assert huffman_decode(p) == "ab"


def test_decode_accepts_noncanonical_prefix_free_codebook():
    # a=1, b=00, c=01 ; "abc" -> 1 00 01 = 10001 (5 bits) -> 10001000
    assert huffman_decode(pkt({"a": "1", "b": "00", "c": "01"}, b64([0b10001000]), 5)) == "abc"


@pytest.mark.parametrize("bad", [None, 1, b"{}", [], {}])
def test_decode_non_string(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


@pytest.mark.parametrize("bad", ["", "not json", "{", "[]", "1", "null", '"x"'])
def test_decode_malformed_json_or_non_object(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


def test_decode_duplicate_keys():
    p = '{"codebook":{},"data":"","bit_length":0,"bit_length":0}'
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_duplicate_codebook_keys():
    p = '{"codebook":{"a":"0","a":"1"},"data":"AA==","bit_length":1}'
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_missing_fields():
    for p in ['{"codebook":{},"data":""}',
              '{"codebook":{},"bit_length":0}',
              '{"data":"","bit_length":0}',
              '{}']:
        with pytest.raises(ValueError):
            huffman_decode(p)


def test_decode_extra_field():
    p = '{"codebook":{},"data":"","bit_length":0,"x":1}'
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_extra_field_valid_otherwise():
    d = json.loads(huffman_encode("ab"))
    d["extra"] = 1
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(d))


@pytest.mark.parametrize("cb,data,bl", [
    ([], "", 0),
    ({}, 1, 0),
    ({}, None, 0),
    ({}, "", "0"),
    ({}, "", 0.0),
    ({}, "", None),
    ({}, "", True),
    ({}, "", False),
    ({"a": "0"}, "AA==", True),
    ({"a": 0}, "AA==", 1),
    ({"a": ["0"]}, "AA==", 1),
])
def test_decode_wrong_types(cb, data, bl):
    with pytest.raises(ValueError):
        huffman_decode(pkt(cb, data, bl))


def test_decode_invalid_base64():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0"}, "!!!!", 1))
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0"}, "AA=", 1))
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0"}, "A", 1))


def test_decode_negative_bit_length():
    with pytest.raises(ValueError):
        huffman_decode(pkt({}, "", -1))
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0"}, "AA==", -1))


def test_decode_zero_bit_length_requires_empty():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0"}, "", 0))
    with pytest.raises(ValueError):
        huffman_decode(pkt({}, "AA==", 0))
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0"}, "AA==", 0))


def test_decode_positive_bit_length_requires_codebook():
    with pytest.raises(ValueError):
        huffman_decode(pkt({}, "AA==", 1))


def test_decode_length_mismatch():
    # 8 bits needs 1 byte; 9 bits needs 2
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0"}, b64([0, 0]), 8))
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0"}, b64([0]), 9))
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0"}, b64([0]), 16))
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0"}, "", 1))


def test_decode_length_valid_boundaries():
    assert huffman_decode(pkt({"a": "0"}, b64([0]), 8)) == "a" * 8
    assert huffman_decode(pkt({"a": "0"}, b64([0]), 1)) == "a"
    assert huffman_decode(pkt({"a": "0"}, b64([0, 0]), 9)) == "a" * 9


def test_decode_nonzero_padding():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0", "b": "1"}, b64([0b01000001]), 2))
    # padding bit just inside: last meaningful bit set is fine
    assert huffman_decode(pkt({"a": "0", "b": "1"}, b64([0b01000000]), 2)) == "ab"
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0", "b": "1"}, b64([0b01100000]), 2))
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0", "b": "1"}, b64([0b01000000, 0]), 2))


def test_decode_no_padding_full_byte():
    assert huffman_decode(pkt({"a": "0", "b": "1"}, b64([0b11111111]), 8)) == "b" * 8


def test_decode_prefix_collision():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0", "b": "01"}, b64([0]), 1))
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "1", "b": "10"}, b64([0]), 1))


def test_decode_duplicate_codes():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "0", "b": "0"}, b64([0]), 1))


def test_decode_bad_code_values():
    for code in ["", "2", "01a", " 0", "0 ", "٠"]:
        with pytest.raises(ValueError):
            huffman_decode(pkt({"a": code}, b64([0]), 1))


def test_decode_bad_codebook_keys():
    with pytest.raises(ValueError):
        huffman_decode(pkt({"ab": "0"}, b64([0]), 1))
    with pytest.raises(ValueError):
        huffman_decode(pkt({"": "0"}, b64([0]), 1))


def test_decode_unknown_bit_path():
    # codes a=00, b=01; bit 1 has no path
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "00", "b": "01"}, b64([0b10000000]), 2))


def test_decode_incomplete_final_code():
    # a=00,b=01 ; bits "0" only
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "00", "b": "01"}, b64([0]), 1))
    # 3 bits: "00" then "0" incomplete
    with pytest.raises(ValueError):
        huffman_decode(pkt({"a": "00", "b": "01"}, b64([0]), 3))
    # 2 bits OK
    assert huffman_decode(pkt({"a": "00", "b": "01"}, b64([0]), 2)) == "a"


def test_decode_does_not_mutate_or_depend():
    p = huffman_encode("hello")
    assert huffman_decode(p) == huffman_decode(p) == "hello"


@pytest.mark.parametrize("s", ["", "a", "aa", "ab", "abc", "hello world", "x" * 100,
                               "mississippi", "日本語テキスト", "\x00\x01\n\t", "a\U0001F600b"])
def test_huffman_roundtrips(s):
    assert huffman_decode(huffman_encode(s)) == s


def test_huffman_encode_non_string():
    for bad in [None, 1, b"a", ["a"]]:
        with pytest.raises(ValueError):
            huffman_encode(bad)


# ---------- R3 ----------

def sc(s):
    return len(s)


def test_shorten_basic():
    r = shorten_prompt("Use Python in order to parse JSON.", sc)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["original_tokens"] == 34
    assert r["candidate_tokens"] == 25
    assert r["saved_tokens"] == 9
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens",
                      "saved_tokens", "candidate"}


def test_shorten_all_phrases():
    r = shorten_prompt("a due to the fact that b for the purpose of c in order to d", sc)
    assert r["candidate"] == "a because b for c to d"


def test_shorten_multiple_occurrences():
    r = shorten_prompt("in order to x; in order to y", sc)
    assert r["candidate"] == "to x; to y"


def test_shorten_start_and_end():
    assert shorten_prompt("in order to", sc)["candidate"] == "to"
    assert shorten_prompt("x in order to", sc)["candidate"] == "x to"


def test_shorten_case_sensitive():
    p = "IN ORDER TO and In order to and in Order to"
    r = shorten_prompt(p, sc)
    assert r["candidate"] == p
    assert r["prompt"] == p
    assert r["saved_tokens"] == 0


def test_shorten_word_boundary_end():
    p = "in order today"
    assert shorten_prompt(p, sc)["candidate"] == p


def test_shorten_word_boundary_start():
    p = "xin order to go"
    assert shorten_prompt(p, sc)["candidate"] == p
    p = "main order to go"
    assert shorten_prompt(p, sc)["candidate"] == p
    p = "_in order to go"
    assert shorten_prompt(p, sc)["candidate"] == p


def test_shorten_boundary_punctuation_ok():
    assert shorten_prompt("(in order to) go", sc)["candidate"] == "(to) go"
    assert shorten_prompt("a-in order to-b", sc)["candidate"] == "a-to-b"


def test_shorten_unicode_word_boundary():
    p = "éin order to go"
    assert shorten_prompt(p, sc)["candidate"] == p
    p = "in order toé"
    assert shorten_prompt(p, sc)["candidate"] == p


def test_shorten_exact_whitespace_required():
    p = "in  order to"
    assert shorten_prompt(p, sc)["candidate"] == p
    p = "in order\nto"
    assert shorten_prompt(p, sc)["candidate"] == p


def test_shorten_preserves_whitespace_numbers_lines():
    p = "Step 1:   in order to run 42 tests\n\n  Step 2:\tdo 3.14 things\n"
    r = shorten_prompt(p, sc)
    assert r["candidate"] == "Step 1:   to run 42 tests\n\n  Step 2:\tdo 3.14 things\n"


def test_shorten_inline_code_protected():
    p = "Use `in order to` here in order to win"
    r = shorten_prompt(p, sc)
    assert r["candidate"] == "Use `in order to` here to win"


def test_shorten_inline_code_double_backticks():
    p = "``a ` in order to`` and in order to"
    assert shorten_prompt(p, sc)["candidate"] == "``a ` in order to`` and to"


def test_shorten_inline_mismatched_run_lengths():
    # `` opens, single ` does not close; unmatched -> protected to end
    p = "``x ` in order to"
    assert shorten_prompt(p, sc)["candidate"] == p


def test_shorten_inline_unmatched_protects_to_end():
    p = "in order to `in order to and in order to"
    assert shorten_prompt(p, sc)["candidate"] == "to `in order to and in order to"


def test_shorten_inline_closed_then_outside():
    p = "`a` in order to `b`"
    assert shorten_prompt(p, sc)["candidate"] == "`a` to `b`"


def test_shorten_fenced_backticks():
    p = "in order to a\n```\nin order to b\n```\nin order to c"
    assert shorten_prompt(p, sc)["candidate"] == "to a\n```\nin order to b\n```\nto c"


def test_shorten_fenced_tildes():
    p = "~~~\nin order to b\n~~~\nin order to c"
    assert shorten_prompt(p, sc)["candidate"] == "~~~\nin order to b\n~~~\nto c"


def test_shorten_fence_with_info_string():
    p = "```python\nin order to b\n```\nin order to"
    assert shorten_prompt(p, sc)["candidate"] == "```python\nin order to b\n```\nto"


def test_shorten_fence_three_leading_spaces():
    p = "   ```\nin order to b\n   ```\nin order to"
    assert shorten_prompt(p, sc)["candidate"] == "   ```\nin order to b\n   ```\nto"


def test_shorten_fence_four_leading_spaces_not_fence():
    p = "    ```\nin order to b"
    assert shorten_prompt(p, sc)["candidate"] == "    ```\nto b"


def test_shorten_fence_two_backticks_not_fence():
    p = "``\nin order to b\n``"
    # not a fence; inline code of run 2 spans across newline
    r = shorten_prompt(p, sc)
    assert r["candidate"] == p


def test_shorten_fence_unclosed_to_end():
    p = "in order to a\n```\nin order to b\nin order to c"
    assert shorten_prompt(p, sc)["candidate"] == "to a\n```\nin order to b\nin order to c"


def test_shorten_fence_closing_shorter_does_not_close():
    p = "````\nin order to b\n```\nin order to c\n````\nin order to d"
    assert shorten_prompt(p, sc)["candidate"] == "````\nin order to b\n```\nin order to c\n````\nto d"


def test_shorten_fence_closing_longer_closes():
    p = "```\nin order to b\n`````\nin order to c"
    assert shorten_prompt(p, sc)["candidate"] == "```\nin order to b\n`````\nto c"


def test_shorten_fence_closing_different_char_does_not_close():
    p = "```\nin order to b\n~~~\nin order to c\n```\nin order to d"
    assert shorten_prompt(p, sc)["candidate"] == "```\nin order to b\n~~~\nin order to c\n```\nto d"


def test_shorten_fence_closing_trailing_spaces_tabs():
    p = "```\nin order to b\n```  \t\nin order to c"
    assert shorten_prompt(p, sc)["candidate"] == "```\nin order to b\n```  \t\nto c"


def test_shorten_fence_closing_with_text_does_not_close():
    p = "```\nin order to b\n``` x\nin order to c"
    assert shorten_prompt(p, sc)["candidate"] == p


def test_shorten_fence_closing_four_spaces_does_not_close():
    p = "```\nin order to b\n    ```\nin order to c"
    r = shorten_prompt(p, sc)
    assert r["candidate"] == p


def test_shorten_backticks_inside_fence_not_inline():
    p = "```\n`\n```\nin order to c `x`"
    assert shorten_prompt(p, sc)["candidate"] == "```\n`\n```\nto c `x`"


def test_shorten_protected_string():
    p = "in order to a and in order to b"
    r = shorten_prompt(p, sc, protected=("in order to",))
    assert r["candidate"] == p
    assert r["prompt"] == p
    assert r["saved_tokens"] == 0


def test_shorten_protected_other_text():
    p = "keep X in order to go"
    r = shorten_prompt(p, sc, protected=("keep X",))
    assert r["candidate"] == "keep X to go"


def test_shorten_protected_partial_overlap_start():
    p = "a in order to b"
    r = shorten_prompt(p, sc, protected=("a in",))
    assert r["candidate"] == p


def test_shorten_protected_partial_overlap_end():
    p = "a in order to b"
    r = shorten_prompt(p, sc, protected=("to b",))
    assert r["candidate"] == p


def test_shorten_protected_adjacent_not_overlapping():
    p = "a in order to b"
    r = shorten_prompt(p, sc, protected=("a ", " b"))
    assert r["candidate"] == "a to b"


def test_shorten_protected_one_char_inside_phrase():
    p = "in order to"
    assert shorten_prompt(p, sc, protected=("r",))["candidate"] == p
    assert shorten_prompt(p, sc, protected=("i",))["candidate"] == p
    assert shorten_prompt(p, sc, protected=("o",))["candidate"] == p


def test_shorten_protected_overlapping_matches():
    p = "in order to in order to"
    r = shorten_prompt(p, sc, protected=("to in",))
    # protects chars spanning end of first phrase and start of second
    assert r["candidate"] == p


def test_shorten_protected_overlapping_occurrences_of_itself():
    p = "xx in order to"
    r = shorten_prompt(p, sc, protected=("xx", "x"))
    assert r["candidate"] == "xx to"
    p = "aaa in order to"
    r = shorten_prompt(p, sc, protected=("aa in order",))
    assert r["candidate"] == p


def test_shorten_protected_overlap_between_protected_strings():
    p = "in order to"
    # overlapping protected strings "in o" and "r to" cover everything but "rde"
    assert shorten_prompt(p, sc, protected=("in o", "r to"))["candidate"] == p


def test_shorten_protected_case_sensitive():
    p = "In order to and in order to"
    r = shorten_prompt(p, sc, protected=("In order to",))
    assert r["candidate"] == "In order to and to"


def test_shorten_matches_against_original_no_new_matches():
    # Replacement must not create new matches
    p = "in order in order to to"
    r = shorten_prompt(p, sc)
    assert r["candidate"] == "in order to to"


def test_shorten_no_replacements_tie():
    log = []
    p = "nothing here"
    r = shorten_prompt(p, make_counter(default=3, log=log))
    assert r["candidate"] == p
    assert r["prompt"] == p
    assert r["saved_tokens"] == 0
    assert log == [p, p]


def test_shorten_tie_keeps_candidate_field():
    p = "Use Python in order to parse JSON."
    r = shorten_prompt(p, lambda s: 5)
    assert r["prompt"] == p
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["saved_tokens"] == 0


def test_shorten_expansion_returns_original():
    p = "Use Python in order to parse JSON."
    cand = "Use Python to parse JSON."
    r = shorten_prompt(p, make_counter({p: 5, cand: 9}))
    assert r["prompt"] == p
    assert r["candidate"] == cand
    assert r["original_tokens"] == 5 and r["candidate_tokens"] == 9
    assert r["saved_tokens"] == 0


def test_shorten_one_token_saved():
    p = "Use Python in order to parse JSON."
    cand = "Use Python to parse JSON."
    r = shorten_prompt(p, make_counter({p: 5, cand: 4}))
    assert r["prompt"] == cand and r["saved_tokens"] == 1


def test_shorten_counter_called_in_order():
    log = []
    p = "in order to x"
    shorten_prompt(p, make_counter(default=1, log=log))
    assert log == [p, "to x"]


def test_shorten_empty_prompt():
    r = shorten_prompt("", sc)
    assert r["prompt"] == "" and r["candidate"] == ""
    assert r["original_tokens"] == 0


def test_shorten_non_string_prompt():
    log = []
    for bad in [None, 1, b"x"]:
        with pytest.raises(ValueError):
            shorten_prompt(bad, make_counter(default=1, log=log))
    assert log == []


@pytest.mark.parametrize("bad", [["a"], "a", None, ("a", 1), ("",), ("a", ""), (None,), {"a"}, 5])
def test_shorten_invalid_protected(bad):
    log = []
    with pytest.raises(ValueError):
        shorten_prompt("a", make_counter(default=1, log=log), protected=bad)
    assert log == []


def test_shorten_protected_empty_tuple_ok():
    r = shorten_prompt("in order to", sc, protected=())
    assert r["candidate"] == "to"


def test_shorten_protected_single_char_tuple_ok():
    r = shorten_prompt("a", sc, protected=("a",))
    assert r["candidate"] == "a"


@pytest.mark.parametrize("bad", [True, False, -1, 1.5])
def test_shorten_invalid_counts(bad):
    log = []
    with pytest.raises(ValueError):
        shorten_prompt("in order to", make_counter({"in order to": bad}, log=log))
    assert log == ["in order to"]


def test_shorten_invalid_candidate_count():
    log = []
    with pytest.raises(ValueError):
        shorten_prompt("in order to", make_counter({"in order to": 3, "to": -1}, log=log))
    assert log == ["in order to", "to"]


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


def test_shorten_no_mutation_and_no_state():
    p = "in order to go"
    prot = ("go",)
    r1 = shorten_prompt(p, sc, protected=prot)
    r2 = shorten_prompt(p, sc, protected=prot)
    assert r1 == r2
    assert p == "in order to go" and prot == ("go",)


def test_shorten_due_to_the_fact_boundaries():
    assert shorten_prompt("due to the fact that x", sc)["candidate"] == "because x"
    p = "due to the fact thatx"
    assert shorten_prompt(p, sc)["candidate"] == p
    p = "Due to the fact that x"
    assert shorten_prompt(p, sc)["candidate"] == p


def test_shorten_for_the_purpose_boundaries():
    assert shorten_prompt("for the purpose of x", sc)["candidate"] == "for x"
    p = "for the purpose off x"
    assert shorten_prompt(p, sc)["candidate"] == p
    p = "xfor the purpose of x"
    assert shorten_prompt(p, sc)["candidate"] == p


def test_shorten_with_huffman_packet_overhead_via_compare():
    s = "aaaa"
    pk = huffman_encode(s)
    r = compare_prompt_tokens(s, pk, len_counter)
    assert r["prompt"] == s and r["saved_tokens"] == 0
