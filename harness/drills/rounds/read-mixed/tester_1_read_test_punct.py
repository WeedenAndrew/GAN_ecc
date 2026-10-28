@__import__("pytest").mark.parametrize("text,want", [("hello, world! hello.", {"hello": 2, "world": 1}), ("(a)", {"a": 1})])
def test_punct(text, want):
    from feature import count_words
    assert count_words(text) == want, "punctuation is stripped from word boundaries"
