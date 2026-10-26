import json
import pytest
from feature import compare_prompt_tokens, huffman_encode, huffman_decode, shorten_prompt


def make_counter(mapping=None, log=None):
    def counter(s):
        if log is not None:
            log.append(s)
        if mapping is not None:
            return mapping[s]
        return len(s)
    return counter


def test_compare_selects_candidate():
    log = []
    r = compare_prompt_tokens("orig", "cand", make_counter({"orig": 20, "cand": 12}, log))
    assert r == {"prompt": "cand", "original_tokens": 20, "candidate_tokens": 12, "saved_tokens": 8}
    assert log == ["orig", "cand"]


@pytest.mark.parametrize("o,c", [(10, 10), (10, 15)])
def test_compare_retains_original(o, c):
    r = compare_prompt_tokens("orig", "cand", make_counter({"orig": o, "cand": c}))
    assert r == {"prompt": "orig", "original_tokens": o, "candidate_tokens": c, "saved_tokens": 0}


def test_compare_zero_and_empty_strings():
    r = compare_prompt_tokens("", "", lambda s: 0)
    assert r == {"prompt": "", "original_tokens": 0, "candidate_tokens": 0, "saved_tokens": 0}
    r = compare_prompt_tokens("a", "", lambda s: 1 if s else 0)
    assert r["prompt"] == "" and r["saved_tokens"] == 1


@pytest.mark.parametrize("o,c", [(1, "x"), ("x", None), (b"x", "x")])
def test_compare_non_string_no_counter_call(o, c):
    log = []
    with pytest.raises(ValueError):
        compare_prompt_tokens(o, c, make_counter(None, log))
    assert log == []


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_invalid_counts_stop_immediately(bad):
    log = []

    def counter(s):
        log.append(s)
        return bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", counter)
    assert log == ["a"]


def test_compare_invalid_candidate_count():
    def counter(s):
        return 1 if s == "a" else -1

    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", counter)


def test_compare_counter_exception_propagates():
    err = RuntimeError("boom")
    log = []

    def counter(s):
        log.append(s)
        raise err

    with pytest.raises(RuntimeError) as ei:
        compare_prompt_tokens("a", "b", counter)
    assert ei.value is err
    assert log == ["a"]


def test_compare_non_callable():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", 5)


# ---- Huffman ----

def test_huffman_exact_packets():
    assert huffman_encode("") == '{"bit_length":0,"codebook":{},"data":""}'
    assert huffman_encode("aaaa") == '{"bit_length":4,"codebook":{"a":"0"},"data":"AA=="}'
    assert huffman_encode("ab") == '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'


def test_huffman_tie_break():
    assert huffman_encode("aabbc") == (
        '{"bit_length":8,"codebook":{"a":"11","b":"0","c":"10"},"data":"8g=="}'
    )


@pytest.mark.parametrize("s", ["", "aaaa", "ab", "hello world, hello prompt", "snowman ☃ and café\n", "😀😀x"])
def test_huffman_round_trip(s):
    p = huffman_encode(s)
    assert p.isascii()
    assert huffman_encode(s) == p
    assert huffman_decode(p) == s


def test_huffman_unicode_escaped():
    assert "\\u2603" in huffman_encode("☃")


def test_decode_accepts_noncanonical_json():
    p = ' { "data" : "QA==", "codebook": {"b":"1","a":"0"}, "bit_length": 2 } '
    assert huffman_decode(p) == "ab"
    assert huffman_decode('{"bit_length":2,"codebook":{"a":"1","b":"0"},"data":"QA=="}') == "ba"


def test_decode_non_string():
    with pytest.raises(ValueError):
        huffman_decode(None)
    with pytest.raises(ValueError):
        huffman_decode(b"{}")


def pk(bl, cb, data):
    return json.dumps({"bit_length": bl, "codebook": cb, "data": data})


BAD = [
    "{",
    "",
    '{"bit_length":2,"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}',
    "[]",
    '{"codebook":{},"data":""}',
    '{"bit_length":0,"codebook":{},"data":"","x":1}',
    pk(2, [], "QA=="),
    pk(2, {"a": "0", "b": "1"}, 5),
    pk("2", {"a": "0", "b": "1"}, "QA=="),
    pk(2, {"a": "0", "b": "1"}, "!!!!"),
    pk(True, {"a": "0"}, "gA=="),
    pk(-1, {}, ""),
    pk(2.0, {"a": "0", "b": "1"}, "QA=="),
    pk(10, {"a": "0", "b": "1"}, "QA=="),
    pk(2, {"a": "0", "b": "1"}, "QQ=="),
    pk(2, {"a": "0", "b": "01"}, "QA=="),
    pk(2, {"a": "0", "b": "0"}, "QA=="),
    pk(2, {"a": "00", "b": "01"}, "gA=="),
    pk(1, {"a": "00", "b": "01", "c": "1"}, "AA=="),
    pk(0, {"a": "0"}, ""),
    pk(0, {}, "AA=="),
    pk(1, {}, "AA=="),
    pk(2, {"ab": "0", "b": "1"}, "QA=="),
    pk(2, {"a": "", "b": "1"}, "QA=="),
    pk(2, {"a": "2", "b": "1"}, "QA=="),
    pk(2, {"a": 0, "b": "1"}, "QA=="),
]


@pytest.mark.parametrize("packet", BAD)
def test_decode_rejects_malformed(packet):
    with pytest.raises(ValueError):
        huffman_decode(packet)


# ---- shorten ----

def test_shorten_basic():
    log = []
    r = shorten_prompt("Use Python in order to parse JSON.", make_counter(None, log))
    assert r == {
        "prompt": "Use Python to parse JSON.",
        "candidate": "Use Python to parse JSON.",
        "original_tokens": 34,
        "candidate_tokens": 25,
        "saved_tokens": 9,
    }
    assert log == ["Use Python in order to parse JSON.", "Use Python to parse JSON."]


def test_shorten_all_replacements_and_whitespace():
    p = "A  in order to b due to the fact that 3 for the purpose of c\n\nD"
    r = shorten_prompt(p, make_counter())
    assert r["candidate"] == "A  to b because 3 for c\n\nD"


@pytest.mark.parametrize("p", ["IN ORDER TO go", "in order today", "xin order to y", "in order tomorrow to"])
def test_shorten_no_change(p):
    log = []
    r = shorten_prompt(p, make_counter(None, log))
    assert r["candidate"] == p
    assert r["prompt"] == p
    assert r["saved_tokens"] == 0
    assert log == [p, p]


@pytest.mark.parametrize("p", [
    "```\nin order to\n```",
    "Run `in order to` now",
    "``a ` in order to``",
    "~~~~\nin order to\n~~~~~\n",
    "   ```py\nin order to\n  ```  \t\n",
    "text\n```\nin order to unclosed",
    "x `unmatched in order to",
])
def test_shorten_code_protected(p):
    assert shorten_prompt(p, make_counter())["candidate"] == p


def test_shorten_outside_code_still_replaced():
    p = "in order to a\n```\nin order to\n```\nin order to b `in order to`"
    r = shorten_prompt(p, make_counter())
    assert r["candidate"] == "to a\n```\nin order to\n```\nto b `in order to`"


def test_shorten_fence_mismatch_not_closed():
    p = "```\nin order to\n~~~\nin order to\n"
    assert shorten_prompt(p, make_counter())["candidate"] == p


def test_shorten_protected_strings():
    p = "in order to a, in order to b"
    r = shorten_prompt(p, make_counter(), protected=("in order to",))
    assert r["candidate"] == p
    r = shorten_prompt("in order to x", make_counter(), protected=("order to",))
    assert r["candidate"] == "in order to x"
    r = shorten_prompt("in order to x in order to", make_counter(), protected=("x in",))
    assert r["candidate"] == "in order to x in order to"
    r = shorten_prompt("aaa in order to", make_counter(), protected=("aa",))
    assert r["candidate"] == "aaa to"


def test_shorten_expansion_returns_original_keeps_candidate():
    p = "Use in order to go"
    counter = make_counter({p: 5, "Use to go": 9})
    r = shorten_prompt(p, counter)
    assert r == {"prompt": p, "candidate": "Use to go", "original_tokens": 5,
                 "candidate_tokens": 9, "saved_tokens": 0}


def test_shorten_tie_keeps_original():
    p = "Use in order to go"
    r = shorten_prompt(p, lambda s: 3)
    assert r["prompt"] == p and r["candidate"] == "Use to go"


@pytest.mark.parametrize("prot", [["a"], "a", ("a", 1), ("a", ""), None])
def test_shorten_invalid_protected(prot):
    log = []
    with pytest.raises(ValueError):
        shorten_prompt("a", make_counter(None, log), protected=prot)
    assert log == []


def test_shorten_invalid_prompt():
    with pytest.raises(ValueError):
        shorten_prompt(5, make_counter())


def test_shorten_counter_errors():
    with pytest.raises(ValueError):
        shorten_prompt("a", lambda s: True)
    err = KeyError("k")

    def counter(s):
        raise err

    with pytest.raises(KeyError) as ei:
        shorten_prompt("a", counter)
    assert ei.value is err
    with pytest.raises(TypeError):
        shorten_prompt("a", None)
