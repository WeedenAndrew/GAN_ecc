# Day-long option positions on the Monday after a "red Friday": is there an edge, and could Andrew take it?

**The idea (Andrew, 2026-11-16 15:42):** "making day long option positions on
post red friday mondays". Read here as: when the US market closes down on a
Friday (a "red Friday"), open an option position on the following Monday and
hold it for about a day. Two holding forms are in scope (Andrew, 15:4x: research
both, with the rule flagged):
- **(a) same day:** opened and closed on the Monday;
- **(b) across days:** opened Monday, closed Tuesday.

**Andrew's standing rule:** no intraday trading in US equities; positions are
held across days. Form (a) is a day trade, so the answer must say plainly what
that would break: his rule, and the day-trading margin rules (FINRA Rule 4210's
pattern day trader terms and what FINRA Notice 26-10 changes, if anything),
including in a cash account versus a margin account. Crypto is not in scope here.

**Context:** this is for options_Trader, an idea still cooling (to 2026-11-22),
the only part that would ever place orders. Every trade it makes is rated on its
exit (selling to close against holding to expiry, after costs). Epoch 4's map
(attached) covers options data, costs and accounts in general; do not repeat it,
cite it where it applies.

What to answer, from primary sources first (peer-reviewed papers, exchange and
regulator documents, OCC, Cboe, FINRA, SEC, broker and data-vendor pages), with
the date each was read:

1. **The underlying effect.** What the literature finds on Monday returns after
   a down Friday (for example the weekend and Monday effects, and work in the
   line of Abraham and Ikenberry, 1994, on Friday's sign carrying into Monday),
   for US index and ETF returns: size, sign, which part of Monday (overnight gap
   or open to close), and whether it has decayed or reversed since publication,
   in samples after 2010. Say where evidence is thin or contradictory.
2. **What options add or take away.** Over a weekend and on Monday: implied
   volatility and theta behaviour (does the market price the weekend in
   advance?), short-dated and same-day expiries (SPX and SPY Monday expiries,
   0DTE options) and the published evidence on their returns to buyers and
   sellers, bid-ask spreads and fees on short-dated contracts, and how much of a
   one-day stock move survives in an option position after costs. Cover both
   holding forms (a) and (b), and for (b) the overnight risk.
3. **The exit rating for these trades.** For a position held about a day, when
   selling to close beats holding to expiry and the reverse (an option expiring
   Monday or Tuesday), assignment and pin risk at a same-day expiry, and
   cash-settled index options against physically settled ETF options.
4. **The account and the rules.** For a US retail account: whether form (a)
   counts as a day trade, the pattern day trader threshold and what Notice 26-10
   changed, cash-account settlement limits for options (T+1, good-faith and
   free-riding violations), the options approval level each structure needs,
   and per-contract costs at two or three brokers with APIs.
5. **How to test it honestly.** The data needed (daily index or ETF prices for
   the signal; intraday or end-of-day option quotes with bid and ask for the
   trade), whether a signals-only first test is possible on daily prices alone,
   the number of red-Friday Mondays per year (so the minimum history for a
   t-statistic that means something), and the multiple-testing count if several
   thresholds, underlyings or structures are tried.
6. **A verdict on readiness:** what would have to be true for this to become a
   signed test, and what a fail would rule out.

Out of scope: running anything on Andrew's data; naming trades to place; live
trading; tax advice.

file: C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Misc/Pairs-LinReg-E4.md
file: C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Ideas/_Inbox.md
