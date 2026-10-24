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
