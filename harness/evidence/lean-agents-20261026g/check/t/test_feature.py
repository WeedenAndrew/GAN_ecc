import json
import base64
import pytest

from feature import (
    compare_prompt_tokens,
    huffman_encode,
    huffman_decode,
    shorten_prompt,
)


def pk(codebook, data, bit_length):
    return json.dumps(
        {"codebook": codebook, "data": data, "bit_length": bit_length},
        ensure_ascii=True, sort_keys=True, separators=(",", ":"),
    )


def b64(bs):
    return base64.b64encode(bs).decode("ascii")


# ---------------- R1 ----------------

def test_compare_selects_candidate():
    c = {"o": 20, "c": 12}
    r = compare_prompt_tokens("o", "c", lambda s: c[s])
    assert r == {"prompt": "c", "original_tokens": 20,
                 "candidate_tokens": 12, "saved_tokens": 8}


def test_compare_one_lower_boundary():
    c = {"o": 5, "c": 4}
    r = compare_prompt_tokens("o", "c", lambda s: c[s])
    assert r["prompt"] == "c" and r["saved_tokens"] == 1


def test_compare_tie_retains_original():
    c = {"o": 5, "c": 5}
    r = compare_prompt_tokens("o", "c", lambda s: c[s])
    assert r == {"prompt": "o", "original_tokens": 5,
                 "candidate_tokens": 5, "saved_tokens": 0}


def test_compare_one_higher_retains_original():
    c = {"o": 5, "c": 6}
    r = compare_prompt_tokens("o", "c", lambda s: c[s])
    assert r["prompt"] == "o" and r["saved_tokens"] == 0
    assert r["candidate_tokens"] == 6


def test_compare_zero_counts_valid():
    r = compare_prompt_tokens("", "", lambda s: 0)
    assert r == {"prompt": "", "original_tokens": 0,
                 "candidate_tokens": 0, "saved_tokens": 0}
    c = {"o": 1, "c": 0}
    r = compare_prompt_tokens("o", "c", lambda s: c[s])
    assert r["saved_tokens"] == 1 and r["prompt"] == "c"


def test_compare_call_order_and_once():
    calls = []

    def f(s):
        calls.append(s)
        return 1

    compare_prompt_tokens("a", "b", f)
    assert calls == ["a", "b"]


@pytest.mark.parametrize("o,c", [(1, "a"), ("a", 1), (None, "a"), ("a", None), (b"a", "a"), ("a", b"a")])
def test_compare_non_string_no_counter_call(o, c):
    calls = []
    with pytest.raises(ValueError):
        compare_prompt_tokens(o, c, lambda s: calls.append(s) or 1)
    assert calls == []


@pytest.mark.parametrize("bad", [-1, 1.5, True, False, "1", None, 2.0])
def test_compare_bad_original_count_stops(bad):
    calls = []

    def f(s):
        calls.append(s)
        return bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", f)
    assert calls == ["a"]


@pytest.mark.parametrize("bad", [-1, 1.5, True, False, "1", None])
def test_compare_bad_candidate_count(bad):
    def f(s):
        return 3 if s == "a" else bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", f)


def test_compare_counter_exception_propagates():
    class Boom(Exception):
        pass

    calls = []

    def f(s):
        calls.append(s)
        raise Boom("x")

    with pytest.raises(Boom):
        compare_prompt_tokens("a", "b", f)
    assert calls == ["a"]

    def g(s):
        calls.append(s)
        if s == "b":
            raise Boom("y")
        return 1

    calls.clear()
    with pytest.raises(Boom):
        compare_prompt_tokens("a", "b", g)
    assert calls == ["a", "b"]


def test_compare_non_callable_counter():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", 5)


# ---------------- R2 ----------------

def test_encode_empty():
    assert huffman_encode("") == pk({}, "", 0)
    assert huffman_decode(huffman_encode("")) == ""


def test_encode_single_char():
    p = huffman_encode("aaaa")
    assert p == pk({"a": "0"}, "AA==", 4)
    assert huffman_decode(p) == "aaaa"


def test_encode_single_char_one():
    p = huffman_encode("a")
    assert p == pk({"a": "0"}, "AA==", 1)
    assert huffman_decode(p) == "a"


def test_encode_ab():
    p = huffman_encode("ab")
    assert p == pk({"a": "0", "b": "1"}, "QA==", 2)
    assert huffman_decode(p) == "ab"


def test_encode_tiebreak():
    p = huffman_encode("aabbc")
    d = json.loads(p)
    assert d["codebook"] == {"b": "0", "c": "10", "a": "11"}
    # bits: a a b b c = 11 11 0 0 10 -> 1111001 0 -> 0xF2 ... 10 bits
    assert d["bit_length"] == 10
    assert base64.b64decode(d["data"]) == bytes([0b11110010, 0b00000000])
    assert huffman_decode(p) == "aabbc"


def test_encode_format_and_fields():
    p = huffman_encode("snowman ☃ and café\n")
    assert p == json.dumps(json.loads(p), ensure_ascii=True, sort_keys=True,
                           separators=(",", ":"))
    assert "☃" not in p and "\\u2603" in p
    assert set(json.loads(p)) == {"codebook", "data", "bit_length"}


@pytest.mark.parametrize("s", [
    "snowman ☃ and café\n", "hello world", "abcabcabc", "a" * 100,
    "😀😀x", "x\ny\tz", "The quick brown fox jumps over the lazy dog",
    "\x00\x01", "aaaaaaaabbbbccd",
])
def test_roundtrip(s):
    assert huffman_decode(huffman_encode(s)) == s


def test_deterministic():
    s = "some prompt text ☃"
    assert huffman_encode(s) == huffman_encode(s)


def test_encode_non_string():
    with pytest.raises(ValueError):
        huffman_encode(1)
    with pytest.raises(ValueError):
        huffman_encode(None)


def test_decode_non_string():
    for v in (1, None, b"{}"):
        with pytest.raises(ValueError):
            huffman_decode(v)


def test_decode_noncanonical_json_accepted():
    p = ('{ "data": "QA==", "bit_length": 2, '
         '"codebook": {"b": "1", "a": "0"} }')
    assert huffman_decode(p) == "ab"


def test_decode_nonstandard_prefix_free_codebook():
    # a=1, b=00, c=01 ; "abc" -> 1 00 01 = 10001 -> 0x88
    p = pk({"a": "1", "b": "00", "c": "01"}, b64(bytes([0b10001000])), 5)
    assert huffman_decode(p) == "abc"


def test_decode_bit_length_byte_boundaries():
    # 8 bits: one byte
    p = pk({"a": "0"}, b64(b"\x00"), 8)
    assert huffman_decode(p) == "a" * 8
    # 9 bits: two bytes
    p = pk({"a": "0"}, b64(b"\x00\x00"), 9)
    assert huffman_decode(p) == "a" * 9
    # 8 bits but two bytes -> invalid
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, b64(b"\x00\x00"), 8))
    # 9 bits but one byte -> invalid
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, b64(b"\x00"), 9))
    # 7 bits, 0 bytes -> invalid
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "", 7))


def test_decode_bad_json():
    for p in ["", "{", "not json", "[]", "null", "1", '"x"']:
        with pytest.raises(ValueError):
            huffman_decode(p)


def test_decode_duplicate_keys():
    p = '{"bit_length":2,"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'
    with pytest.raises(ValueError):
        huffman_decode(p)
    p = '{"bit_length":2,"codebook":{"a":"0","a":"0","b":"1"},"data":"QA=="}'
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_missing_and_extra_fields():
    good = {"codebook": {"a": "0", "b": "1"}, "data": "QA==", "bit_length": 2}
    for k in good:
        d = dict(good)
        del d[k]
        with pytest.raises(ValueError):
            huffman_decode(json.dumps(d))
    d = dict(good)
    d["extra"] = 1
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(d))


@pytest.mark.parametrize("cb,data,bl", [
    ([], "QA==", 2),
    ({"a": "0", "b": "1"}, 5, 2),
    ({"a": "0", "b": "1"}, None, 2),
    ({"a": "0", "b": "1"}, "QA==", "2"),
    ({"a": "0", "b": "1"}, "QA==", 2.0),
    ({"a": "0", "b": "1"}, "QA==", None),
])
def test_decode_wrong_types(cb, data, bl):
    with pytest.raises(ValueError):
        huffman_decode(pk(cb, data, bl))


def test_decode_bool_and_negative_bit_length():
    for bl in (True, False, -1, -8):
        with pytest.raises(ValueError):
            huffman_decode(pk({"a": "0", "b": "1"}, "QA==", bl))
    with pytest.raises(ValueError):
        huffman_decode(pk({}, "", False))


def test_decode_invalid_base64():
    for data in ["!!!!", "QA=", "QA", "Q", "QA==QA=="]:
        with pytest.raises(ValueError):
            huffman_decode(pk({"a": "0", "b": "1"}, data, 2))


def test_decode_nonzero_padding():
    # bits 01 then padding with a 1 bit
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0", "b": "1"}, b64(bytes([0b01000001])), 2))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0", "b": "1"}, b64(bytes([0b01100000])), 2))
    # full byte has no padding; any value is fine
    assert huffman_decode(pk({"a": "0", "b": "1"}, b64(bytes([0b01010101])), 8)) == "abababab"


def test_decode_zero_bit_length_rules():
    assert huffman_decode(pk({}, "", 0)) == ""
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "", 0))
    with pytest.raises(ValueError):
        huffman_decode(pk({}, "AA==", 0))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, "AA==", 0))


def test_decode_positive_bits_empty_codebook():
    with pytest.raises(ValueError):
        huffman_decode(pk({}, "AA==", 1))


def test_decode_codebook_invalid_entries():
    bad = [
        {"ab": "0", "c": "1"},        # key length 2
        {"": "0", "b": "1"},          # empty key
        {"a": "", "b": "1"},          # empty code
        {"a": "2", "b": "1"},         # non-binary
        {"a": "0 ", "b": "1"},
        {"a": 0, "b": "1"},           # non-string code
        {"a": None, "b": "1"},
    ]
    for cb in bad:
        with pytest.raises(ValueError):
            huffman_decode(pk(cb, "QA==", 2))


def test_decode_conflicting_codes():
    # duplicate codes
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0", "b": "0"}, "AA==", 2))
    # prefix collision
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0", "b": "01", "c": "1"}, "QA==", 2))
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "1", "b": "10"}, "gA==", 2))


def test_decode_unknown_path():
    # only code "0" and "10"; bit "11" is unknown
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0", "b": "10"}, b64(bytes([0b11000000])), 2))


def test_decode_incomplete_final_code():
    # a=0, b=10, c=11; bits "01" => a then incomplete "1"
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0", "b": "10", "c": "11"}, b64(bytes([0b01000000])), 2))
    # single bit "1" only, incomplete
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0", "b": "10", "c": "11"}, b64(bytes([0b10000000])), 1))


def test_decode_single_char_code_one_bit_one_invalid_path():
    # only code "0": bit 1 is unknown
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, b64(bytes([0b10000000])), 1))


# ---------------- R3 ----------------

def run(prompt, protected=(), counter=len):
    return shorten_prompt(prompt, counter, protected)


def test_shorten_basic():
    r = run("Use Python in order to parse JSON.")
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["original_tokens"] == len("Use Python in order to parse JSON.")
    assert r["candidate_tokens"] == len("Use Python to parse JSON.")
    assert r["saved_tokens"] == 9
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens",
                      "saved_tokens", "candidate"}


def test_shorten_other_phrases():
    assert run("X due to the fact that Y.")["candidate"] == "X because Y."
    assert run("X for the purpose of Y.")["candidate"] == "X for Y."
    r = run("in order to a, due to the fact that b, for the purpose of c")
    assert r["candidate"] == "to a, because b, for c"


def test_shorten_case_sensitive():
    p = "IN ORDER TO go. In order to go."
    assert run(p)["candidate"] == p
    assert run(p)["prompt"] == p


def test_shorten_word_boundaries():
    for p in ["in order today", "xin order to", "in order to_x", "in order too",
              "in order toé", "ein order to go"]:
        assert run(p)["candidate"] == p
    assert run("(in order to)")["candidate"] == "(to)"
    assert run("in order to")["candidate"] == "to"


def test_shorten_whitespace_exact():
    p = "a  in order to\tb\n\nc  due to the fact that  d "
    assert run(p)["candidate"] == "a  to\tb\n\nc  because  d "
    # internal whitespace differences don't match
    q = "in  order to"
    assert run(q)["candidate"] == q


def test_shorten_numbers_and_order_kept():
    p = "Step 1: in order to do 42 things.\nStep 2: wait 3.5s."
    assert run(p)["candidate"] == "Step 1: to do 42 things.\nStep 2: wait 3.5s."


def test_shorten_inline_code_protected():
    p = "`in order to` and in order to"
    assert run(p)["candidate"] == "`in order to` and to"
    p = "``a ` in order to`` x in order to"
    assert run(p)["candidate"] == "``a ` in order to`` x to"


def test_shorten_inline_mismatched_run_lengths():
    # `` doesn't close with ` ; unmatched protects to end
    p = "``in order to` in order to"
    assert run(p)["candidate"] == p


def test_shorten_unmatched_inline_protects_rest():
    p = "in order to `in order to and in order to"
    assert run(p)["candidate"] == "to `in order to and in order to"


def test_shorten_fenced_code_protected():
    p = "in order to\n```\nin order to\n```\nin order to"
    assert run(p)["candidate"] == "to\n```\nin order to\n```\nto"
    p = "~~~\nin order to\n~~~\nin order to"
    assert run(p)["candidate"] == "~~~\nin order to\n~~~\nto"
    p = "   ```py\nin order to\n   ```  \t\nin order to"
    assert run(p)["candidate"] == "   ```py\nin order to\n   ```  \t\nto"


def test_shorten_fence_closing_rules():
    # closing run shorter than opening: doesn't close
    p = "````\nin order to\n```\nin order to\n````\nin order to"
    assert run(p)["candidate"] == "````\nin order to\n```\nin order to\n````\nto"
    # longer closing run closes
    p = "```\nin order to\n`````\nin order to"
    assert run(p)["candidate"] == "```\nin order to\n`````\nto"
    # different char doesn't close
    p = "```\nin order to\n~~~\nin order to\n```\nin order to"
    assert run(p)["candidate"] == "```\nin order to\n~~~\nin order to\n```\nto"
    # trailing text on closing line prevents closing
    p = "```\nin order to\n``` x\nin order to"
    assert run(p)["candidate"] == p


def test_shorten_unclosed_fence():
    p = "in order to\n```\nin order to\nin order to"
    assert run(p)["candidate"] == "to\n```\nin order to\nin order to"


def test_shorten_four_space_indent_not_fence():
    p = "    ```\nin order to go\n```\nin order to x"
    assert run(p)["candidate"] == p
    assert run(p)["prompt"] == p


def test_shorten_four_space_inline_closed():
    p = "    ``` a\nin order to\nb ```\nin order to"
    assert run(p)["candidate"] == "    ``` a\nin order to\nb ```\nto"


def test_shorten_three_space_is_fence():
    p = "   ```\nin order to\n```\nin order to"
    assert run(p)["candidate"] == "   ```\nin order to\n```\nto"


def test_shorten_protected_strings():
    p = "in order to a. in order to b."
    r = run(p, ("in order to",))
    assert r["candidate"] == p
    assert r["prompt"] == p
    r = run("in order to a. keep in order to b", ("keep in order to",))
    assert r["candidate"] == "to a. keep in order to b"


def test_shorten_protected_overlap_partial():
    p = "x in order to y"
    # protected covers only part of phrase
    assert run(p, ("order",))["candidate"] == p
    assert run(p, ("in o",))["candidate"] == p
    assert run(p, ("r to",))["candidate"] == p
    # protected adjacent but not overlapping
    assert run(p, ("x ",))["candidate"] == "x to y"
    assert run(p, (" y",))["candidate"] == "x to y"


def test_shorten_protected_overlapping_matches():
    p = "aaa in order to"
    # overlapping occurrences of "aa" protect "aaa"
    assert run(p, ("aa",))["candidate"] == "aaa to"
    p = "in order to in order to"
    assert run(p, ("to in",))["candidate"] == p


def test_shorten_protected_validation():
    for bad in (["a"], "a", ("",), ("a", ""), (1,), ("a", None), None):
        calls = []
        with pytest.raises(ValueError):
            shorten_prompt("in order to", lambda s: calls.append(s) or 1, bad)
        assert calls == []
    assert run("a", ())["candidate"] == "a"


def test_shorten_prompt_validation():
    for bad in (1, None, b"x"):
        with pytest.raises(ValueError):
            shorten_prompt(bad, len)


def test_shorten_tie_returns_original():
    p = "Use Python in order to parse JSON."
    r = shorten_prompt(p, lambda s: 5)
    assert r["prompt"] == p
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["saved_tokens"] == 0


def test_shorten_expansion_returns_original():
    p = "Use Python in order to parse JSON."
    r = shorten_prompt(p, lambda s: 100 if s != p else 1)
    assert r["prompt"] == p
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["saved_tokens"] == 0
    assert r["candidate_tokens"] == 100


def test_shorten_no_replacements_calls_counter_twice():
    calls = []
    p = "nothing here"

    def f(s):
        calls.append(s)
        return 3

    r = shorten_prompt(p, f)
    assert calls == [p, p]
    assert r["candidate"] == p and r["prompt"] == p
    assert r["saved_tokens"] == 0


def test_shorten_counter_validation_and_errors():
    with pytest.raises(ValueError):
        shorten_prompt("a", lambda s: True)
    with pytest.raises(ValueError):
        shorten_prompt("a", lambda s: -1)
    with pytest.raises(ValueError):
        shorten_prompt("a", lambda s: 1.5)

    class Boom(Exception):
        pass

    def f(s):
        raise Boom()

    with pytest.raises(Boom):
        shorten_prompt("a", f)
    with pytest.raises(TypeError):
        shorten_prompt("a", None)


def test_shorten_matches_against_original_no_cascade():
    # replacing must not create new matches
    p = "in order in order to to"
    assert run(p)["candidate"] == "in order to to"


def test_shorten_empty_prompt():
    r = run("")
    assert r["candidate"] == "" and r["prompt"] == ""
    assert r["saved_tokens"] == 0


def test_shorten_does_not_mutate_protected_tuple():
    prot = ("in order to",)
    run("in order to", prot)
    assert prot == ("in order to",)
