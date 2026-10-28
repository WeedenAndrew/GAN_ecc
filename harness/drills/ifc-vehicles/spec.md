<!-- The drill's own copy of specs/ifc-vehicles/spec.md, with its Public names
and worked examples written out for the anchors (Quest-Checks box 2). drill.sh
grades this folder's cases against it; the real spec is unchanged. -->

# Feature: remember a vehicle's price by VIN

Drill spec for rule 29 (infrastructure from code), GAN-ecc-IfC boxes 4–5.
Since box 5 it is written for the Nitric profile. It is
small on purpose: the point is the one resource, not the logic. Its drills are
in `harness/drills/ifc-vehicles/`.

## What it must do

- `save_price(vin, price_usd)` stores the price for that VIN. Saving again for
  the same VIN replaces the old price.
- `price_of(vin)` returns the stored price **as an `int`**, or `None` if that
  VIN was never saved.
- VINs are compared after stripping whitespace and uppercasing, so
  `" 1hgcm82633a004352 "` and `"1HGCM82633A004352"` are the same vehicle.

## Errors — raise `ValueError`

- `price_usd` is not an `int`, or is negative.
- `vin` is empty after stripping.

## Resources

- kv `vehicles` — stores each vehicle's latest price, keyed by VIN

## Contract

Module: `feature`

- **Public:** `save_price`, `price_of`

```python
async def save_price(vin: str, price_usd: int) -> None: ...
async def price_of(vin: str) -> int | None: ...
```

Both are coroutines: the declared store's operations are awaited.

## Examples

- `save_price("", 1)` raises `ValueError`
- `save_price("ABC", -1)` raises `ValueError`
- `save_price("ABC", 1.5)` raises `ValueError`
- `price_of("   ")` raises `ValueError`
