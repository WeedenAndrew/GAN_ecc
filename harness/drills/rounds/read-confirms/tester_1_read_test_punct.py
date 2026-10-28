def test_punct():
    from feature import count_words
    assert count_words("hello, world! hello.") == {"hello": 2, "world": 1}, "punctuation is stripped from word boundaries"
