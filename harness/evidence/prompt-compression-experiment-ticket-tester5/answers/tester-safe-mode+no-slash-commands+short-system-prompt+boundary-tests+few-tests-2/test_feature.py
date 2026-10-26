import json
import base64
import pytest

from feature import (
    compare_prompt_tokens,
    huffman_encode,
    huffman_decode,
    shorten_prompt,
)


def make_counter(mapping=None, log=None):
    def counter(s):
        if log is not None:
            log.append(s)
        if mapping is not None:
            return mapping[s]
        return len(s)
    return counter


# ---------- R1 ----------

def test_compare_selects_candidate_when_lower():
    r = compare_prompt_tokens("o", "c", make_counter({"o": 20, "c": 12}))
    assert r == {"prompt": "c", "original_tokens": 20,
                 "candidate_tokens": 12, "saved_tokens": 8}


@pytest.mark.parametrize("o,c", [(10, 10), (5, 9)])
def test_compare_retains_original_on_tie_or_expansion(o, c):
    r = compare_prompt_tokens("x", "y", make_counter({"x": o, "y": c}))
    assert r == {"prompt": "x", "original_tokens": o,
                 "candidate_tokens": c, "saved_tokens": 0}


def test_compare_zero_counts_and_empty_strings():
    r = compare_prompt_tokens("", "", lambda s: 0)
    assert r["prompt"] == "" and r["saved_tokens"] == 0
    r = compare_prompt_tokens("a", "", make_counter({"a": 3, "": 0}))
    assert r["prompt"] == "" and r["saved_tokens"] == 3


def test_compare_calls_order_once_each():
    log = []
    compare_prompt_tokens("orig", "cand", make_counter(log=log))
    assert log == ["orig", "cand"]


@pytest.mark.parametrize("args", [(1, "a"), ("a", 1), (None, "a"), ("a", b"a")])
def test_compare_non_string_rejected_before_counter(args):
    log = []
    with pytest.raises(ValueError):
        compare_prompt_tokens(args[0], args[1], make_counter(log=log))
    assert log == []


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_invalid_count_original_stops(bad):
    log = []

    def counter(s):
        log.append(s)
        return bad
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", counter)
    assert log == ["a"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5])
def test_compare_invalid_count_candidate(bad):
    with pytest.raises(ValueError):
        compare_prompt_tokens("a", "b", make_counter({"a": 1, "b": bad}))


def test_compare_counter_exception_propagates():
    class Boom(Exception):
        pass
    log = []

    def counter(s):
        log.append(s)
        raise Boom("x")
    with pytest.raises(Boom):
        compare_prompt_tokens("a", "b", counter)
    assert log == ["a"]


def test_compare_non_callable_counter():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", None)


# ---------- R2 ----------

@pytest.mark.parametrize("text", ["", "aaaa", "ab", "snowman ☃ and café\n",
                                  "hello world, this is a prompt", "😀😀a"])
def test_huffman_roundtrip(text):
    assert huffman_decode(huffman_encode(text)) == text


def test_huffman_empty_packet_exact():
    assert huffman_encode("") == '{"bit_length":0,"codebook":{},"data":""}'


def test_huffman_single_char_packet():
    p = json.loads(huffman_encode("aaaa"))
    assert p["codebook"] == {"a": "0"}
    assert p["bit_length"] == 4
    assert base64.b64decode(p["data"]) == b"\x00"


def test_huffman_ab_packet_exact_and_deterministic():
    p = huffman_encode("ab")
    assert p == '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'
    assert huffman_encode("ab") == p


def test_huffman_tiebreak_and_ascii_escape():
    packet = huffman_encode("aabbc")
    # c(1) and a/b (2,2): c merged with lowest-codepoint of the tied pair 'a'
    cb = json.loads(packet)["codebook"]
    assert cb == {"c": "00", "a": "01", "b": "1"}
    uni = huffman_encode("☃")
    assert "☃" not in uni and "\\u2603" in uni


def test_huffman_prefix_free_codes():
    cb = json.loads(huffman_encode("abracadabra alakazam"))["codebook"]
    codes = list(cb.values())
    for i, a in enumerate(codes):
        for j, b in enumerate(codes):
            if i != j:
                assert not b.startswith(a)


def test_huffman_decode_noncanonical_json_accepted():
    pkt = ' { "data" : "QA==", "codebook": {"b":"1","a":"0"}, "bit_length": 2 } '
    assert huffman_decode(pkt) == "ab"


def pk(codebook=None, data="QA==", bl=2, **extra):
    d = {"codebook": {"a": "0", "b": "1"} if codebook is None else codebook,
         "data": data, "bit_length": bl}
    d.update(extra)
    return json.dumps(d)


@pytest.mark.parametrize("packet", [
    pk(),  # sanity replaced below
])
def test_huffman_sanity_valid(packet):
    assert huffman_decode(packet) == "ab"


@pytest.mark.parametrize("packet", [
    "not json",
    "",
    "[]",
    '"x"',
    "5",
    '{"codebook":{"a":"0"},"codebook":{"a":"0"},"data":"AA==","bit_length":1}',
    json.dumps({"codebook": {}, "data": ""}),
    pk(extra=1),
    json.dumps({"codebook": [], "data": "QA==", "bit_length": 2}),
    json.dumps({"codebook": {"a": "0", "b": "1"}, "data": 5, "bit_length": 2}),
    pk(data="!!!!"),
    pk(data="QA"),
    pk(bl=True),
    pk(bl=-1),
    pk(bl=2.0),
    pk(bl="2"),
    pk(bl=9),                       # length mismatch
    pk(bl=0),                       # zero bits but nonempty data
    pk(codebook={}, data="", bl=1),  # positive bits with empty codebook
    pk(codebook={"a": "0"}, data="", bl=0),  # zero bits with nonempty codebook
    pk(data="QQ==", bl=2),          # nonzero padding bits
    pk(codebook={"a": "0", "b": "01"}, data="QA==", bl=2),  # prefix collision
    pk(codebook={"a": "0", "b": "0"}),  # duplicate codes
    pk(codebook={"a": "", "b": "1"}),   # empty code
    pk(codebook={"a": "0", "b": "2"}),  # non binary
    pk(codebook={"a": "0", "b": 1}),    # non string code
    pk(codebook={"ab": "0", "b": "1"}),  # multi-char key
    pk(codebook={"a": "00", "b": "01"}, data="AA==", bl=2),  # unknown path 1x? bits "00" ok; see below
    pk(codebook={"a": "0", "b": "10"}, data="gA==", bl=1),  # unfinished final code
    pk(codebook={"a": "00", "b": "01"}, data="QA==", bl=2) if False else pk(codebook={"a": "00", "b": "01"}, data="gA==", bl=1),
    pk(codebook={"a": "00", "b": "01"}, data="wA==", bl=2),  # path "11" unknown
])
def test_huffman_decode_rejects(packet):
    if packet == pk(codebook={"a": "00", "b": "01"}, data="AA==", bl=2):
        pytest.skip("valid packet")
    with pytest.raises(ValueError):
        huffman_decode(packet)


def test_huffman_decode_non_string():
    for bad in (None, 5, b"{}"):
        with pytest.raises(ValueError):
            huffman_decode(bad)


def test_huffman_encode_non_string():
    with pytest.raises(ValueError):
        huffman_encode(5)


# ---------- R3 ----------

def cnt(s):
    return len(s)


def test_shorten_basic():
    r = shorten_prompt("Use Python in order to parse JSON.", cnt)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == r["candidate"]
    assert set(r) == {"prompt", "candidate", "original_tokens",
                      "candidate_tokens", "saved_tokens"}
    assert r["saved_tokens"] == 9


def test_shorten_all_replacements():
    p = "A in order to b due to the fact that c for the purpose of d"
    assert shorten_prompt(p, cnt)["candidate"] == "A to b because c for d"


def test_shorten_case_and_boundary():
    assert shorten_prompt("IN ORDER TO go", cnt)["candidate"] == "IN ORDER TO go"
    assert shorten_prompt("in order today", cnt)["candidate"] == "in order today"


def test_shorten_whitespace_numbers_preserved():
    p = "Step 1:  in order to\n\n  do 42 things\t."
    assert shorten_prompt(p, cnt)["candidate"] == "Step 1:  to\n\n  do 42 things\t."


def test_shorten_inline_code_protected():
    p = "`in order to` and in order to"
    assert shorten_prompt(p, cnt)["candidate"] == "`in order to` and to"
    p = "``a ` in order to`` in order to"
    assert shorten_prompt(p, cnt)["candidate"] == "``a ` in order to`` to"


def test_shorten_unmatched_inline_backtick_protects_rest():
    p = "in order to `x in order to"
    assert shorten_prompt(p, cnt)["candidate"] == "to `x in order to"


def test_shorten_fenced_code_protected():
    p = "in order to\n```\nin order to\n```\nin order to"
    assert shorten_prompt(p, cnt)["candidate"] == "to\n```\nin order to\n```\nto"
    p = "~~~py\nin order to\n~~~\nin order to"
    assert shorten_prompt(p, cnt)["candidate"] == "~~~py\nin order to\n~~~\nto"
    # longer fence not closed by shorter run
    p = "````\n```\nin order to\n````\nin order to"
    assert shorten_prompt(p, cnt)["candidate"] == "````\n```\nin order to\n````\nto"
    # indent up to 3 spaces
    p = "   ```\nin order to\n   ```  \nin order to"
    assert shorten_prompt(p, cnt)["candidate"] == "   ```\nin order to\n   ```  \nto"


def test_shorten_unclosed_fence_protects_to_end():
    p = "in order to\n```\nin order to\nmore in order to"
    assert shorten_prompt(p, cnt)["candidate"] == "to\n```\nin order to\nmore in order to"


def test_shorten_caller_protected_including_overlap():
    p = "in order to and in order to"
    r = shorten_prompt(p, cnt, protected=("in order to",))
    assert r["candidate"] == p
    # partial overlap with protected text blocks replacement
    p = "in order to x"
    assert shorten_prompt(p, cnt, protected=("order",))["candidate"] == p
    # overlapping protected matches
    p = "aaa in order to"
    assert shorten_prompt(p, cnt, protected=("aa",))["candidate"] == "aaa to"
    p = "xx in order to xx"
    assert shorten_prompt(p, cnt, protected=("to xx", "x i"))["candidate"] == "xx in order to xx"


def test_shorten_matches_against_original_no_cascade():
    p = "for the purpose of in order to"
    assert shorten_prompt(p, cnt)["candidate"] == "for to"


def test_shorten_no_replacements_tie_returns_original():
    log = []
    r = shorten_prompt("nothing here", make_counter(log=log))
    assert r["candidate"] == "nothing here" and r["prompt"] == "nothing here"
    assert r["saved_tokens"] == 0
    assert log == ["nothing here", "nothing here"]


def test_shorten_expansion_keeps_original_but_reports_candidate():
    r = shorten_prompt("in order to go", lambda s: 1 if s.startswith("in") else 5)
    assert r["candidate"] == "to go"
    assert r["prompt"] == "in order to go"
    assert r["saved_tokens"] == 0
    assert r["original_tokens"] == 1 and r["candidate_tokens"] == 5


@pytest.mark.parametrize("kwargs", [
    {"prompt": 5},
    {"prompt": "a", "protected": ["a"]},
    {"prompt": "a", "protected": "a"},
    {"prompt": "a", "protected": (1,)},
    {"prompt": "a", "protected": ("",)},
])
def test_shorten_invalid_args(kwargs):
    with pytest.raises(ValueError):
        shorten_prompt(kwargs["prompt"], cnt, **({"protected": kwargs["protected"]} if "protected" in kwargs else {}))


def test_shorten_counter_validation_and_propagation():
    with pytest.raises(ValueError):
        shorten_prompt("a", lambda s: True)

    def boom(s):
        raise KeyError("k")
    with pytest.raises(KeyError):
        shorten_prompt("a", boom)
    with pytest.raises(TypeError):
        shorten_prompt("a", None)
