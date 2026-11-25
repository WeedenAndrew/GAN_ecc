# Feature: crude oil futures carry, the calendar and monthly outcomes of trial 4, in pairs_Tracker

Written 2026-11-16 by Claude from pairs_Tracker's signed and frozen
`Trial4_Crude_Carry.md` (§§ 3–4, Amendments 1 and 2; sha256 9c05cce6…). This
spec builds pure functions on in-memory lists. It reads no file and no market
data. Applying them to the stored prices is a separate runner, one logged trial.

Dates are ISO strings `YYYY-MM-DD`; months are `YYYY-MM`. A **calendar** is a
list of dates in strictly increasing order: the business days. Prices are two
lists `c1`, `c2` (contract 1 and contract 2), one value per calendar date.

## What it must do

### R1 — the last trading days (NYMEX light sweet crude, CME Rulebook 200102.F)

`last_trading_days(calendar) -> dict[str, str]`: for each month `P` the
calendar covers (below), the last trading day of the contract whose
**delivery month** is the month after `P`, keyed by that delivery month.

- Let `D` be the 25th of `P`. If `D` is in the calendar, the last trading day
  is the **third calendar date before `D`** (counting only dates in the
  calendar, `D` itself not counted). If `D` is not in the calendar, let `Q` be
  the last calendar date before `D`; the last trading day is the third
  calendar date before `Q` (`Q` not counted).
- `P` is covered when the calendar has at least one date in the month before
  `P` and at least one date on or after `D`. Months not covered are left out of
  the result (no error).
- The result's keys are in increasing order of month.

### R2 — which contract is which

`contract_months(day, ltds) -> tuple[str, str]`: with `ltds` the result of R1,
the delivery months of contract 1 and contract 2 on `day`. Contract 1 is the
smallest delivery month whose last trading day is on or after `day`; contract 2
is the month after it. The delivery month just before contract 1 must also be
in `ltds`, with its last trading day before `day` (otherwise the contract
trading on `day` may be one R1 did not cover): `ValueError` if it is not, or if
no last trading day is on or after `day`.

### R3 — the monthly outcomes

`monthly_outcomes(calendar, c1, c2, ltds) -> list[dict]`: one record for every
calendar month `m` from the month of the first date to the month before the
month of the last date, in order. For `m`:

- `t0` is the first calendar date in `m`, `t1` the first in the month after.
  If either does not exist, the record's `left_out` is `"no_date"`.
- Otherwise, if `contract_months` raises for `t0` or for `t1`, `left_out` is
  `"outside_calendar"`.
- Otherwise: `held` = contract 2's month at `t0`; `p0 = c2[t0]`; at `t1`,
  `p1 = c1[t1]` if contract 1's month at `t1` is `held`, `p1 = c2[t1]` if
  contract 2's is; if neither, `ValueError("the held contract expired")`.
  `f1 = c1[t0]`, `f2 = c2[t0]`.
- If any of `f1`, `f2`, `p0`, `p1` is at or below 0: `left_out` is
  `"price_at_or_below_zero"`.
- Otherwise `carry = f1 / f2 − 1`; if `carry == 0`: `left_out` is
  `"carry_zero"`.
- Otherwise `position = 1` if `carry > 0` else `-1`; `R = p1 / p0 − 1`;
  `D = position · R`; `left_out` is `None`.

Every record has exactly the keys `month`, `t0`, `t1`, `held`, `carry`,
`position`, `p0`, `p1`, `R`, `D`, `left_out`, in that order. A key with no value
(for example every number in a `"no_date"` record) is `None`. `t0` and `t1` are
`None` when not found. `held` is `None` unless it was determined.

### R4 — the roll check

`roll_check(calendar, c1, c2, ltds) -> dict`: over every last trading day `L`
in `ltds` that is in the calendar and is not its last date (with `L+1` the next
calendar date), `same = |c1[L+1] − c2[L]|` and `other = |c1[L+1] − c1[L]|`.
Returns `{"rolls": n, "sum_same": Σ same, "sum_other": Σ other,
"share_closer": (number of rolls with same < other) / n, "passed": sum_same <
sum_other}`. With `n = 0`: `sum_same` and `sum_other` are `0.0`,
`share_closer` is `None` and `passed` is `False`.

## Errors

Raise `ValueError` for: a date that is not a valid `YYYY-MM-DD`; a calendar
not strictly increasing (including duplicates) or empty; `c1` or `c2` not the
calendar's length; a price that is not a finite number (`True` and `False` are
not numbers); a `day` that is not a valid date; a month key in `ltds` that is
not `YYYY-MM`; `contract_months` as R2 says; the held contract expiring (R3).
R1 raises if fewer than three calendar dates exist before `D` (or `Q`) for a
covered month.

## Edge cases

- The 25th on a weekend or a holiday (not in the calendar) uses the last
  calendar date before it as `Q`.
- A calendar missing whole months: those months give `"no_date"` records.
- April 2020 had a negative price for an expiring contract on a day that is
  not a first business day; only the four prices of R3 decide.
- Results are plain Python `str`, `int`, `float`, `None`, `list`, `dict`.

## Examples

- `last_trading_days(["2024-02-29", "2024-03-20", "2024-03-21", "2024-03-22", "2024-03-25"])` → `{"2024-04": "2024-03-20"}`
- `last_trading_days(["2024-01-31", "2024-02-20", "2024-02-21", "2024-02-22", "2024-02-23", "2024-02-26"])` → `{"2024-03": "2024-02-20"}`
- `last_trading_days(["2024-04-30", "2024-05-21", "2024-05-22", "2024-05-23", "2024-05-24", "2024-05-27"])` → `{"2024-06": "2024-05-21"}`
- `last_trading_days(["2024-02-29", "2024-03-22", "2024-03-25"])` raises `ValueError`
- `contract_months("2024-03-20", {"2024-03": "2024-02-20", "2024-04": "2024-03-20", "2024-05": "2024-04-22"})` → `("2024-04", "2024-05")`
- `contract_months("2024-03-21", {"2024-03": "2024-02-20", "2024-04": "2024-03-20", "2024-05": "2024-04-22"})` → `("2024-05", "2024-06")`
- `contract_months("2024-01-02", {"2024-02": "2024-01-22", "2024-03": "2024-02-20"})` raises `ValueError`

## Non-functional

- Python standard library only (`datetime`, `math`); no other dependency, no
  change to `pyproject.toml` or `requirements.txt`.
- Deterministic; no state kept between calls; caller inputs never changed.
- `monthly_outcomes` and `roll_check` on 10,500 calendar dates finish in under
  5 seconds on Andrew's PC.

## Resources

none — pure local functions on in-memory lists; no storage, services or
infrastructure.

## Contract

- **Module:** `feature`
- **Public:** `last_trading_days`, `contract_months`, `monthly_outcomes`, `roll_check`
- **Signature:** `last_trading_days(calendar: Sequence[str]) -> dict[str, str]`; `contract_months(day: str, ltds: Mapping[str, str]) -> tuple[str, str]`; `monthly_outcomes(calendar: Sequence[str], c1: Sequence[float], c2: Sequence[float], ltds: Mapping[str, str]) -> list[dict]`; `roll_check(calendar: Sequence[str], c1: Sequence[float], c2: Sequence[float], ltds: Mapping[str, str]) -> dict`
- **Returns:** as R1–R4; plain Python types only.
- **Raises:** `ValueError` as listed under Errors.
- **Side effects:** none.
- **Frozen:** yes

## Do Not

- Do not read, download or touch any market data or file.
- Do not change the frozen choices of `Trial4_Crude_Carry.md`: the NYMEX rule;
  contract 1 as the earliest delivery month; sampling on the first business day
  of each month; holding contract 2; the sign of carry; the four prices that
  decide the at-or-below-0 rule; the aggregate roll gate.
- These are this spec's own choices, for Andrew to keep or change: a month is
  covered by R1 only with a date in the month before it and one on or after its
  25th; `contract_months` needs the delivery month before contract 1 in `ltds`.
- Do not compute statistics, verdicts, windows or files; no CLI. Do not import
  any other project module; add the module and its tests only.

## Target

- codebase `pairs_Tracker`
- path `src/pairs/carry.py`

## Steward

- plan `harness/plans/pairs_Tracker/20261116-200441/plan.json`
