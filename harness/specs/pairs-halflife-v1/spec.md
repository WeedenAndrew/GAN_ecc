# Feature: the half-life estimator and test V1, in pairs_Tracker

Written 2026-11-13 by Claude from pairs_Tracker's signed pre-registration
(`pairs_Tracker/Pre_Registration.md`, sha256 970b56ab…, § 3 steps 1–4 and
"Choosing T without data"). Andrew: "lets utilize it for pairs_Tracker".
No market data is used or read anywhere in this spec.

This spec builds the module only. Running test V1 at the full grid and
recording which T it picks is a separate, logged step (a trial in § 10).

## What it must do

### R1 — the bias correction

`correct_phi(phi_hat, T)` returns `(T * phi_hat + 1) / (T - 3)`, then capped:
a result above 0.999 is returned as 0.999 (pre-registration § 3 step 2).
T is the number of observations of the series the estimate came from.

### R2 — the half-life

`half_life(phi)` returns `ln(0.5) / ln(phi)` in trading days for
0 < phi < 1. For phi ≥ 1 it returns `math.inf` ("does not revert"). For
phi ≤ 0 it returns `0.0`, the limit of the formula as phi falls to 0
(this case is not settled in the pre-registration; it is this spec's choice,
listed in Do Not so it is never hidden).

### R3 — the AR(1) fit

`fit_ar1(x)` fits X_{s+1} = a + φ·X_s + ζ_s by ordinary least squares over
the pairs (x[s], x[s+1]), s = 0 … len(x) − 2, and returns the tuple
`(a, phi_hat, resid_var)`, where `resid_var` is the sum of squared residuals
divided by (number of pairs − 2).

### R4 — the bootstrap interval

`bootstrap_interval(x, B, seed)`: fit R3 on x, keep its residuals e (one per
pair). For each of B draws, using one `random.Random(seed)` for all draws:
resample len(e) residuals with replacement (`rng.choice` for each, in
order), rebuild a series x* with x*[0] = x[0] and
x*[s+1] = a + phi_hat · x*[s] + e*[s], refit R3 on x*, correct with R1
(T = len(x)) and take R2. Return `(H_low, H_high)`: the first and last of
`statistics.quantiles(H_values, n=20, method="inclusive")` (the 5th and
95th percentiles).

### R5 — test V1: choosing T without data

`choose_T(H_grid, T_grid, n_series, seed, tol)`: one `random.Random(seed)`
for the whole run. For each T in `T_grid` in the order given, and for each H
in `H_grid` in the order given, simulate `n_series` AR(1) series of length T
with phi = 0.5 ** (1 / H), zero intercept, unit-variance normal shocks
(`rng.gauss(0.0, 1.0)`), and x[0] drawn from the stationary distribution
(`rng.gauss(0.0, 1 / sqrt(1 - phi**2))`, drawn before that series' shocks).
For each series: fit R3; the corrected H is R2 of R1 (T = len(series)); the
naive H is R2 of `min(phi_hat, 0.999)`. A cell passes when
|median corrected H − H| ≤ tol · H (`statistics.median`).

Return a dict with exactly these keys:

- `T`: the smallest T in `T_grid` at which every H's cell passes; if no T
  passes, the largest T in `T_grid`.
- `passed`: True if some T passed, else False (the miss is recorded, § 3).
- `cells`: a list, one dict per (T, H) in the order run, with exactly the keys
  `T`, `H`, `median_corrected`, `median_naive`, `passes`.

The signed run is `choose_T((2, 3, 5, 8, 10, 15), (60, 120, 252), 2000,
seed, 0.10)`; these are the parameter defaults, and the seed default is
`20261113`.

## Errors

Raise `ValueError` for:

- `correct_phi`: T ≤ 3, or phi_hat not a finite number.
- `half_life`: phi not a finite number.
- `fit_ar1`: fewer than 4 values; any value not finite; every regressor value
  (x[0] … x[-2]) the same.
- `bootstrap_interval`: B < 2; anything `fit_ar1` refuses. A draw whose x*
  `fit_ar1` refuses (a constant regressor) is counted as H = `math.inf`, not
  an error.
- `choose_T`: an empty grid; any H ≤ 0; any T < 4; n_series < 1; tol < 0.

Booleans are not numbers anywhere here: `True` or `False` in place of a
number is a `ValueError`.

## Edge cases

- `correct_phi` of a value that would exceed 0.999 returns exactly 0.999.
- `half_life(1.0)` and `half_life(1.5)` are `math.inf`; `half_life(0.0)` and
  `half_life(-0.4)` are `0.0`.
- A series that alternates exactly (residuals all 0) gives a bootstrap whose
  every draw equals the original series.
- `choose_T` with the same arguments returns the same dict every time.
- A cell where the corrected H is capped (φ_c = 0.999, H ≈ 692.8) still
  counts in that cell's median.

## Examples

- `correct_phi(0.25, 7)` → `0.6875`
- `correct_phi(0.0, 103)` → `0.01`
- `correct_phi(0.5, 5)` → `0.999`
- `correct_phi(0.9, 3)` raises `ValueError`
- `half_life(0.5)` → `1.0`
- `half_life(0.25)` → `0.5`
- `half_life(0.0)` → `0.0`
- `half_life(-0.4)` → `0.0`
- `fit_ar1([0.0, 1.0, 0.0, 1.0, 0.0])` → `(1.0, -1.0, 0.0)`
- `fit_ar1([1.0, 2.0, 3.0])` raises `ValueError`
- `fit_ar1([1.0, 1.0, 1.0, 1.0])` raises `ValueError`
- `bootstrap_interval([0.0, 1.0, 0.0, 1.0, 0.0], 999, 1)` → `(0.0, 0.0)`
- `bootstrap_interval([0.0, 1.0, 0.0, 1.0, 0.0], 1, 1)` raises `ValueError`
- `choose_T((2.0,), (60,), 0, 1, 0.1)` raises `ValueError`
- `choose_T((), (60,), 10, 1, 0.1)` raises `ValueError`
- `choose_T((2.0,), (3,), 10, 1, 0.1)` raises `ValueError`

## Non-functional

- Python standard library only (`math`, `random`, `statistics`); no numpy,
  no new dependencies, no change to `pyproject.toml`.
- Deterministic: the same arguments give the same results.
- The signed run (`choose_T()` with its defaults) finishes in under 120
  seconds on Andrew's PC.
- No network, files, database or other infrastructure; no state kept between
  calls; caller inputs never changed.

## Resources

none — pure local functions on in-memory lists, with a seeded random
generator; no storage, services or infrastructure.

## Contract

- **Module:** `feature`
- **Public:** `correct_phi`, `half_life`, `fit_ar1`, `bootstrap_interval`, `choose_T`
- **Signature:** `correct_phi(phi_hat: float, T: int) -> float`; `half_life(phi: float) -> float`; `fit_ar1(x: Sequence[float]) -> tuple[float, float, float]`; `bootstrap_interval(x: Sequence[float], B: int = 999, seed: int = 20261113) -> tuple[float, float]`; `choose_T(H_grid: Sequence[float] = (2, 3, 5, 8, 10, 15), T_grid: Sequence[int] = (60, 120, 252), n_series: int = 2000, seed: int = 20261113, tol: float = 0.10) -> dict`
- **Returns:** as R1–R5; `fit_ar1` and `bootstrap_interval` return tuples; `choose_T` returns exactly the keys `T`, `passed`, `cells`.
- **Raises:** `ValueError` as listed under Errors.
- **Side effects:** none.
- **Frozen:** yes

## Do Not

- Do not read, download or touch any market data, holdings or prices.
- Do not change the formulas or the defaults signed in the pre-registration
  (φ_c = (T·φ̂ + 1)/(T − 3), cap 0.999, B = 999, the ±10% rule, the grids,
  2,000 series). The phi ≤ 0 → H = 0.0 rule (R2) and the constant-draw rule
  (Errors) are this spec's own choices, for Andrew to keep or change.
- Do not add the AR(p) check (§ 3 step 5), signals, eigenportfolios or a
  CLI; each is its own spec.
- Do not edit `Pre_Registration.md`, the drafts, `pyproject.toml` or any
  existing file in pairs_Tracker except adding the module and its tests.

## Target

- codebase `pairs_Tracker`
- path `src/pairs/halflife.py`

## Steward

- plan `harness/plans/pairs_Tracker/20261113-010302/plan.json`
