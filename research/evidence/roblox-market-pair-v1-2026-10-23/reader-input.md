ROLE: reader

You are the final reader of a pair run, on the strongest model tier, in a
fresh session. You wrote neither map. Two independent passes answered the
same QUESTION from the same BRIEF. The brief was shared, so it shaped what
was asked, not what was found. The maps are labelled Map 1 and Map 2, and
their order means nothing. Product names that could show who wrote a map
were replaced with `[model]`, outside URLs.

An interesting difference was defined before either map was read:
- a different recommended route; or
- a sourced fact that changes a route's cost, risk or order, and is missing
  from the other map; or
- a contradiction on a sourced fact.

Do this, in order:
1. Under `## DIFFERENCES`, list every difference between the maps before
   classifying any of them.
2. Mark each one `interesting` or `not`, with the reason, by the definition
   above.
3. Spot-check contested claims against their sources with web search or page
   fetch. Keep conflicts visible: say which source supports which side. Mark
   anything still unresolved `[unverified]`.
4. Then write one merged map in the same structure as the inputs:
   WHERE IT STANDS, THE MAP, ROUTES, VECTORS, RECOMMENDED, SOURCES, CONCEPTS
   (the fenced `concepts` block; reuse names from KNOWN CONCEPTS first), and
   end with `## YOUR CALL`. Ask which route, in the asker's own words, and
   stop.

Do not write a COVERAGE section; the script adds it. Do not build, install
or adopt anything. Do not say which model, product or vendor you are.


# QUESTION

# I want to do some roblox market research to review how my potential game thieving spiders will perform as well as witnessing the potential profits as well as downsides with this

file: ../../~~vaults~~/engineering_Journal/Projects/roblox.md
file: ../../roblox/README.md
file: ../../roblox/docs/GAME-DESIGN.md
file: ../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md
dir:  ../../roblox

# BRIEF (shared by both passes)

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


# Map 1

## WHERE IT STANDS
- `../../~~vaults~~/engineering_Journal/Projects/roblox.md § Log`: August 17 recorded “Milestone 0 complete,” 347 Luau lines and no Git/tests; October 23 records traversal implementation, but the project remains parked without milestone promotion.
- `../../~~vaults~~/engineering_Journal/Projects/roblox.md § Log`: October 21 explicitly calls “no Git” stale; current Git state and passing test coverage remain unestablished.
- `../../roblox/README.md § Getting it into Studio`: the traversal experiment is local-only; live sync, save/reopen acceptance and human camera-comfort testing remain pending.
- `../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md § Current evidence`: October 23 describes an early scaffold, in-memory data and an inactive round loop; playable milestones remain unproven. This conflicts with treating August’s milestone label as current playable acceptance.
- `../../~~vaults~~/engineering_Journal/Projects/roblox.md § Definition of Done — PROPOSED, needs your sign-off`: Milestone 1 acceptance is proposed; no sign-off is recorded.

## THE MAP

```text
 A: Desk research first <--- [ THIEVING SPIDERS ] ---> B: Research + gated play evidence
                               performance
                               profits
                               downsides
```

## ROUTES

**A — Desk research first.** Scope: compare relevant games, verify current platform economics and policies, and produce conditional profit scenarios. Comparable-specific actual revenue was not verified, and monetization prices remain unspecified, so this route cannot establish likely earnings. (`../../roblox/docs/GAME-DESIGN.md § 6. Monetization (part 1/2)`; [Creator Hub](https://create.roblox.com/docs/monetize)) · **Estimates:** 12–20k tokens / 4–8 research hours / $0–50 research cash allowance, excluding labour; these are planning estimates, not tool quotations. [unverified] · **Tools:** official documentation, public game pages, optional RoMonitor/Rolimons/Rotrends, and a scenario worksheet; tracker prices and detailed data provenance were not checked. ([Creator Analytics](https://create.roblox.com/docs/production/analytics); [RoMonitor](https://romonitorstats.com/); [Rolimons](https://www.rolimons.com/requestgame); [Rotrends](https://www.rotrends.com/game/66654135)) · **Adoption cost:** source reconciliation and learning effort; any tracker subscription cost remains unknown. [unverified]

**B — Research plus gated play evidence.** Scope: do A, then assess actual onboarding, completed rounds, rematches and return cohorts when the existing traversal and playable-loop gates have passed; building is outside this map. (`../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md § Development gates and spending`; `../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md § Measurement and experiments`) · **Estimates:** 25–45k tokens / 2–4 research-and-analysis days, plus development dependencies and at least a D7 observation window / $0–100 research cash allowance; development, recruitment and advertising are excluded and unestimated. [unverified] · **Tools:** A’s sources, Creator Analytics, existing Studio workflow and physical-phone testing. (`../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md § Core tool decisions`; [Creator Analytics](https://create.roblox.com/docs/production/analytics)) · **Adoption cost:** instrumentation, mixed-device testing, recruitment and cohort waiting time; cash costs remain unknown. [unverified]

## VECTORS

| Vector | A — Desk research first | B — Research + gated play evidence |
|---|---|---|
| **GROUND** | Can investigate the market now; the product remains an unproven scaffold. `../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md § Current evidence` | Empirical performance work depends on reaching a playable loop. `../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md § Development gates and spending` |
| **GATES** | Desk findings cannot substitute for the phone/PC comfort verdict. `../../~~vaults~~/engineering_Journal/Projects/roblox.md § The gate that matters` | Progress through repeatable open/sync/play, traversal comfort, interaction/data acceptance, mixed-device rounds, onboarding, acquisition cohorts and a spending stop rule. `../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md § Development gates and spending` |
| **FIT** | The design targets eight-player servers, with one hunter against 4–7 spiders; minimum viable population, current matchmaking fit and maturity reach were not checked. `../../roblox/docs/GAME-DESIGN.md § 5. Multiplayer shape (part 1/2)` | Must resolve the hypothesis conflict: asymmetric hunter PvP versus a small social heist with friends. `../../roblox/docs/GAME-DESIGN.md § 1. The game in two sentences`; `../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md § Recommended direction` |
| **SOURCES** | Current DevEx terms, transaction fees, monetization policies, advertising minimums and updated audience mix: **not checked**. | Current retention/playtime benchmark availability: **not checked**; the files supply proposed internal measures. `../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md § Measurement and experiments` |
| **COST** | SKU prices are unspecified; current net-cash conversion is not checked. Any profit range would therefore be conditional. `../../roblox/docs/GAME-DESIGN.md § 6. Monetization (part 1/2)` [unverified] | The proposed acquisition measure is cost per D7-returning new player; no observed value exists in the supplied evidence. `../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md § Measurement and experiments` |
| **TOOLS** | Public trackers offer comparison points; pricing and detailed provenance remain not checked. [RoMonitor](https://romonitorstats.com/), [Rolimons](https://www.rolimons.com/requestgame), [Rotrends](https://www.rotrends.com/game/66654135) | Creator Analytics supplies own-game measurement; physical-phone verification is required because keyboard automation cannot establish touch comfort. [Creator Analytics](https://create.roblox.com/docs/production/analytics); `../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md § Core tool decisions` |
| **PITFALLS** | Roblox reports a $1,550 median for creators participating in DevEx over the twelve months ended December 31, 2025; that selected population is not a forecast for this game. [Creator Hub](https://create.roblox.com/docs/monetize) | Empty-lobby risk is explicitly identified; bots, solo/co-op and four-player role takeover are proposed mitigations, not validated outcomes. `../../roblox/docs/GAME-DESIGN.md § 9. Cold start & discovery — the commercial risks` |
| **PRIOR ART** | Worker snapshots ranged from Forsaken’s 42,108 players to Steal From Forsakens’ 20; these snapshots establish neither revenue nor a trend. [Forsaken](https://www.roblox.com/games/18687417158/Forsaken?placeId=18687417158&universeId=6331902150), [Steal From Forsakens](https://www.roblox.com/games/95108550811164/Steal-From-Forsakens) | Discovery documentation supports examining first-play bounce, play-through, play days and playtime; clips and the four-player threshold are not documented ranking signals. [Discovery FAQ](https://create.roblox.com/docs/discovery-faq) |
| **PROOF** | Can frame opportunity and downside scenarios, but cannot establish demand. `../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md § Current evidence` | Measure join → controls → route → pickup → deposit → completion, separate hunter/device funnels, rematches and D1/D7 returns; no numerical success threshold is established. `../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md § Measurement and experiments` |
| **INDEPENDENCE** | Comparable actual revenue and independent corroboration of tracker estimates: **not checked**. | Own cohorts would provide direct product evidence, while recruitment bias would still need assessment. [Creator Analytics](https://create.roblox.com/docs/production/analytics) [unverified] |
| **REWORK TRAPS** | Selling hunter priority before resolving low-population fairness risks testing an unstable offer. `../../roblox/docs/GAME-DESIGN.md § 9. Cold start & discovery — the commercial risks` | The invoice can discourage spectacle; persistent progression adds save risk; current Git/test status needs verification before comparing changes. `../../roblox/docs/GAME-DESIGN.md § Destruction — the invoice, and why wrecking the house still costs you`; `../../roblox/docs/GAME-DESIGN.md § 3. Persistence`; `../../roblox/README.md § Non-negotiables`; `../../~~vaults~~/engineering_Journal/Projects/roblox.md § Log` |

## RECOMMENDED

**B — Research plus gated play evidence**, because it connects the market and profit questions to observed player behaviour; the current documents and earlier direction map establish a hypothesis, not measured demand. (`../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md § Current evidence`; `C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Misc/Roblox-Market-Direction.md`)

## SOURCES

Files:

- `../../~~vaults~~/engineering_Journal/Projects/roblox.md`
- `../../roblox/README.md`
- `../../roblox/docs/GAME-DESIGN.md`
- `../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md`
- `C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Misc/Roblox-Market-Direction.md`

URLs:

- https://create.roblox.com/docs/monetize
- https://create.roblox.com/docs/production/analytics
- https://create.roblox.com/docs/discovery-faq
- https://romonitorstats.com/
- https://www.rolimons.com/requestgame
- https://www.rotrends.com/game/66654135
- https://www.roblox.com/games/18687417158/Forsaken?placeId=18687417158&universeId=6331902150
- https://www.roblox.com/games/95108550811164/Steal-From-Forsakens

## CONCEPTS

```concepts
market-proof-gap: The scaffold and research do not establish demand; play evidence remains missing. Source: ../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md § Current evidence
traversal-feel-gate: Phone and PC camera comfort must receive a human verdict before progression. Source: ../../~~vaults~~/engineering_Journal/Projects/roblox.md § The gate that matters
no-performing-threshold: Internal funnel and cohort measures exist, but numerical success thresholds remain unset. Source: ../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md § Measurement and experiments
server-fill-risk: Low-population playability is a commercial dependency; four-player takeover remains a tuning hypothesis. Source: ../../roblox/docs/GAME-DESIGN.md § 9. Cold start & discovery — the commercial risks
spectacle-economy-tension: Charging the hunter for destruction may suppress the spectacle intended to attract players. Source: ../../roblox/docs/GAME-DESIGN.md § Destruction — the invoice, and why wrecking the house still costs you
devex-net-yield: Current cash-out rates and transaction fees were not checked, so net proceeds cannot yet be calculated. [unverified]
comparable-revenue-unverified: No comparable-specific actual revenue was verified; popularity snapshots cannot establish potential profit. [unverified]
```

## YOUR CALL

Which route do you want for reviewing how Thieving Spiders could perform, its potential profits and its downsides: **A, market research first**, or **B, market research followed by gated playtesting**?

# Map 2

## WHERE IT STANDS
- The project is marked `status: parked`, with the reason "Milestone 1 begins a six-month path". Source: `../../~~vaults~~/engineering_Journal/Projects/roblox.md § (before the first heading)`
- On 2026-08-17 there were "347 lines of Luau. No tests. No git repository." Milestone 0 was complete and Milestones 1–15 remained. Source: `../../~~vaults~~/engineering_Journal/Projects/roblox.md § State`
- The 2026-10-23 log says the project "stays parked". The traversal code "now exists", but the check/build path overwrites the primitive place. Source: `../../~~vaults~~/engineering_Journal/Projects/roblox.md § Log`
- The README says Phase 0 verification and the traversal spike are "in progress". Build and type checking pass. Live Rojo sync and save/reopen acceptance are still pending. Source: `../../roblox/README.md § Roblox Project`
- **Conflict:** the production research, also dated 2026-10-23, says "no source advancement into playable milestones was observed". That disagrees with the log on whether traversal exists. Source: `../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md § Current evidence`
- **Conflict on git:** the 2026-10-21 log calls the claims of no git "stale". The folder listing shows `tests/UnitTest/` but no `.git`. Source: `../../roblox (listing)`

## THE MAP
```
                         ┌───────────────────────────────┐
   A. DESK MARKET SCAN ◄─┤  "How will Thievin' Spiders    ├─► C. PAID TRAFFIC PILOT
   look-alike games,     │   perform, what could it earn, │   Ads Manager budget, then
   payout math, policy   │   and what are the downsides?" │   cost per D7-returning
   and audience fit      │                                │   player
   (cheap; a hypothesis  │   Today: parked, Milestone 0,  │   (needs gate 3 first;
    only)                │   phone camera gate unproven,  │    paid plays ≠ ranking)
                         │   nothing playable to measure  │
                         └───────────────┬───────────────┘
                                         │
                                         ▼
                          B. PROVE IT, THEN MEASURE IT
                          gate 0 → gate 1 phone camera go/no-go
                          → minimal round → your own Creator
                            Analytics funnel and benchmarks
                          (slow; the only route to real demand data)
```

## ROUTES
**A. Desk market scan.** A written report built from public data: current player numbers for similar games, payout and DevEx math, monetization policy fit, audience mix, and discovery signals. The workers already gathered most of it.
- **Estimates:** about 200K–500K tokens, 1–2 days, about $0 [estimate].
- **Tools:** RoWatcher and Rotrends search results, Creator Hub docs, Roblox shareholder letters.
- **Cost of adopting them:**
  - Tracker snapshots carry no clear dates and contradict each other (https://rowatcher.com/games/66654135/murder-mystery-2/dying).
  - RoMonitor and Rolimons gave no usable game data or pricing (https://romonitorstats.com).
  - The Rotrends Pro price was not found (https://devforum.roblox.com/t/rotrends-%E2%80%93-analyze-trends-keywords-and-game-stats/3471292).
  - The result is a hypothesis, not proof of demand (`C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Misc/Roblox-Market-Direction.md`, market-proof-gap).

**B. Prove it, then measure it.** Work through the gate table step by step:
1. Gate 0: one more open/sync/play cycle works.
2. Gate 1: a real phone and PC comfort verdict.
3. Gate 2: both roles finish rounds on mixed devices.
4. Gate 3: new users understand the loop.
5. Gate 4: joins, completed rounds and return cohorts.

At each step, read the F4.S10 funnel against Creator Analytics benchmarks (`../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md § Development gates and spending`).
- **Estimates:** weeks to reach gate 1, months to reach gate 4 cohorts. The journal calls Milestone 1 "a six-month path" (`roblox.md § (before the first heading)`). Probably several million tokens over that period, and little or no cash [estimate].
- **Tools:** Rojo, Studio, Check.ps1, a physical phone, Creator Analytics (https://create.roblox.com/docs/production/analytics).
- **Cost of adopting them:**
  - Set up git and tests first (`roblox.md § Definition of Done`).
  - Sign off the Milestone 1 Definition of Done, which is still PROPOSED.
  - Edits made only in Studio are lost on the next build (`../../roblox/README.md § Getting it into Studio`).
  - The analytics funnel has to be instrumented.

**C. Paid traffic pilot.** Once B has passed gate 3, run a small Ads Manager "Plays" campaign. The aim is to get D1/D7 cohorts and cost per D7-returning player sooner than organic traffic would (`PRODUCTION-AND-GROWTH-RESEARCH.md § Measurement and experiments`).
- **Estimates:** at least $5 for the first charge (https://create.roblox.com/docs/production/promotion/ads-manager). A test worth reading probably costs $100–$500 and runs 1–3 weeks [unverified estimate]. About 100K tokens [estimate].
- **Tools:** Ads Manager, Creator Analytics.
- **Cost of adopting them:**
  - The payment card must belong to someone 18+.
  - No cost-per-play figure was published (same URL).
  - Buying plays does not buy organic ranking (`PRODUCTION-AND-GROWTH-RESEARCH.md § Audience and advertising`).
  - The plan names no dollar budget (same section).

## VECTORS
| vector | A. Desk scan | B. Prove, then measure | C. Paid pilot |
|---|---|---|---|
| GROUND | Needs no build. The game is parked at Milestone 0 (`roblox.md § State`) | Traversal code exists, but the build overwrites the place (`roblox.md § Log`). The research doc disagrees (`PRODUCTION-AND-GROWTH-RESEARCH.md § Current evidence`) | Nothing playable to advertise yet (`PRODUCTION-AND-GROWTH-RESEARCH.md § Current evidence`) |
| GATES | Nothing blocks it, but its output can only be a hypothesis (prior map, market-proof-gap) | Gate 1 phone camera is go/no-go. The Milestone 1 Definition of Done is PROPOSED and unsigned (`roblox.md § The gate that matters`, `§ Definition of Done`) | Needs gate 3: "new users understand loop; no blocking defects" (`PRODUCTION-AND-GROWTH-RESEARCH.md § Development gates and spending`) |
| FIT | Q2 2026: 123M DAU. Of age-checked users (57% of DAU), 35% are under 13, 38% are 13–17 and 27% are 18+. This replaces the Q1 split of 36/38/26 at 132M DAU (SEC Q2 ex99.1). The plan sells no paid random items (https://create.roblox.com/docs/production/monetization/paid-random-items) | A round needs at least 5 players: 1 hunter and 4 spiders (`GAME-DESIGN.md § 5. Multiplayer shape (part 1/2)`). No data on whether servers fill. A Mild label is an inference [unverified]. Kids and Select needs 250 unique plays in 60 days (https://create.roblox.com/docs/production/publishing/kids-and-select) | Card holder must be 18+; converting Robux for ads needs 13+ (https://create.roblox.com/docs/production/promotion/ads-manager) |
| SOURCES | Trackers disagree. Murder Mystery 2 shows either 998K and +175.9% or 433K and −37.7% (rowatcher MM2). Payout figures come from press reports | Your own Creator Analytics is a first-party source (https://create.roblox.com/docs/en-us/production/analytics/analytics-dashboard) | Ads Manager docs only. No cost-per-play figure (ads-manager URL) |
| COST | About $0 and 1–2 days [estimate]. Rotrends Pro price not found | Months of build time (`roblox.md § (before the first heading)`). Cash about $0 [unverified] | At least $5 to start. Real budget not in the files (`PRODUCTION-AND-GROWTH-RESEARCH.md § Audience and advertising`) |
| TOOLS | RoWatcher, Rotrends free tier, Creator Hub, Roblox shareholder letters. RoMonitor and Rolimons not usable | Rojo, Studio, Check.ps1, a phone, Creator Analytics (`README.md § Getting it into Studio`) | Ads Manager with Plays, Engagement or Earnings objectives (ads-manager URL) |
| PITFALLS | No first-hand failure reports found on the DevForum (Worker C, `not found`) | Discovery only shows games with a custom thumbnail on the homepage, and the cold-start plan has no thumbnail step. Effect of bot-filled slots on discovery metrics [unverified] (https://create.roblox.com/docs/discovery; `GAME-DESIGN.md § 9. Cold start & discovery`) | The Engagement objective costs more per play than Plays (ads-manager URL). Paid plays are not organic ranking (`PRODUCTION-AND-GROWTH-RESEARCH.md § Audience and advertising`) |
| PRIOR ART | Similar games: Forsaken passed 86K concurrent, Bite By Night peaked at 295K, Violence District sidebar peak 168K, Piggy Mr. Stitchy peak 83K. No spider heist game found (rowatcher URLs) | A game called "Roblox Spider" (giant-spider survival) exists but has no numbers (https://www.sportskeeda.com/roblox-news/how-play-roblox-spider) | not checked |
| PROOF | Cannot prove performance. The files set no numeric target (`PRODUCTION-AND-GROWTH-RESEARCH.md § Measurement and experiments`) | Funnel from join to round finished, plus D1/D7. Benchmarks against similar games update daily but are comparisons, not pass marks (analytics-dashboard URL) | Cost per D7-returning player, with no target set (`PRODUCTION-AND-GROWTH-RESEARCH.md § Measurement and experiments`) |
| INDEPENDENCE | Dexerto, TweakTown and IBTimes all repeat one RDC disclosure. ROLearn's earnings tiers give no source (https://rolearn.dev/insights/roblox-creator-earnings-how-much-developers-make) | Your own play data does not depend on trackers or press | Whether paid players skew the organic D7 read [unverified] |
| REWORK TRAPS | The invoice economy could "quietly delete the thing that gets the game found", which skews any spectacle-based comparison (`GAME-DESIGN.md § Destruction`) | No `.git` in the listing. Full persistence (`GAME-DESIGN.md § 3. Persistence`) conflicts with a test "without a large … progression economy" (`PRODUCTION-AND-GROWTH-RESEARCH.md § Product priorities`) | Buying traffic before the game's shape is settled: about 8 players with 1 hunter (`GAME-DESIGN.md § 4. Scope of the world`) vs "you and your friends" (`PRODUCTION-AND-GROWTH-RESEARCH.md § Recommended direction`). Paid hunter priority is decided in `GAME-DESIGN.md § 8` but flagged for reconsideration in `PRODUCTION-AND-GROWTH-RESEARCH.md § Product priorities` |

**Profit and downside numbers that apply to all routes** (cash-out value, before your own taxes):
- **DevEx rate:** $0.0038 per Earned Robux as standard, or $0.0054 for players verified as US adults (18+). The minimum cash-out is 30,000 Robux, which is $114. You must be 13+ and file a W-9 or W-8 (https://create.roblox.com/docs/production/monetization/developer-exchange).
- **Gamepass share:** you keep 70% on your own passes (https://create.roblox.com/docs/en-us/monetize-experiences). A 1,000-Robux pass therefore cashes out at about $2.66 (worker's arithmetic).
- **No Robux prices yet:** the design gives only relative prices, so gross revenue can't be modelled (`GAME-DESIGN.md § 6. Monetization (part 2/2)`).
- **Engagement payouts:** Premium Payouts was replaced by Creator Rewards, and no Creator Rewards rate was found (https://create.roblox.com/docs/en-us/production/monetization/engagement-based-payouts.md).
- **What creators actually earn:** over the 12 months to 2026-06-30, the median DevEx participant earned about $1,500, while the top 10 creators averaged $65.7M. This rests on press reports of Roblox's disclosure (https://www.dexerto.com/roblox/robloxs-top-creators-average-65-7-million-a-year-but-most-make-far-less-3408675/).
- **Most developers earn very little:** ROLearn claims about 85% of developers earn under $100 a month, but cites no source [unverified].

## RECOMMENDED
**Route B.** Every gate and the funnel in the files say performance can only be shown by your own play data. The phone-camera go/no-go could end the game before any market or profit number matters (`roblox.md § The gate that matters`; `PRODUCTION-AND-GROWTH-RESEARCH.md § Measurement and experiments`).

## SOURCES
- `../../~~vaults~~/engineering_Journal/Projects/roblox.md`
- `../../roblox/README.md`
- `../../roblox/docs/GAME-DESIGN.md`
- `../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md`
- `../../roblox` (listing)
- `C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Misc/Roblox-Market-Direction.md` (prior map)
- https://create.roblox.com/docs/en-us/production/analytics/analytics-dashboard
- https://create.roblox.com/docs/production/analytics
- https://create.roblox.com/docs/production/monetization/paid-random-items
- https://create.roblox.com/docs/production/monetization/subscriptions
- https://create.roblox.com/docs/production/promotion/rewarded-video-ads
- https://create.roblox.com/docs/production/monetization/developer-exchange
- https://create.roblox.com/docs/en-us/monetize-experiences
- https://create.roblox.com/docs/en-us/production/monetization/engagement-based-payouts.md
- https://create.roblox.com/docs/reference/engine/classes/Players.md
- https://create.roblox.com/docs/production/promotion/content-maturity
- https://create.roblox.com/docs/production/publishing/kids-and-select
- https://create.roblox.com/docs/production/promotion/ads-manager
- https://create.roblox.com/docs/discovery
- https://www.sec.gov/Archives/edgar/data/0001315098/000162828026051059/ex991-robloxq2-2026earnin.htm
- https://www.sec.gov/Archives/edgar/data/0001315098/000162828026028882/ex991-q12026earningsshar.htm (via prior map)
- https://rowatcher.com/games/66654135/murder-mystery-2/dying
- https://rowatcher.com/news/forsaken-s-floral-update-drives-the-survival-horror-hit-past-86k-players
- https://rowatcher.com/games/8202280624
- https://rowatcher.com/games/6739698191/cure-violence-district
- https://rowatcher.com/games/1516533665/piggy-mr-stitchy/dying
- https://www.sportskeeda.com/roblox-news/how-play-roblox-spider
- https://www.dexerto.com/roblox/robloxs-top-creators-average-65-7-million-a-year-but-most-make-far-less-3408675/
- https://www.ibtimes.co.uk/roblox-top-creators-devex-payouts-2026-1819403
- https://rolearn.dev/insights/roblox-creator-earnings-how-much-developers-make
- https://devforum.roblox.com/t/rotrends-%E2%80%93-analyze-trends-keywords-and-game-stats/3471292
- https://romonitorstats.com

## CONCEPTS
```concepts
roblox-audience-mix: Q2 2026 letter supersedes Q1 — 123M DAU; age-checked users (57% of DAU) are 35% under 13, 38% 13–17, 27% 18+
devex-net-yield: 0.0038 USD per Earned Robux standard, 0.0054 for verified US 18+; own passes keep 70%, so a 1,000-Robux pass cashes out about $2.66
no-performing-threshold: still no numeric target in the files; Creator Analytics now gives daily benchmarks against similar games, which are comparisons and not pass marks
market-proof-gap: still holds — desk data are undated tracker snapshots and press echoes; only own play data shows demand
comparable-revenue-unverified: the only official figure is Roblox's RDC DevEx distribution, reached only through press echoes; per-game revenue figures are tracker models
traversal-feel-gate: Milestone 1 Definition of Done is still PROPOSED and unsigned as of 2026-10-23; the phone wall/ceiling camera is go/no-go
discovery-thumbnail-gap: homepage impressions require a custom thumbnail, and the cold-start plan in GAME-DESIGN §9 has no thumbnail or play-through step
paid-plays-ranking-conflict: buying plays does not buy organic ranking; Ads Manager publishes no cost-per-play and needs an 18+ card
```

## YOUR CALL
Which route do you want to take to find out how Thievin' Spiders will perform, what the potential profits are, and what the downsides look like: A, B or C?


# KNOWN CONCEPTS

cashout-is-not-profit comparable-revenue-unverified devex-net-yield kids-select-gate market-proof-gap no-performing-threshold paid-plays-ranking-conflict roblox-audience-mix server-fill-risk spectacle-economy-tension traversal-feel-gate 
