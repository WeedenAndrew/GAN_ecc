# Feature: eigenportfolios and cumulative residuals, in pairs_Tracker

Written 2026-11-14 by Claude from pairs_Tracker's signed
`Pre_Registration.md` (sha256 970b56ab…, § 2) and frozen `ETF_Pick_Rule.md`
(sha256 00b68975…, § 2 steps 1–3: how the half-life gate is computed).
This spec builds pure functions on arrays; it reads no file and no market
data. The half-life itself comes from the existing `src/pairs/arp.py` and
`halflife.py`, applied to this module's output by a separate, logged step.

## What it must do

Returns are given as a 2-D array, one row per **day** (in date order) and one
column per stock, daily simple returns. numpy is allowed; every vector and
matrix step is one matrix operation over all stocks (no Python loop over
stocks), as the DoD's "Vectors kept as matrices" box asks.

### R1 — the Marchenko–Pastur edge

`mp_edge(n_stocks, n_days)` returns (1 + √(n_stocks / n_days))².

### R2 — the eigenportfolios

`eigenportfolios(returns)` on a window of T days × N stocks:

1. Each stock's mean and standard deviation over the window (sample
   standard deviation, `ddof=1`); the standardised returns Y = (R − mean) / sd.
2. The correlation matrix C = Yᵀ·Y / (T − 1), and its eigenvalues and
   eigenvectors (`numpy.linalg.eigh`), sorted by eigenvalue, largest first.
3. **k** = the number of eigenvalues above `mp_edge(N, T)`, and at least 1.
4. **Signs fixed:** each eigenvector is multiplied by −1 if the sum of its
   components is below 0 (if the sum is exactly 0: if its first non-zero
   component is below 0).
5. **Weights:** for each of the first k eigenvectors v, the eigenportfolio's
   weight on stock i is vᵢ / sdᵢ (Avellaneda and Lee).

Return a dict with exactly these keys: `k` (int), `eigenvalues` (all N, a
list, largest first), `weights` (a list of k lists of N floats).

### R3 — cumulative residuals

`cumulative_residuals(returns, weights, start, loadings_window, x_window)`
on a T_total × N returns array, with the weights from R2 (fitted on days
before `start`). The eigenportfolio returns are F = returns · Wᵀ (one column
per eigenportfolio). For each day s = start, start + 1, …, start + x_window − 1:

1. Over the days s − loadings_window … s − 1, regress each stock's returns
   on a constant and the k eigenportfolio returns by ordinary least squares
   (all stocks in one solve, `numpy.linalg.lstsq`), giving each stock's
   intercept a and loadings β.
2. The residual at s is returns[s] − (a + F[s]·β) for every stock. Nothing
   from day s on is used to fit a and β.

X is the running sum of those residuals over the x_window days: X[0] is the
residual at `start`, X[j] = X[j−1] + the residual at start + j. Return X as
a list of N lists of x_window floats (one list per stock, in column order).

## Errors

Raise `ValueError` for:

- `mp_edge`: n_stocks or n_days below 1.
- `eigenportfolios`: not 2-D; fewer than 3 days or fewer than 2 stocks; any
  value not finite; a stock whose standard deviation is 0.
- `cumulative_residuals`: not 2-D; weights not k lists of N values; start <
  loadings_window; start + x_window > the number of days; loadings_window <
  k + 2; x_window < 1; any value not finite.

Booleans are not numbers anywhere here: `True` or `False` in place of a
number is a `ValueError`.

## Edge cases

- k is at least 1 even when no eigenvalue is above the edge.
- The eigenvalues sum to N (the trace of a correlation matrix), to rounding.
- Two calls with the same input give the same weights, signs included.
- A stock whose returns are an exact linear combination of the
  eigenportfolio returns plus a constant has residuals 0 (to rounding).

## Examples

- `mp_edge(1, 1)` → `4.0`
- `mp_edge(4, 1)` → `9.0`
- `mp_edge(0, 252)` raises `ValueError`
- `eigenportfolios([[0.01, 0.02], [0.02, 0.01]])` raises `ValueError`
- `eigenportfolios([[0.01, 0.0], [0.02, 0.0], [0.03, 0.0]])` raises `ValueError`
- `cumulative_residuals([[0.01, 0.02], [0.02, 0.01], [0.0, 0.01]], [[1.0, 1.0]], 1, 3, 1)` raises `ValueError`

## Non-functional

- Python standard library and numpy (pinned 2.5.4 in pairs_Tracker's
  `requirements.txt`) only; no other dependency, no change to
  `pyproject.toml` or `requirements.txt`.
- Deterministic: the same arguments give the same results.
- For 186 stocks: `eigenportfolios` on 252 days, and `cumulative_residuals`
  with loadings_window 60 and x_window 120 on 432 days, each finish in under
  10 seconds on Andrew's PC.
- No network, files, database or other infrastructure; no state kept between
  calls; caller inputs never changed.

## Resources

none — pure local functions on in-memory arrays; no storage, services or
infrastructure.

## Contract

- **Module:** `feature`
- **Public:** `mp_edge`, `eigenportfolios`, `cumulative_residuals`
- **Signature:** `mp_edge(n_stocks: int, n_days: int) -> float`; `eigenportfolios(returns: ArrayLike) -> dict`; `cumulative_residuals(returns: ArrayLike, weights: Sequence[Sequence[float]], start: int, loadings_window: int = 60, x_window: int = 120) -> list[list[float]]`
- **Returns:** as R1–R3; plain Python types only (no numpy scalars or arrays in any result).
- **Raises:** `ValueError` as listed under Errors.
- **Side effects:** none.
- **Frozen:** yes

## Do Not

- Do not read, download or touch any market data, holdings or prices.
- Do not change the signed and frozen choices: the 252-day correlation of
  standardised returns, k by Marchenko–Pastur with λ₊ = (1 + √(N/252))², the
  weights vᵢ / sdᵢ, 60-day loadings with nothing from day s on, X as the
  running sum over T = 120 days. These are this spec's own choices, for
  Andrew to keep or change: the sample standard deviation (`ddof=1`); the
  sign rule; an intercept in the loadings regression, left out of the
  residual; X starting from the residual at `start` (not from 0).
- Do not compute half-lives, signals, scores, floors, the pick or anything
  over time beyond R3; no CLI and no file output.
- Do not import any other project module; do not edit any existing file in
  pairs_Tracker; add the module and its tests only.

## Target

- codebase `pairs_Tracker`
- path `src/pairs/eigen.py`

## Steward

- plan `harness/plans/pairs_Tracker/20261114-131633/plan.json`
