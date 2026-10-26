import json
import base64
import pytest

from feature import (
    compare_prompt_tokens,
    huffman_encode,
    huffman_decode,
    shorten_prompt,
)


def _packet(codebook, data, bit_length):
    return json.dumps(
        {"codebook": codebook, "data": data, "bit_length": bit_length},
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    )


class Recorder:
    def __init__(self, values):
        self.values = list(values)
        self.calls = []

    def __call__(self, text):
        self.calls.append(text)
        return self.values[len(self.calls) - 1]


# ---------------- R1 ----------------

def test_compare_selects_candidate():
    c = Recorder([20, 12])
    r = compare_prompt_tokens("orig", "cand", c)
    assert r == {
        "prompt": "cand",
        "original_tokens": 20,
        "candidate_tokens": 12,
        "saved_tokens": 8,
    }
    assert c.calls == ["orig", "cand"]


def test_compare_tie_retains_original():
    r = compare_prompt_tokens("orig", "cand", Recorder([5, 5]))
    assert r == {
        "prompt": "orig",
        "original_tokens": 5,
        "candidate_tokens": 5,
        "saved_tokens": 0,
    }


def test_compare_expansion_retains_original():
    r = compare_prompt_tokens("orig", "cand", Recorder([5, 9]))
    assert r["prompt"] == "orig"
    assert r["saved_tokens"] == 0
    assert r["candidate_tokens"] == 9


def test_compare_zero_counts_valid():
    r = compare_prompt_tokens("", "", Recorder([0, 0]))
    assert r["prompt"] == ""
    assert r["saved_tokens"] == 0
    r = compare_prompt_tokens("a", "", Recorder([1, 0]))
    assert r["prompt"] == ""
    assert r["saved_tokens"] == 1


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_invalid_original_count(bad):
    c = Recorder([bad, 1])
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", c)
    assert len(c.calls) == 1


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_invalid_candidate_count(bad):
    c = Recorder([3, bad])
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", c)
    assert len(c.calls) == 2


@pytest.mark.parametrize("orig,cand", [(1, "a"), ("a", 1), (None, "a"), ("a", None), (b"a", "a")])
def test_compare_non_string_no_counter_call(orig, cand):
    c = Recorder([1, 1])
    with pytest.raises(ValueError):
        compare_prompt_tokens(orig, cand, c)
    assert c.calls == []


def test_compare_counter_exception_propagates_and_stops():
    class Boom(Exception):
        pass

    calls = []

    def counter(t):
        calls.append(t)
        raise Boom("x")

    with pytest.raises(Boom):
        compare_prompt_tokens("a", "b", counter)
    assert calls == ["a"]


def test_compare_candidate_counter_exception_propagates():
    class Boom(Exception):
        pass

    def counter(t):
        if t == "b":
            raise Boom()
        return 3

    with pytest.raises(Boom):
        compare_prompt_tokens("a", "b", counter)


def test_compare_non_callable_counter():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", None)


def test_compare_exact_keys():
    r = compare_prompt_tokens("a", "b", Recorder([1, 2]))
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens", "saved_tokens"}


# ---------------- R2 ----------------

def test_huffman_empty():
    p = huffman_encode("")
    assert json.loads(p) == {"codebook": {}, "data": "", "bit_length": 0}
    assert p == _packet({}, "", 0)
    assert huffman_decode(p) == ""


def test_huffman_single_char_repeated():
    p = huffman_encode("aaaa")
    assert p == _packet({"a": "0"}, "AA==", 4)
    assert huffman_decode(p) == "aaaa"


def test_huffman_single_char_once():
    p = huffman_encode("z")
    assert json.loads(p)["codebook"] == {"z": "0"}
    assert huffman_decode(p) == "z"


def test_huffman_ab_exact_packet():
    p = huffman_encode("ab")
    assert p == _packet({"a": "0", "b": "1"}, "QA==", 2)
    assert huffman_decode(p) == "ab"


def test_huffman_lowest_frequency_is_left():
    p = json.loads(huffman_encode("aab"))
    assert p["codebook"] == {"a": "1", "b": "0"}
    assert p["bit_length"] == 3
    # bits: 1 1 0 -> 11000000
    assert base64.b64decode(p["data"]) == bytes([0b11000000])


def test_huffman_tie_break_by_lowest_codepoint():
    p = huffman_encode("abc")
    assert p == _packet({"a": "10", "b": "11", "c": "0"}, "sA==", 5)
    assert huffman_decode(p) == "abc"


def test_huffman_tie_break_independent_of_input_order():
    assert json.loads(huffman_encode("cba"))["codebook"] == {"a": "10", "b": "11", "c": "0"}


def test_huffman_unicode_roundtrip():
    s = "snowman ☃ and café\n"
    p = huffman_encode(s)
    assert huffman_decode(p) == s
    p.encode("ascii")  # ASCII escaped
    assert "\\u2603" in p


def test_huffman_non_bmp_roundtrip():
    s = "hi 😀😀 there"
    assert huffman_decode(huffman_encode(s)) == s


def test_huffman_deterministic_and_compact():
    s = "the quick brown fox jumps over the lazy dog"
    a = huffman_encode(s)
    assert a == huffman_encode(s)
    d = json.loads(a)
    assert set(d) == {"codebook", "data", "bit_length"}
    assert a == json.dumps(d, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def test_huffman_codebook_prefix_free_and_bitlength():
    s = "mississippi river"
    d = json.loads(huffman_encode(s))
    codes = list(d["codebook"].values())
    assert set(d["codebook"]) == set(s)
    for x in codes:
        assert x and set(x) <= {"0", "1"}
        for y in codes:
            if x is not y:
                assert not y.startswith(x) or x == y
    assert d["bit_length"] == sum(len(d["codebook"][ch]) for ch in s)
    assert len(base64.b64decode(d["data"])) == (d["bit_length"] + 7) // 8


def test_huffman_roundtrip_various():
    for s in ["a", "ab" * 50, "  \t\n", "Hello, World! 12345", "ééé☃☃x", "x" * 1000]:
        assert huffman_decode(huffman_encode(s)) == s


def test_huffman_encode_non_string():
    for bad in [None, 1, b"a", ["a"]]:
        with pytest.raises(ValueError):
            huffman_encode(bad)


def test_decode_non_string():
    for bad in [None, 1, b"{}", {}]:
        with pytest.raises(ValueError):
            huffman_decode(bad)


def test_decode_accepts_noncanonical_formatting():
    p = ' { "data" : "QA==", "codebook": {"b": "1", "a": "0"}, "bit_length": 2 } '
    assert huffman_decode(p) == "ab"


def test_decode_accepts_other_valid_prefix_free_codebook():
    # a=1, b=0 ; bits 1 0 -> 10000000 -> 0x80
    p = _packet({"a": "1", "b": "0"}, "gA==", 2)
    assert huffman_decode(p) == "ab"


@pytest.mark.parametrize(
    "packet",
    [
        "",
        "not json",
        "{",
        "[]",
        "null",
        '"x"',
        "1",
        '{"bit_length":0,"bit_length":0,"codebook":{},"data":""}',
        '{"codebook":{},"data":""}',
        '{"bit_length":0,"data":""}',
        '{"bit_length":0,"codebook":{}}',
        '{"bit_length":0,"codebook":{},"data":"","extra":1}',
    ],
)
def test_decode_malformed_structure(packet):
    with pytest.raises(ValueError):
        huffman_decode(packet)


@pytest.mark.parametrize(
    "packet",
    [
        _packet({}, 5, 0),
        _packet({}, None, 0),
        _packet([], "", 0),
        _packet("x", "", 0),
        _packet({}, "", "0"),
        _packet({}, "", 0.0),
        _packet({}, "", None),
        '{"bit_length":false,"codebook":{},"data":""}',
        '{"bit_length":true,"codebook":{"a":"0"},"data":"gA=="}',
        _packet({}, "", -1),
    ],
)
def test_decode_wrong_types(packet):
    with pytest.raises(ValueError):
        huffman_decode(packet)


def test_decode_invalid_base64():
    with pytest.raises(ValueError):
        huffman_decode(_packet({"a": "0", "b": "1"}, "!!!!", 2))
    with pytest.raises(ValueError):
        huffman_decode(_packet({"a": "0", "b": "1"}, "QA=", 2))


def test_decode_prefix_collision():
    with pytest.raises(ValueError):
        huffman_decode(_packet({"a": "0", "b": "01"}, "QA==", 2))


def test_decode_duplicate_codes():
    with pytest.raises(ValueError):
        huffman_decode(_packet({"a": "0", "b": "0"}, "AA==", 2))


def test_decode_bad_code_values():
    for cb in [{"a": ""}, {"a": "2"}, {"a": "0a"}, {"a": 0}, {"a": None}, {"ab": "0"}, {"": "0"}]:
        with pytest.raises(ValueError):
            huffman_decode(_packet(cb, "AA==", 1))


def test_decode_nonzero_padding():
    with pytest.raises(ValueError):
        huffman_decode(_packet({"a": "0", "b": "1"}, "QQ==", 2))


def test_decode_length_inconsistent():
    with pytest.raises(ValueError):
        huffman_decode(_packet({"a": "0", "b": "1"}, "QA==", 9))
    with pytest.raises(ValueError):
        huffman_decode(_packet({"a": "0", "b": "1"}, "QEA=", 2))
    with pytest.raises(ValueError):
        huffman_decode(_packet({"a": "0", "b": "1"}, "", 2))


def test_decode_negative_bit_length():
    with pytest.raises(ValueError):
        huffman_decode(_packet({"a": "0"}, "", -1))


def test_decode_zero_length_requires_empty():
    with pytest.raises(ValueError):
        huffman_decode(_packet({"a": "0"}, "", 0))
    with pytest.raises(ValueError):
        huffman_decode(_packet({}, "AA==", 0))


def test_decode_positive_length_requires_codebook():
    with pytest.raises(ValueError):
        huffman_decode(_packet({}, "gA==", 1))


def test_decode_incomplete_final_code():
    # a=0, b=10, c=11 ; bits "1" -> unfinished
    with pytest.raises(ValueError):
        huffman_decode(_packet({"a": "0", "b": "10", "c": "11"}, "gA==", 1))
    # bits "01" -> a then unfinished
    with pytest.raises(ValueError):
        huffman_decode(_packet({"a": "0", "b": "10", "c": "11"}, "QA==", 2))


def test_decode_unknown_bit_path():
    # codebook a=00, b=01; bit "1" has no path
    with pytest.raises(ValueError):
        huffman_decode(_packet({"a": "00", "b": "01"}, "gA==", 1))


# ---------------- R3 ----------------

def test_shorten_basic():
    r = shorten_prompt("Use Python in order to parse JSON.", len)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["original_tokens"] == len("Use Python in order to parse JSON.")
    assert r["candidate_tokens"] == len("Use Python to parse JSON.")
    assert r["saved_tokens"] == 9
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens", "saved_tokens", "candidate"}


def test_shorten_all_phrases():
    s = "A in order to B due to the fact that C for the purpose of D."
    r = shorten_prompt(s, len)
    assert r["candidate"] == "A to B because C for D."


def test_shorten_multiple_occurrences_and_whitespace_kept():
    s = "x  in order to y\n\n  in order to z\t1234"
    r = shorten_prompt(s, len)
    assert r["candidate"] == "x  to y\n\n  to z\t1234"


def test_shorten_case_sensitive():
    s = "IN ORDER TO win. In order to lose."
    r = shorten_prompt(s, len)
    assert r["candidate"] == s


def test_shorten_word_boundaries():
    for s in ["in order today", "xin order to go", "in order tomorrow", "Pin order to"]:
        assert shorten_prompt(s, len)["candidate"] == s


def test_shorten_no_replacement_candidate_equals_original():
    c = Recorder([4, 4])
    r = shorten_prompt("hello", c)
    assert r["candidate"] == "hello"
    assert r["prompt"] == "hello"
    assert r["saved_tokens"] == 0
    assert c.calls == ["hello", "hello"]


def test_shorten_counter_called_once_each_original_first():
    c = Recorder([30, 20])
    r = shorten_prompt("go in order to run", c)
    assert c.calls == ["go in order to run", "go to run"]
    assert r["saved_tokens"] == 10
    assert r["prompt"] == "go to run"


def test_shorten_tie_returns_original_keeps_candidate():
    r = shorten_prompt("go in order to run", Recorder([5, 5]))
    assert r["prompt"] == "go in order to run"
    assert r["candidate"] == "go to run"
    assert r["saved_tokens"] == 0


def test_shorten_expansion_returns_original():
    r = shorten_prompt("go in order to run", Recorder([5, 9]))
    assert r["prompt"] == "go in order to run"
    assert r["candidate"] == "go to run"
    assert r["saved_tokens"] == 0
    assert r["candidate_tokens"] == 9


def test_shorten_fenced_code_protected():
    s = "in order to a\n```\nin order to b\n```\nin order to c"
    r = shorten_prompt(s, len)
    assert r["candidate"] == "to a\n```\nin order to b\n```\nto c"


def test_shorten_tilde_fence_and_info_string():
    s = "~~~python\nin order to b\n~~~\nin order to c"
    assert shorten_prompt(s, len)["candidate"] == "~~~python\nin order to b\n~~~\nto c"


def test_shorten_fence_indent_up_to_three():
    s = "   ```\nin order to b\n   ```\nin order to c"
    assert shorten_prompt(s, len)["candidate"] == "   ```\nin order to b\n   ```\nto c"


def test_shorten_fence_closing_needs_same_char_and_length():
    s = "````\nin order to a\n```\nin order to b\n````\nin order to c"
    assert shorten_prompt(s, len)["candidate"] == "````\nin order to a\n```\nin order to b\n````\nto c"
    s2 = "```\nin order to a\n~~~\nin order to b\n```\nin order to c"
    assert shorten_prompt(s2, len)["candidate"] == "```\nin order to a\n~~~\nin order to b\n```\nto c"


def test_shorten_closing_fence_trailing_whitespace():
    s = "```\nin order to a\n```  \t\nin order to c"
    assert shorten_prompt(s, len)["candidate"] == "```\nin order to a\n```  \t\nto c"


def test_shorten_unclosed_fence_protected_to_end():
    s = "in order to a\n```\nin order to b\nin order to c"
    assert shorten_prompt(s, len)["candidate"] == "to a\n```\nin order to b\nin order to c"


def test_shorten_inline_code_protected():
    s = "`in order to` in order to x"
    assert shorten_prompt(s, len)["candidate"] == "`in order to` to x"


def test_shorten_inline_code_double_backticks():
    s = "``a ` in order to`` in order to z"
    assert shorten_prompt(s, len)["candidate"] == "``a ` in order to`` to z"


def test_shorten_unmatched_inline_run_protected_to_end():
    s = "in order to a `in order to b"
    assert shorten_prompt(s, len)["candidate"] == "to a `in order to b"


def test_shorten_protected_string_every_occurrence():
    s = "in order to a; in order to b"
    r = shorten_prompt(s, len, protected=("in order to",))
    assert r["candidate"] == s
    assert r["prompt"] == s
    assert r["saved_tokens"] == 0


def test_shorten_protected_only_covers_its_text():
    s = "keep ABC in order to ok; in order to go"
    r = shorten_prompt(s, len, protected=("ABC in order to ok",))
    assert r["candidate"] == "keep ABC in order to ok; to go"


def test_shorten_partial_overlap_not_replaced():
    s = "in order to run"
    r = shorten_prompt(s, len, protected=("order to run",))
    assert r["candidate"] == s
    r = shorten_prompt(s, len, protected=("in order",))
    assert r["candidate"] == s


def test_shorten_overlapping_protected_matches():
    s = "aaa in order to b"
    r = shorten_prompt(s, len, protected=("aa", "in order to b", "r to"))
    assert r["candidate"] == s


def test_shorten_protected_not_affecting_distant_phrase():
    s = "foo in order to bar"
    r = shorten_prompt(s, len, protected=("foo",))
    assert r["candidate"] == "foo to bar"


def test_shorten_numbers_and_order_unchanged():
    s = "1. Use 42 items in order to count.\n2. Then for the purpose of 3.14 stop.\n"
    r = shorten_prompt(s, len)
    assert r["candidate"] == "1. Use 42 items to count.\n2. Then for 3.14 stop.\n"


def test_shorten_invalid_prompt():
    c = Recorder([1, 1])
    for bad in [None, 1, b"x"]:
        with pytest.raises(ValueError):
            shorten_prompt(bad, c)
    assert c.calls == []


@pytest.mark.parametrize("bad", [["a"], "a", None, ("a", 1), ("",), ("a", ""), {"a"}, (b"a",)])
def test_shorten_invalid_protected(bad):
    c = Recorder([1, 1])
    with pytest.raises(ValueError):
        shorten_prompt("text", c, protected=bad)
    assert c.calls == []


def test_shorten_empty_prompt_and_empty_protected():
    r = shorten_prompt("", lambda t: 0, protected=())
    assert r["prompt"] == ""
    assert r["candidate"] == ""
    assert r["saved_tokens"] == 0


@pytest.mark.parametrize("bad", [True, -1, 1.5])
def test_shorten_preserves_count_validation(bad):
    with pytest.raises(ValueError):
        shorten_prompt("in order to", lambda t: bad)


def test_shorten_counter_exception_propagates():
    class Boom(Exception):
        pass

    def counter(t):
        raise Boom()

    with pytest.raises(Boom):
        shorten_prompt("in order to", counter)


def test_shorten_non_callable_counter():
    with pytest.raises(TypeError):
        shorten_prompt("in order to", None)


def test_shorten_no_state_between_calls():
    a = shorten_prompt("go in order to run", len)
    b = shorten_prompt("go in order to run", len)
    assert a == b
    r = shorten_prompt("go in order to run", len, protected=("in order to",))
    assert r["candidate"] == "go in order to run"
    assert shorten_prompt("go in order to run", len)["candidate"] == "go to run"
