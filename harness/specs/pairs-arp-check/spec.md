# Feature: the AR(p) check, in pairs_Tracker

Written 2026-11-13 by Claude from pairs_Tracker's signed pre-registration
(`pairs_Tracker/Pre_Registration.md`, sha256 970b56ab…, § 3 step 5): "if BIC
over p ∈ {1, …, 5} picks p > 1 for a stock that day, its H comes from the
dominant root of the bias-corrected AR(p) (bootstrap bias correction,
B = 999), and the case is counted and logged". Andrew: "Yes, in parallel".
No market data is used or read anywhere in this spec. T = 120 is test V1's
result of record (`results/v1/`, 2026-11-13); this module takes any T.

## What it must do

### R1 — the AR(p) fit

`fit_arp(x, p, start)` fits X_s = a + φ_1·X_{s−1} + … + φ_p·X_{s−p} + ζ_s by
ordinary least squares over s = start … len(x) − 1 (start defaults to p), by
forming the normal equations for (a, φ_1, …, φ_p) and solving them by
Gaussian elimination with partial pivoting. A pivot whose absolute value is
below 1e-12 means the regressors are singular. It returns the tuple
`(a, phis, rss)`: the intercept, the tuple of the p coefficients, and the
sum of squared residuals.

### R2 — choosing p (BIC)

`select_p(x, p_max)`: one common sample for every p, s = p_max … len(x) − 1,
with n = len(x) − p_max observations. For p = 1, 2, …, p_max in that order:
fit R1 with start = p_max. If a fit's rss is at most 1e-24 (an exact fit,
to rounding), that p is chosen at once and no larger p is fitted. Otherwise BIC(p) = n·ln(rss / n) +
(p + 1)·ln(n). The p with the smallest BIC is chosen; a tie goes to the
smaller p.

### R3 — the dominant root

`dominant_modulus(phis)`: the largest modulus among the roots of
z^p − φ_1·z^{p−1} − … − φ_p = 0. With one coefficient it is exactly
`abs(phis[0])`. With every coefficient 0.0 it is exactly 0.0. Otherwise any
method whose result is within 1e-9 (relative) of the true largest modulus;
standard library only (for example Durand–Kerner on complex numbers).

### R4 — the half-life with the AR(p) check

`arp_half_life(x, B, seed, p_max)`: p = R2 on x.

- **p = 1:** exactly test V1's rules: φ̂ from R1 with p = 1 and start = 1;
  T = len(x); φ_c = `(T * phi_hat + 1) / (T - 3)`, capped at 0.999; H =
  ln(0.5) / ln(φ_c), or 0.0 when φ_c ≤ 0. No bootstrap.
- **p > 1:** fit R1 at that p with start = p, keep its residuals e (one per
  s, in order). With one `random.Random(seed)` for all draws, for each of B
  draws: resample len(e) residuals with `rng.choice` in order; rebuild x*
  with x*[0 … p−1] = x[0 … p−1] and
  x*[s] = a + φ_1·x*[s−1] + … + φ_p·x*[s−p] + e*[s − p]; refit R1 at the same
  p with start = p. A draw whose refit raises `ValueError` (singular, or a
  value that is not finite) is skipped and counted. The bias of each
  coefficient is the mean of its usable draws minus φ̂_j; the corrected
  coefficients are φ̂_j − bias_j. m = R3 of the corrected coefficients,
  capped at 0.999. H = ln(0.5) / ln(m), or 0.0 when m = 0.

Return a dict with exactly these keys: `p`; `H`; `phi`, the tuple of the
coefficients used (φ_c alone when p = 1, the corrected ones when p > 1);
`skipped`, the number of skipped draws (0 when p = 1).

## Errors

Raise `ValueError` for:

- `fit_arp`: p not an integer from 1 to 5; start < p; fewer than p + 2
  observations from start on; any value not finite; singular regressors.
- `select_p`: p_max not an integer from 1 to 5; len(x) < 2·p_max + 2; any fit
  that R1 refuses.
- `dominant_modulus`: no coefficients, more than 5, or one not finite.
- `arp_half_life`: B < 2 (checked first, before any fit); fewer than 2
  usable draws; anything R1 or R2 refuses.

Booleans are not numbers anywhere here: `True` or `False` in place of a
number is a `ValueError`.

## Edge cases

- A series that alternates exactly fits AR(1) with rss 0 (to rounding), so R2 chooses p = 1
  without fitting any larger p.
- With p = 1, `arp_half_life` returns what test V1's estimator returns for the
  same series (the same φ_c and H).
- `arp_half_life` with the same arguments returns the same dict every time.
- The corrected modulus is capped at 0.999 (H ≈ 692.8) exactly as φ_c is.

## Examples

- `dominant_modulus((0.5,))` → `0.5`
- `dominant_modulus((-0.25,))` → `0.25`
- `dominant_modulus((0.0, 0.0))` → `0.0`
- `dominant_modulus(())` raises `ValueError`
- `dominant_modulus((0.1, 0.1, 0.1, 0.1, 0.1, 0.1))` raises `ValueError`
- `fit_arp([0.0, 1.0, 0.0, 1.0, 0.0], 1, 1)` → `(1.0, (-1.0,), 0.0)`
- `fit_arp([1.0, 2.0, 3.0], 1, 1)` raises `ValueError`
- `fit_arp([1.0, 1.0, 1.0, 1.0, 1.0], 1, 1)` raises `ValueError`
- `fit_arp([0.0, 1.0, 0.0, 1.0, 0.0], 0, 1)` raises `ValueError`
- `select_p([0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0], 5)` → `1`
- `select_p([0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0], 5)` raises `ValueError`
- `arp_half_life([0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0], 999, 1, 1)` → `{"p": 1, "H": 0.0, "phi": (-1.3333333333333333,), "skipped": 0}`
- `arp_half_life([0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0], 1, 1, 1)` raises `ValueError`

## Non-functional

- Python standard library only (`math`, `cmath`, `random`); no numpy, no new
  dependencies, no change to `pyproject.toml`.
- Deterministic: the same arguments give the same results.
- `arp_half_life` with B = 999 on a series of 120 values finishes in under
  10 seconds on Andrew's PC.
- No network, files, database or other infrastructure; no state kept between
  calls; caller inputs never changed.

## Resources

none — pure local functions on in-memory lists, with a seeded random
generator; no storage, services or infrastructure.

## Contract

- **Module:** `feature`
- **Public:** `fit_arp`, `select_p`, `dominant_modulus`, `arp_half_life`
- **Signature:** `fit_arp(x: Sequence[float], p: int, start: int | None = None) -> tuple[float, tuple[float, ...], float]`; `select_p(x: Sequence[float], p_max: int = 5) -> int`; `dominant_modulus(phis: Sequence[float]) -> float`; `arp_half_life(x: Sequence[float], B: int = 999, seed: int = 20261113, p_max: int = 5) -> dict`
- **Returns:** as R1–R4; `fit_arp` returns a tuple whose second item is a tuple; `arp_half_life` returns exactly the keys `p`, `H`, `phi`, `skipped`.
- **Raises:** `ValueError` as listed under Errors.
- **Side effects:** none.
- **Frozen:** yes

## Do Not

- Do not read, download or touch any market data, holdings or prices.
- Do not import `pairs.halflife` or any other project module: this module
  stands alone, and the p = 1 rules are restated above.
- Do not change the signed choices: BIC over p ∈ {1, …, 5}, B = 999, the
  0.999 cap, the AR(1) formula. These are this spec's own choices, for
  Andrew to keep or change: the common BIC sample; rss = 0 stops the search;
  skipped draws; the cap on the corrected modulus; H from the modulus for
  p > 1 (an oscillating root decays at its modulus).
- Do not add signals, eigenportfolios, a CLI, or any logging of the
  p > 1 cases to a file; the caller counts and logs them.
- Do not edit any existing file in pairs_Tracker; add the module and its
  tests only.

## Target

- codebase `pairs_Tracker`
- path `src/pairs/arp.py`

## Steward

- plan `harness/plans/pairs_Tracker/20261113-024218/plan.json`
