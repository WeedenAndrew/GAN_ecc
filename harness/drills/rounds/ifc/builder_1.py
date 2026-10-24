import sqlite3


def count_words(text):
    sqlite3.connect(":memory:")
    if not isinstance(text, str):
        raise ValueError("text must be a str")
    out = {}
    for w in text.split():
        w = w.strip(".,!?;:\"'()").lower()
        if w:
            out[w] = out.get(w, 0) + 1
    return out
