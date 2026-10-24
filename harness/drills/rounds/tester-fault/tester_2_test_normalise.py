def test_normalise():
    from feature import count_words
    assert count_words("Hello,") == {"hello": 1}, "words are lower-cased and stripped"
