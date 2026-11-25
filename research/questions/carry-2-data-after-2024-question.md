# Where can Andrew get NYMEX futures prices after 2024-04-05 (where EIA's series stops) to test trial 4's carry rule on data no one has seen?

Andrew, 2026-11-16 21:59: "lets run multiple research runs as many as we need to
secure a potential edge". Trial 4 passed on EIA's history, 1985 to 2024-04-05
(summary below). EIA's futures series stops there, so the months since then are
data nobody on this project has looked at: the cleanest out-of-sample check. A
wider set of commodities (metals, grains, natural gas, softs, livestock) would also
allow carry across many markets, which is where published carry results are
strongest. Andrew is one person on a home PC; free or cheap matters.

Trial 4 (signed, frozen, run once on 2026-11-16, result of record PASS): the sign of
crude oil carry (F1/F2 - 1, EIA NYMEX WTI contracts 1 and 2) on the first business
day of each month, held in contract 2 for the month (long in backwardation, short
in contango). 463 used months, 1985-03 to 2024-02, before costs: mean 1.01% a month,
Newey-West (lag 5) z 2.43, one-sided p 0.0076, annual Sharpe 0.34; windows: to 1999
1.32% (p 0.031), 2000-2013 0.88% (p 0.082), 2014-2024 0.74% (p 0.20, 95% interval
-1.4% to +2.9% a month). Long months 1.83% (220), short months +0.27% (243). Holding
contract 2 every month: 0.72% a month, Sharpe 0.24. Annual volatility 36%, worst
drawdown -74% (to 2021-01), 81 months under water (2009-02 to 2015-11), 17 losing
years of 40, 2020 -52%. Hit rate 55%. Smallest Sharpe the test was powered to find:
0.40. Trials so far: 4 in all variants, 1 in commodity futures.

**Hard limit:** do not download or compute any futures prices. Describe sources
only from their own pages, terms and documentation.

What to answer, with prices and terms read from each provider's own pages (and the
date read):

1. **Sources** of daily settlement prices for individual NYMEX WTI crude contracts
   (not only a continuous front-month series) from 2024 to now: CME itself
   (DataMine, daily settlement reports, delayed data), data vendors (for example
   Norgate, CSI Data, Barchart, Databento, Nasdaq Data Link, Stooq, Quandl
   successors), and brokers' APIs. For each: price, history length, whether expired
   contracts are kept, settlement vs close, file format, and its licence terms for
   personal research and for feeding an order tool.
2. **The same for heating oil, RBOB** and for a broad commodity set (at least 15
   markets), with history back to 2000 or earlier.
3. **Checks**: how to confirm a new source matches EIA's numbers on their overlap
   (before 2024-04-05) without opening EIA's products sheets, and what differences
   to expect (closing time, settlement method).
4. **The out-of-sample test**: how many months exist from 2024-04 to now, the power
   of trial 4's rule over them at Sharpe 0.2-0.4, and whether to wait (and how long)
   before running it.
5. A ranked shortlist of at most three sources, with the reason for each.

Out of scope: running anything; naming trades; live trading; tax advice.

file: C:/Users/andre/Desktop/projects/pairs_Tracker/Trial4_Crude_Carry.md
file: C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Misc/Pairs-Data-Direction.md
