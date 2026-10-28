<!-- The drill's own copy of specs/vincheck-normalize/spec.md, with the worked
examples written under ## Examples (Quest-Checks box 2). drill.sh grades this
folder's cases against it; the real spec is unchanged. -->

# Feature: normalise and merge auction price-index rows

Second real spec. From `iaa_Profitability` (Read B, the VinCheck Auction Price
Index, profiled in `docs/vincheck-profile.md` of that project). The source has
the same vehicle split across rows by capitalisation, truncated make names,
and model names that differ only by spelling style. This function produces
one row per vehicle. Pure data transformation — no file, network or data
access. Approved by Andrew 2026-10-23 by running it.

## Input

A list of rows. Each row is a dict with exactly these keys:

`year`, `make`, `model`, `sample_count`, `median_usd`, `p25_usd`, `p75_usd`

## Normalising a row

**Make:**
1. Strip leading and trailing whitespace.
2. Replace every run of internal whitespace with a single space.
3. Lowercase.
4. If the result is a key in this table, replace it with the value:

   | found | becomes |
   |---|---|
   | `chev` | `chevrolet` |
   | `niss` | `nissan` |
   | `volv` | `volvo` |
   | `yama` | `yamaha` |
   | `tesl` | `tesla` |
   | `harley` | `harley-davidson` |

   No other make is changed. Do not guess aliases beyond this table.

**Model:**
1. Lowercase.
2. Remove every character that is not `a`–`z` or `0`–`9`. Spaces, hyphens
   and punctuation all go.
3. If the result is exactly one digit followed by `er`, replace it with that
   digit followed by `series`. So `5er` becomes `5series`. Nothing else is
   rewritten: `x5`, `11er` and `5era` are left as they are.

Examples: `F-150` → `f150`, `5 Series` → `5series`, `5er` → `5series`,
`Silverado 1500` → `silverado1500`.

## Merging

Rows whose `year`, normalised make and normalised model are all equal are
one vehicle, and become one output row:

- `sample_count` is the sum of the group's `sample_count` values.
- `median_usd`, `p25_usd` and `p75_usd` are each computed **separately**, by
  the count-weighted lower median rule below.
- `merged_from` is the number of input rows in the group. It is 1 for a row
  that was not merged.

**Count-weighted lower median**, for one price field:
1. Sort the group's rows by that field, ascending.
2. Let `T` be the group's total `sample_count`.
3. Walk the sorted rows, adding up `sample_count`.
4. The result is the field's value on the first row where the running total
   is **greater than or equal to `T / 2`**.

A group of one row returns that row's value unchanged.

## Output

- A new list of new dicts, one per vehicle.
- Each dict has exactly these keys: `year`, `make`, `model`, `sample_count`,
  `median_usd`, `p25_usd`, `p75_usd`, `merged_from`.
- `make` and `model` are the normalised values.
- Sorted by `year` descending, then `make` ascending, then `model` ascending.
- Every output row satisfies `p25_usd <= median_usd <= p75_usd`. The
  merge rule guarantees this, because every input row does.

## Errors — raise `ValueError`

- `rows` is not a list, or any row is not a dict.
- A row is missing any input key, or has any extra key.
- `year` or `sample_count` is not an `int`. `bool` is not an `int` here.
- `sample_count` is less than 1.
- `make` or `model` is not a `str`, or either is empty after normalising.
- Any price is not a number (`int` or `float`; `bool` is not a number), or is
  not greater than zero.
- In any row, `p25_usd > median_usd` or `median_usd > p75_usd`.

## Edge cases that must be handled

- `normalize_rows([])` → `[]`
- Two rows for year 2025, `"Acura"/"MDX"` (count 10, median 20000, p25 15000,
  p75 25000) and `"ACURA"/"Mdx"` (count 30, median 22000, p25 18000,
  p75 26000) →
  one row: year 2025, make `"acura"`, model `"mdx"`, sample_count 40,
  median 22000, p25 18000, p75 26000, merged_from 2.
- An exact half takes the lower value. `"Ford"/"F-150"` (count 10, median
  1000, p25 800, p75 1200) and `"FORD"/"F150"` (count 10, median 2000,
  p25 1500, p75 2500), same year →
  one row: make `"ford"`, model `"f150"`, sample_count 20, median 1000,
  p25 800, p75 1200, merged_from 2.
- `"BMW"/"5er"` and `"BMW"/"5 Series"` in the same year merge, giving model
  `"5series"`.
- `"Chev"/"Silverado 1500"` → make `"chevrolet"`, model `"silverado1500"`,
  merged_from 1.
- The same make and model in different years are **not** merged.
- A row with `p25_usd` greater than `median_usd` raises `ValueError`.
- A row with model `"--"` raises `ValueError`, because it is empty after
  normalising.

## Non-functional

- Standard library only.
- Does not modify the list or the dicts it is given.
- Runs in O(n log n) for n rows.

## Resources

none — pure data transformation; no file, network or data access.

> Added 2026-10-23 for rule 29 (infrastructure from code). No behaviour changed.

## Contract

- **Module:** `feature`
- **Public:** `normalize_rows`
- **Signature:** `normalize_rows(rows: list[dict]) -> list[dict]`
- **Returns:** a new list of new dicts, as described under Output.
- **Raises:** `ValueError` in every case listed under Errors.
- **Side effects:** none. No file or network access.
- **Frozen:** yes

## Examples

- `normalize_rows([])` → `[]`
- `normalize_rows([{"year": 2025, "make": "Acura", "model": "MDX", "sample_count": 10, "median_usd": 20000, "p25_usd": 15000, "p75_usd": 25000}, {"year": 2025, "make": "ACURA", "model": "Mdx", "sample_count": 30, "median_usd": 22000, "p25_usd": 18000, "p75_usd": 26000}])` → `[{"year": 2025, "make": "acura", "model": "mdx", "sample_count": 40, "median_usd": 22000, "p25_usd": 18000, "p75_usd": 26000, "merged_from": 2}]`
- `normalize_rows([{"year": 2024, "make": "Ford", "model": "F-150", "sample_count": 10, "median_usd": 1000, "p25_usd": 800, "p75_usd": 1200}, {"year": 2024, "make": "FORD", "model": "F150", "sample_count": 10, "median_usd": 2000, "p25_usd": 1500, "p75_usd": 2500}])` → `[{"year": 2024, "make": "ford", "model": "f150", "sample_count": 20, "median_usd": 1000, "p25_usd": 800, "p75_usd": 1200, "merged_from": 2}]`
- `normalize_rows([{"year": 2023, "make": "Chev", "model": "Silverado 1500", "sample_count": 5, "median_usd": 30000, "p25_usd": 25000, "p75_usd": 35000}])` → `[{"year": 2023, "make": "chevrolet", "model": "silverado1500", "sample_count": 5, "median_usd": 30000, "p25_usd": 25000, "p75_usd": 35000, "merged_from": 1}]`
- `normalize_rows([{"year": 2023, "make": "Ford", "model": "F-150", "sample_count": 5, "median_usd": 1000, "p25_usd": 1200, "p75_usd": 1500}])` raises `ValueError`
- `normalize_rows([{"year": 2023, "make": "Ford", "model": "--", "sample_count": 5, "median_usd": 1000, "p25_usd": 800, "p75_usd": 1200}])` raises `ValueError`
- `normalize_rows([{"year": 2022, "make": "BMW", "model": "5er", "sample_count": 4, "median_usd": 40000, "p25_usd": 35000, "p75_usd": 45000}, {"year": 2022, "make": "BMW", "model": "5 Series", "sample_count": 4, "median_usd": 42000, "p25_usd": 36000, "p75_usd": 46000}])` → `[{"year": 2022, "make": "bmw", "model": "5series", "sample_count": 8, "median_usd": 40000, "p25_usd": 35000, "p75_usd": 45000, "merged_from": 2}]`
