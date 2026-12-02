# Feature: word frequency counter, in Rust

## Language

rust

## What it must do

- Count how many times each word appears in a string.
- Words are separated by any whitespace.
- Case-insensitive: `The` and `the` are the same word.
- Strip leading and trailing punctuation from each word (`.,!?;:"'` and
  parentheses). `hello,` counts as `hello`.
- A word that is only punctuation is not a word and is skipped.
- The empty string returns an empty map.

## Examples

- `count_words("")` → `{}`
- `count_words("a a a")` → `{"a": 3}`
- `count_words("The the THE")` → `{"the": 3}`
- `count_words("hello, world! hello.")` → `{"hello": 2, "world": 1}`
- `count_words("...")` → `{}`

## Resources

none

## Contract

- **Crate:** `feature` (library crate; the file is `src/lib.rs`).
- **Module:** crate root of `feature` (`src/lib.rs`).
- **Public:** `count_words`, defined at the crate root (not inside a nested module).
- **Import:** tests use `use feature::count_words;`.
- **Signature:** `pub fn count_words(text: &str) -> std::collections::HashMap<String, usize>`.
- **Side effects:** none. No file or network access.
- **Frozen:** yes

## Errors

No errors are specified for string input.

## Edge cases

Empty input and words made entirely of the listed punctuation produce no entries.

## Non-functional

The function has no file, network, or infrastructure dependencies.
