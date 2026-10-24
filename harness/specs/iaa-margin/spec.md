# Feature: vehicle margin from a market range

First real spec. From `iaa_Profitability`: the purchase price comes from IAA,
the market reference is the advertised price range of comparable
branded-title vehicles, and profit is what is left after costs. Approved by
Andrew 2026-10-17. Arithmetic only — no data access, no network.

## What it must do

Given a purchase price, a list of comparable market prices, and a single
total for all other costs:

- Report the market range: lowest price, average (arithmetic mean), highest
  price, and how many comparables there were.
- Revenue `R` is the **average** market price.
- Total cost `C` is purchase price plus other costs.
- `profit = R - C`
- `margin = profit / R`  (profit as a share of revenue)
- `return_on_cost = profit / C`  (profit as a share of total cost)
- Profit, margin and return on cost may be negative. A loss is a valid answer.
- Values are not rounded.

## Errors — raise `ValueError` rather than return a ratio that looks trustworthy

- `market_prices` is empty.
- Any market price is not greater than zero.
- `purchase_price` or `costs` is negative.
- Total cost `C` is zero.
- Any input is not a number. `int` and `float` are numbers; `bool` is not.
- `market_prices` is not a list.

## Edge cases that must be handled

- `evaluate_margin(5000, [8000, 10000, 12000], 2000)` →
  low 8000, average 10000, high 12000, count 3, profit 3000,
  margin 0.3, return_on_cost 3000/7000
- `evaluate_margin(9000, [8000], 2000)` → count 1, profit -3000,
  margin -0.375, return_on_cost -3000/11000
- `evaluate_margin(5000, [], 2000)` raises `ValueError`
- `evaluate_margin(5000, [8000, 0], 2000)` raises `ValueError`
- `evaluate_margin(0, [8000], 0)` raises `ValueError`
- `evaluate_margin(True, [8000], 2000)` raises `ValueError`

## Non-functional

- Standard library only.
- Does not modify the list it is given.

## Resources

none — pure calculation; no file, network or data access.

> Added 2026-10-23 for rule 29 (infrastructure from code). No behaviour changed.

## Contract

- **Module:** `feature`
- **Public:** `evaluate_margin`
- **Signature:** `evaluate_margin(purchase_price: float, market_prices: list[float], costs: float) -> dict[str, float]`
- **Returns:** a dict with exactly these keys: `low`, `average`, `high`, `count`, `profit`, `margin`, `return_on_cost`. `count` is an `int`; the rest are numbers.
- **Raises:** `ValueError` in every case listed under Errors
- **Side effects:** none. No file or network access.
- **Frozen:** yes
