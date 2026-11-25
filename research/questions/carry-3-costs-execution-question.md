# What would it really cost Andrew to trade trial 4's monthly crude carry rule, and in which instrument?

Andrew, 2026-11-16 21:59: "lets run multiple research runs as many as we need to
secure a potential edge". Trial 4 passed before costs (summary below). It holds
contract 2 for a month, long or short by the sign of carry, rolling once a month,
with 36% annual volatility. Andrew is a US retail trader with a small account; his
options_Trader project may later trade options. Find what the rule earns after
every real cost, and what account size it needs.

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

What to answer, from exchange, broker and regulator pages first, with the date read:

1. **Instruments**: NYMEX CL, E-mini QM and Micro MCL crude futures (contract size,
   tick value, which months list, whether contract 2 is liquid in each), options on
   them, and crude ETFs/ETNs such as USO and their roll methods. Which can carry out
   "hold contract 2 for the month, long or short" faithfully.
2. **Costs**: commissions and exchange/NFA fees at three or more US retail futures
   brokers; typical bid-ask spread and slippage for contract 2 at the first business
   day of a month; the cost of each monthly trade and roll as a share of notional,
   set against a 0.7-1.0% a month gross edge.
3. **Margin and size**: initial and maintenance margin for one MCL and one CL; the
   account size at which one MCL is a sane position at 36% volatility and a -74%
   past drawdown; what margin calls in April 2020 and March 2022 did to retail
   futures accounts.
4. **Rules**: US retail futures account requirements, the pattern-day-trader rule's
   (non-)application to futures, and the general Section 1256 treatment (as a fact,
   not advice).
5. **Net**: the rule's expected monthly return after costs for each workable
   instrument, and which instrument a trial of the net result should use.

Out of scope: naming trades; telling Andrew to trade; personal tax advice.

file: C:/Users/andre/Desktop/projects/pairs_Tracker/Trial4_Crude_Carry.md
