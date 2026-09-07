"""Canned 'builder' output for --stub mode.

Written as if by an agent that read spec.md and nothing else, and never saw the
tests. It follows the Contract exactly, but misses one behavioural requirement
(punctuation stripping) — which is exactly the kind of thing this experiment is
meant to surface.
"""

from __future__ import annotations


def count_words(text: str) -> dict[str, int]:
    if not isinstance(text, str):
        raise ValueError("text must be a str")

    counts: dict[str, int] = {}
    for word in text.split():
        # NOTE: spec said strip punctuation. This implementation does not.
        # Left in on purpose so the classifier has a behaviour failure to find.
        key = word.lower()
        if not key:
            continue
        counts[key] = counts.get(key, 0) + 1
    return counts
