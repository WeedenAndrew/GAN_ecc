"""Unit tests for ratchet.py: the v1 rules on their own, against real pytest reports."""
from __future__ import annotations

import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ratchet  # noqa: E402

SPEC = Path(__file__).resolve().parent / "specs" / "wordcount" / "spec.md"

TESTS = textwrap.dedent('''
    import pytest
    from feature import count_words

    def test_literal():
        assert count_words("a") == {"a": 2}, "repeated words are counted"

    def test_bare():
        assert count_words("a") == {"a": 2}

    def test_fstring():
        n = count_words("a")["a"]
        assert n == 2, f"count was {n}"

    @pytest.mark.parametrize("v", ["A", "b"])
    def test_param(v):
        assert count_words(v) == {"a": 1}, "counting is case-insensitive"

    class TestK:
        def test_method(self):
            assert count_words("a") == {"a": 2}

    def test_invented():
        from feature import normalise_word
        assert normalise_word("x") == "x"

    def test_raises():
        with pytest.raises(ValueError):
            count_words("a")
''')

IMPL = 'def count_words(text):\n    return {w.lower(): 1 for w in text.split()}\n'


@pytest.fixture(scope="module")
def results(tmp_path_factory):
    d = tmp_path_factory.mktemp("r")
    (d / "tests").mkdir(); (d / "impl").mkdir()
    (d / "tests" / "test_feature.py").write_text(TESTS)
    (d / "impl" / "feature.py").write_text(IMPL)
    # The full environment: on Windows, Python cannot start without SYSTEMROOT
    # (a stripped-down env broke this fixture on Andrew's machine, 2026-10-24).
    p = subprocess.run([sys.executable, "-m", "pytest", "tests", "-q", "--junit-xml=r.xml", "-p", "no:cacheprovider"],
                       cwd=d, env=dict(os.environ, PYTHONPATH=str(d / "impl")), capture_output=True, text=True)
    assert (d / "r.xml").is_file(), f"the inner pytest wrote no report (exit {p.returncode}):\n{p.stdout}{p.stderr}"
    return {o.test_id.split("::")[1]: o for o in ratchet.outcomes(str(d / "r.xml"), str(SPEC))}


def test_kinds(results):
    assert results["test_literal"].kind == "behaviour"
    assert results["test_param[A]"].kind == "pass"
    assert results["test_param[b]"].kind == "behaviour"
    assert results["test_invented"].kind == "contract-tester"
    assert results["test_raises"].exc_type == "Failed"
    assert results["test_method"].unit == "TestK.test_method"
    assert results["test_method"].exc_type == "AssertionError"     # pytest omits the type here


def test_only_hand_written_messages_cross(results):
    fb = {f["name"]: f for f in ratchet.builder_feedback(list(results.values()), TESTS)}
    assert fb["test_literal"]["message"] == "repeated words are counted"
    assert fb["test_bare"]["message"] is None
    assert fb["test_fstring"]["message"] is None          # "count was 1" holds a runtime value
    assert fb["test_raises"]["message"] is None           # pytest's "DID NOT RAISE", not the author's
    assert fb["test_param"]["message"] == "counting is case-insensitive"
    assert "test_param[b]" not in fb                      # the parametrize id never crosses
    assert "test_invented" not in fb                      # a tester fault is not the builder's
    text = repr(fb)
    for leak in ("{'a': 1}", "== {", "where", "Differing", "count was"):
        assert leak not in text


def test_freeze_and_splice():
    before = ratchet.unit_hashes(TESTS)
    new = ratchet.splice(TESTS, "test_invented",
                         'def test_invented():\n    from feature import count_words\n    assert count_words("x") == {"x": 1}, "x"\n')
    after = ratchet.unit_hashes(new)
    assert {u for u in before if before[u] != after[u]} == {"test_invented"}
    assert ratchet.check_freeze({u: h for u, h in before.items() if u != "test_invented"}, new) == []
    assert ratchet.check_freeze(before, new) == ["test_invented"]


@pytest.mark.parametrize("bad", [
    "def test_other():\n    pass\n",                            # wrong name
    "def test_invented():\n    pass\ndef test_x():\n    pass\n", # two functions
    "import os\ndef test_invented():\n    pass\n",              # top-level statement
])
def test_splice_refuses(bad):
    with pytest.raises(ValueError):
        ratchet.splice(TESTS, "test_invented", bad)


def test_splice_refuses_a_method():
    with pytest.raises(ValueError):
        ratchet.splice(TESTS, "TestK.test_method", "def test_method(self):\n    pass\n")


def O(kind, test_id="m::test_a", unit="test_a"):
    return ratchet.Outcome(test_id, unit, kind, "", "")


def test_decide_order():
    assert ratchet.decide(1, [O("pass")], False, set(), {})[0] == "PASS"
    assert ratchet.decide(1, [O("pass")], True, set(), {})[0] == "CONTINUE"        # IFC block is never a pass
    assert ratchet.decide(1, [], False, set(), {})[0] == "HALT"                   # nothing ran
    assert ratchet.decide(1, [O("contract-spec"), O("behaviour")], False, set(), {})[0] == "HALT"
    assert ratchet.decide(2, [O("contract-tester")], False, {"test_a"}, {})[0] == "HALT"   # inside a frozen test
    assert ratchet.decide(2, [O("contract-tester", unit="")], False, {"test_b"}, {})[0] == "HALT"
    assert ratchet.decide(2, [O("contract-tester", unit="K.test_a")], False, set(), {})[0] == "HALT"
    assert ratchet.decide(3, [O("behaviour")], False, set(), {"m::test_a": 2})[0] == "STALL"
    assert ratchet.decide(3, [O("behaviour")], False, set(), {"m::test_a": 1})[0] == "CONTINUE"
    assert ratchet.decide(5, [O("behaviour")], False, set(), {})[0] == "CAP"
    assert ratchet.decide(5, [O("pass")], False, set(), {})[0] == "PASS"            # a pass in round 5 is a pass


def test_streak():
    s = ratchet.next_streak({}, [O("behaviour")], True)
    assert s == {"m::test_a": 1}
    s = ratchet.next_streak(s, [O("behaviour")], False)              # tester-only round: unchanged
    assert s == {"m::test_a": 1}
    s = ratchet.next_streak(s, [O("behaviour")], True)
    assert s == {"m::test_a": 2}
    assert ratchet.next_streak(s, [O("pass")], True) == {}           # fixed: the count resets


def test_codex_actions_reads_the_cli_log():
    # The format codex exec prints on stderr (event_processor_with_human_output.rs).
    log = ("OpenAI Codex v0.164.0\n--------\nuser\nImplement...\n"
           "\x1b[3m\x1b[35mexec\x1b[0m\n\x1b[1mbash -lc 'cat ../evidence/x/test_feature.py'\x1b[0m in C:\\tmp\n"
           " succeeded in 12ms:\nimport pytest\n"
           "web search: nitric kv\napply patch\ncodex\ndef f(): pass\ntokens used\n5,759\n")
    assert ratchet.codex_actions(log) == ["exec: bash -lc 'cat ../evidence/x/test_feature.py' in C:\\tmp",
                                          "web search: nitric kv", "apply patch"]
    assert ratchet.codex_actions("OpenAI Codex v0.164.0\ncodex\ndef f(): pass\ntokens used\n12\n") == []


def test_prior_tests_are_found(tmp_path):
    h = tmp_path / "harness"
    spec = h / "specs" / "iaa-margin"
    (spec / "stub").mkdir(parents=True)
    (h / "evidence" / "iaa-margin-2026-10-23" / "tests").mkdir(parents=True)
    (h / "evidence" / "iaa-margin-2026-10-23" / "tests" / "test_feature.py").write_text("x")
    (h / "evidence" / "other-2026-10-23" / "tests").mkdir(parents=True)
    (h / "evidence" / "other-2026-10-23" / "tests" / "test_feature.py").write_text("x")
    (h / "drills" / "iaa-margin" / "case").mkdir(parents=True)
    (h / "drills" / "iaa-margin" / "case" / "test_feature.py").write_text("x")
    (spec / "stub" / "test_stub.py").write_text("x")
    found = ratchet.prior_tests(spec, h)
    assert len(found) == 3 and not any("other-" in f for f in found)


# --- Wrong-Tests box 1: an error raised by the test file's own code -----------------------

import classify  # noqa: E402

# The real failure, from harness/specs/rounds-summary-line/run/report.xml (2026-10-28):
# the tester's own helper rnd() was given `round` twice. The run halted as a spec gap.
REAL_RND = (
    "TypeError: test_feature.rnd() got multiple values for keyword argument 'round'\n"
    "key = 'round', val = True\n\n"
    "    def test_round_bad_int(key, val):\n"
    ">           summary_line(base(rounds=[rnd(), rnd(round=2, **{key: val})]))\n"
    "E           TypeError: test_feature.rnd() got multiple values for keyword argument 'round'\n\n"
    "tests\\test_feature.py:206: TypeError")
REAL_DECLARED = {"dict", "feature", "str", "summary", "summary_line"}


def test_the_real_rnd_case_is_the_testers():
    who, why = classify.attribute_contract(REAL_RND, REAL_DECLARED)
    assert who == "tester" and why.startswith(classify.OWN_CODE) and "`rnd()`" in why
    assert classify.attribute_contract(REAL_RND, None)[0] == "tester"      # no spec needed for this one


def test_older_python_names_the_function_bare():
    bare = REAL_RND.replace("test_feature.rnd()", "rnd()")
    assert classify.attribute_contract(bare, REAL_DECLARED)[0] == "spec"                  # unknown: not presumed
    assert classify.attribute_contract(bare, REAL_DECLARED, ({"test_feature"}, {"rnd"}))[0] == "tester"
    # a bare name the Contract declares could be either side's: left as it was
    assert classify.attribute_contract(bare.replace("rnd()", "summary_line()"), REAL_DECLARED,
                                       ({"test_feature"}, {"summary_line"}))[0] == "spec"


@pytest.mark.parametrize("detail", [
    "TypeError: feature.summary_line() got an unexpected keyword argument 'x'\n\ntests/test_feature.py:3: TypeError",
    "TypeError: summary_line() takes 1 positional argument but 2 were given\n\ntests/test_feature.py:3: TypeError",
    "NameError: name 'helper' is not defined\n\nimpl/feature.py:9: NameError",
    "AttributeError: 'dict' object has no attribute 'rounds'\n\ntests/test_feature.py:4: AttributeError",
])
def test_not_the_test_files_own_code(detail):
    """A call into the code under test, an error raised inside it, or a wrong
    attribute on a value it returned: none is presumed the tester's."""
    assert classify.own_code_fault(detail, REAL_DECLARED, ({"test_feature"}, {"rnd"})) is None


OWN = textwrap.dedent('''
    import pytest
    from feature import count_words

    def words(text="a", **extra):
        return count_words(text, **extra)

    @pytest.mark.parametrize("t", ["a", "b"])
    def test_helper_misused(t):
        assert words(text=t, **{"text": "x"}) == {"x": 1}, "one word"

    def test_unbound():
        assert count_wrds("a") == {"a": 1}, "one word"

    def test_feature_misused():
        assert count_words("a", "b") == {"a": 1}, "one word"

    def test_fine():
        assert words("a") == {"a": 1}, "one word"
''')


def test_own_code_on_a_real_report(tmp_path):
    d = tmp_path
    (d / "tests").mkdir(); (d / "impl").mkdir()
    (d / "tests" / "test_feature.py").write_text(OWN)
    (d / "impl" / "feature.py").write_text(IMPL)
    subprocess.run([sys.executable, "-m", "pytest", "tests", "-q", "--junit-xml=report.xml", "-p", "no:cacheprovider"],
                   cwd=d, env=dict(os.environ, PYTHONPATH=str(d / "impl")), capture_output=True, text=True)
    got = {o.test_id.split("::")[1]: o for o in ratchet.outcomes(str(d / "report.xml"), str(SPEC))}
    assert got["test_helper_misused[a]"].kind == "contract-tester" and ratchet.own_code(got["test_helper_misused[a]"])
    assert got["test_unbound"].kind == "contract-tester" and "`count_wrds`" in got["test_unbound"].why
    assert got["test_feature_misused"].kind == "contract-spec"          # a call into the code: unchanged
    assert got["test_fine"].kind == "pass"
    invented = ratchet.Outcome("m::t", "t", "contract-tester", "", "", "Contract never declares `x`")
    assert not ratchet.own_code(invented)                              # the old tester fault keeps its prompt


# --- a test file that does not parse (2026-11-13, the first pairs_Tracker run) -----------

BAD_INDENT = ("from feature import count_words\n\n\ndef test_a():\n        x = 'a'\n"
              "    assert count_words(x) == {'a': 1}, 'one word'\n")


def test_a_file_that_does_not_parse_has_no_units():
    """The loop crashed in the freeze on this; now such a file has no units."""
    assert ratchet.test_units(BAD_INDENT) == {}
    assert ratchet.unit_hashes(BAD_INDENT) == {}
    assert ratchet.check_freeze({}, BAD_INDENT) == []
    # a frozen unit in a file that no longer parses has vanished, and the freeze still says so
    assert ratchet.check_freeze({"test_a": "0" * 64}, BAD_INDENT) == ["test_a"]


def _report(d: Path, tests: str, impl: str) -> list:
    (d / "tests").mkdir(); (d / "impl").mkdir()
    (d / "tests" / "test_feature.py").write_text(tests)
    (d / "impl" / "feature.py").write_text(impl)
    subprocess.run([sys.executable, "-m", "pytest", "tests", "-q", "--junit-xml=report.xml", "-p", "no:cacheprovider"],
                   cwd=d, env=dict(os.environ, PYTHONPATH=str(d / "impl")), capture_output=True, text=True)
    return ratchet.outcomes(str(d / "report.xml"), str(SPEC))


@pytest.mark.parametrize("bad, etype", [
    (BAD_INDENT, "IndentationError"),
    ("from feature import count_words\n\n\ndef test_a(:\n    pass\n", "SyntaxError"),
], ids=["indentation", "syntax"])
def test_a_test_file_that_does_not_parse_is_the_testers_on_a_real_report(tmp_path, bad, etype):
    """One collection error for the whole file, the tester's own code: a whole-file
    rewrite from the spec, not a spec halt. The why names the error type only."""
    got = _report(tmp_path, bad, IMPL)
    assert len(got) == 1, got
    o = got[0]
    assert o.unit == "" and o.kind == "contract-tester" and ratchet.own_code(o), o
    assert o.why == f"{classify.OWN_CODE}: the test file does not parse ({etype})"


def test_code_under_test_that_does_not_parse_is_not_the_testers(tmp_path):
    """The same error raised from impl/feature.py is not presumed the tester's."""
    good = "from feature import count_words\n\n\ndef test_a():\n    assert count_words('a') == {'a': 1}, 'one word'\n"
    got = _report(tmp_path, good, "def count_words(text):\n        x = 1\n    return {}\n")
    assert len(got) == 1, got
    assert got[0].unit == "" and not ratchet.own_code(got[0]), got[0]


# --- Wrong-Tests box 2: the second reading ---------------------------------------------

@pytest.mark.parametrize("src,ok", [
    ("def test_a():\n    assert 1 == 1, 'x'\n", True),
    ("def test_a():\n    import pytest\n    with pytest.raises(ValueError):\n        int('x')\n", True),
    ("def test_a():\n    pass\n", False),
    ("def test_a():\n    print('looks busy')\n", False),
    ("def test_a(:\n", False),
])
def test_a_reading_must_check_something(src, ok):
    assert ratchet.asserts_something(src) is ok


def test_reading_verdict():
    def o(unit, kind):
        return ratchet.Outcome(f"m::{unit}", unit, kind, "", "")
    res = [o("test_a", "pass"), o("test_a", "pass"), o("test_b", "pass"), o("test_b", "behaviour"),
           o("test_c", "contract-tester"), o("test_d", "behaviour")]
    assert ratchet.reading_verdict("test_a", res) == "replaced"
    assert ratchet.reading_verdict("test_b", res) == "confirmed"     # one case failing is enough
    assert ratchet.reading_verdict("test_c", res) == "undecided"     # could not run: decides nothing
    assert ratchet.reading_verdict("test_d", res) == "confirmed"
    assert ratchet.reading_verdict("test_e", res) == "undecided"     # not in the report at all
