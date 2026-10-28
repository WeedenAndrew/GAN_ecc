def test_one_word():
    from feature import count_words
    assert count_words("x") == {"x": 1}, "a single word is counted once"
