# Feature: word frequency counter, in C#

## Language

csharp

## What it must do

- Count how many times each word appears in a string.
- Words are separated by any whitespace.
- Case-insensitive: `The` and `the` are the same word.
- Strip leading and trailing punctuation from each word (`.,!?;:"'` and
  parentheses). `hello,` counts as `hello`.
- A word that is only punctuation is not a word and is skipped.
- The empty string returns an empty map.

## Examples

- `CountWords("")` → `{}`
- `CountWords("a a a")` → `{"a": 3}`
- `CountWords("The the THE")` → `{"the": 3}`
- `CountWords("hello, world! hello.")` → `{"hello": 2, "world": 1}`
- `CountWords("...")` → `{}`

## Resources

none

## Contract

- **Module:** `Feature`
- **Public:** `CountWords`
- **Signature:** `public static Dictionary<string,int> CountWords(string text)`
- **Side effects:** none. No file or network access.
- **Frozen:** yes

## Errors

No errors are specified for string input.

## Edge cases

Empty input and words made entirely of the listed punctuation produce no entries.

## Non-functional

The function has no file, network, or infrastructure dependencies.
