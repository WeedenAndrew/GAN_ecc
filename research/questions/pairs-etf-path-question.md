# Is DRAFT 3 a smart path for pairs_Tracker, which industry ETFs fit it, and does it scale to the whole market by industry

Andrew, 2026-11-06 04:23: "review if this is a smart path and or if there
exists etf's that move like this eventually I hope to apply this to the entire
market and being able to seperate it by industry, and other various forms of
data to identify the outliers and mark any potential reversions".

The project is a watch, not a trader: signals only, no orders, no broker, no
live money. The path is DRAFT 3 of the Definition of Done, in the attached
project note (not signed yet): one industry ETF; its holdings from SEC N-PORT
by filing date; eigenportfolios and every holding's residual computed as
matrices per date; half-lives with a bias correction; z-score signals frozen as
the baseline; a pairs graph of the strongest residual relations kept as a
watch, never as a screen; a small CPU network as an exploratory challenger,
judged on forecast error, hit rate and calibration; trading figures reported,
not gates. The earlier reality check (attached) found about 1,759 trading days
of N-PORT history, so 3 folds of 125 days plus a 59-102-day lockbox.

What to answer, as of November 2026, with sources:
1. The path. Is DRAFT 3 sound for a mean-reversion and eigenportfolio watch?
   What would a quant researcher change, add or drop? Is the pairs graph (a
   dated adjacency matrix of residual relations) a sound design, and how do
   published works build such graphs (correlation thresholds, partial
   correlation, graphical lasso, minimum spanning trees)?
2. Industry ETFs that fit. Which US industry or sector ETFs file Form N-PORT
   with history from Oct 2019, hold enough stocks for eigenportfolios and a
   pooled challenger (say 50 or more), hold liquid stocks, and are likely to
   show more residual (idiosyncratic) variance than a broad index? Give each
   candidate's issuer, holdings count and its date, and the source. Note that
   more residual variance is not the same as more alpha: say what evidence
   exists either way.
3. Scaling to the whole market. When the watch grows from one ETF to the whole
   US market, split by industry: how do published methods do it (Avellaneda and
   Lee's ETF factors per industry, whole-market PCA, industry plus statistical
   factors, the GOPZ cross-section)? Which industry classification is free and
   point-in-time (SIC codes from EDGAR, GICS, others), and which is not?
4. Other data for spotting outliers. Which other data, free or cheap, is used to
   flag a stock that has moved away from its peers (volume, filings, earnings
   dates, short interest, fund holdings), and how is an outlier told apart from
   a real repricing that will not revert (news, earnings, mergers)?
5. Data at market scale. What breaks at ~4,000+ stocks with free data: price
   source limits, delisted stocks, the N-PORT approach (which only covers fund
   holdings), compute on an i5 with 64 GB RAM. Do the matrix sizes as
   arithmetic.
6. Order. Which steps of DRAFT 3 carry over unchanged to the whole market, and
   which would need redoing, so the one-ETF build does not trap the later one?

Out of scope: the certifications, Phase 2's cloud and infrastructure work,
custom_Database, Studier.

file: ../../~~vaults~~/engineering_Journal/Projects/pairs_Tracker.md
file: ../../~~vaults~~/engineering_Journal/Misc/Pairs-Reality-Check.md
file: ../../pairs_Tracker/Spec_Addendum_R4_Draft.md
file: ../../pairs_Tracker/Math_Spec_Draft.md
file: ../../pairs_Tracker/Project_Plan_Draft.md
dir:  ../../pairs_Tracker
