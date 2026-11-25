# How much of trial 4's crude carry edge should Andrew expect to survive, going forward, and what evidence would make it trustworthy?

Andrew, 2026-11-16 21:59: "lets run multiple research runs as many as we need to
secure a potential edge". Trial 4 passed (summary below), but the edge is smaller in
each later window and the last window alone is not significant. Find what the
published record says about how commodity carry and term-structure signals have held
up, and how to discount trial 4's numbers honestly.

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

What to answer, from peer-reviewed papers and working papers first (with the date
read); say which papers share data and so are not independent:

1. **The record**: time-series and cross-sectional commodity carry / backwardation
   results (for example Erb-Harvey, Gorton-Rouwenhorst, Szymanowska et al.,
   Koijen-Moskowitz-Pedersen-Vrugt, Bakshi-Gao-Rossi, Boons-Prado), for crude
   alone and for portfolios; performance after each paper's sample ended and
   after 2013; any reported decay, crowding or capacity estimate.
2. **Why it should exist**: the explanations (hedging pressure, storage and
   convenience yield, inventory, risk premium vs mispricing) and which predict that
   it persists.
3. **Discounts**: post-publication decay estimates (for example McLean-Pontiff),
   multiple-testing haircuts (Harvey-Liu-Zhu; Bailey-Lopez de Prado's deflated
   Sharpe) applied to trial 4's numbers with its 4 trials; a range for the Sharpe
   to expect going forward.
4. **The 2014-2024 window**: what happened to crude's term structure then (shale,
   2020, ETF flows) and whether the weaker result fits a known change.
5. **What would most raise confidence**: rank the next checks (products, later data,
   costs, more markets, a pre-registered variant scan) by how much a pass would add.

Out of scope: running anything; naming trades; live trading; tax advice.

file: C:/Users/andre/Desktop/projects/pairs_Tracker/Trial4_Crude_Carry.md
file: C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Misc/Trial4-Crude-Carry-Check.md
