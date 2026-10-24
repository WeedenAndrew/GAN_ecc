def count_words(text):
    if not isinstance(text, str):
        raise ValueError("text must be a str")
    if text == "":
        return None
    out = {}
    for w in text.split():
        w = w.strip(".,!?;:\"'()").lower()
        if w:
            out[w] = out.get(w, 0) + 1
    return out
