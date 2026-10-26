import base64
import json

import pytest

from feature import (
    compare_prompt_tokens,
    huffman_encode,
    huffman_decode,
    shorten_prompt,
)


def make_counter(mapping=None, default=0):
    calls = []

    def counter(s):
        calls.append(s)
        if mapping is not None and s in mapping:
            return mapping[s]
        return default

    counter.calls = calls
    return counter


def word_counter(s):
    return len(s.split())


def len_counter(s):
    return len(s)


def packet(codebook, data, bit_length):
    return json.dumps(
        {"codebook": codebook, "data": data, "bit_length": bit_length},
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    )


# ---------------- R1 ----------------

def test_compare_selects_candidate_when_lower():
    c = make_counter({"orig": 20, "cand": 12})
    r = compare_prompt_tokens("orig", "cand", c)
    assert r == {
        "prompt": "cand",
        "original_tokens": 20,
        "candidate_tokens": 12,
        "saved_tokens": 8,
    }
    assert c.calls == ["orig", "cand"]


def test_compare_tie_retains_original():
    c = make_counter({"a": 5, "b": 5})
    r = compare_prompt_tokens("a", "b", c)
    assert r["prompt"] == "a"
    assert r["saved_tokens"] == 0
    assert r["original_tokens"] == 5 and r["candidate_tokens"] == 5


def test_compare_expansion_retains_original():
    c = make_counter({"a": 5, "b": 9})
    r = compare_prompt_tokens("a", "b", c)
    assert r == {
        "prompt": "a",
        "original_tokens": 5,
        "candidate_tokens": 9,
        "saved_tokens": 0,
    }


def test_compare_zero_counts_valid():
    r = compare_prompt_tokens("", "", make_counter(default=0))
    assert r["prompt"] == ""
    assert r["saved_tokens"] == 0
    r = compare_prompt_tokens("x", "", make_counter({"x": 3, "": 0}))
    assert r["prompt"] == ""
    assert r["saved_tokens"] == 3


def test_compare_exact_keys():
    r = compare_prompt_tokens("a", "b", make_counter(default=1))
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens", "saved_tokens"}


@pytest.mark.parametrize("orig,cand", [(1, "a"), ("a", 1), (None, "a"), ("a", None), (b"a", "a"), ("a", ["a"])])
def test_compare_non_string_rejected_before_counter(orig, cand):
    c = make_counter(default=1)
    with pytest.raises(ValueError):
        compare_prompt_tokens(orig, cand, c)
    assert c.calls == []


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None, 2.0])
def test_compare_invalid_original_count_stops_immediately(bad):
    calls = []

    def counter(s):
        calls.append(s)
        return bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", counter)
    assert calls == ["a"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_invalid_candidate_count(bad):
    calls = []

    def counter(s):
        calls.append(s)
        return 4 if s == "a" else bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", counter)
    assert calls == ["a", "b"]


def test_compare_counter_exception_propagates_unchanged():
    class Boom(Exception):
        pass

    err = Boom("x")
    calls = []

    def counter(s):
        calls.append(s)
        raise err

    with pytest.raises(Boom) as ei:
        compare_prompt_tokens("a", "b", counter)
    assert ei.value is err
    assert calls == ["a"]


def test_compare_candidate_counter_exception_propagates():
    def counter(s):
        if s == "b":
            raise KeyError("k")
        return 1

    with pytest.raises(KeyError):
        compare_prompt_tokens("a", "b", counter)


def test_compare_non_callable_counter_type_error():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", 5)


# ---------------- R2 ----------------

@pytest.mark.parametrize(
    "text",
    ["", "aaaa", "ab", "a", "hello world", "snowman ☃ and café\n", "😀😀x😀", "the quick brown fox jumps over the lazy dog " * 3, "\x00\x01\x00"],
)
def test_huffman_roundtrip(text):
    assert huffman_decode(huffman_encode(text)) == text


def test_huffman_empty_packet_exact():
    assert huffman_encode("") == '{"bit_length":0,"codebook":{},"data":""}'


def test_huffman_single_char_exact():
    assert huffman_encode("aaaa") == packet({"a": "0"}, "AA==", 4)


def test_huffman_two_chars_exact():
    assert huffman_encode("ab") == packet({"a": "0", "b": "1"}, "QA==", 2)


def test_huffman_tie_breaking_exact():
    assert huffman_encode("aabc") == packet({"a": "0", "b": "10", "c": "11"}, "LA==", 6)


def test_huffman_deterministic():
    t = "some prompt with ☃ and repeated letters eee"
    assert huffman_encode(t) == huffman_encode(t)
    assert huffman_encode(t) == huffman_encode("".join(t))


def test_huffman_packet_format():
    t = "snowman ☃ and café\n"
    p = huffman_encode(t)
    assert p.isascii()
    obj = json.loads(p)
    assert set(obj) == {"codebook", "data", "bit_length"}
    assert p == json.dumps(obj, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    cb = obj["codebook"]
    assert set(cb) == set(t)
    codes = list(cb.values())
    assert all(c and set(c) <= {"0", "1"} for c in codes)
    for i, a in enumerate(codes):
        for j, b in enumerate(codes):
            if i != j:
                assert not b.startswith(a)
    assert obj["bit_length"] == sum(len(cb[ch]) for ch in t)
    raw = base64.b64decode(obj["data"], validate=True)
    assert len(raw) == (obj["bit_length"] + 7) // 8


def test_huffman_counts_characters_not_bytes():
    p = json.loads(huffman_encode("☃☃"))
    assert p["codebook"] == {"☃": "0"}
    assert p["bit_length"] == 2


def test_huffman_encode_non_string():
    for bad in (None, 1, b"a", ["a"]):
        with pytest.raises(ValueError):
            huffman_encode(bad)


def test_huffman_decode_non_string():
    for bad in (None, 1, b"{}", {}):
        with pytest.raises(ValueError):
            huffman_decode(bad)


def test_decode_accepts_noncanonical_formatting_and_codebook():
    p = '{ "data" : "gA==", "bit_length": 2, "codebook": {"b": "0", "a": "1"} }'
    assert huffman_decode(p) == "ab"


def test_decode_accepts_escaped_unicode():
    p = huffman_encode("☃☃x")
    assert "\\u2603" in p
    assert huffman_decode(p) == "☃☃x"


BAD_PACKETS = {
    "malformed_json": "{not json",
    "empty_string": "",
    "array": "[]",
    "string": '"x"',
    "null": "null",
    "duplicate_keys": '{"bit_length":0,"bit_length":0,"codebook":{},"data":""}',
    "duplicate_codebook_keys": '{"bit_length":2,"codebook":{"a":"0","a":"1"},"data":"QA=="}',
    "missing_field": '{"bit_length":0,"codebook":{}}',
    "extra_field": '{"bit_length":0,"codebook":{},"data":"","x":1}',
    "codebook_not_object": '{"bit_length":0,"codebook":[],"data":""}',
    "data_not_string": '{"bit_length":0,"codebook":{},"data":1}',
    "bit_length_string": '{"bit_length":"0","codebook":{},"data":""}',
    "bit_length_bool": '{"bit_length":false,"codebook":{},"data":""}',
    "bit_length_true": '{"bit_length":true,"codebook":{"a":"0"},"data":"gA=="}',
    "bit_length_negative": '{"bit_length":-1,"codebook":{},"data":""}',
    "bit_length_float": '{"bit_length":2.0,"codebook":{"a":"0","b":"1"},"data":"QA=="}',
    "invalid_base64": packet({"a": "0", "b": "1"}, "!!!!", 2),
    "length_mismatch_long": packet({"a": "0", "b": "1"}, "QAA=", 2),
    "length_mismatch_short": packet({"a": "0", "b": "1"}, "", 2),
    "bad_padding": packet({"a": "0", "b": "1"}, "QQ==", 2),
    "prefix_collision": packet({"a": "0", "b": "01"}, "AA==", 2),
    "equal_codes": packet({"a": "0", "b": "0"}, "AA==", 2),
    "unfinished_final_code": packet({"a": "0", "b": "10", "c": "11"}, "gA==", 1),
    "unknown_path": packet({"a": "00", "b": "01"}, "gA==", 1),
    "unknown_path_mid": packet({"a": "00", "b": "01"}, "QA==", 2) ,
    "empty_code": packet({"a": ""}, "AA==", 1),
    "non_binary_code": packet({"a": "2"}, "AA==", 1),
    "code_not_string": '{"bit_length":1,"codebook":{"a":0},"data":"AA=="}',
    "multi_char_key": packet({"ab": "0"}, "AA==", 1),
    "empty_key": packet({"": "0"}, "AA==", 1),
    "positive_bits_empty_codebook": packet({}, "AA==", 1),
    "zero_bits_nonempty_codebook": packet({"a": "0"}, "", 0),
    "zero_bits_nonempty_data": packet({}, "AA==", 0),
}


@pytest.mark.parametrize("name", sorted(BAD_PACKETS))
def test_decode_rejects_malformed(name):
    if name == "unknown_path_mid":
        # codebook {a:00,b:01}; bits "01" decode as b, valid -> not malformed
        assert huffman_decode(BAD_PACKETS[name]) == "b"
        return
    with pytest.raises(ValueError):
        huffman_decode(BAD_PACKETS[name])


# ---------------- R3 ----------------

def test_shorten_basic_example():
    r = shorten_prompt("Use Python in order to parse JSON.", len_counter)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["original_tokens"] == len("Use Python in order to parse JSON.")
    assert r["candidate_tokens"] == len("Use Python to parse JSON.")
    assert r["saved_tokens"] == 9
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens", "saved_tokens", "candidate"}


def test_shorten_all_phrases():
    p = "Do it in order to win, due to the fact that it is good, for the purpose of fun."
    r = shorten_prompt(p, len_counter)
    assert r["candidate"] == "Do it to win, because it is good, for fun."


def test_shorten_case_sensitive():
    r = shorten_prompt("IN ORDER TO", len_counter)
    assert r["candidate"] == "IN ORDER TO"
    r = shorten_prompt("In order to go", len_counter)
    assert r["candidate"] == "In order to go"


def test_shorten_word_boundary():
    r = shorten_prompt("in order today", len_counter)
    assert r["candidate"] == "in order today"
    r = shorten_prompt("bin order to", len_counter)
    assert r["candidate"] == "bin order to"


def test_shorten_fenced_code_protected():
    p = "Use in order to a\n```\nin order to x\n```\nthen in order to b"
    r = shorten_prompt(p, len_counter)
    assert r["candidate"] == "Use to a\n```\nin order to x\n```\nthen to b"


def test_shorten_tilde_fence_and_longer_close():
    p = "~~~py\nin order to x\n~~~~\nin order to y"
    r = shorten_prompt(p, len_counter)
    assert r["candidate"] == "~~~py\nin order to x\n~~~~\nto y"


def test_shorten_shorter_closing_run_does_not_close():
    p = "````\nin order to x\n```\nin order to y\n````\nin order to z"
    r = shorten_prompt(p, len_counter)
    assert r["candidate"] == "````\nin order to x\n```\nin order to y\n````\nto z"


def test_shorten_unclosed_fence_protected_to_end():
    p = "in order to a\n```\nin order to b\nin order to c"
    r = shorten_prompt(p, len_counter)
    assert r["candidate"] == "to a\n```\nin order to b\nin order to c"


def test_shorten_inline_code_protected():
    p = "Run `in order to` in order to go"
    r = shorten_prompt(p, len_counter)
    assert r["candidate"] == "Run `in order to` to go"


def test_shorten_double_backtick_inline():
    p = "a ``in `order` to in order to`` in order to b"
    r = shorten_prompt(p, len_counter)
    assert r["candidate"] == "a ``in `order` to in order to`` to b"


def test_shorten_unmatched_inline_opening_protected_to_end():
    p = "in order to a `in order to b"
    r = shorten_prompt(p, len_counter)
    assert r["candidate"] == "to a `in order to b"


def test_shorten_protected_string_all_occurrences():
    p = "in order to a, in order to b"
    r = shorten_prompt(p, len_counter, protected=("in order to",))
    assert r["candidate"] == p
    assert r["prompt"] == p
    assert r["saved_tokens"] == 0


def test_shorten_protected_partial_overlap_not_replaced():
    p = "go in order to win in order to"
    r = shorten_prompt(p, len_counter, protected=("order to win",))
    assert r["candidate"] == "go in order to win to"


def test_shorten_protected_overlapping_matches():
    p = "in order to in order to"
    r = shorten_prompt(p, len_counter, protected=("aa",))
    assert r["candidate"] == "to to"
    p2 = "xaaay in order to"
    r2 = shorten_prompt(p2, len_counter, protected=("aa",))
    assert r2["candidate"] == "xaaay to"
    # overlapping protected occurrences "aa" in "aaa" cover whole run
    p3 = "in order to aaa"
    r3 = shorten_prompt(p3, len_counter, protected=("in order to a", "to aaa"))
    assert r3["candidate"] == p3


def test_shorten_other_text_and_whitespace_unchanged():
    p = "  Step 1:   in order to  do 42 things\n\tStep 2:  keep   3.14  \n"
    r = shorten_prompt(p, len_counter)
    assert r["candidate"] == "  Step 1:   to  do 42 things\n\tStep 2:  keep   3.14  \n"


def test_shorten_no_replacements_calls_counter_twice():
    c = make_counter(default=3)
    r = shorten_prompt("nothing here", c)
    assert r["candidate"] == "nothing here"
    assert r["prompt"] == "nothing here"
    assert r["saved_tokens"] == 0
    assert c.calls == ["nothing here", "nothing here"]


def test_shorten_tie_keeps_original_but_reports_candidate():
    p = "Use Python in order to parse JSON."
    r = shorten_prompt(p, lambda s: 10)
    assert r["prompt"] == p
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["saved_tokens"] == 0


def test_shorten_expansion_keeps_original():
    p = "Use Python in order to parse JSON."
    r = shorten_prompt(p, lambda s: 5 if s == p else 9)
    assert r["prompt"] == p
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["original_tokens"] == 5
    assert r["candidate_tokens"] == 9
    assert r["saved_tokens"] == 0


def test_shorten_counter_call_order():
    c = make_counter(default=1)
    p = "a in order to b"
    shorten_prompt(p, c)
    assert c.calls == [p, "a to b"]


def test_shorten_empty_prompt():
    r = shorten_prompt("", len_counter)
    assert r["prompt"] == "" and r["candidate"] == ""


@pytest.mark.parametrize("bad", [None, 1, b"x", ["a"]])
def test_shorten_non_string_prompt(bad):
    c = make_counter(default=1)
    with pytest.raises(ValueError):
        shorten_prompt(bad, c)
    assert c.calls == []


@pytest.mark.parametrize("bad", [["a"], "a", None, ("a", 1), ("",), ("a", ""), {"a"}, 5])
def test_shorten_bad_protected(bad):
    c = make_counter(default=1)
    with pytest.raises(ValueError):
        shorten_prompt("hello", c, protected=bad)
    assert c.calls == []


def test_shorten_empty_protected_tuple_ok():
    r = shorten_prompt("hello", len_counter, protected=())
    assert r["prompt"] == "hello"


def test_shorten_counter_validation_and_propagation():
    with pytest.raises(ValueError):
        shorten_prompt("a in order to b", lambda s: True)
    with pytest.raises(ValueError):
        shorten_prompt("a in order to b", lambda s: -1)

    def boom(s):
        raise RuntimeError("bad")

    with pytest.raises(RuntimeError):
        shorten_prompt("a", boom)
    with pytest.raises(TypeError):
        shorten_prompt("a", None)


def test_shorten_does_not_apply_unapproved_replacements():
    p = "because of utilize in addition to the fact that"
    r = shorten_prompt(p, len_counter)
    assert r["candidate"] == p


def test_shorten_repeatable_no_global_state():
    p = "Use Python in order to parse JSON."
    a = shorten_prompt(p, len_counter)
    b = shorten_prompt(p, len_counter)
    assert a == b
