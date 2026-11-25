# Feature: word frequency counter, in Dart

The Dart twin of `specs/wordcount`. It exists to prove that the loop builds and
grades a pure-Dart spec (`dart_grade.py`), the way `wordcount` proves the
Python path. `run.sh specs/wordcount-dart --stub` must print 4 / 0 / 1 (passed / contract / behaviour).

## Language

dart

## What it must do

- Count how many times each word appears in a string.
- Words are separated by any whitespace.
- Case-insensitive: `The` and `the` are the same word.
- Strip leading and trailing punctuation from each word (`.,!?;:"'` and
  parentheses). `hello,` counts as `hello`.
- A word that is only punctuation is not a word and is skipped.
- The empty string returns an empty map.

## Examples

- `countWords("")` → `{}`
- `countWords("a a a")` → `{"a": 3}`
- `countWords("The the THE")` → `{"the": 3}`
- `countWords("hello, world! hello.")` → `{"hello": 2, "world": 1}`
- `countWords("...")` → `{}`

## Resources

none — a pure function on a string; no infrastructure.

## Contract

- **Module:** `package:feature/feature.dart`
- **Public:** `countWords`
- **Signature:** `Map<String, int> countWords(String text)`
- **Side effects:** none. No file or network access.
- **Frozen:** yes
