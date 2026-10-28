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


def words(text="a", **extra):
    return count_words(text, **extra)


@pytest.mark.parametrize("text", ["a", "b"])
def test_one_word(text):
    assert words(text=text, **{"text": "x"}) == {"x": 1}, "a single word is counted once"
