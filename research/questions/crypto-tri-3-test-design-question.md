# Crypto triangular arbitrage 3: how would one signed trial judge a statistical triangular-arbitrage rule, and what would kill the idea?

Andrew, 2026-11-18 14:17: "try to hammer down crypto opportunities I like the 24/7 watching ... I can tend to triangular statistical arbitrage a lot more efficiently I believe". He is one person in the US, on a Windows home PC, with a small retail account and a preference for free data. His pairs_Tracker project has run four signed, pre-registered trials (two pairs approaches failed; crude carry passed in trial 4). Every test is signed before its data is looked at, run once, and counted. Set B already mapped crypto funding rates and the spot–perpetual basis (`Misc/SetB-Crypto-Funding-Basis.md`); this set is about triangular arbitrage: cycles such as USD → BTC → ETH → USD on one exchange, priced through the BTC/USD, ETH/USD and ETH/BTC books.

**Hard limit:** open, download or compute nothing from any price, rate or trade history. Describe data and results only from documentation, terms and published work, with the date each was read. Use at most three workers.

1. **The one statistic:** for a rule that trades when the implied cross rate deviates by more than a fixed threshold and exits on reversion or a time stop, what single statistic a pre-registered trial should judge (net return per cycle after fees and spread, hit rate, Sharpe of the daily P&L), and how fees, partial fills and latency enter it.
2. **Power:** how many cycles or days of a forward log are needed to detect a realistic net edge, from published deviation sizes and their variability; state the inputs and mark the arithmetic as an estimate.
3. **Trial accounting:** how the threshold, holding period and triangle choice are fixed before the data (this is Andrew's fifth or later trial), and how multiple triangles are corrected for (for example Holm).
4. **What would kill it:** the strongest evidence or reason against the idea for a home retail trader (fees, competition, latency, exchange rules against certain order patterns), and whether it sinks the idea outright.

If a source shows the question rests on a wrong premise, end with one PIVOT line naming the one lookup that would settle it.

Out of scope: trading, naming trades, telling Andrew to trade; personal tax advice.
