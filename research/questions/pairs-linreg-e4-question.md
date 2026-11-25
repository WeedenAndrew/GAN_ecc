# Epoch 4 of 4, depth: what options_Trader needs to act on pairs_Tracker's signals, and how each trade's exit should be rated

Epochs 1 to 3 are attached, each with Claude's verification appended at its
end (`Misc/Pairs-LinReg-E1.md`, `E2`, `E3`, and E3's second map). Their
convergent recommendation: the first stage is **US equities, linear-regression
pairs at daily bars, with a maximum hold measured in days**, pre-registered as
trial 4 in a signed DRAFT 4, run as a one-way screen on survivor data with a
delisted-inclusive source (Norgate) to confirm a pass. Crypto is blocked for
live use until a data source's terms allow feeding a live-order tool.

**The architecture (Andrew, 2026-11-15 23:53):** "pairs_Tracker is the tool the
options_Trader will utilize this doesn't break the rule and keeps it aligned".
pairs_Tracker emits signals only; **options_Trader** is a separate, later
project, the only part that places orders, built only if a pairs_Tracker stage
passes its signed gates. **Andrew's rules:** no intraday trading in US
equities (positions held across days; the day-trading margin rules are out of
scope); crypto may be intraday. **Every options_Trader trade is rated on its
exit** (2026-11-16 00:25: "rating on selling the options contract vs
completing it"): selling the contract to close before expiry, against holding
it to expiry (exercise or assignment), after costs.

What to answer, from primary sources first (OCC, Cboe, FINRA, SEC, broker and
data-vendor documentation and terms, peer-reviewed papers), with dates:
1. **The signal interface.** What one pairs_Tracker signal record must carry
   for a separate trading tool to act on it safely and reproducibly (pair,
   hedge ratio, z-score, expected half-life or horizon, the data and code
   versions, the time it was knowable, an expiry), and how a signal-to-order
   boundary is kept auditable (the signal tool never sees orders).
2. **Expressing a pairs signal in options.** The ways an equity pairs signal
   can be expressed with listed options (for example a call on the laggard
   and a put on the leader, vertical spreads on each leg, or one leg in
   options and one in stock), each with its payoff, its defined risk, the
   Greeks it adds (delta matching the hedge ratio, vega, theta over the
   expected holding days), and published evidence on whether options improve
   or worsen a stock-pairs or reversal signal after costs. Epoch 1 found
   none; search again, including option-based reversal and dispersion work.
3. **The exit rating: sell to close versus hold to expiry.** For American-style
   equity options held for days: when early exercise or holding to expiry can
   beat selling to close (dividends, deep in-the-money, the time value lost
   at the bid), assignment risk on a short leg, pin risk at expiry, the costs
   on each path (commission, OCC and ORF fees, the bid–ask spread, exercise
   and assignment fees at a US retail broker); and how a backtest should
   score both exits for the same trade from the same data so the comparison
   is fair.
4. **Options data and its rights.** Historical quotes needed for honest
   options backtests (NBBO bid and ask, not just last trades or mids): ThetaData
   (Standard, $80 a month, 10 years, read 2026-11-16), Cboe DataShop,
   OptionMetrics IvyDB through a university library (WRDS), others; their
   prices, history, survivorship of option chains (expired and delisted
   underlyings), and their terms for personal research and for feeding a tool
   that places live orders.
5. **The account.** What a US retail account needs for these trades: options
   approval levels (which level allows which spread), margin for spreads under
   FINRA Rule 4210 and at named brokers, the costs per contract at two or three
   brokers with APIs, and what the new intraday margin rule (FINRA Notice
   26-10) changes, if anything, for positions held across days.
6. **Paper trading before any live order.** Which brokers' paper accounts
   support multi-leg options, what they leave out (fills at the mid, no queue,
   no assignment simulation, no borrow fees), how long a paper stage must run
   to say anything (the MinTRL logic of epochs 1–3, about 684 days for a
   Sharpe of 1.0), and what evidence must exist before a first live order.
7. **A staged gate plan for options_Trader**, after a pairs_Tracker pass:
   the interface, a backtest with both exits rated, paper trading, a capped
   live stage; each gate's pass and stop rules.

Out of scope: running anything on Andrew's data; naming tickers or trades;
live trading; tax advice.

file: C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Misc/Pairs-LinReg-E1.md
file: C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Misc/Pairs-LinReg-E2.md
file: C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Misc/Pairs-LinReg-E3.md
file: C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Misc/Pairs-LinReg-E3-second.md
file: C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Projects/pairs_Tracker.md
file: C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Ideas/_Inbox.md
