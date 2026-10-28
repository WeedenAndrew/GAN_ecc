def test_only_punct():
    from feature import count_words
    assert count_words("...") == {}, "a word that is only punctuation is skipped"
