# How should Andrew design a pre-registered scan of several carry-rule variants so that a winner can be trusted?

Andrew, 2026-11-16 21:59: "lets run multiple research runs as many as we need to
secure a potential edge". Trial 4 passed (summary below). A logged later idea is a
pre-registered scan of several statistical variations, each one counted as a trial.
The danger is trying variants on the same history until one looks good. Find the
method that lets a scan look for something better without fooling itself.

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

What to answer, from statistics and finance methods papers first, with the date read:

1. **Candidate variants** worth including, each with its reason and published
   support: contracts 2-3 or 1-3 instead of 1-2; sizing by carry's size instead of
   its sign; volatility targeting; a different sampling day; adding heating oil,
   RBOB and other markets; combining carry with momentum. Which are likely to add,
   and which are noise.
2. **Counting and correction**: Bonferroni and Holm, White's reality check,
   Hansen's SPA, Romano-Wolf stepdown, the deflated Sharpe ratio, and false
   discovery rate. Which fits 5-20 correlated variants on about 460 months, with
   the exact rule to write down beforehand.
3. **Holdout**: how to keep data no variant has seen (months after 2024-04, other
   markets) as the final judge, and how big it must be.
4. **Writing it down**: what the signed file must fix before any variant runs
   (the list, the statistic, the correction, the holdout, the stop rule), as a
   one-page outline in the form of Trial4_Crude_Carry.md.

Out of scope: running anything; naming trades; live trading; tax advice.

file: C:/Users/andre/Desktop/projects/pairs_Tracker/Trial4_Crude_Carry.md
file: C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Misc/Trial4-Crude-Carry-Check.md
