def test_two_words():
    from feature import count_words
    assert count_words("a b") == {"a": 1, "b": 1}, "each distinct word is counted once"
