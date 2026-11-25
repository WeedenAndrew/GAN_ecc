# Epoch 2 of 4, depth: how should pairs_Tracker pre-register an honest linear-regression pairs test on US equities at daily bars, held across days

Epoch 1's map is attached (`Misc/Pairs-LinReg-E1.md`, with Claude's
verification appended at its end). It recommended R1, equities daily on the
data already held behind a feasibility gate (G0), with R2, one paid
delisted-inclusive pull, lined up if the survivorship gap cannot be bounded.
This epoch goes deep on that, and only on it: crypto and shorter frames are
epoch 3, options_Trader epoch 4.

**Andrew's rules, 2026-11-16 00:25:** "I don't wish to take part in intraday
trading, so lets skip the 25k rule, allowing for sales accross days". So
**every position is opened on one trading day and closed on a later one**
(no same-day round trip); intraday trading, the old pattern-day-trader rule
and FINRA's new intraday margin-deficit rule are out of scope. "Shorter trade
frames" now means **shorter holding periods measured in days**, not intraday
bars. pairs_Tracker still emits signals only; options_Trader would act on
them later.

**Settled from the files (see the appended verification):** the next test is
**trial 4** for the deflated Sharpe count (V1's simulation run, the existence
check and the persistence test are trials 1 to 3), unless Andrew rules that a
simulation trial does not count; DRAFT 3's boxes bind its eigen design only,
so a pairs test needs a **DRAFT 4** (or an amendment) before it runs; the price
window is about 586 trading days (2017-06-01 to 2019-09-30), 330 survivor
symbols, 122 names missing; each earlier half-life band belongs to its own
signed test.

What to answer, from primary sources first (the papers themselves, data
vendors' own terms and documentation, SEC, FINRA and broker pages), with
dates:
1. **The pre-registration itself.** What a signed pre-registration for this
   test must fix before data is touched, item by item, with the published
   defaults and their sources: the universe and pair cap (within each fund's
   holdings, as in Do and Faff's within-industry matching); formation and
   trading lengths that fit about 586 days; the hedge ratio (formation-period
   OLS with Engle–Granger) and the distance-method comparator (Gatev,
   Goetzmann and Rouwenhorst); entry, exit and stop thresholds; a maximum
   holding period in days, and a minimum of one night; how a pair is closed
   when a leg stops trading; the cost model (commissions, the spread from the
   Corwin–Schultz estimate already built, short-borrow fees); what counts as
   a pass and what stops the line.
2. **Survivorship, bounded or repaired.** How large is survivorship bias in
   published pairs studies, and can it be bounded on survivor-only data (for
   example by treating every missing name as a worst case)? If it must be
   repaired: which sources give delisted US daily prices for 2017–2019 and
   later (CRSP through WRDS at a university library, Massive, Norgate, Nasdaq
   Data Link's Sharadar, EODHD, others), their prices, and their terms for
   storing the data locally and for use by a later trading tool.
3. **Power.** With about 586 days, how many independent formation and trading
   windows exist, what effect can a signals-shaped G1 test (hit rate,
   calibration, Diebold–Mariano or Giacomini–White) detect, and how the
   out-of-sample folds (post-2019, about 1,790 days) and the lockbox should be
   laid out against the MinTRL of about 684 days.
4. **Multiple testing.** Benjamini–Hochberg or Benjamini–Yekutieli for
   thousands of dependent pairs; the Harvey, Liu and Zhu bar; how the trial
   count enters the deflated Sharpe ratio.
5. **Shorting for a retail account, held across days.** Locates under
   Reg SHO, borrow fees and hard-to-borrow names, what a US retail broker
   charges and shows, and how a backtest should charge for it.
6. **Stooq's bulk-file terms**, if they can be found, for local research use.
7. **Open questions for epochs 3 and 4**, ranked.

Out of scope: running anything on Andrew's data; intraday trading; naming
pairs to trade; live trading; tax advice.

file: ../../~~vaults~~/engineering_Journal/Misc/Pairs-LinReg-E1.md
file: ../../~~vaults~~/engineering_Journal/Projects/pairs_Tracker.md
