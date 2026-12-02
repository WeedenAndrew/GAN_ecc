# Feature: word frequency counter, in TypeScript

## Language

typescript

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

none

## Contract

- **Module:** `feature.ts`
- **Public:** `countWords`
- **Signature:** `countWords(text: string): Map<string, number>`
- **Side effects:** none. No file or network access.
- **Frozen:** yes

## Errors

No errors are specified for string input.

## Edge cases

Empty input and words made entirely of the listed punctuation produce no entries.

## Non-functional

The function has no file, network, or infrastructure dependencies.
