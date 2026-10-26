import json
import base64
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


def len_counter(s):
    return len(s)


# ---------- R1 ----------

def test_compare_selects_candidate():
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
    assert r == {"prompt": "a", "original_tokens": 5, "candidate_tokens": 5, "saved_tokens": 0}


def test_compare_expansion_retains_original():
    c = make_counter({"a": 5, "b": 9})
    r = compare_prompt_tokens("a", "b", c)
    assert r["prompt"] == "a"
    assert r["saved_tokens"] == 0
    assert r["candidate_tokens"] == 9


def test_compare_zero_counts_valid():
    c = make_counter({"a": 0, "b": 0})
    r = compare_prompt_tokens("a", "b", c)
    assert r["original_tokens"] == 0 and r["saved_tokens"] == 0


def test_compare_empty_strings():
    c = make_counter({"": 0, "x": 0})
    r = compare_prompt_tokens("", "", c)
    assert r["prompt"] == ""
    assert c.calls == ["", ""]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_invalid_original_count(bad):
    calls = []

    def counter(s):
        calls.append(s)
        return bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", counter)
    assert calls == ["a"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5])
def test_compare_invalid_candidate_count(bad):
    def counter(s):
        return 3 if s == "a" else bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", counter)


@pytest.mark.parametrize("o,c", [(1, "a"), ("a", 1), (None, "a"), ("a", b"x")])
def test_compare_non_string(o, c):
    calls = []

    def counter(s):
        calls.append(s)
        return 1

    with pytest.raises(ValueError):
        compare_prompt_tokens(o, c, counter)
    assert calls == []


def test_compare_counter_exception_propagates():
    class Boom(Exception):
        pass

    calls = []

    def counter(s):
        calls.append(s)
        raise Boom("x")

    with pytest.raises(Boom):
        compare_prompt_tokens("a", "b", counter)
    assert calls == ["a"]


def test_compare_candidate_counter_exception():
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
        compare_prompt_tokens("a", "b", 5)


# ---------- R2 ----------

@pytest.mark.parametrize("text", [
    "", "aaaa", "ab", "snowman ☃ and café\n",
    "hello world, this is an ordinary prompt.", "a", "😀😀x",
    "abracadabra",
])
def test_huffman_roundtrip(text):
    assert huffman_decode(huffman_encode(text)) == text


def test_huffman_empty_packet():
    p = huffman_encode("")
    assert json.loads(p) == {"codebook": {}, "data": "", "bit_length": 0}
    assert p == '{"bit_length":0,"codebook":{},"data":""}'


def test_huffman_single_char():
    p = json.loads(huffman_encode("aaaa"))
    assert p["codebook"] == {"a": "0"}
    assert p["bit_length"] == 4
    assert base64.b64decode(p["data"]) == b"\x00"


def test_huffman_two_chars():
    p = json.loads(huffman_encode("ab"))
    assert p["codebook"] == {"a": "0", "b": "1"}
    assert p["bit_length"] == 2
    assert base64.b64decode(p["data"]) == bytes([0b01000000])


def test_huffman_tie_breaking_and_format():
    # a:2 b:1 c:1 -> merge b,c (b left) => node(min 'b'), then a vs bc: a freq2, bc freq2, tie -> a lowest
    p = huffman_encode("aabc")
    d = json.loads(p)
    assert d["codebook"] == {"a": "0", "b": "10", "c": "11"}
    assert d["bit_length"] == 8
    assert p == json.dumps(d, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def test_huffman_ascii_escaping():
    p = huffman_encode("é☃")
    assert p.isascii()


def test_huffman_deterministic():
    t = "the quick brown fox jumps over the lazy dog"
    assert huffman_encode(t) == huffman_encode(t)


def test_huffman_encode_non_string():
    with pytest.raises(ValueError):
        huffman_encode(5)


def test_huffman_decode_non_string():
    with pytest.raises(ValueError):
        huffman_decode(None)
    with pytest.raises(ValueError):
        huffman_decode(b"{}")


def _pkt(codebook, data, bit_length, **extra):
    d = {"codebook": codebook, "data": data, "bit_length": bit_length}
    d.update(extra)
    return json.dumps(d)


def _b64(b):
    return base64.b64encode(b).decode()


def test_decode_noncanonical_json_accepted():
    p = '{ "codebook": {"a": "0", "b": "1"}, "data": "%s", "bit_length": 2 }' % _b64(bytes([0b01000000]))
    assert huffman_decode(p) == "ab"


def test_decode_non_prefix_free_but_valid_custom():
    p = _pkt({"x": "1", "y": "00", "z": "01"}, _b64(bytes([0b10001000])), 5)
    # bits 1 00 01 -> x y z
    assert huffman_decode(p) == "xyz"


@pytest.mark.parametrize("packet", [
    "not json",
    "",
    "[]",
    '"x"',
    "5",
    "null",
    '{"codebook":{},"data":"","bit_length":0,"bit_length":0}',
    '{"codebook":{},"data":""}',
    '{"data":"","bit_length":0}',
])
def test_decode_malformed_structure(packet):
    with pytest.raises(ValueError):
        huffman_decode(packet)


def test_decode_extra_field():
    with pytest.raises(ValueError):
        huffman_decode(_pkt({}, "", 0, extra=1))


def test_decode_wrong_types():
    ok = _b64(bytes([0b01000000]))
    cb = {"a": "0", "b": "1"}
    with pytest.raises(ValueError):
        huffman_decode(_pkt([], ok, 2))
    with pytest.raises(ValueError):
        huffman_decode(_pkt(cb, 5, 2))
    with pytest.raises(ValueError):
        huffman_decode(_pkt(cb, ok, "2"))
    with pytest.raises(ValueError):
        huffman_decode(_pkt(cb, ok, 2.0))
    with pytest.raises(ValueError):
        huffman_decode(_pkt(cb, ok, True))
    with pytest.raises(ValueError):
        huffman_decode(_pkt(cb, ok, -2))


def test_decode_invalid_base64():
    with pytest.raises(ValueError):
        huffman_decode(_pkt({"a": "0", "b": "1"}, "!!!notbase64", 2))


def test_decode_bad_padding_bits():
    with pytest.raises(ValueError):
        huffman_decode(_pkt({"a": "0", "b": "1"}, _b64(bytes([0b01000001])), 2))


def test_decode_length_mismatch():
    with pytest.raises(ValueError):
        huffman_decode(_pkt({"a": "0", "b": "1"}, _b64(bytes([0b01000000, 0])), 2))
    with pytest.raises(ValueError):
        huffman_decode(_pkt({"a": "0", "b": "1"}, _b64(b""), 2))


def test_decode_prefix_collision():
    with pytest.raises(ValueError):
        huffman_decode(_pkt({"a": "0", "b": "01"}, _b64(bytes([0])), 1))


def test_decode_duplicate_codes():
    with pytest.raises(ValueError):
        huffman_decode(_pkt({"a": "0", "b": "0"}, _b64(bytes([0])), 1))


def test_decode_bad_codebook_entries():
    d = _b64(bytes([0]))
    for cb in [{"ab": "0"}, {"": "0"}, {"a": ""}, {"a": "2"}, {"a": "0x"}, {"a": 0}]:
        with pytest.raises(ValueError):
            huffman_decode(_pkt(cb, d, 1))


def test_decode_unfinished_final_code():
    # codes 00, 01, 1 ; bits "0" is incomplete
    with pytest.raises(ValueError):
        huffman_decode(_pkt({"a": "00", "b": "01", "c": "1"}, _b64(bytes([0])), 1))


def test_decode_unknown_path():
    # only code "0"; bit 1 unknown
    with pytest.raises(ValueError):
        huffman_decode(_pkt({"a": "0"}, _b64(bytes([0b10000000])), 1))


def test_decode_zero_length_requires_empty():
    with pytest.raises(ValueError):
        huffman_decode(_pkt({"a": "0"}, "", 0))
    with pytest.raises(ValueError):
        huffman_decode(_pkt({}, _b64(bytes([0])), 0))


def test_decode_positive_length_requires_codebook():
    with pytest.raises(ValueError):
        huffman_decode(_pkt({}, _b64(bytes([0])), 1))


# ---------- R3 ----------

def test_shorten_basic():
    r = shorten_prompt("Use Python in order to parse JSON.", len_counter)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["original_tokens"] == len("Use Python in order to parse JSON.")
    assert r["candidate_tokens"] == len("Use Python to parse JSON.")
    assert r["saved_tokens"] == 9
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens", "saved_tokens", "candidate"}


def test_shorten_all_replacements():
    r = shorten_prompt(
        "Do it due to the fact that X, for the purpose of Y, in order to Z.", len_counter)
    assert r["candidate"] == "Do it because X, for Y, to Z."


def test_shorten_case_sensitive():
    p = "IN ORDER TO win. In order to win."
    r = shorten_prompt(p, len_counter)
    assert r["candidate"] == "IN ORDER TO win. In order to win."


def test_shorten_word_boundary():
    p = "in order today"
    assert shorten_prompt(p, len_counter)["candidate"] == p
    p2 = "xin order to"
    assert shorten_prompt(p2, len_counter)["candidate"] == p2


def test_shorten_inline_code():
    p = "Run `in order to` now in order to win."
    assert shorten_prompt(p, len_counter)["candidate"] == "Run `in order to` now to win."


def test_shorten_double_backtick_inline():
    p = "Use ``a ` in order to`` and in order to go"
    assert shorten_prompt(p, len_counter)["candidate"] == "Use ``a ` in order to`` and to go"


def test_shorten_unmatched_inline_runs_to_end():
    p = "go in order to `in order to stop"
    assert shorten_prompt(p, len_counter)["candidate"] == "go to `in order to stop"


def test_shorten_fenced_code():
    p = "in order to a\n```\nin order to b\n```\nin order to c\n"
    assert shorten_prompt(p, len_counter)["candidate"] == "to a\n```\nin order to b\n```\nto c\n"


def test_shorten_tilde_fence_and_longer_close():
    p = "~~~py\nin order to b\n~~~~\nin order to c"
    assert shorten_prompt(p, len_counter)["candidate"] == "~~~py\nin order to b\n~~~~\nto c"


def test_shorten_fence_not_closed_by_shorter_or_other_char():
    p = "````\nin order to a\n```\nin order to b\n~~~~\nin order to c"
    assert shorten_prompt(p, len_counter)["candidate"] == p


def test_shorten_unclosed_fence():
    p = "in order to a\n```\nin order to b"
    assert shorten_prompt(p, len_counter)["candidate"] == "to a\n```\nin order to b"


def test_shorten_fence_indent_up_to_three():
    p = "   ```\nin order to b\n   ```  \t\nin order to c"
    assert shorten_prompt(p, len_counter)["candidate"] == "   ```\nin order to b\n   ```  \t\nto c"


def test_shorten_user_protected():
    p = "in order to a, in order to b"
    r = shorten_prompt(p, len_counter, protected=("in order to",))
    assert r["candidate"] == p
    assert r["prompt"] == p
    assert r["saved_tokens"] == 0


def test_shorten_protected_partial():
    p = "Keep ABC in order to go; in order to stop"
    r = shorten_prompt(p, len_counter, protected=("ABC in",))
    assert r["candidate"] == "Keep ABC in order to go; to stop"


def test_shorten_protected_overlapping_matches():
    p = "aaa in order to"
    r = shorten_prompt(p, len_counter, protected=("aa", "r to"))
    assert r["candidate"] == p


def test_shorten_numbers_and_whitespace_preserved():
    p = "Step 1:  in order to  do 2\n\n  in order to 3\t."
    r = shorten_prompt(p, len_counter)
    assert r["candidate"] == "Step 1:  to  do 2\n\n  to 3\t."


def test_shorten_no_replacements_tie():
    c = make_counter({"hello": 3})
    r = shorten_prompt("hello", c)
    assert r["candidate"] == "hello"
    assert r["prompt"] == "hello"
    assert r["saved_tokens"] == 0
    assert c.calls == ["hello", "hello"]


def test_shorten_expansion_retains_original():
    p = "Use in order to now"
    cand = "Use to now"

    def counter(s):
        return 1 if s == p else 10

    r = shorten_prompt(p, counter)
    assert r["prompt"] == p
    assert r["candidate"] == cand
    assert r["saved_tokens"] == 0
    assert r["candidate_tokens"] == 10


def test_shorten_counter_calls_order():
    c = make_counter(default=1)
    shorten_prompt("a in order to b", c)
    assert c.calls == ["a in order to b", "a to b"]


def test_shorten_validation():
    c = make_counter()
    with pytest.raises(ValueError):
        shorten_prompt(5, c)
    with pytest.raises(ValueError):
        shorten_prompt("a", c, protected=["x"])
    with pytest.raises(ValueError):
        shorten_prompt("a", c, protected=("x", 1))
    with pytest.raises(ValueError):
        shorten_prompt("a", c, protected=("",))
    with pytest.raises(ValueError):
        shorten_prompt("a", c, protected="x")
    assert c.calls == []


def test_shorten_counter_errors():
    with pytest.raises(ValueError):
        shorten_prompt("a", lambda s: True)
    with pytest.raises(ValueError):
        shorten_prompt("a", lambda s: -1)

    class Boom(Exception):
        pass

    def bad(s):
        raise Boom()

    with pytest.raises(Boom):
        shorten_prompt("a", bad)


def test_shorten_non_callable():
    with pytest.raises(TypeError):
        shorten_prompt("a in order to b", 3)
