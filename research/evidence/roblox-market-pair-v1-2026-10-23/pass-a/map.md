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
