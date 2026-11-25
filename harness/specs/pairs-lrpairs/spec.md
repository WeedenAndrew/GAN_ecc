# Feature: linear-regression pairs, the maths of trial 3, in pairs_Tracker

Written 2026-11-16 by Claude from pairs_Tracker's signed and frozen
`Trial3_LR_Pairs.md` (sha256 69f5d6bc…, §§ 4, 5 and 7). This spec builds pure
functions on arrays; it reads no file and no market data. Applying them to the
stored prices is a separate runner, one logged trial.

## What it must do

Prices are given as **log prices**: a 1-D sequence per stock, or a 2-D array
(one row per day, in date order, one column per stock). numpy is allowed.

### R1 — the hedge regression

`ols_hedge(log_a, log_b) -> (a, b, residuals)`: ordinary least squares of
`log_a` on a constant and `log_b`, over equal-length sequences:
`b = Σ (x − x̄)(y − ȳ) / Σ (x − x̄)²` with `x = log_b`, `y = log_a`;
`a = ȳ − b · x̄`; `residuals[t] = y[t] − a − b · x[t]`. Returns floats and a
list of floats.

### R2 — the Engle–Granger statistic and its critical value

- `adf_t(residuals) -> float`: the ADF regression with **no constant and one
  lag**, `Δe_t = γ · e_{t−1} + δ · Δe_{t−1} + u_t`, for every `t` with both
  lags available (`t = 2 … n−1`, 0-based, so `T = n − 2` observations), by OLS
  on the two regressors; returns the t-statistic of `γ`:
  `γ̂ / sqrt(s² · [(XᵀX)⁻¹]₁₁)` with `s² = Σ û² / (T − 2)`.
- `adf_observations(n) -> int`: `n − 2`.
- `mackinnon_cv(T) -> float`: MacKinnon (2010), Table 2, N = 2, constant, 5%:
  `−3.33613 − 6.1101 / T − 6.823 / T²`.

### R3 — the AR(1) coefficient

`ar1_phi(residuals) -> float`: OLS of `e_t` on `e_{t−1}`, no constant, over
`t = 1 … n−1`: `Σ e_t e_{t−1} / Σ e_{t−1}²`.

### R4 — selecting the pairs of one fund in one cycle

`select_regression_pairs(log_prices, symbols, cap=20) -> list[dict]`, with
`log_prices` the formation days only (rows) for the fund's eligible stocks
(columns, in the order of `symbols`, which are distinct strings):

- every unordered pair once; **A is the symbol first in code-point order**,
  B the other;
- `a, b, e = ols_hedge(log A, log B)`; `stat = adf_t(e)`;
  `cv = mackinnon_cv(adf_observations(len(e)))`;
- kept if `stat < cv`; of those, at most `cap`, the most negative `stat`
  first; ties broken by `(A, B)` in code-point order;
- each kept pair: `{"a_symbol": A, "b_symbol": B, "a": a, "b": b,
  "sigma": sample standard deviation of e (ddof = 1), "phi": ar1_phi(e),
  "adf": stat, "cv": cv}`, in that order of the list.

`select_distance_pairs(log_prices, symbols, cap=20) -> list[dict]`, the
comparator (Gatev, Goetzmann and Rouwenhorst): normalised price
`p_t / p_0` (from the log prices: `exp(l_t − l_0)`) per stock over the
formation days; for every unordered pair (A first in code-point order) the sum
of squared differences of the two normalised series; the `cap` smallest, ties
by `(A, B)`; each `{"a_symbol", "b_symbol", "ssd", "mean": mean of the
difference nA − nB, "sigma": its sample sd (ddof = 1), "phi": ar1_phi of the
difference minus its mean}`.

### R5 — the loss differentials on signal days

`regression_spread(pair, log_a, log_b) -> list[float]`: `log_a[t] − a − b ·
log_b[t]` for the evaluation days given.

`distance_spread(pair, log_a, log_b, log_a0, log_b0) -> list[float]`:
`exp(log_a[t] − log_a0) − exp(log_b[t] − log_b0) − mean`, with `log_a0`,
`log_b0` the first formation day's log prices.

`loss_differentials(spread, sigma, phi) -> list[tuple[int, float]]`: for every
evaluation index `t` from 0 to `len(spread) − 2` with `|spread[t] / sigma| ≥ 2`:
`(t, d)` with `d = (s[t+1] − s[t])² − (s[t+1] − phi · s[t])²`.

### R6 — pooling and the Diebold–Mariano statistic

`pool_by_day(per_pair) -> list[float]`: `per_pair` is a list (one entry per
pair) of lists of `(day, d)`, where `day` is any comparable label (an integer
or a date string); returns, for each day that appears at least once, in
ascending order of day, the mean of the `d` values on that day.

`newey_west_lag(n) -> int`: `floor(4 · (n / 100) ** (2 / 9))`.

`dm_test(D) -> dict`: for the series `D` of length `n`:
`mean = D̄`; `γ_l = (1/n) Σ_{t=l}^{n−1} (D_t − D̄)(D_{t−l} − D̄)` for
`l = 0 … L` with `L = newey_west_lag(n)`; `var = γ_0 + 2 Σ_{l=1}^{L}
(1 − l / (L + 1)) γ_l`; `z = D̄ / sqrt(var / n)`; one-sided
`p = 0.5 · erfc(z / sqrt(2))` (small p favours the model). Returns
`{"n": n, "mean": D̄, "lag": L, "variance": var, "z": z, "p": p}`.

## Errors

Raise `ValueError` for: sequences of different lengths; any value not finite;
`ols_hedge` with fewer than 3 points or `log_b` with zero variance; `adf_t`
with fewer than 5 residuals or a singular regression; `ar1_phi` with fewer
than 2 values or all lags 0; `mackinnon_cv` with `T` below 1;
`select_*` with fewer than 2 stocks, duplicate symbols, a shape that does not
match `symbols`, fewer than 5 days, or `cap` below 1; `loss_differentials`
with `sigma` not above 0; `dm_test` with fewer than 2 values or a variance not
above 0; `newey_west_lag` with `n` below 1. Booleans are not numbers anywhere
here: `True` or `False` in place of a number is a `ValueError`.

## Edge cases

- Two exactly cointegrated series (`log_a = c + log_b`) give residuals of 0;
  `adf_t` then raises (singular regression), and the selection skips that
  pair (it is counted, not kept).
- A stock with a constant price: every pair with it as B raises in
  `ols_hedge`; the selection skips the pair.
- No pair below its critical value: `select_regression_pairs` returns `[]`.
- `loss_differentials` on a spread with no stretched day returns `[]`.
- Results are plain Python floats, ints, strings, lists and dicts.

## Examples

- `ols_hedge([1.0, 2.0, 3.0], [0.0, 1.0, 2.0])` → `(1.0, 1.0, [0.0, 0.0, 0.0])`
- `ar1_phi([1.0, 0.5, 0.25, 0.125])` → `0.5`
- `newey_west_lag(100)` → `4`
- `newey_west_lag(30)` → `3`
- `adf_observations(252)` → `250`
- `mackinnon_cv(0)` raises `ValueError`
- `dm_test([1.0, 1.0, 1.0])` raises `ValueError`
- `ols_hedge([1.0, 2.0], [0.0, 1.0])` raises `ValueError`

## Non-functional

- Python standard library and numpy (pinned 2.5.4 in pairs_Tracker's
  `requirements.txt`) only; no other dependency, no change to
  `pyproject.toml` or `requirements.txt`.
- Deterministic: the same arguments give the same results.
- `select_regression_pairs` on 186 stocks × 252 days (17,205 pairs) finishes
  in under 60 seconds on Andrew's PC.
- No network, files, database or other infrastructure; no state kept between
  calls; caller inputs never changed.

## Resources

none — pure local functions on in-memory arrays; no storage, services or
infrastructure.

## Contract

- **Module:** `feature`
- **Public:** `ols_hedge`, `adf_t`, `adf_observations`, `mackinnon_cv`, `ar1_phi`, `select_regression_pairs`, `select_distance_pairs`, `regression_spread`, `distance_spread`, `loss_differentials`, `pool_by_day`, `newey_west_lag`, `dm_test`
- **Signature:** `ols_hedge(log_a: Sequence[float], log_b: Sequence[float]) -> tuple[float, float, list[float]]`; `adf_t(residuals: Sequence[float]) -> float`; `adf_observations(n: int) -> int`; `mackinnon_cv(T: int) -> float`; `ar1_phi(residuals: Sequence[float]) -> float`; `select_regression_pairs(log_prices: ArrayLike, symbols: Sequence[str], cap: int = 20) -> list[dict]`; `select_distance_pairs(log_prices: ArrayLike, symbols: Sequence[str], cap: int = 20) -> list[dict]`; `regression_spread(pair: dict, log_a: Sequence[float], log_b: Sequence[float]) -> list[float]`; `distance_spread(pair: dict, log_a: Sequence[float], log_b: Sequence[float], log_a0: float, log_b0: float) -> list[float]`; `loss_differentials(spread: Sequence[float], sigma: float, phi: float) -> list[tuple[int, float]]`; `pool_by_day(per_pair: Sequence[Sequence[tuple]]) -> list[float]`; `newey_west_lag(n: int) -> int`; `dm_test(D: Sequence[float]) -> dict`
- **Returns:** as R1–R6; plain Python types only (no numpy scalars or arrays in any result).
- **Raises:** `ValueError` as listed under Errors.
- **Side effects:** none.
- **Frozen:** yes

## Do Not

- Do not read, download or touch any market data, holdings or prices.
- Do not change the frozen choices of `Trial3_LR_Pairs.md`: OLS on log prices
  with A first in code-point order; the ADF regression with no constant and
  one lag; MacKinnon's 5% coefficients; at most 20 pairs; |z| ≥ 2 at the
  close; the next-day forecasts φ·s against s; squared-error loss; pooling by
  day; the Newey–West lag rule; the one-sided normal p-value.
- These are this spec's own choices, for Andrew to keep or change: the
  t-statistic's `s²` with `T − 2` degrees of freedom; skipping (not failing
  on) a pair whose regression is singular; ties by `(A, B)`.
- Do not compute verdicts, costs, holds or Sharpe ratios; no CLI and no file
  output. Do not import any other project module; add the module and its
  tests only.

## Target

- codebase `pairs_Tracker`
- path `src/pairs/lrpairs.py`

## Steward

- plan `harness/plans/pairs_Tracker/20261116-094400/plan.json`
