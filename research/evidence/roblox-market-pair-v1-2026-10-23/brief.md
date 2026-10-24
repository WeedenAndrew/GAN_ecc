## Task
"I want to do some roblox market research to review how my potential game thieving spiders will perform as well as witnessing the potential profits as well as downsides with this"

## Worker briefs

### Worker A — GROUND, GATES, PROOF, REWORK TRAPS
- **Owns:** F1.*, F2.*, F5.*, F3.S1, F3.S2, F3.S3, F3.S4, F3.S5, F3.S6, F3.S7, F3.S8, F3.S11, F3.S12, F3.S14, F4.S1, F4.S2, F4.S3, F4.S4, F4.S10, F4.S11, F4.S12

- **Q1:** What exists today: how many lines, which milestone, tests, git, parked or active? Where do the README, the journal log and the production research disagree about status, and which is newest?
  - **Tools:** own sections
  - **Aim for:** F1.S3, F1.S6, F1.S7 (latest log entries), F2.S1, F4.S3, F5.S1
  - **Start from:** F1.S7
  - **Stop when:** every status claim is quoted with its date

- **Q2:** What must be proven before any market number means anything? Cover the phone wall/ceiling camera gate (traversal-feel-gate), the Milestone 1 Definition of Done and whether it has been signed off, the gate table, and the open decisions.
  - **Tools:** own sections
  - **Aim for:** F1.S4, F1.S5, F4.S11, F4.S12, F3.S12, F3.S14
  - **Start from:** F1.S4
  - **Stop when:** each gate is listed with its evidence-to-proceed line

- **Q3:** What counts as "performs well"? List every metric, funnel step or threshold in the files. Then check what benchmarks Roblox Creator Analytics gives creators today, such as retention and playtime percentiles against similar experiences. Prior research found no performing threshold anywhere (no-performing-threshold) and said only play data can prove demand (market-proof-gap). Check whether both still hold.
  - **Tools:** own sections, then web search and page fetch
  - **Aim for:** F4.S10, and the create.roblox.com analytics docs
  - **Start from:** F4.S10; search `site:create.roblox.com analytics benchmarks retention`
  - **Stop when:** 3 fetches at most

- **Q4:** Rework traps. Name any part of the current setup that would undo market-test work or skew its results:
  - the 1v4–7 asymmetric PvP in GAME-DESIGN against the "small social heist with friends" in F4.S2
  - the destruction "invoice" economy against spectacle (spectacle-economy-tension)
  - the persistence design
  - having no git and no tests
  - **Tools:** own sections
  - **Aim for:** F3.S3, F3.S4, F3.S6, F3.S7, F4.S2, F4.S4, F2.S6
  - **Start from:** F4.S2 compared against F3.S3
  - **Stop when:** each conflict is cited on both sides

### Worker B — FIT, COST, SOURCES
- **Owns:** F3.S9, F3.S10, F4.S9

- **Q1:** What does the monetization plan sell, at what prices, to which role? Which items run into current Roblox policy? Check:
  - paid random items
  - paid access
  - selling to users under 13
  - subscriptions
  - rewarded and video ads
  - price optimization rules
  - **Tools:** own sections, then web fetch
  - **Aim for:** F3.S10, then Roblox's own monetization and policy pages
  - **Start from:** `site:create.roblox.com monetization policies paid random items`
  - **Stop when:** 4 fetches at most

- **Q2:** How much of a Robux spent actually reaches the developer as profit? Find:
  - the current DevEx rate, minimum, age and ID requirements
  - the marketplace fee on passes and products
  - the current engagement-based payout (Creator Rewards or Premium Payouts)

  Prior concepts devex-net-yield and cashout-is-not-profit apply. Check that they still hold at today's rates, and note taxes and fees.
  - **Tools:** web search and page fetch
  - **Aim for:** the official DevEx terms and Creator Hub earning docs
  - **Start from:** `create.roblox.com/docs/earning-on-roblox/developer-exchange`
  - **Stop when:** a primary source gives each figure, 4 fetches at most

- **Q3:** Platform fit. Check:
  - whether 8-player servers with a 1v4–7 split fill under current matchmaking (server-fill-risk)
  - the minimum players the design needs
  - which maturity label destruction and pest-control violence would get
  - whether that label limits reach to younger users (kids-select-gate)

  Also recheck roblox-audience-mix (Q1 2026: 132M DAU; age-checked users 36% under 13, 38% aged 13–17, 26% 18+). Does the Q2 or Q3 2026 shareholder letter supersede it?
  - **Tools:** own sections, then web search and page fetch
  - **Aim for:** F3.S9, Roblox maturity-label docs, ir.roblox.com shareholder letters
  - **Start from:** F3.S9.1; `ir.roblox.com quarterly results 2026`
  - **Stop when:** 5 fetches at most

- **Q4:** What does it cost to buy players? Find Ads Manager and Sponsored Experience pricing and minimums. Does paid traffic help or hurt organic ranking (paid-plays-ranking-conflict)? Compare against the plan's budget.
  - **Tools:** own sections, then web search and page fetch
  - **Aim for:** F4.S9, and Roblox Ads Manager docs
  - **Start from:** F4.S9; `site:create.roblox.com ads manager sponsored experiences cost`
  - **Stop when:** 4 fetches at most

### Worker C — PRIOR ART, PITFALLS, INDEPENDENCE, TOOLS
- **Owns:** F3.S13, F4.S5, F4.S6, F4.S7, F4.S8

- **Q1:** Which Roblox games are closest, and how are they doing now in concurrent players, visits and trend? Look at asymmetric 1vN games (Piggy, Flee the Facility, Murder Mystery 2, Forsaken and similar) and at any existing spider or tiny-thief heist game.
  - **Tools:** web search, and page fetch where it is allowed
  - **Aim for:** each game's Roblox page and tracker pages
  - **Start from:** `roblox asymmetric horror game concurrent players 2026`; `roblox spider heist game`
  - **Stop when:** 5 comparables have current numbers, 6 fetches at most

- **Q2:** Is any per-game revenue figure verifiable (comparable-revenue-unverified)? For each figure found, name who produced it: Roblox itself, a tracker's model, or a developer's own report. Say whether sources agree only because they echo one origin. Include Roblox's published creator-earnings distribution.
  - **Tools:** web search and page fetch
  - **Aim for:** Roblox earnings releases or RDC posts, and named developer postmortems
  - **Start from:** `roblox creator earnings distribution top experiences 2026`
  - **Stop when:** 5 fetches at most

- **Q3:** Pitfalls. What failure reports exist from people who built asymmetric or round-based Roblox games? Look for empty servers, hunter-role queue imbalance, mobile camera complaints, and cold-start discovery failure. Compare these against the risks listed in F3.S13.
  - **Tools:** own sections, then web search
  - **Aim for:** DevForum threads and postmortems
  - **Start from:** F3.S13; `devforum roblox asymmetric game postmortem servers empty`
  - **Stop when:** 4 first-hand reports, 5 fetches at most

- **Q4:** How does Roblox discovery rank experiences today? List the documented signals, such as qualified play-through, retention, playtime and spend per user. Does the cold-start plan in F3.S13 match them?
  - **Tools:** own sections, then page fetch
  - **Aim for:** create.roblox.com discovery docs
  - **Start from:** `create.roblox.com/docs/discovery`
  - **Stop when:** 3 fetches at most

- **Q5:** Which market-research tools help (RoMonitor, Rolimons, Rotrends, Creator Analytics, Roblox's experience guidelines)? For each, give what it measures, where its data comes from, and its cost to adopt. Also note any tool in F4.S5 to F4.S8 that bears on measurement.
  - **Tools:** own sections, then web search
  - **Aim for:** each tool's own site or pricing page
  - **Start from:** F4.S5; `romonitor stats pricing`
  - **Stop when:** 4 fetches at most

## Known tool limits
- GitHub tree pages are robots-blocked for page fetch. Use the raw file URL, or search.
- Some sites return 403 on fetch but show their facts in search results (Sketchfab was one). Use search for those; do not retry the fetch.
- Bot-protected sites (iaai.com was one) are never worked around. Report `not found` and name the site.
- Roblox trackers (RoMonitor, Rolimons, Rotrends) may sit behind bot protection. The same rule applies: read search snippets, never work around it.
- DevForum pages may need a login. Use search snippets, and never log in.
- SEC EDGAR may refuse fetches. Use ir.roblox.com for the same letters.
- Licence summaries are not quotable. Fetch the licence's own text.
- Workers have web search and page fetch only. Every file they need is already in FILES.

## Not applicable
(none). All eleven vectors are assigned.

## Sections not needed
(none)

## Return format, for every worker
```
Q1: <facts> — <URL, or path § heading (section id)>
Q2: <facts> — <URL, or path § heading (section id)>
Uncertain: <anything not verified>
```
`not found` beats a guess. Under about 400 words.
