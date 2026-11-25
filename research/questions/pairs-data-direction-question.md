# pairs_Tracker after three fails: which data to hold next, and what it opens

pairs_Tracker has failed three signed trials on the data it holds: the existence
check and the persistence test (eigen-portfolio residuals, 2026-11-14) and
trial 3 (linear-regression pairs, 2026-11-16, attached: on 332 signal days the
spread's AR(1) forecast lost to a random walk, z = -10.2, in every fund and
every window; pairs that looked cointegrated over a formation year did not stay
so for the next six months; the distance method failed the same way).

**What it holds now:** daily Stooq prices for the stage A holdings of four
sector ETFs (VPU, VDE, KRE, VNQ), 2017-06-01 to 2019-09-30, survivors only (122
names missing), fund lists filed in 2019 (not point in time). Nothing after
2019-09-30 is read until a lockbox is opened under a signed rule.

**Andrew, 2026-11-16 15:26:** "perhaps if we change what we hold then that
allows me a direction to point and a vector to start from". Also logged (15:22):
a later scan across several statistical or signal variations, which will be
pre-registered and counted as trials.

**Fixed rules:** pairs_Tracker emits signals only; options_Trader, a separate
later project, places orders and owns holds, exits and costs. No intraday
trading in US equities (positions held across days); crypto may be intraday. A
data source that will feed a tool placing live orders must allow that in its
terms. Every new test is signed before it runs, and every variation counts as a
trial.

What to answer, from primary sources first (vendor documentation, prices and
terms pages, exchange and regulator documents, peer-reviewed papers), with the
date each was read:

1. **Candidate data sets.** For each, what it is, its history, its price for a
   single person (monthly and one-off), whether it includes delisted or dead
   instruments, whether it is point in time, and its terms for personal research
   and for feeding a live-order tool. At least: delisted-inclusive US equities
   (Norgate, CRSP through a library, others); longer or wider US equity history;
   ETF-against-ETF data (sector, country, factor ETFs); share classes and dual
   listings (for example ADR against home listing); futures (calendar and
   inter-commodity spreads, continuous-contract construction); FX; crypto spot
   and perpetuals across venues (funding rates, basis); listed options data
   (implied volatility, skew); fundamentals and point-in-time holdings (for
   example SEC N-PORT).
2. **What each opens.** Which relative-value or signal families each data set
   makes testable that the current data cannot (for example pairs on
   structurally linked instruments, basis and carry, lead-lag, volatility
   relative value, mean reversion of ETF premiums to NAV), with the published
   out-of-sample evidence after 2010, after costs, and whether the effect has
   decayed. Say where evidence is thin.
3. **Why the current tests may have failed.** From the literature: is the
   breakdown of cointegration out of sample, as trial 3 found, typical for
   same-sector US stock pairs since the 2000s, and which data or pair
   constructions (economically linked legs, shorter formation, regime filters)
   have been shown to hold up better?
4. **A ranked shortlist** of at most three data choices as the next starting
   point, each with: the cost to get it, the first signals-only test it allows
   (one sentence), the survivorship and look-ahead risks, and what a fail on it
   would rule out.

Out of scope: running anything on Andrew's data; naming trades or tickers to
buy or sell; live trading; tax advice.

file: C:/Users/andre/Desktop/projects/pairs_Tracker/Trial3_LR_Pairs.md
file: C:/Users/andre/Desktop/projects/pairs_Tracker/results/trial3/trial3-20261116T170733Z.json
file: C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Projects/pairs_Tracker.md
file: C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Misc/Pairs-LinReg-E1.md
file: C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Misc/Pairs-LinReg-E2.md
file: C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Misc/Pairs-LinReg-E3.md
file: C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Misc/Pairs-LinReg-E4.md
file: C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Misc/Pairs-Reality-Check.md
