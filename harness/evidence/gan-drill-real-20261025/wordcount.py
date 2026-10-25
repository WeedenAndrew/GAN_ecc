def count_words(text: str) -> dict[str, int]:
    if not isinstance(text, str):
        raise ValueError("text must be a string")

    counts: dict[str, int] = {}
    punctuation = ".,!?;:\"'()"

    for token in text.split():
        word = token.strip(punctuation).lower()
        if word:
            counts[word] = counts.get(word, 0) + 1

    return counts
