# Set B3: beyond crude, which futures term-structure and currency carry edges are testable for a US retail trader?

Andrew, 2026-11-17 02:22: "launch set B". His pairs_Tracker project has run four
signed, pre-registered trials: eigen-residual and linear-regression pairs on US
equities failed (trial 3 bars re-running linear-regression pairs on US equities at
daily bars); crude oil futures carry passed (trial 4: 463 months 1985-2024, mean 1.01%
a month gross, p 0.0076, Sharpe 0.34; research since then puts its forward Sharpe at
about 0.10-0.25, with most of its return being long crude). Set B looks for OTHER
edges to test the same way. Andrew is one person in the US, on a Windows home PC,
with a small retail account and a preference for free or cheap data. Every test is
signed before its data is looked at, run once, and counted as a trial (4 so far).

**Hard limit:** do not download, open or compute anything from any price, rate or
trade history. Describe data and results only from documentation, terms and published
work. Looking at the data now would spoil the pre-registration.

For every edge, answer from primary sources first (papers, exchange and regulator
pages, provider terms), with the date each was read:
- the evidence: sign, size, Sharpe or t, sample, and results after 2015 and after costs;
- why it should exist (risk premium, constraint, behaviour) and whether it has decayed;
- the data Andrew would need: source, price, history, licence for personal research
  and for an order tool, survivorship and point-in-time issues;
- costs and capacity for a small retail account, and the account size needed;
- legal, tax, platform or rule barriers for a US retail trader;
- how a signed trial would be built (the one statistic, the windows, the trial count)
  and its power over the data that exists.

The edges to cover: calendar-spread and carry signals in natural gas, grains, metals, VIX futures (Cboe licence needed for its data), and Treasury futures; FX carry through CME currency futures or a retail FX account (US leverage rules, NFA). Say which overlap with trial 4's crude carry (so would not be independent evidence) and which are different mechanisms; and for VIX, the term-structure roll premium and its tail risk (February 2018).

Out of scope: running anything; naming trades; telling Andrew to trade; personal tax advice.

file: C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Misc/Pairs-Data-Direction.md
file: C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Misc/Pairs-Reality-Check.md

file: C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Misc/Carry-Evidence-Decay.md
