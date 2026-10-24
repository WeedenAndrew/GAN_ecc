import pytest
from feature import count_words


def test_empty():
    assert count_words("") == {}, "empty string returns an empty dict"


def test_repeat():
    assert count_words("a a a") == {"a": 3}, "repeated words are counted"


def test_case():
    assert count_words("The the THE") == {"the": 3}, "counting is case-insensitive"


def test_punct():
    got = count_words("hello, world! hello.")
    assert got == {"hello": 2, "world": 1}, "punctuation is stripped from word boundaries"


def test_only_punct():
    assert count_words("...") == {}


def test_not_string():
    with pytest.raises(ValueError):
        count_words(42)


def test_normalise():
    from feature import normalise_word
    assert normalise_word("Hello,") == "hello", "words are lower-cased and stripped"
