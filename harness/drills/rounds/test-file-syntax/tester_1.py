import pytest
from feature import count_words


def test_empty():
    assert count_words("") == {}, "empty string returns an empty dict"


def test_repeat():
        got = count_words("a a a")
    assert got == {"a": 3}, "repeated words are counted"
