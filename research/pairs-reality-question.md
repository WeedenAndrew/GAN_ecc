# Is pairs_Tracker's R4 plan realistic, for an eigenportfolio and mean-reversion watch that emits signals only

Andrew, 2026-11-06: "check the reality of my projects plan ... restrict it to
only the pairs_Tracker goal such as the mean reversion and eigenportofolio
watch". The goal is a watch, not a trader: "this is simply an establishment
of data and signals it isn't an actual trader". Signals only, no orders, no
broker, no live money.

The plan (signed 2026-10-30, route R4 from the earlier map, which is attached):
one ETF; its holdings from SEC N-PORT by filing date, behind point-in-time
guards; the holdings' eigenportfolios from past data only; one stock's
residual; its half-life with a bias correction and a bootstrap CI; z-score
signals (the frozen baseline, R1). Then a challenger (R4): a small network on
CPU over 30-day residual windows, trained walk-forward (1,000-day window,
retrained every 125 days). A proof bar written before any result: out of
sample after costs, deflated Sharpe, probability of backtest overfitting,
Benjamini-Hochberg, at least 3 folds, a lockbox opened once. A loss is a
valid result. Hardware: an Intel i5, 64 GB RAM, an RTX 2080. Budget: a
student's; free data unless Andrew decides otherwise.

What to check against reality, as of November 2026, with sources:
1. Data. Is about 7 years of N-PORT (Oct 2019 to Sep 2026) enough for a
   1,000-day window, 125-day steps, at least 3 folds, the "test window at
   least 4x the half-life's upper bound" rule and a lockbox? Do the arithmetic.
   What is N-PORT's real public-release lag? Which free daily-price sources
   still work in 2026, and what do they do about delisted stocks?
2. The method. Does a single-ETF eigenportfolio residual still mean-revert
   out of sample in recent years (post-2015 evidence), after costs? What do
   recent replications say about decay?
3. Statistical power. With one residual and a handful of folds, can deflated
   Sharpe and PBO reach a verdict at all, or is "inconclusive" the likely
   outcome? What sample would they need?
4. The challenger. Is a small CPU network on 30-day residual windows likely to
   beat an OU or z-score baseline on this little data? What does the
   literature show for small models and short histories?
5. The watch itself. For a monitoring tool that only emits signals, which
   parts of the proof bar matter, and which are built for a trading strategy?
   What would a realistic, honest first result look like?
6. Effort. A rough, sourced effort for a student building R1 and R4 by hand.

Out of scope: the certifications, Phase 2 (PostgreSQL, Go, Kubernetes, cloud),
custom_Database, Studier.

file: ../../~~vaults~~/engineering_Journal/Projects/pairs_Tracker.md
file: ../../pairs_Tracker/Spec_Addendum_R4_Draft.md
file: ../../~~vaults~~/engineering_Journal/Misc/Pairs-Eigen-Direction.md
file: ../../pairs_Tracker/Math_Spec_Draft.md
file: ../../pairs_Tracker/Project_Plan_Draft.md
file: ../../pairs_Tracker/src/pairs/integrity.py
dir:  ../../pairs_Tracker
