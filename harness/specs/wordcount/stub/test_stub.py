"""Canned 'tester' output for --stub mode.

Written as if by an agent that read spec.md and nothing else. It imports
exactly what the Contract section says.

Deliberately contains a mix so the classifier has all three buckets to sort:
  - tests that pass
  - one behaviour failure (the stub impl gets punctuation wrong)
  - one contract failure (a name the stub impl does not export)
"""

import pytest

from feature import count_words


def test_empty_string():
    assert count_words("") == {}


def test_repeated_word():
    assert count_words("a a a") == {"a": 3}


def test_case_insensitive():
    assert count_words("The the THE") == {"the": 3}


def test_strips_punctuation():
    # The stub implementation does NOT strip punctuation -> behaviour failure.
    assert count_words("hello, world! hello.") == {"hello": 2, "world": 1}


def test_punctuation_only_is_skipped():
    assert count_words("...") == {}


def test_rejects_non_string():
    with pytest.raises(ValueError):
        count_words(42)


def test_normalise_helper_exists():
    # The spec's Contract never mentioned this name, but the tester assumed it.
    # Import fails -> ERROR, not FAILURE -> classified as a contract problem.
    from feature import normalise_word

    assert normalise_word("Hello,") == "hello"
