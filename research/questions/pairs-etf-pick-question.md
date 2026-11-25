# Which single US industry ETF should pairs_Tracker watch first: little outside interference, or interference that is recorded and trackable

Andrew, 2026-11-06 04:56: "lets start with a single etf switch away from xbi to
something with less outside interference, curate a single draft for gan to do
a deep research into possible picks or ones that have their outside
interference recordable and trackable".

The project is an eigenportfolio and mean-reversion watch: signals only, no
orders, no broker, no live money. DRAFT 3 of its Definition of Done (attached
project note, not signed) builds eigenportfolios from one industry ETF's
holdings (SEC N-PORT, by filing date), each holding's residual, its half-life
and z-score signals, a dated pairs graph, and labels each signal news or
no-news. The last run (attached map) recommended one ETF built so the code
later scales to the whole market, and named XBI. Andrew has ruled out XBI:
biotech moves are driven by trial and FDA news, which tends to drift, not
revert (Chan 2003). "Outside interference" here means anything that moves a
holding away from its peers for reasons outside the group: company news,
mergers, regulation, or a driver the peers do not share.

What to answer, as of November 2026, with sources:
1. Candidates. List US industry or sector ETFs that (a) file Form N-PORT with
   history from Oct 2019 (give the filer and CIK where found), (b) hold 50 or
   more stocks (give the count, its date and the issuer's page), (c) hold
   liquid stocks, and (d) are equity, not leveraged or inverse. Cover several
   issuers (State Street SPDR, iShares, Vanguard, Invesco equal-weight, others)
   and several industries (for example utilities, consumer staples, regional
   banks, REITs, energy, industrials, semiconductors, software).
2. Outside interference by industry. What does published evidence say about
   how much of each industry's stock-specific movement comes on news days
   (earnings, mergers, regulation), and how much reverses? Which industries
   are known for steadier, more shared drivers?
3. Recordable and trackable drivers. For each candidate, is its main shared or
   outside driver recorded in free, dated data that could be added as an
   observed factor or a label? For example: interest rates and the yield curve
   (FRED) for banks and utilities, oil and gas prices (EIA) for energy, rate
   cases and regulators' dockets for utilities, earnings calendars and 8-K
   items for all. Give the source and its history length.
4. Mean reversion evidence. Which of these industries show residual or pairs
   mean reversion in published work, preferably after 2015 and after costs?
   Note decay and crowding where found.
5. Trade-offs. Fewer holdings means fewer residuals to pool and noisier
   eigenportfolios; equal weight raises small, less liquid names; a dominant
   driver (oil, rates) may become one big eigenportfolio. Say how each
   candidate fares.
6. A short list of 3 to 5, ranked, each with its reasons and its unknowns, and
   the rule a pre-registration file could use to pick one of them using only
   prices from before Oct 2019.

Out of scope: the whole-market build, the certifications, Phase 2's cloud and
infrastructure work, custom_Database, Studier.

file: ../../~~vaults~~/engineering_Journal/Projects/pairs_Tracker.md
file: ../../~~vaults~~/engineering_Journal/Misc/Pairs-ETF-Path.md
file: ../../pairs_Tracker/Spec_Addendum_R4_Draft.md
