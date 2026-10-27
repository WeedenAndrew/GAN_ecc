# Feature: word frequency counter

Deliberately boring. Obvious right and wrong answers, no ambiguity to argue
about, nothing to do with the harness itself. That is the point — see
`BUILD-V0.md` step 1.

## What it must do

- Count how many times each word appears in a string.
- Words are separated by any whitespace.
- Case-insensitive: `The` and `the` are the same word.
- Strip leading and trailing punctuation from each word (`.,!?;:"'` and
  parentheses). `hello,` counts as `hello`.
- A word that is *only* punctuation is not a word and is skipped.
- Empty string returns an empty dict.
- Raise `ValueError` if the input is not a string.

## Edge cases that must be handled

- `""` → `{}`
- `"a a a"` → `{"a": 3}`
- `"The the THE"` → `{"the": 3}`
- `"hello, world! hello."` → `{"hello": 2, "world": 1}`
- `"..."` → `{}`
- `count_words(42)` raises `ValueError`

## Non-functional

- Single pass over the input. No regex backtracking, no repeated scans.
- No third-party dependencies. Standard library only.

## Resources

none — pure function on a string; no infrastructure.

> Added 2026-10-23 for rule 29 (infrastructure from code). No behaviour changed.

## Contract

- **Module:** `feature`
- **Public:** `count_words`
- **Signature:** `count_words(text: str) -> dict[str, int]`
- **Raises:** `ValueError` when `text` is not a `str`
- **Side effects:** none. No file or network access.
- **Frozen:** yes
