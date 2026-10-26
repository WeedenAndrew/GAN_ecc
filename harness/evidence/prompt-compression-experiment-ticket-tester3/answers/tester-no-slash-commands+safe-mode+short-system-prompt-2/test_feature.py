from feature import compare_prompt_tokens, huffman_encode, huffman_decode, shorten_prompt
import json
import base64
import pytest


def counter_map(m):
    calls = []

    def c(s):
        calls.append(s)
        return m[s]
    c.calls = calls
    return c


def test_compare_select():
    c = counter_map({"o": 20, "c": 12})
    r = compare_prompt_tokens("o", "c", c)
    assert r == {"prompt": "c", "original_tokens": 20, "candidate_tokens": 12, "saved_tokens": 8}
    assert c.calls == ["o", "c"]


def test_compare_tie_and_expansion():
    r = compare_prompt_tokens("o", "c", counter_map({"o": 5, "c": 5}))
    assert r == {"prompt": "o", "original_tokens": 5, "candidate_tokens": 5, "saved_tokens": 0}
    r = compare_prompt_tokens("o", "c", counter_map({"o": 5, "c": 9}))
    assert r["prompt"] == "o" and r["saved_tokens"] == 0 and r["candidate_tokens"] == 9


def test_compare_zero_and_empty():
    r = compare_prompt_tokens("", "", lambda s: 0)
    assert r == {"prompt": "", "original_tokens": 0, "candidate_tokens": 0, "saved_tokens": 0}


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_bad_counts(bad):
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", lambda s: bad)


def test_compare_bad_candidate_count_and_stops():
    calls = []

    def c(s):
        calls.append(s)
        return 1 if s == "a" else -1
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", c)
    assert calls == ["a", "b"]


def test_compare_bad_original_stops_early():
    calls = []

    def c(s):
        calls.append(s)
        return True
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", c)
    assert calls == ["a"]


def test_compare_non_string_no_calls():
    calls = []

    def c(s):
        calls.append(s)
        return 1
    for a, b in [(1, "b"), ("a", None), (b"a", "b")]:
        with pytest.raises(ValueError):
            compare_prompt_tokens(a, b, c)
    assert calls == []


def test_counter_exception_propagates():
    class E(Exception):
        pass

    def c(s):
        raise E("x")
    with pytest.raises(E):
        compare_prompt_tokens("a", "b", c)


def test_noncallable():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", None)


@pytest.mark.parametrize("s", ["", "aaaa", "ab", "hello world, this is a prompt", "snowman ☃ and café\n", "😀😀a"])
def test_roundtrip(s):
    assert huffman_decode(huffman_encode(s)) == s


def test_encode_empty():
    assert huffman_encode("") == '{"bit_length":0,"codebook":{},"data":""}'


def test_encode_single():
    p = json.loads(huffman_encode("aaaa"))
    assert p["codebook"] == {"a": "0"}
    assert p["bit_length"] == 4
    assert base64.b64decode(p["data"]) == b"\x00"


def test_encode_ab():
    s = huffman_encode("ab")
    p = json.loads(s)
    assert p["codebook"] == {"a": "0", "b": "1"}
    assert p["bit_length"] == 2
    assert base64.b64decode(p["data"]) == b"\x40"
    assert s == json.dumps(p, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def test_encode_tiebreak_and_deterministic():
    s = "aabbc"
    # c(1) merged with lowest of a(2)/b(2) -> a; then ...
    assert huffman_encode(s) == huffman_encode(s)
    p = json.loads(huffman_encode(s))
    # c:1, a:2, b:2 -> merge c(first) and a(second): node(3, min 'a'); then b(2) and node(3)
    assert p["codebook"] == {"b": "0", "c": "10", "a": "11"}


def test_ascii_escaping():
    s = huffman_encode("☃")
    assert s.isascii()


def pkt(codebook, data, bits):
    return json.dumps({"codebook": codebook, "data": data, "bit_length": bits})


def b64(b):
    return base64.b64encode(b).decode()


def test_decode_valid_noncanonical():
    assert huffman_decode(pkt({"a": "0", "b": "1"}, b64(b"\x40"), 2) + " ") == "ab"


@pytest.mark.parametrize("p", [
    "not json",
    "[]",
    '"x"',
    '{"codebook":{},"data":"","bit_length":0,"extra":1}',
    '{"codebook":{},"data":""}',
    '{"codebook":{},"data":"","bit_length":0,"bit_length":0}',
    '{"codebook":{},"data":"","bit_length":false}',
    '{"codebook":{},"data":"","bit_length":-1}',
    '{"codebook":{},"data":"","bit_length":0.0}',
    '{"codebook":{},"data":5,"bit_length":0}',
    '{"codebook":[],"data":"","bit_length":0}',
    '{"codebook":{},"data":"!!!","bit_length":0}',
    '{"codebook":{"a":"0"},"data":"","bit_length":0}',
    '{"codebook":{},"data":"AA==","bit_length":0}',
    '{"codebook":{},"data":"","bit_length":3}',
])
def test_decode_malformed(p):
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_bad_cases():
    bad = [
        pkt({"a": "0", "b": "01"}, b64(b"\x00"), 2),  # prefix
        pkt({"a": "0", "b": "1"}, b64(b"\x41"), 2),  # bad padding
        pkt({"a": "0", "b": "1"}, b64(b"\x40\x00"), 2),  # length mismatch
        pkt({"a": "00", "b": "01"}, b64(b"\x80"), 1),  # unfinished
        pkt({"a": "0", "b": "1"}, "AA", 2),  # invalid b64 padding
        pkt({"a": "0", "b": "0"}, b64(b"\x00"), 1),  # duplicate code
        pkt({"ab": "0", "b": "1"}, b64(b"\x00"), 1),  # key length
        pkt({"a": "", "b": "1"}, b64(b"\x00"), 1),  # empty code
        pkt({"a": "2", "b": "1"}, b64(b"\x00"), 1),  # non-binary
        pkt({"a": "0"}, "", 0) if False else pkt({}, b64(b"\x00"), 1),  # empty codebook positive
        pkt({"a": "00", "b": "01"}, b64(b"\xc0"), 2),  # unknown path
    ]
    for p in bad:
        with pytest.raises(ValueError):
            huffman_decode(p)


def test_decode_nonstring():
    for x in (None, 1, b"{}"):
        with pytest.raises(ValueError):
            huffman_decode(x)


def test_huffman_nonstring():
    with pytest.raises(ValueError):
        huffman_encode(None)


def len_counter(s):
    return len(s)


def test_shorten_basic():
    r = shorten_prompt("Use Python in order to parse JSON.", len_counter)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["saved_tokens"] == len("Use Python in order to parse JSON.") - len("Use Python to parse JSON.")
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens", "saved_tokens", "candidate"}


def test_shorten_all_phrases():
    r = shorten_prompt("a due to the fact that b for the purpose of c in order to d", len_counter)
    assert r["candidate"] == "a because b for c to d"


def test_shorten_case_and_boundary():
    for s in ["IN ORDER TO go", "in order today", "xin order to y"]:
        assert shorten_prompt(s, len_counter)["candidate"] == s


def test_shorten_no_change_tie():
    c = counter_map({"hello": 3})
    r = shorten_prompt("hello", c)
    assert r["candidate"] == "hello" and r["prompt"] == "hello" and r["saved_tokens"] == 0
    assert c.calls == ["hello", "hello"]


def test_shorten_expansion_retains_original():
    r = shorten_prompt("do in order to x", lambda s: 1 if s == "do in order to x" else 5)
    assert r["prompt"] == "do in order to x"
    assert r["candidate"] == "do to x"
    assert r["saved_tokens"] == 0


def test_shorten_fenced_code():
    s = "```\nin order to\n```\nin order to go"
    assert shorten_prompt(s, len_counter)["candidate"] == "```\nin order to\n```\nto go"
    s = "~~~python\nin order to\n~~~\n"
    assert shorten_prompt(s, len_counter)["candidate"] == s
    s = "```\nin order to"
    assert shorten_prompt(s, len_counter)["candidate"] == s
    s = "   ```\nin order to\n  ```  \nin order to"
    assert shorten_prompt(s, len_counter)["candidate"] == "   ```\nin order to\n  ```  \nto"


def test_shorten_fence_closer_rules():
    s = "````\nin order to\n```\nin order to\n````\nin order to"
    assert shorten_prompt(s, len_counter)["candidate"] == "````\nin order to\n```\nin order to\n````\nto"


def test_shorten_inline_code():
    s = "`in order to` in order to"
    assert shorten_prompt(s, len_counter)["candidate"] == "`in order to` to"
    s = "x `in order to"
    assert shorten_prompt(s, len_counter)["candidate"] == s
    s = "``a ` in order to`` in order to"
    assert shorten_prompt(s, len_counter)["candidate"] == "``a ` in order to`` to"


def test_shorten_protected():
    s = "in order to a in order to"
    r = shorten_prompt(s, len_counter, protected=("in order to",))
    assert r["candidate"] == s


def test_shorten_protected_partial_overlap():
    s = "go in order to now"
    r = shorten_prompt(s, len_counter, protected=("r to n",))
    assert r["candidate"] == s
    r = shorten_prompt(s, len_counter, protected=("now",))
    assert r["candidate"] == "go to now"


def test_shorten_numbers_whitespace():
    s = "Step 1:  in order to  run 42\n\nin order to stop"
    assert shorten_prompt(s, len_counter)["candidate"] == "Step 1:  to  run 42\n\nto stop"


@pytest.mark.parametrize("prot", [["a"], "a", ("",), (1,), None])
def test_shorten_bad_protected(prot):
    calls = []

    def c(s):
        calls.append(s)
        return 1
    with pytest.raises(ValueError):
        shorten_prompt("x", c, protected=prot)
    assert calls == []


def test_shorten_bad_prompt():
    with pytest.raises(ValueError):
        shorten_prompt(None, len_counter)


def test_shorten_bad_count():
    with pytest.raises(ValueError):
        shorten_prompt("in order to", lambda s: True)


def test_shorten_counter_exception():
    def c(s):
        raise KeyError("k")
    with pytest.raises(KeyError):
        shorten_prompt("x", c)
