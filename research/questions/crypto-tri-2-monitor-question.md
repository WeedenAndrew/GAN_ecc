# Crypto triangular arbitrage 2: what would a free 24/7 monitor need, and how could it log a forward record without spoiling a later trial?

Andrew, 2026-11-18 14:17: "try to hammer down crypto opportunities I like the 24/7 watching ... I can tend to triangular statistical arbitrage a lot more efficiently I believe". He is one person in the US, on a Windows home PC, with a small retail account and a preference for free data. His pairs_Tracker project has run four signed, pre-registered trials (two pairs approaches failed; crude carry passed in trial 4). Every test is signed before its data is looked at, run once, and counted. Set B already mapped crypto funding rates and the spot–perpetual basis (`Misc/SetB-Crypto-Funding-Basis.md`); this set is about triangular arbitrage: cycles such as USD → BTC → ETH → USD on one exchange, priced through the BTC/USD, ETH/USD and ETH/BTC books.

**Hard limit:** open, download or compute nothing from any price, rate or trade history. Describe data and results only from documentation, terms and published work, with the date each was read. Use at most three workers.

1. **Free real-time data:** the public WebSocket and REST market-data APIs of Coinbase Advanced Trade, Kraken and Gemini: what order-book and trade channels exist, rate and connection limits, whether an account or key is needed, and their **terms for personal research use and for logging**.
2. **Running 24/7 on a Windows home PC:** reconnects, clock sync, missed messages and sequence numbers, sleep and update restarts (the PC rebooted overnight for a system update), storage per day for three books, and a simple, robust design. Name maintained open-source libraries (for example ccxt / ccxt.pro) with their licence and Windows support.
3. **A forward log as the honest test bed:** how a monitor could record implied-cross-rate deviations, their duration and the would-be cost of each cycle *going forward only*, so the record is uncontaminated for a pre-registered trial; what has to be fixed and signed before logging starts.
4. **Free history, for completeness:** what historical order-book or trade data the exchanges publish for free, its depth and terms, and what using it would do to a blind trial.

If a source shows the question rests on a wrong premise, end with one PIVOT line naming the one lookup that would settle it.

Out of scope: trading, naming trades, telling Andrew to trade; personal tax advice.
