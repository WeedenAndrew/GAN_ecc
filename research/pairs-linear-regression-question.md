# Epoch 1 of 4, breadth: can linear-regression statistical arbitrage work for pairs_Tracker on equities, crypto or shorter time frames, and what would an options_Trader built on its signals need

Andrew, 2026-11-15 23:50: "lets explore if we can utilize linear regression
for statistical arbitrage and from there explore both crypto and shorter trade
frames if any of those consistently prove I can build an options trader on top
to take advantage". Andrew, 23:53: "pairs_Tracker is the tool the
options_Trader will utilize this doesn't break the rule and keeps it
aligned". So: **pairs_Tracker stays research and monitoring only: it emits
signals, never orders.** A separate, later project, **options_Trader**,
would consume those signals and be the only part that ever trades; it is
built only if a stage below passes.

**This is epoch 1 of a planned four** (Andrew asked for "a deep research run
with various epochs of search"): this run maps the whole ground broadly and
names what it could not settle; epoch 2 goes deep on equities daily and the
design of the first honest test; epoch 3 on crypto and shorter time frames;
epoch 4 on options_Trader. Each later epoch's question is written from this
map's gaps, with this map attached. So end with an explicit list of open
questions per area, ranked by how much they would change the plan.

What has been tried, on record (attached note, Log of 2026-11-14): the
eigenportfolio-residual method (Avellaneda and Lee) on four ETFs' holdings
(VPU, VDE, KRE, VNQ, lists filed before 2019-10-01). Two trials, both
negative: the **existence check** (median residual half-life 31 to 41 trading
days against a band of 2 to 15) and the **persistence test** (a stock fast in
one window is not more likely to be fast in the next: lift 0.92, p = 0.70).
The data on hand: daily prices from Stooq's bulk file, sealed, readable only
for 2017-06-01 to 2019-09-30 (about 590 trading days), 330 symbols, survivors
only (122 names gone since 2019 are missing). The years after 2019 are held
back for an out-of-sample test. The project's proof bar, signed earlier:
out of sample after costs, deflated Sharpe ratio, probability of backtest
overfitting, Benjamini-Hochberg across tests, at least 3 folds, a lockbox
opened once; a loss is a valid result; every trial is counted. Hardware: an
Intel i5, 64 GB RAM, an RTX 2080. Budget: a student's; free data unless
Andrew decides otherwise. He is a US college student.

What to answer, as of November 2026, from primary sources first (peer-reviewed
papers and working papers, exchange and data-vendor documentation and terms,
SEC and FINRA pages), with dates:
1. **The methods.** Linear-regression statistical arbitrage as practised:
   OLS hedge ratios with Engle-Granger or Johansen cointegration, rolling
   versus Kalman-filter hedge ratios, the distance method (Gatev, Goetzmann
   and Rouwenhorst 2006), and regression on a sector ETF. Which is best
   practice for a small, honest study; the known pitfalls (look-ahead in the
   hedge ratio, selecting pairs on the test period, multiple testing across
   many pairs, cointegration that breaks); and what post-2010 evidence says
   after costs (decay; Do and Faff; later replications).
2. **An honest first test on the data already held.** Can about 590 days of
   survivor-only daily prices for 330 US stocks support a pre-registered
   existence test of linear-regression pairs (formation and trading periods,
   how many pairs may be tested, which correction, what power)? Which way does
   the survivorship gap bias such a test? What should its pass and stop rules
   be?
3. **Crypto.** Evidence since 2020 for cointegration or regression pairs on
   crypto assets, daily and intraday, after fees, spreads and (for perpetual
   futures) funding; how shorting works (spot versus perpetuals or margin) and
   what that costs; free historical data (for example Binance's public data)
   with its licence terms and how delisted coins are handled; exchange and
   custody risks that a backtest does not show.
4. **Shorter time frames.** For US equities: free or cheap intraday data, its
   licences, and whether intraday pairs reversion survives costs and slippage
   for a retail account (including the pattern day trader rule). For crypto:
   the same at hourly and minute bars. Where reversion is faster, is it still
   there after costs?
5. **options_Trader, if a strategy passes.** How a separate trading tool
   would consume a statistical-arbitrage signal from a signals-only tool
   (the interface between them: what a signal record must carry); what an
   options expression of such a signal would look like (for example
   defined-risk spreads), the historical options data it needs and what that
   costs, any evidence that it improves results rather than adds cost; what a
   US student needs (options approval levels, margin, the PDT rule); and what
   a paper-trading stage before any live order would need.
6. **A staged plan with stop gates:** the order of stages (equities daily,
   crypto daily, shorter frames, then options_Trader), what must pass before
   each next stage, and how each gate maps onto the proof bar above, counting
   every trial.
7. **Open questions for epochs 2 to 4**, per area, ranked.

Out of scope: running anything on Andrew's data; naming assets to trade;
live trading; tax advice.

file: ../../~~vaults~~/engineering_Journal/Projects/pairs_Tracker.md
