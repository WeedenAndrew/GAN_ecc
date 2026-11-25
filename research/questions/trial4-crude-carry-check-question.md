# A check of pairs_Tracker's signed trial 4 (crude oil futures carry) before it is built or run

`Trial4_Crude_Carry.md` (attached) was signed by Andrew on 2026-11-16 at 16:36
and is frozen: changes are made only as dated amendments below its last line,
and only before its data is downloaded. Andrew, 16:36: "lets launch a research
module first against it before we move forward". Find every reason the test as
signed could give a wrong, meaningless or uninformative answer, and what an
amendment would fix, before anything is downloaded.

**Hard limit:** do not download, open or compute anything from EIA's price
files or any other crude oil price history. Describe the data only from its
documentation, definitions and published work. Looking at the prices now would
spoil the pre-registration.

What to answer, from primary sources first (EIA's definitions and notes, the
CME/NYMEX rulebook and its history, CFTC filings, peer-reviewed papers), with
the date each was read:

1. **EIA's series.** How EIA builds "contract 1" to "contract 4" for WTI crude
   (RCLC1, RCLC2) over 1983–2024: when contract 2 begins, how days without
   trading are shown, whether the "official daily closing prices at 2:30 p.m."
   were always the closing time and how they relate to NYMEX settlement
   prices, known errors or revisions, why the series ends on 2024-04-05, and
   the file's format (sheets, columns, `.xls` type, whether Python's `xlrd`
   reads it).
2. **The roll rule over the whole history.** Has the termination-of-trading
   rule for NYMEX light sweet crude (CME Rulebook 200102.F, quoted in the
   file) been the same since 1983? Name any change and its date, and any
   one-off exceptions (exchange closures such as September 2001 and October
   2012, holidays). Is there an official list of actual last trading days to
   check the rule against? Will "12 last trading days in every full year" (§ 3)
   hold?
3. **The signal and its evidence.** Published results on time-series carry, or
   backwardation against contango, for crude oil alone at about a one-month
   horizon: the sign and size of the effect, single-commodity Sharpe ratios or
   t-statistics, and results after 2013 (after Koijen et al.'s working paper).
   Separate papers using the same data are not independent; say which overlap.
4. **Power.** Given the published size of the effect for one commodity, the
   t-score to expect over about 470 monthly observations and in each window of
   § 6 (to 1999, 2000–2013, 2014–2024). Can this test pass if the effect is
   real but modest, and is "above 0 in the last window" likely to fail by
   chance alone?
5. **Design flaws.** Anything in §§ 3–6 that could bias the answer: sampling on
   the first business day, holding contract 2 across a roll, months with
   prices at or below 0, the Newey–West lag on non-overlapping months, the
   window rules, survivorship (none expected for one contract series), and
   whether a pass or a fail would mean what § 6 says. For each, an amendment
   in one sentence, or "none needed".
6. **The backup.** For Cboe's VIX futures history (CFE historical data, from
   2013): its terms of use for personal research and for feeding a live-order
   tool, and whether expired contracts are included.

Out of scope: running anything; naming trades; live trading; tax advice.

file: C:/Users/andre/Desktop/projects/pairs_Tracker/Trial4_Crude_Carry.md
file: C:/Users/andre/Desktop/projects/pairs_Tracker/Trial3_LR_Pairs.md
file: C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Misc/Pairs-Data-Direction.md
