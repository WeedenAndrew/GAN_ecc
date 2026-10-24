# Feature: remember a vehicle's price by VIN

Drill spec for rule 29 (infrastructure from code), GAN-ecc-IfC box 4. It is
small on purpose: the point is the one resource, not the logic. Its drills are
in `harness/drills/ifc-vehicles/`.

## What it must do

- `save_price(vin, price_usd)` stores the price for that VIN. Saving again for
  the same VIN replaces the old price.
- `price_of(vin)` returns the stored price, or `None` if that VIN was never
  saved.
- VINs are compared after stripping whitespace and uppercasing, so
  `" 1hgcm82633a004352 "` and `"1HGCM82633A004352"` are the same vehicle.

## Errors — raise `ValueError`

- `price_usd` is not an `int`, or is negative.
- `vin` is empty after stripping.

## Resources

- database `vehicles` — stores each vehicle's latest price, keyed by VIN

## Contract

Module: `feature`

```python
def save_price(vin: str, price_usd: int) -> None: ...
def price_of(vin: str) -> int | None: ...
```
