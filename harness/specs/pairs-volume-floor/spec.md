# Feature: the volume-floor scan, in pairs_Tracker

Written 2026-11-14 by Claude from pairs_Tracker's frozen
`Volume_Floor_Tool_Spec.md` (sha256 0ee81a80…, "Method of record: the exact
scan") and `ETF_Pick_Rule.md` (sha256 00b68975…, § 1 gates; § 3 the
existence check). Andrew: "lets utilize the legacy data for confirmation of
existence of strategy". This spec builds pure functions on arrays; it reads
no file and no market data. Applying them to the stored prices is a separate,
logged step. The gradient-descent lesson is not part of this spec.

## What it must do

All inputs are rectangular: one row per stock, one column per trading day,
the same days for every stock, in date order. numpy is allowed.

### R1 — the Corwin–Schultz estimate per day

`cs_spread(high, low)`, for one stock's daily highs and lows (two lists of
the same length n): a list of n values. Element 0 is `None`. For each day
t ≥ 1, from days t−1 and t (Corwin and Schultz 2012, without the overnight
adjustment):

    beta  = ln(H[t-1]/L[t-1])**2 + ln(H[t]/L[t])**2
    gamma = ln(max(H[t-1], H[t]) / min(L[t-1], L[t]))**2
    k     = 3 - 2*sqrt(2)
    alpha = (sqrt(2*beta) - sqrt(beta)) / k - sqrt(gamma / k)
    S     = 2*(exp(alpha) - 1) / (1 + exp(alpha))

Element t is S, a plain float (it may be negative or zero).

### R2 — each stock's share and reliability

`share_and_reliability(close, high, low, volume)`, four 2-D arrays
(stocks × days, days ≥ 2): two lists, one value per stock.

- **share:** the stock's mean daily dollar volume (close × volume, averaged
  over the days) divided by the sum of every stock's mean daily dollar
  volume. The shares sum to 1.
- **reliability:** the fraction of the days on which the stock's volume is
  above 0 **and** its R1 estimate for that day is above 0. Day 0 has no
  estimate, so it never counts as reliable, and it stays in the denominator.

### R3 — the exact scan

`scan(share, reliability, funds, eps, min_holdings)`. `funds` maps a fund's
name to the list of row indexes of its holdings (a stock may be in several
funds).

- **floors:** every distinct value of `share`, ascending. For a floor f the
  kept set K(f) is every stock with share ≥ f, and R(f) is the mean
  reliability over K(f).
- **near_best:** every floor with R(f) ≥ max R − eps, ascending (it may have
  gaps).
- **floor:** the lowest floor in near_best that leaves at least
  `min_holdings` stocks of at least one fund in K(f); `None` if there is none.
- **kept:** for each fund, how many of its stocks are in K(floor) (0 for
  every fund when floor is `None`).
- **boundary:** for each fund, the highest floor (of `floors`) that still
  leaves at least `min_holdings` of its stocks; `None` if no floor does.

Return a dict with exactly these keys: `floors`, `R` (the R(f) values, in
the order of `floors`), `near_best`, `floor`, `kept`, `boundary`. Every
number is a plain Python float or int, every list a plain list, every map a
plain dict.

### R4 — stability

`stability(close, high, low, volume, funds, eps, min_holdings, block, draws, seed)`:
the full-data floor F is R3 on R2 of all the days.

- **halves:** R2 and R3 on the first ⌊days/2⌋ days and on the remaining
  days, separately; for each half, whether F is in that half's near_best.
- **bootstrap:** `draws` draws with one `numpy.random.default_rng(seed)`.
  Each draw picks ⌈days/block⌉ block starts with
  `rng.integers(0, days - block + 1, size=...)`, joins those blocks of
  `block` consecutive days in the order drawn, and keeps the first `days`
  of them; the same days for every stock. R2 and R3 on the draw; record
  whether F is in that draw's near_best.

Return a dict with exactly these keys: `floor` (F), `first_half` and
`second_half` (True or False; False when F is `None`), `bootstrap_inside`
(the fraction of draws with F inside), and `trials` (the total number of
floors evaluated by every scan this call ran, the full-data scan included).

## Errors

Raise `ValueError` for:

- `cs_spread`: lists of different lengths or of length 0; a high or low that
  is not finite or not above 0; a high below its day's low.
- `share_and_reliability`: arrays of different shapes, not 2-D, fewer than 2
  days or no stocks; any value not finite; a close, high or low not above 0;
  a negative volume; a high below its low; every stock with zero dollar
  volume.
- `scan`: share and reliability of different lengths or empty; a fund with
  no holdings or an index out of range; eps < 0; min_holdings < 1.
- `stability`: block < 1 or block > days; draws < 1; anything R2 or R3
  refuses.

Booleans are not numbers anywhere here: `True` or `False` in place of a
number is a `ValueError`.

## Edge cases

- A day whose high equals its low on both days gives S = 0.0, which is not
  above 0.
- Ties in share are one floor; K(f) uses ≥, so tied stocks are kept or
  dropped together.
- The highest floor keeps at least one stock, so R is defined at every floor.
- With one stock, floors and R have one element each.
- `stability` with the same arguments returns the same dict every time.

## Examples

- `cs_spread([10.0, 10.0], [10.0, 10.0])` → `[None, 0.0]`
- `cs_spread([10.0], [11.0])` raises `ValueError`
- `cs_spread([10.0, 10.0], [10.0])` raises `ValueError`
- `scan([0.5, 0.3, 0.2], [1.0, 0.5, 0.0], {"A": [0, 1, 2]}, 0.25, 2)` → `{"floors": [0.2, 0.3, 0.5], "R": [0.5, 0.75, 1.0], "near_best": [0.3, 0.5], "floor": 0.3, "kept": {"A": 2}, "boundary": {"A": 0.3}}`
- `scan([0.5, 0.3, 0.2], [1.0, 0.5, 0.0], {"A": [0, 1, 2]}, 0.0, 2)` → `{"floors": [0.2, 0.3, 0.5], "R": [0.5, 0.75, 1.0], "near_best": [0.5], "floor": None, "kept": {"A": 0}, "boundary": {"A": 0.3}}`
- `scan([0.5, 0.3, 0.2], [1.0, 0.5, 0.0], {"A": [0, 1, 2]}, -0.1, 2)` raises `ValueError`
- `scan([0.5, 0.3, 0.2], [1.0, 0.5, 0.0], {"A": [0, 3]}, 0.25, 2)` raises `ValueError`
- `scan([0.5, 0.3, 0.2], [1.0, 0.5, 0.0], {"A": []}, 0.25, 2)` raises `ValueError`

## Non-functional

- Python standard library and numpy (pinned 2.5.4 in pairs_Tracker's
  `requirements.txt`) only; no other dependency, no change to
  `pyproject.toml` or `requirements.txt`.
- Deterministic: the same arguments give the same results.
- `stability` with 330 stocks, 252 days, block 21 and 200 draws finishes in
  under 60 seconds on Andrew's PC.
- No network, files, database or other infrastructure; no state kept between
  calls; caller inputs never changed.

## Resources

none — pure local functions on in-memory arrays, with a seeded random
generator; no storage, services or infrastructure.

## Contract

- **Module:** `feature`
- **Public:** `cs_spread`, `share_and_reliability`, `scan`, `stability`
- **Signature:** `cs_spread(high: Sequence[float], low: Sequence[float]) -> list[float | None]`; `share_and_reliability(close: ArrayLike, high: ArrayLike, low: ArrayLike, volume: ArrayLike) -> tuple[list[float], list[float]]`; `scan(share: Sequence[float], reliability: Sequence[float], funds: dict[str, list[int]], eps: float = 0.02, min_holdings: int = 50) -> dict`; `stability(close: ArrayLike, high: ArrayLike, low: ArrayLike, volume: ArrayLike, funds: dict[str, list[int]], eps: float = 0.02, min_holdings: int = 50, block: int = 21, draws: int = 200, seed: int = 20261113) -> dict`
- **Returns:** as R1–R4; plain Python types only (no numpy scalars or arrays in any result).
- **Raises:** `ValueError` as listed under Errors.
- **Side effects:** none.
- **Frozen:** yes

## Do Not

- Do not read, download or touch any market data, holdings or prices.
- Do not change the frozen choices: the pooled relative share, the
  reliability objective, the exact scan over every distinct share, ε = 0.02,
  the lowest floor in the near-best range leaving ≥ 50 holdings in a fund, a
  21-day block bootstrap of 200 draws. These are this spec's own choices, for
  Andrew to keep or change: the Corwin–Schultz estimate without the
  overnight adjustment; a day's estimate from that day and the day before;
  "positive" meaning above 0; the halves as ⌊days/2⌋ and the rest; the
  bootstrap's draw rule; seed 20261113 (the frozen file says "seed fixed"
  and gives no value).
- Do not add the gradient-descent lesson, the ETF score, the pick, a CLI or
  any file output.
- Do not import any other project module; do not edit any existing file in
  pairs_Tracker; add the module and its tests only.

## Target

- codebase `pairs_Tracker`
- path `src/pairs/floor.py`

## Steward

- plan `harness/plans/pairs_Tracker/20261114-131633/plan.json`
