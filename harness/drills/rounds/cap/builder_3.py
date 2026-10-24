def count_words(text):
    if not isinstance(text, str):
        return {}
    out = {}
    for w in text.split():
        w = w.strip(".,!?;:\"'()").lower()
        if w:
            out[w] = out.get(w, 0) + 1
    return out
