# Epoch 3 of 4, depth: crypto pairs (daily and intraday) and shorter equity holding periods in days, for pairs_Tracker

Epochs 1 and 2 are attached (`Misc/Pairs-LinReg-E1.md`, `Misc/Pairs-LinReg-E2.md`,
each with Claude's verification appended at its end). Epoch 2 set out what a
DRAFT 4 pre-registration must fix for US equities at daily bars, and
recommended a one-way screen on the survivor data already held, with a paid
delisted-inclusive source (Norgate) ready to confirm a pass. This epoch goes
deep on the two other stages, and only on them: **crypto**, and **shorter
holding periods** (for equities and crypto). options_Trader is epoch 4.

**Andrew's rules:** for **US equities**, no intraday trading: every position
is opened on one day and closed on a later one ("allowing for sales accross
days", 2026-11-16 00:25), and "shorter trade frames" means shorter holding
periods measured in days. For **crypto**, intraday is allowed (Andrew, 01:09:
"crypto can skip the intraday restriction as there is no min account
requirements"), so Epoch 1's 5-minute result (Fil and Kristoufek 2020: daily
distance −0.07% a month, 5-minute 11.61% a month gross, "underperform
classical benchmarks") is back in scope and must be tested against real
intraday costs. pairs_Tracker emits signals only; options_Trader would act on
them later. Every new test is a numbered trial (the next is trial 4) with its
own signed pre-registration.

What to answer, from primary sources first (papers, exchange and data-vendor
documentation and terms, CFTC, SEC and NFA pages), with dates:
1. **Crypto pairs, daily and intraday.** Evidence since 2020 for
   cointegration, regression or distance pairs on crypto at daily, hourly and
   minute bars after fees, spreads, slippage and the cost of the short leg;
   whether Fil and Kristoufek's 5-minute result survives realistic maker and
   taker fees, the bid–ask spread and the delay between signal and fill (later
   replications, and what they charged); what "a day" means in a market open
   every hour of the week (which daily close, and why); how often
   cointegration between coins breaks, and what published studies did about
   it.
2. **Crypto data with delisted coins, and the right to use it later.** Which
   sources give daily and minute (or trade and order-book) history that keeps
   delisted or dead coins (exchange
   archives such as Binance's and Kraken's, and vendors such as CoinDesk Data,
   Kaiko, Tardis, CoinMetrics, CoinGecko), their prices, and their terms on
   two separate uses: personal research and backtesting, and **feeding a later
   tool that places live orders**. Binance's public data is CC BY-NC-SA 4.0
   and its §4.2 bars live trading execution (read 2026-11-16); name sources
   whose terms allow the second use, quoting them.
3. **Shorting crypto from the US, intraday and across days.** How a US
   retail account can hold a short leg for minutes or for days: regulated perpetual-style futures (Coinbase
   Derivatives: funding accrues hourly and settles twice daily), dated
   futures, margin borrowing; what each costs per day held, the margin and
   liquidation rules, and what is not available to US persons.
4. **Crypto risks a backtest does not show:** exchange failures, frozen
   withdrawals, auto-deleveraging, delistings mid-trade; their recorded
   frequency from CFTC, SEC, court or exchange sources; how a study should
   charge for them or stop on them.
5. **Shorter holding periods for equities, in days.** Evidence on short-term
   reversal and on pairs held 1 to 10 trading days (Lehmann 1990; Lo and
   MacKinlay 1990; later work on its decay and on costs), how the edge changes
   with the holding period after costs, and what a shorter maximum hold does
   to the number of independent observations and to power on about 586 days.
6. **How trials are counted across stages:** whether equities, crypto and
   each holding period are separate trials in one deflated-Sharpe family or
   separate families, with the sources' reasoning.
7. **Open questions for epoch 4** (options_Trader), ranked.

Out of scope: intraday trading; running anything on Andrew's data; naming
coins or pairs to trade; live trading; tax advice.

file: ../../~~vaults~~/engineering_Journal/Misc/Pairs-LinReg-E1.md
file: ../../~~vaults~~/engineering_Journal/Misc/Pairs-LinReg-E2.md
file: ../../~~vaults~~/engineering_Journal/Projects/pairs_Tracker.md
