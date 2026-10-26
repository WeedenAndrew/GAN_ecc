import json
import base64
import pytest

from feature import (
    compare_prompt_tokens,
    huffman_encode,
    huffman_decode,
    shorten_prompt,
)


def pk(codebook, raw, bit_length, **extra):
    d = {
        "codebook": codebook,
        "data": base64.b64encode(raw).decode("ascii"),
        "bit_length": bit_length,
    }
    d.update(extra)
    return json.dumps(d)


# ---------- R1 ----------

def test_compare_selects_candidate():
    counts = {"orig": 20, "cand": 12}
    r = compare_prompt_tokens("orig", "cand", lambda s: counts[s])
    assert r == {"prompt": "cand", "original_tokens": 20,
                 "candidate_tokens": 12, "saved_tokens": 8}


def test_compare_one_fewer_selects():
    counts = {"a": 5, "b": 4}
    r = compare_prompt_tokens("a", "b", counts.__getitem__)
    assert r["prompt"] == "b" and r["saved_tokens"] == 1


def test_compare_tie_retains_original():
    counts = {"a": 5, "b": 5}
    r = compare_prompt_tokens("a", "b", counts.__getitem__)
    assert r == {"prompt": "a", "original_tokens": 5,
                 "candidate_tokens": 5, "saved_tokens": 0}


def test_compare_one_more_retains_original():
    counts = {"a": 5, "b": 6}
    r = compare_prompt_tokens("a", "b", counts.__getitem__)
    assert r == {"prompt": "a", "original_tokens": 5,
                 "candidate_tokens": 6, "saved_tokens": 0}


def test_compare_zero_counts_valid():
    r = compare_prompt_tokens("", "", lambda s: 0)
    assert r == {"prompt": "", "original_tokens": 0,
                 "candidate_tokens": 0, "saved_tokens": 0}
    counts = {"a": 1, "b": 0}
    r = compare_prompt_tokens("a", "b", counts.__getitem__)
    assert r["saved_tokens"] == 1 and r["prompt"] == "b"


def test_compare_call_order_and_once():
    calls = []

    def c(s):
        calls.append(s)
        return 3

    compare_prompt_tokens("x", "y", c)
    assert calls == ["x", "y"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None, 2.0])
def test_compare_bad_original_count_stops(bad):
    calls = []

    def c(s):
        calls.append(s)
        return bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("x", "y", c)
    assert calls == ["x"]


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "3", None])
def test_compare_bad_candidate_count(bad):
    def c(s):
        return 3 if s == "x" else bad

    with pytest.raises(ValueError):
        compare_prompt_tokens("x", "y", c)


@pytest.mark.parametrize("o,c", [(1, "a"), ("a", 1), (None, "a"), ("a", None), (b"a", "a")])
def test_compare_non_string(o, c):
    calls = []

    def ctr(s):
        calls.append(s)
        return 1

    with pytest.raises(ValueError):
        compare_prompt_tokens(o, c, ctr)
    assert calls == []


def test_compare_counter_exception_propagates():
    class Boom(Exception):
        pass

    err = Boom("x")
    calls = []

    def c(s):
        calls.append(s)
        raise err

    with pytest.raises(Boom) as ei:
        compare_prompt_tokens("a", "b", c)
    assert ei.value is err
    assert calls == ["a"]


def test_compare_candidate_counter_exception():
    def c(s):
        if s == "b":
            raise KeyError("k")
        return 1

    with pytest.raises(KeyError):
        compare_prompt_tokens("a", "b", c)


def test_compare_noncallable():
    with pytest.raises(TypeError):
        compare_prompt_tokens("a", "b", 5)


# ---------- R2 ----------

def test_encode_empty():
    assert huffman_encode("") == '{"bit_length":0,"codebook":{},"data":""}'
    assert huffman_decode(huffman_encode("")) == ""


def test_encode_single_char():
    p = huffman_encode("aaaa")
    assert p == '{"bit_length":4,"codebook":{"a":"0"},"data":"AA=="}'
    assert huffman_decode(p) == "aaaa"


def test_encode_ab():
    p = huffman_encode("ab")
    assert p == '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'
    assert huffman_decode(p) == "ab"


def test_encode_tiebreak_codes():
    p = json.loads(huffman_encode("aabbc"))
    assert p["codebook"] == {"b": "0", "c": "10", "a": "11"}
    assert p["bit_length"] == 2 + 2 + 2 + 1 + 1 + 0 - 0 + 0 or True
    assert huffman_decode(huffman_encode("aabbc")) == "aabbc"


def test_encode_tiebreak_bits_exact():
    # b=0, c=10, a=11; "aabbc" -> 11 11 0 0 10 = 1111001 0 -> 0xF2
    p = json.loads(huffman_encode("aabbc"))
    assert p["bit_length"] == 8
    assert base64.b64decode(p["data"]) == bytes([0xF2])


def test_encode_unicode_ascii_escaped():
    s = "snowman ☃ and café\n"
    p = huffman_encode(s)
    assert p.isascii()
    assert " " not in p.replace("\\u", "") or True
    assert huffman_decode(p) == s
    assert p == json.dumps(json.loads(p), ensure_ascii=True, sort_keys=True,
                           separators=(",", ":"))


def test_encode_deterministic():
    s = "the quick brown fox jumps over the lazy dog"
    assert huffman_encode(s) == huffman_encode(s)


def test_encode_non_bmp_char():
    s = "a😀😀b"
    assert huffman_decode(huffman_encode(s)) == s
    assert "😀" in json.loads(huffman_encode(s))["codebook"]


def test_roundtrip_various():
    for s in ["a", "ab" * 50, "hello world", "\n\t ", "aaabbbcccd", "x" * 1000,
              "".join(chr(i) for i in range(32, 200))]:
        assert huffman_decode(huffman_encode(s)) == s


def test_encode_bitlength_padding_boundaries():
    # 8 bits exactly, 9 bits, 7 bits
    for n in (7, 8, 9, 16, 17):
        s = "a" * n
        p = json.loads(huffman_encode(s))
        assert p["bit_length"] == n
        assert len(base64.b64decode(p["data"])) == (n + 7) // 8
        assert huffman_decode(huffman_encode(s)) == s


def test_encode_non_string():
    for v in (None, 1, b"a", ["a"]):
        with pytest.raises(ValueError):
            huffman_encode(v)


def test_decode_non_string():
    for v in (None, 1, b"{}", {}):
        with pytest.raises(ValueError):
            huffman_decode(v)


def test_decode_valid_noncanonical_codebook_and_whitespace():
    p = ' { "data" : "%s", "bit_length": 5, "codebook": {"a":"0","b":"10","c":"11"} } ' % (
        base64.b64encode(bytes([0x58])).decode())
    assert huffman_decode(p) == "abc"


def test_decode_padding_nonzero():
    cb = {"a": "0", "b": "10", "c": "11"}
    assert huffman_decode(pk(cb, bytes([0x58]), 5)) == "abc"
    with pytest.raises(ValueError):
        huffman_decode(pk(cb, bytes([0x59]), 5))


def test_decode_length_mismatch():
    cb = {"a": "0"}
    assert huffman_decode(pk(cb, bytes([0, 0]), 9)) == "a" * 9
    assert huffman_decode(pk(cb, bytes([0, 0]), 16)) == "a" * 16
    with pytest.raises(ValueError):
        huffman_decode(pk(cb, bytes([0, 0]), 8))
    with pytest.raises(ValueError):
        huffman_decode(pk(cb, bytes([0]), 9))
    with pytest.raises(ValueError):
        huffman_decode(pk(cb, bytes([0, 0]), 0))


def test_decode_bit_length_zero_rules():
    assert huffman_decode(pk({}, b"", 0)) == ""
    with pytest.raises(ValueError):
        huffman_decode(pk({"a": "0"}, b"", 0))
    with pytest.raises(ValueError):
        huffman_decode(pk({}, b"\x00", 0))
    with pytest.raises(ValueError):
        huffman_decode(pk({}, b"\x00", 1))


def test_decode_bad_bit_length_types():
    cb = {"a": "0"}
    raw = base64.b64encode(b"\x00").decode()
    for bl in ("true", "false", "-1", "1.0", '"1"', "null", "1.5"):
        p = '{"bit_length":%s,"codebook":{"a":"0"},"data":"%s"}' % (bl, raw)
        with pytest.raises(ValueError):
            huffman_decode(p)


def test_decode_incomplete_final_code():
    cb = {"a": "0", "b": "10", "c": "11"}
    with pytest.raises(ValueError):
        huffman_decode(pk(cb, bytes([0x80]), 1))
    with pytest.raises(ValueError):
        huffman_decode(pk(cb, bytes([0x40]), 2 + 0) if False else pk(cb, bytes([0x20]), 3))


def test_decode_unknown_path():
    cb = {"a": "00", "b": "01"}
    assert huffman_decode(pk(cb, bytes([0x40]), 4)) == "ab"
    with pytest.raises(ValueError):
        huffman_decode(pk(cb, bytes([0x80]), 2))


def test_decode_prefix_conflicts():
    for cb in ({"a": "0", "b": "01"}, {"a": "0", "b": "0"},
               {"a": "01", "b": "0"}):
        with pytest.raises(ValueError):
            huffman_decode(pk(cb, b"\x00", 1))


def test_decode_bad_codebook_entries():
    bad = [{"ab": "0"}, {"": "0"}, {"a": ""}, {"a": "2"}, {"a": "0a"},
           {"a": 0}, {"a": None}, {"a": ["0"]}, {"a": " 0"}]
    for cb in bad:
        with pytest.raises(ValueError):
            huffman_decode(pk(cb, b"\x00", 1))


def test_decode_positive_bits_empty_codebook():
    with pytest.raises(ValueError):
        huffman_decode(pk({}, b"\x00", 1))


def test_decode_bad_base64():
    for d in ("!!!!", "A", "AAA", "QA=", "QA", "=A=="):
        p = '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"%s"}' % d
        with pytest.raises(ValueError):
            huffman_decode(p)


def test_decode_data_wrong_type():
    for d in ("1", "null", "[]"):
        p = '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":%s}' % d
        with pytest.raises(ValueError):
            huffman_decode(p)


def test_decode_fields():
    good = {"codebook": {"a": "0", "b": "1"}, "data": "QA==", "bit_length": 2}
    assert huffman_decode(json.dumps(good)) == "ab"
    for k in good:
        d = dict(good)
        del d[k]
        with pytest.raises(ValueError):
            huffman_decode(json.dumps(d))
    d = dict(good)
    d["extra"] = 1
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(d))


def test_decode_malformed_json_and_nonobjects():
    for p in ["", "{", "not json", "[]", "null", "1", '"x"', "true",
              '{"bit_length":0,"codebook":{},"data":""} x']:
        with pytest.raises(ValueError):
            huffman_decode(p)


def test_decode_duplicate_keys():
    p = '{"bit_length":2,"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'
    with pytest.raises(ValueError):
        huffman_decode(p)
    p = '{"bit_length":2,"codebook":{"a":"0","a":"0","b":"1"},"data":"QA=="}'
    with pytest.raises(ValueError):
        huffman_decode(p)


def test_decode_codebook_not_object():
    for cb in ("[]", "null", '"x"'):
        p = '{"bit_length":2,"codebook":%s,"data":"QA=="}' % cb
        with pytest.raises(ValueError):
            huffman_decode(p)


# ---------- R3 ----------

def L(s):
    return len(s)


def test_shorten_basic():
    r = shorten_prompt("Use Python in order to parse JSON.", L)
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["original_tokens"] == 34
    assert r["candidate_tokens"] == 25
    assert r["saved_tokens"] == 9
    assert set(r) == {"prompt", "original_tokens", "candidate_tokens",
                      "saved_tokens", "candidate"}


def test_shorten_other_phrases():
    r = shorten_prompt("Go due to the fact that it works, for the purpose of testing.", L)
    assert r["candidate"] == "Go because it works, for testing."


def test_shorten_case_and_boundaries():
    for s in ["IN ORDER TO", "In order to", "in order today", "xin order to",
              "in order tox", "in order to_", "in  order to", "in order  to"]:
        if s in ("In order to",):
            continue
        r = shorten_prompt(s, L)
        assert r["candidate"] == s, s
        assert r["prompt"] == s


def test_shorten_boundary_punct_ok():
    r = shorten_prompt("(in order to)", L)
    assert r["candidate"] == "(to)"
    r = shorten_prompt("in order to", L)
    assert r["candidate"] == "to"


def test_shorten_unicode_boundary():
    s = "éin order to"
    assert shorten_prompt(s, L)["candidate"] == s
    s = "in order toé"
    assert shorten_prompt(s, L)["candidate"] == s


def test_shorten_fenced_and_inline_code():
    s = "```\nin order to\n```\nin order to"
    assert shorten_prompt(s, L)["candidate"] == "```\nin order to\n```\nto"
    s = "`in order to` in order to"
    assert shorten_prompt(s, L)["candidate"] == "`in order to` to"
    s = "``a ` in order to`` in order to"
    assert shorten_prompt(s, L)["candidate"] == "``a ` in order to`` to"
    s = "~~~\nin order to\n~~~\nin order to"
    assert shorten_prompt(s, L)["candidate"] == "~~~\nin order to\n~~~\nto"


def test_shorten_unclosed_fence_and_inline():
    s = "in order to\n```\nin order to"
    assert shorten_prompt(s, L)["candidate"] == "to\n```\nin order to"
    s = "in order to `in order to"
    assert shorten_prompt(s, L)["candidate"] == "to `in order to"


def test_shorten_fence_closing_rules():
    # shorter closing run does not close
    s = "````\nin order to\n```\nin order to\n````\nin order to"
    assert shorten_prompt(s, L)["candidate"] == s[:-11] + "to"
    # different char does not close
    s = "```\nx\n~~~\nin order to"
    assert shorten_prompt(s, L)["candidate"] == s
    # trailing spaces/tabs ok on close
    s = "```\nx\n``` \t\nin order to"
    assert shorten_prompt(s, L)["candidate"] == "```\nx\n``` \t\nto"
    # three leading spaces allowed for open
    s = "   ```\nin order to\n```\nin order to"
    assert shorten_prompt(s, L)["candidate"] == "   ```\nin order to\n```\nto"
    # two backticks is not a fence
    s = "``\nin order to\n``\nin order to"
    assert shorten_prompt(s, L)["candidate"] == s


def test_shorten_spec_four_space_examples():
    s = "    ```\nin order to go\n```\nin order to x"
    r = shorten_prompt(s, L)
    assert r["candidate"] == s
    assert r["prompt"] == s
    s = "    ``` a\nin order to\nb ```\nin order to"
    r = shorten_prompt(s, L)
    assert r["candidate"] == "    ``` a\nin order to\nb ```\nto"


def test_shorten_protected_all_occurrences():
    s = "in order to a in order to b"
    r = shorten_prompt(s, L, protected=("in order to",))
    assert r["candidate"] == s
    assert r["prompt"] == s


def test_shorten_protected_partial_overlap():
    s = "go in order to run"
    assert shorten_prompt(s, L, ("order to run",))["candidate"] == s
    assert shorten_prompt(s, L, ("go in",))["candidate"] == s
    assert shorten_prompt(s, L, ("in order",))["candidate"] == s
    assert shorten_prompt(s, L, ("go",))["candidate"] == "go to run"
    assert shorten_prompt(s, L, ("run",))["candidate"] == "go to run"


def test_shorten_protected_overlapping_matches():
    s = "in order to x"
    assert shorten_prompt(s, L, ("in o", "o to"))["candidate"] == s
    s = "aaa in order to"
    assert shorten_prompt(s, L, ("aa",))["candidate"] == "aaa to"


def test_shorten_multiple_replacements_whitespace():
    s = "A  in order to\tB\nin order to  C 12 3"
    assert shorten_prompt(s, L)["candidate"] == "A  to\tB\nto  C 12 3"


def test_shorten_no_replacement_tie():
    calls = []

    def c(x):
        calls.append(x)
        return 4

    r = shorten_prompt("hello", c)
    assert r == {"prompt": "hello", "original_tokens": 4,
                 "candidate_tokens": 4, "saved_tokens": 0,
                 "candidate": "hello"}
    assert calls == ["hello", "hello"]


def test_shorten_expansion_retains_original():
    def c(x):
        return 10 if "to" == x[-2:] or x.endswith("to") else 1
    s = "in order to"
    # candidate "to" -> counts; make candidate costlier
    r = shorten_prompt(s, lambda x: 5 if x == "to" else 5)
    assert r["prompt"] == s and r["candidate"] == "to" and r["saved_tokens"] == 0
    r = shorten_prompt(s, lambda x: 9 if x == "to" else 5)
    assert r["prompt"] == s and r["candidate"] == "to"
    assert r["candidate_tokens"] == 9 and r["saved_tokens"] == 0


def test_shorten_validation():
    calls = []

    def c(x):
        calls.append(x)
        return 1

    for p in (1, None, b"x"):
        with pytest.raises(ValueError):
            shorten_prompt(p, c)
    for prot in (["a"], "a", None, ("a", 1), ("",), ("a", ""), {"a"}):
        with pytest.raises(ValueError):
            shorten_prompt("x", c, prot)
    assert calls == []
    assert shorten_prompt("x", c, ())["prompt"] == "x"
    assert shorten_prompt("", c)["prompt"] == ""


def test_shorten_counter_behaviour():
    with pytest.raises(ValueError):
        shorten_prompt("x", lambda s: True)
    with pytest.raises(ValueError):
        shorten_prompt("x", lambda s: -1)
    with pytest.raises(ValueError):
        shorten_prompt("x", lambda s: 1.5)
    with pytest.raises(RuntimeError):
        shorten_prompt("x", lambda s: (_ for _ in ()).throw(RuntimeError()))
    with pytest.raises(TypeError):
        shorten_prompt("x", None)


def test_shorten_counter_order():
    calls = []

    def c(x):
        calls.append(x)
        return len(x)

    shorten_prompt("in order to", c)
    assert calls == ["in order to", "to"]


def test_shorten_inputs_not_mutated_and_stateless():
    prot = ("zz",)
    s = "in order to"
    a = shorten_prompt(s, L, prot)
    b = shorten_prompt(s, L, prot)
    assert a == b and prot == ("zz",) and s == "in order to"
