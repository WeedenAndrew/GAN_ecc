# Before a signed trial 5: would trial 4's carry rule work on NYMEX heating oil and RBOB gasoline, and how must the test be built?

Andrew, 2026-11-16 21:59: "lets run multiple research runs as many as we need to
secure a potential edge". Trial 4 passed (summary below). The cheapest independent
check is the same rule on the other NYMEX energy contracts in EIA's free file
(PET_PRI_FUT_S1_D), as a new trial signed before any of its prices are looked at.
Find what that trial needs, and every reason it could give a wrong answer.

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

**Hard limit:** do not download, open or compute anything from EIA's price files or
any other heating oil, gasoline or crude price history. EIA's workbook is already on
Andrew's PC, but only its crude oil sheet has been converted; nobody has looked at
the other sheets, and that must stay true until trial 5 is signed. Describe the data
only from documentation, definitions and published work.

What to answer, from primary sources first (EIA's definitions and notes, the CME
rulebook and its history, CFTC, peer-reviewed papers), with the date each was read:

1. **EIA's series.** Which contracts 1-4 series the file holds besides crude (No. 2
   heating oil / ULSD, RBOB, and the older New York Harbor unleaded gasoline), their
   first and last dates, and every splice or contract change: the switch from
   unleaded gasoline to RBOB (2005-2006) and from heating oil to ULSD (2013), and
   what each did to the series. Which of them can be one unbroken trial.
2. **The roll rules.** CME's termination-of-trading rule for each contract over its
   whole history (they differ from crude's 25th-of-the-month rule), with chapter
   numbers, changes and dates, and one-off exceptions.
3. **Evidence.** Published results on carry or backwardation for heating oil and
   gasoline alone, at about a one-month horizon, after 2010 where possible; their
   seasonality (winter heating oil, summer gasoline) and whether seasonal carry
   would make the sign of carry a calendar signal instead.
4. **Dependence on crude.** How correlated these contracts' monthly returns and
   carry signs are with crude's, from published work, and what that means for
   reading a pass: how much independent evidence a pass on products adds to trial 4.
5. **Design.** Whether to test each product alone, or one equal-weight combination
   with crude, and how to count trials either way; power over the usable months;
   pass rule, windows and inconclusive rules that keep trial 4's form. For each
   choice, one sentence of reason.

Out of scope: running anything; naming trades; live trading; tax advice.

file: C:/Users/andre/Desktop/projects/pairs_Tracker/Trial4_Crude_Carry.md
file: C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Misc/Trial4-Crude-Carry-Check.md
file: C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Misc/Pairs-Data-Direction.md
