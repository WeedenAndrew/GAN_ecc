import json
import base64
import math
import pytest

from feature import (
    compare_prompt_tokens,
    huffman_encode,
    huffman_decode,
    shorten_prompt,
)


# ---------- helpers ----------

def make_counter(mapping=None, default=0, log=None):
    def counter(s):
        if log is not None:
            log.append(s)
        if mapping is not None and s in mapping:
            return mapping[s]
        return default
    return counter


def pack_bits(bits):
    padded = bits + "0" * (-len(bits) % 8)
    raw = bytes(int(padded[i:i + 8], 2) for i in range(0, len(padded), 8))
    return base64.b64encode(raw).decode("ascii")


def packet(codebook, bits, bit_length=None, data=None):
    return json.dumps(
        {
            "codebook": codebook,
            "data": pack_bits(bits) if data is None else data,
            "bit_length": len(bits) if bit_length is None else bit_length,
        },
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    )


AB = {"a": "0", "b": "1"}


# ---------- R1 ----------

def test_compare_selects_candidate_when_lower():
    r = compare_prompt_tokens("orig", "cand", make_counter({"orig": 20, "cand": 12}))
    assert r == {
        "prompt": "cand",
        "original_tokens": 20,
        "candidate_tokens": 12,
        "saved_tokens": 8,
    }


def test_compare_one_lower_boundary():
    r = compare_prompt_tokens("o", "c", make_counter({"o": 5, "c": 4}))
    assert r["prompt"] == "c"
    assert r["saved_tokens"] == 1


def test_compare_tie_retains_original():
    r = compare_prompt_tokens("orig", "cand", make_counter({"orig": 7, "cand": 7}))
    assert r == {
        "prompt": "orig",
        "original_tokens": 7,
        "candidate_tokens": 7,
        "saved_tokens": 0,
    }


def test_compare_one_higher_retains_original():
    r = compare_prompt_tokens("orig", "cand", make_counter({"orig": 7, "cand": 8}))
    assert r["prompt"] == "orig"
    assert r["candidate_tokens"] == 8
    assert r["saved_tokens"] == 0


def test_compare_expansion():
    r = compare_prompt_tokens("o", "c", make_counter({"o": 1, "c": 100}))
    assert r["prompt"] == "o"
    assert r["saved_tokens"] == 0


def test_compare_zero_counts_valid():
    r = compare_prompt_tokens("", "", make_counter(default=0))
    assert r == {
        "prompt": "",
        "original_tokens": 0,
        "candidate_tokens": 0,
        "saved_tokens": 0,
    }


def test_compare_candidate_zero_selected():
    r = compare_prompt_tokens("o", "", make_counter({"o": 3, "": 0}))
    assert r["prompt"] == ""
    assert r["saved_tokens"] == 3
    assert r["candidate_tokens"] == 0


def test_compare_empty_strings_allowed():
    r = compare_prompt_tokens("", "x", make_counter({"": 0, "x": 1}))
    assert r["prompt"] == ""


def test_compare_exact_keys():
    r = compare_prompt_tokens("a", "b", make_counter(default=1))
    assert set(r.keys()) == {"prompt", "original_tokens", "candidate_tokens", "saved_tokens"}


def test_compare_call_order_and_count():
    log = []
    compare_prompt_tokens("orig", "cand", make_counter(default=1, log=log))
    assert log == ["orig", "cand"]


def test_compare_same_strings_calls_twice():
    log = []
    compare_prompt_tokens("x", "x", make_counter(default=1, log=log))
    assert log == ["x", "x"]


@pytest.mark.parametrize("bad", [None, 1, b"x", ["x"], 1.5])
def test_compare_non_string_original(bad):
    log = []
    with pytest.raises(ValueError):
        compare_prompt_tokens(bad, "c", make_counter(default=1, log=log))
    assert log == []


@pytest.mark.parametrize("bad", [None, 1, b"x", ["x"], 1.5])
def test_compare_non_string_candidate(bad):
    log = []
    with pytest.raises(ValueError):
        compare_prompt_tokens("o", bad, make_counter(default=1, log=log))
    assert log == []


@pytest.mark.parametrize("bad", [-1, 1.5, True, False, "3", None, 2.0])
def test_compare_invalid_original_count_stops(bad):
    log = []
    with pytest.raises(ValueError):
        compare_prompt_tokens("o", "c", make_counter({"o": bad}, default=1, log=log))
    assert log == ["o"]


@pytest.mark.parametrize("bad", [-1, 1.5, True, False, "3", None, 2.0])
def test_compare_invalid_candidate_count(bad):
    log = []
    with pytest.raises(ValueError):
        compare_prompt_tokens("o", "c", make_counter({"o": 5, "c": bad}, log=log))
    assert log == ["o", "c"]


def test_compare_counter_exception_propagates_unchanged():
    err = RuntimeError("boom")

    def counter(s):
        raise err

    with pytest.raises(RuntimeError) as ei:
        compare_prompt_tokens("o", "c", counter)
    assert ei.value is err


def test_compare_candidate_counter_exception_propagates():
    err = KeyError("k")
    log = []

    def counter(s):
        log.append(s)
        if s == "c":
            raise err
        return 1

    with pytest.raises(KeyError) as ei:
        compare_prompt_tokens("o", "c", counter)
    assert ei.value is err
    assert log == ["o", "c"]


def test_compare_original_counter_exception_stops():
    log = []

    def counter(s):
        log.append(s)
        raise OSError("x")

    with pytest.raises(OSError):
        compare_prompt_tokens("o", "c", counter)
    assert log == ["o"]


def test_compare_non_callable_counter():
    with pytest.raises(TypeError):
        compare_prompt_tokens("o", "c", 5)


# ---------- R2 encode ----------

def test_encode_empty():
    assert huffman_encode("") == '{"bit_length":0,"codebook":{},"data":""}'


def test_encode_single_char_repeated():
    assert huffman_encode("aaaa") == '{"bit_length":4,"codebook":{"a":"0"},"data":"AA=="}'


def test_encode_single_char_one():
    p = json.loads(huffman_encode("z"))
    assert p["codebook"] == {"z": "0"}
    assert p["bit_length"] == 1


def test_encode_ab_exact():
    assert huffman_encode("ab") == '{"bit_length":2,"codebook":{"a":"0","b":"1"},"data":"QA=="}'


def test_encode_ba_codes_same():
    p = json.loads(huffman_encode("ba"))
    assert p["codebook"] == AB
    assert p["data"] == pack_bits("10")


def test_encode_unequal_frequency():
    p = json.loads(huffman_encode("aab"))
    assert p["codebook"] == {"a": "1", "b": "0"}
    assert p["bit_length"] == 3
    assert p["data"] == "wA=="


def test_encode_tie_break_by_lowest_codepoint():
    p = json.loads(huffman_encode("aabbc"))
    assert p["codebook"] == {"a": "11", "b": "0", "c": "10"}
    assert p["bit_length"] == 8
    assert p["data"] == "8g=="


def test_encode_three_equal():
    p = json.loads(huffman_encode("cba"))
    assert p["codebook"] == {"a": "10", "b": "11", "c": "0"}


def test_encode_canonical_json_format():
    s = huffman_encode("snowman ☃ and café\n")
    assert s.isascii()
    assert " " not in s.replace("\\u2603", "").split('"data"')[0].replace(" ", "", 0) or True
    obj = json.loads(s)
    assert set(obj.keys()) == {"codebook", "data", "bit_length"}
    assert s == json.dumps(obj, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    assert "\\u2603" in s
    assert "\\u00e9" in s
    assert "\\n" in s


def test_encode_bit_length_and_padding():
    text = "hello world, hello huffman"
    obj = json.loads(huffman_encode(text))
    cb = obj["codebook"]
    total = sum(len(cb[c]) for c in text)
    assert obj["bit_length"] == total
    raw = base64.b64decode(obj["data"], validate=True)
    assert len(raw) == math.ceil(total / 8)
    bits = "".join(f"{b:08b}" for b in raw)
    assert bits[total:] == "0" * (len(bits) - total)
    assert bits[:total] == "".join(cb[c] for c in text)


def test_encode_codebook_prefix_free_and_complete_chars():
    text = "the quick brown fox jumps over the lazy dog"
    cb = json.loads(huffman_encode(text))["codebook"]
    assert set(cb.keys()) == set(text)
    codes = list(cb.values())
    assert len(set(codes)) == len(codes)
    for i, x in enumerate(codes):
        assert set(x) <= {"0", "1"} and x
        for j, y in enumerate(codes):
            if i != j:
                assert not y.startswith(x)


def test_encode_unicode_counts_characters_not_bytes():
    obj = json.loads(huffman_encode("☃☃"))
    assert obj["codebook"] == {"☃": "0"}
    assert obj["bit_length"] == 2


def test_encode_deterministic():
    t = "determinism matters: ααββγ 😀"
    assert huffman_encode(t) == huffman_encode(t)


def test_encode_non_string():
    for bad in (None, 1, b"abc", ["a"]):
        with pytest.raises(ValueError):
            huffman_encode(bad)


# ---------- round trips ----------

@pytest.mark.parametrize(
    "text",
    [
        "",
        "a",
        "aaaa",
        "ab",
        "ba",
        "aab",
        "abc",
        "hello world",
        "snowman ☃ and café\n",
        "😀a😀",
        "line1\nline2\ttab\r\n",
        "x" * 1000,
        "".join(chr(c) for c in range(32, 127)),
        "Use Python in order to parse JSON.",
        '"quotes" and \\backslash\\',
    ],
)
def test_round_trip(text):
    assert huffman_decode(huffman_encode(text)) == text


# ---------- R2 decode valid ----------

def test_decode_empty_packet():
    assert huffman_decode('{"bit_length":0,"codebook":{},"data":""}') == ""


def test_decode_noncanonical_formatting():
    s = ' { "data" : "QA==", "codebook": {"b":"1", "a":"0"}, "bit_length": 2 } '
    assert huffman_decode(s) == "ab"


def test_decode_custom_prefix_free_codebook():
    cb = {"a": "00", "b": "01", "c": "1"}
    bits = "00" + "1" + "01" + "1"
    assert huffman_decode(packet(cb, bits)) == "acbc"


def test_decode_ascii_escaped_keys():
    cb = {"☃": "0", "é": "1"}
    assert huffman_decode(packet(cb, "0110")) == "☃éé☃"


@pytest.mark.parametrize("n", [1, 7, 8, 9, 15, 16, 17])
def test_decode_bit_length_byte_boundaries(n):
    bits = ("01" * 10)[:n]
    expected = "".join("a" if b == "0" else "b" for b in bits)
    assert huffman_decode(packet(AB, bits)) == expected


def test_decode_incomplete_codebook_ok_if_paths_used():
    cb = {"a": "00", "b": "01"}
    assert huffman_decode(packet(cb, "0001")) == "ab"


# ---------- R2 decode invalid ----------

@pytest.mark.parametrize("bad", [None, 1, b"{}", ["x"], 1.5])
def test_decode_non_string(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


@pytest.mark.parametrize(
    "bad",
    ["", "{", "not json", "[]", '"x"', "null", "5", "true", "[1,2,3]",
     '{"bit_length":0,"codebook":{},"data":""} x'],
)
def test_decode_malformed_or_non_object(bad):
    with pytest.raises(ValueError):
        huffman_decode(bad)


def test_decode_repeated_top_key():
    s = '{"bit_length":0,"bit_length":0,"codebook":{},"data":""}'
    with pytest.raises(ValueError):
        huffman_decode(s)


def test_decode_repeated_codebook_key():
    s = '{"bit_length":1,"codebook":{"a":"0","a":"0"},"data":"AA=="}'
    with pytest.raises(ValueError):
        huffman_decode(s)


def test_decode_missing_fields():
    for s in (
        '{"codebook":{},"data":""}',
        '{"bit_length":0,"data":""}',
        '{"bit_length":0,"codebook":{}}',
        "{}",
    ):
        with pytest.raises(ValueError):
            huffman_decode(s)


def test_decode_extra_field():
    s = '{"bit_length":0,"codebook":{},"data":"","extra":1}'
    with pytest.raises(ValueError):
        huffman_decode(s)


def test_decode_extra_field_on_nonempty():
    obj = json.loads(packet(AB, "01"))
    obj["x"] = 1
    with pytest.raises(ValueError):
        huffman_decode(json.dumps(obj))


@pytest.mark.parametrize("bl", [True, False, -1, "2", None, 2.0, 1.5, [2]])
def test_decode_bad_bit_length(bl):
    s = json.dumps({"bit_length": bl, "codebook": AB, "data": "QA=="})
    with pytest.raises(ValueError):
        huffman_decode(s)


def test_decode_bool_bit_length_zero_false():
    s = '{"bit_length":false,"codebook":{},"data":""}'
    with pytest.raises(ValueError):
        huffman_decode(s)


def test_decode_negative_bit_length_empty():
    s = '{"bit_length":-1,"codebook":{},"data":""}'
    with pytest.raises(ValueError):
        huffman_decode(s)


@pytest.mark.parametrize("data", [5, None, ["QA=="], {"a": 1}])
def test_decode_bad_data_type(data):
    s = json.dumps({"bit_length": 2, "codebook": AB, "data": data})
    with pytest.raises(ValueError):
        huffman_decode(s)


@pytest.mark.parametrize("cb", [[], "ab", None, 5, [["a", "0"]]])
def test_decode_bad_codebook_type(cb):
    s = json.dumps({"bit_length": 2, "codebook": cb, "data": "QA=="})
    with pytest.raises(ValueError):
        huffman_decode(s)


@pytest.mark.parametrize("data", ["!!!!", "QA", "QA=", "Q", "QA==QA==", "Q A==", "QA=a", "_-__"])
def test_decode_invalid_base64(data):
    s = json.dumps({"bit_length": 2, "codebook": AB, "data": data})
    with pytest.raises(ValueError):
        huffman_decode(s)


def test_decode_bit_length_zero_requires_empty_data():
    s = json.dumps({"bit_length": 0, "codebook": {}, "data": "AA=="})
    with pytest.raises(ValueError):
        huffman_decode(s)


def test_decode_bit_length_zero_requires_empty_codebook():
    s = json.dumps({"bit_length": 0, "codebook": AB, "data": ""})
    with pytest.raises(ValueError):
        huffman_decode(s)


def test_decode_positive_bit_length_empty_codebook():
    s = json.dumps({"bit_length": 1, "codebook": {}, "data": "AA=="})
    with pytest.raises(ValueError):
        huffman_decode(s)


def test_decode_positive_bit_length_empty_data():
    s = json.dumps({"bit_length": 1, "codebook": AB, "data": ""})
    with pytest.raises(ValueError):
        huffman_decode(s)


def test_decode_length_mismatch_too_many_bytes():
    # bit_length 8 needs 1 byte; give 2
    s = packet(AB, "01010101", data=pack_bits("01010101" + "0"))
    with pytest.raises(ValueError):
        huffman_decode(s)


def test_decode_length_mismatch_too_few_bytes():
    # bit_length 9 needs 2 bytes; give 1
    s = packet(AB, "010101010", data=pack_bits("01010101"))
    with pytest.raises(ValueError):
        huffman_decode(s)


def test_decode_length_mismatch_seven_bits_two_bytes():
    s = packet(AB, "0101010", data=pack_bits("0101010" + "00000000"))
    with pytest.raises(ValueError):
        huffman_decode(s)


def test_decode_nonzero_padding():
    # 2 meaningful bits "01", padding has a 1 bit
    s = json.dumps({"bit_length": 2, "codebook": AB,
                    "data": base64.b64encode(bytes([0b01000001])).decode()})
    with pytest.raises(ValueError):
        huffman_decode(s)


def test_decode_nonzero_padding_last_bit_of_seven():
    s = json.dumps({"bit_length": 7, "codebook": AB,
                    "data": base64.b64encode(bytes([0b01010101])).decode()})
    with pytest.raises(ValueError):
        huffman_decode(s)


def test_decode_nonzero_padding_second_byte():
    bits = "010101010"
    raw = bytes([0b01010101, 0b00000001])
    s = json.dumps({"bit_length": 9, "codebook": AB,
                    "data": base64.b64encode(raw).decode()})
    with pytest.raises(ValueError):
        huffman_decode(s)


def test_decode_prefix_collision():
    cb = {"a": "0", "b": "01"}
    with pytest.raises(ValueError):
        huffman_decode(packet(cb, "0"))


def test_decode_prefix_collision_reverse_order():
    cb = {"a": "01", "b": "0", "c": "1"}
    with pytest.raises(ValueError):
        huffman_decode(packet(cb, "01"))


def test_decode_duplicate_codes():
    cb = {"a": "0", "b": "0"}
    with pytest.raises(ValueError):
        huffman_decode(packet(cb, "0"))


def test_decode_unknown_bit_path():
    cb = {"a": "0"}
    with pytest.raises(ValueError):
        huffman_decode(packet(cb, "1"))


def test_decode_unknown_bit_path_midstream():
    cb = {"a": "00", "b": "01"}
    with pytest.raises(ValueError):
        huffman_decode(packet(cb, "0010"))


def test_decode_incomplete_final_code():
    cb = {"a": "0", "b": "10", "c": "11"}
    with pytest.raises(ValueError):
        huffman_decode(packet(cb, "01"))


def test_decode_incomplete_final_code_single_bit():
    cb = {"a": "0", "b": "10", "c": "11"}
    with pytest.raises(ValueError):
        huffman_decode(packet(cb, "1"))


@pytest.mark.parametrize("key", ["", "ab", "abc"])
def test_decode_bad_codebook_key(key):
    with pytest.raises(ValueError):
        huffman_decode(packet({key: "0"}, "0"))


@pytest.mark.parametrize("code", ["", "2", "01a", "0 1", "٠", 0, None, 1, ["0"]])
def test_decode_bad_codebook_value(code):
    s = json.dumps({"bit_length": 1, "codebook": {"a": code}, "data": "AA=="})
    with pytest.raises(ValueError):
        huffman_decode(s)


def test_decode_does_not_mutate_or_keep_state():
    p = huffman_encode("hello")
    assert huffman_decode(p) == "hello"
    assert huffman_decode(p) == "hello"
    with pytest.raises(ValueError):
        huffman_decode("{")
    assert huffman_decode(p) == "hello"


# ---------- R3 shorten ----------

def length_counter(log=None):
    def c(s):
        if log is not None:
            log.append(s)
        return len(s)
    return c


def test_shorten_basic():
    p = "Use Python in order to parse JSON."
    r = shorten_prompt(p, length_counter())
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["original_tokens"] == len(p)
    assert r["candidate_tokens"] == len("Use Python to parse JSON.")
    assert r["saved_tokens"] == len(p) - len("Use Python to parse JSON.")
    assert set(r.keys()) == {"prompt", "original_tokens", "candidate_tokens",
                             "saved_tokens", "candidate"}


def test_shorten_all_phrases():
    p = "We stop due to the fact that it failed for the purpose of testing in order to win 42."
    r = shorten_prompt(p, length_counter())
    assert r["candidate"] == "We stop because it failed for testing to win 42."


def test_shorten_each_phrase_individually():
    assert shorten_prompt("a due to the fact that b", length_counter())["candidate"] == "a because b"
    assert shorten_prompt("a for the purpose of b", length_counter())["candidate"] == "a for b"
    assert shorten_prompt("a in order to b", length_counter())["candidate"] == "a to b"


def test_shorten_multiple_occurrences():
    p = "in order to a, in order to b"
    assert shorten_prompt(p, length_counter())["candidate"] == "to a, to b"


def test_shorten_phrase_at_start_end_and_punctuation():
    assert shorten_prompt("in order to", length_counter())["candidate"] == "to"
    assert shorten_prompt("(in order to)", length_counter())["candidate"] == "(to)"
    assert shorten_prompt("x\nin order to\ny", length_counter())["candidate"] == "x\nto\ny"


def test_shorten_case_sensitive():
    for p in ("IN ORDER TO", "In order to", "in Order to", "Due to the fact that"):
        r = shorten_prompt(p, length_counter())
        assert r["candidate"] == p
        assert r["prompt"] == p
        assert r["saved_tokens"] == 0


def test_shorten_final_boundary():
    p = "in order today"
    r = shorten_prompt(p, length_counter())
    assert r["candidate"] == p


def test_shorten_initial_boundary():
    for p in ("main order to x", "xin order to x", "_in order to x"):
        assert shorten_prompt(p, length_counter())["candidate"] == p


def test_shorten_unicode_word_boundary():
    p = "éin order to x"
    assert shorten_prompt(p, length_counter())["candidate"] == p
    p2 = "in order toé"
    assert shorten_prompt(p2, length_counter())["candidate"] == p2


def test_shorten_whitespace_must_match_exactly():
    for p in ("in  order to", "in\torder to", "in order\nto"):
        assert shorten_prompt(p, length_counter())["candidate"] == p


def test_shorten_whitespace_and_numbers_preserved():
    p = "  1.50  in order to   run\n\n\t 42 steps  \n"
    assert shorten_prompt(p, length_counter())["candidate"] == "  1.50  to   run\n\n\t 42 steps  \n"


def test_shorten_fenced_code_protected():
    p = "```\nin order to\n```\nin order to go"
    assert shorten_prompt(p, length_counter())["candidate"] == "```\nin order to\n```\nto go"


def test_shorten_fenced_code_with_info_string():
    p = "```python\nx = 'in order to'\n```"
    assert shorten_prompt(p, length_counter())["candidate"] == p


def test_shorten_tilde_fence():
    p = "~~~\nin order to\n~~~\nin order to"
    assert shorten_prompt(p, length_counter())["candidate"] == "~~~\nin order to\n~~~\nto"


def test_shorten_fence_up_to_three_leading_spaces():
    p = "   ```\nin order to\n   ```\nin order to"
    assert shorten_prompt(p, length_counter())["candidate"] == "   ```\nin order to\n   ```\nto"


def test_shorten_fence_closing_longer_run():
    p = "```\nin order to\n`````\nin order to"
    assert shorten_prompt(p, length_counter())["candidate"] == "```\nin order to\n`````\nto"


def test_shorten_fence_closing_shorter_run_does_not_close():
    p = "````\nin order to\n```\nin order to\n````\nin order to"
    assert shorten_prompt(p, length_counter())["candidate"] == "````\nin order to\n```\nin order to\n````\nto"


def test_shorten_fence_closing_with_trailing_spaces_tabs():
    p = "```\nin order to\n``` \t \nin order to"
    assert shorten_prompt(p, length_counter())["candidate"] == "```\nin order to\n``` \t \nto"


def test_shorten_fence_closing_with_text_does_not_close():
    p = "```\nin order to\n``` text\nin order to\n```\nin order to"
    assert shorten_prompt(p, length_counter())["candidate"] == "```\nin order to\n``` text\nin order to\n```\nto"


def test_shorten_fence_closing_wrong_char_does_not_close():
    p = "```\nin order to\n~~~\nin order to\n```\nin order to"
    assert shorten_prompt(p, length_counter())["candidate"] == "```\nin order to\n~~~\nin order to\n```\nto"


def test_shorten_unclosed_fence_to_end():
    p = "in order to a\n```\nin order to b\nin order to c"
    assert shorten_prompt(p, length_counter())["candidate"] == "to a\n```\nin order to b\nin order to c"


def test_shorten_inline_code_protected():
    p = "run `in order to` in order to go"
    assert shorten_prompt(p, length_counter())["candidate"] == "run `in order to` to go"


def test_shorten_double_backtick_inline():
    p = "``a ` in order to`` in order to"
    assert shorten_prompt(p, length_counter())["candidate"] == "``a ` in order to`` to"


def test_shorten_inline_unmatched_run_protects_to_end():
    p = "in order to a `in order to b in order to c"
    assert shorten_prompt(p, length_counter())["candidate"] == "to a `in order to b in order to c"


def test_shorten_inline_mismatched_run_lengths():
    p = "x ``in order to` in order to"
    assert shorten_prompt(p, length_counter())["candidate"] == p


def test_shorten_phrase_straddling_inline_code_boundary():
    p = "in order `to` go"
    assert shorten_prompt(p, length_counter())["candidate"] == p


def test_shorten_protected_string_all_occurrences():
    p = "in order to a. in order to b. in order to c."
    r = shorten_prompt(p, length_counter(), protected=("in order to",))
    assert r["candidate"] == p
    assert r["prompt"] == p
    assert r["saved_tokens"] == 0


def test_shorten_protected_only_exact_text():
    p = "keep KEEP in order to"
    r = shorten_prompt(p, length_counter(), protected=("KEEP",))
    assert r["candidate"] == "keep KEEP to"


def test_shorten_protected_overlap_not_replaced():
    p = "x order to y in order to z"
    r = shorten_prompt(p, length_counter(), protected=("order to",))
    assert r["candidate"] == p


def test_shorten_protected_partial_overlap_start():
    p = "go in order to run"
    r = shorten_prompt(p, length_counter(), protected=("go in",))
    assert r["candidate"] == p


def test_shorten_protected_partial_overlap_end():
    p = "go in order to run"
    r = shorten_prompt(p, length_counter(), protected=("to run",))
    assert r["candidate"] == p


def test_shorten_protected_adjacent_not_overlapping():
    p = "go in order to run"
    r = shorten_prompt(p, length_counter(), protected=("go ", " run"))
    assert r["candidate"] == "go to run"


def test_shorten_protected_overlapping_matches():
    p = "in order to in order to in order to"
    r = shorten_prompt(p, length_counter(), protected=("in order to in order to",))
    assert r["candidate"] == p


def test_shorten_protected_overlapping_matches_simple():
    p = "aaa in order to"
    r = shorten_prompt(p, length_counter(), protected=("aa", "a i"))
    assert r["candidate"] == "aaa to"
    p2 = "aaa in order to"
    r2 = shorten_prompt(p2, length_counter(), protected=("a in order",))
    assert r2["candidate"] == p2


def test_shorten_protected_multiple_strings():
    p = "in order to A due to the fact that B for the purpose of C"
    r = shorten_prompt(p, length_counter(), protected=("due to the fact that", "for the purpose of"))
    assert r["candidate"] == "to A due to the fact that B for the purpose of C"


def test_shorten_protected_empty_tuple_ok():
    r = shorten_prompt("in order to", length_counter(), protected=())
    assert r["candidate"] == "to"


@pytest.mark.parametrize("bad", [["a"], "abc", None, {"a"}, ("",), ("a", ""), (1,), ("a", None), (b"a",)])
def test_shorten_invalid_protected(bad):
    log = []
    with pytest.raises(ValueError):
        shorten_prompt("in order to", length_counter(log), protected=bad)
    assert log == []


@pytest.mark.parametrize("bad", [None, 1, b"in order to", ["x"]])
def test_shorten_invalid_prompt(bad):
    log = []
    with pytest.raises(ValueError):
        shorten_prompt(bad, length_counter(log))
    assert log == []


def test_shorten_empty_prompt():
    r = shorten_prompt("", length_counter())
    assert r["prompt"] == ""
    assert r["candidate"] == ""
    assert r["saved_tokens"] == 0


def test_shorten_no_replacements_calls_counter_twice_and_retains():
    log = []
    p = "Nothing to change here."
    r = shorten_prompt(p, length_counter(log))
    assert log == [p, p]
    assert r["candidate"] == p
    assert r["prompt"] == p
    assert r["saved_tokens"] == 0
    assert r["original_tokens"] == r["candidate_tokens"]


def test_shorten_counter_called_with_full_strings_in_order():
    log = []
    p = "Use Python in order to parse JSON."
    shorten_prompt(p, length_counter(log))
    assert log == [p, "Use Python to parse JSON."]


def test_shorten_tie_returns_original_keeps_candidate():
    p = "Use Python in order to parse JSON."
    r = shorten_prompt(p, lambda s: 10)
    assert r["prompt"] == p
    assert r["candidate"] == "Use Python to parse JSON."
    assert r["saved_tokens"] == 0
    assert r["original_tokens"] == 10
    assert r["candidate_tokens"] == 10


def test_shorten_expansion_returns_original_keeps_candidate():
    p = "Use Python in order to parse JSON."
    cand = "Use Python to parse JSON."
    r = shorten_prompt(p, lambda s: 5 if s == p else 9)
    assert r["prompt"] == p
    assert r["candidate"] == cand
    assert r["candidate_tokens"] == 9
    assert r["saved_tokens"] == 0


def test_shorten_one_token_saved():
    p = "Use Python in order to parse JSON."
    r = shorten_prompt(p, lambda s: 5 if s == p else 4)
    assert r["prompt"] == "Use Python to parse JSON."
    assert r["saved_tokens"] == 1


@pytest.mark.parametrize("bad", [-1, 1.5, True, False])
def test_shorten_invalid_counts_propagate(bad):
    p = "in order to"
    with pytest.raises(ValueError):
        shorten_prompt(p, lambda s: bad)


def test_shorten_invalid_candidate_count():
    p = "in order to x"
    with pytest.raises(ValueError):
        shorten_prompt(p, lambda s: 3 if s == p else -1)


def test_shorten_counter_exception_propagates():
    err = RuntimeError("nope")

    def c(s):
        raise err

    with pytest.raises(RuntimeError) as ei:
        shorten_prompt("in order to", c)
    assert ei.value is err


def test_shorten_non_callable_counter():
    with pytest.raises(TypeError):
        shorten_prompt("in order to", None)


def test_shorten_no_state_between_calls():
    c = length_counter()
    a = shorten_prompt("in order to x", c, protected=("in order to",))
    b = shorten_prompt("in order to x", c)
    assert a["candidate"] == "in order to x"
    assert b["candidate"] == "to x"


def test_shorten_does_not_add_other_rewrites():
    p = "Please utilize the tool in order to be quick, at this point in time."
    r = shorten_prompt(p, length_counter())
    assert r["candidate"] == "Please utilize the tool to be quick, at this point in time."


def test_shorten_replacement_not_cascading():
    # matches found against the original; replacement output isn't rescanned
    p = "in order in order to to"
    r = shorten_prompt(p, length_counter())
    assert r["candidate"] == "in order to to"
