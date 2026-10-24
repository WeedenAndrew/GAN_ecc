## DIFFERENCES

Every difference is listed first. Each one is then marked against the definition.

| # | Difference | Map 1 | Map 2 | Mark |
|---|---|---|---|---|
| D1 | Route set | Two routes: A desk, B desk plus gated play | Three routes: A, B and **C, a paid traffic pilot** | **interesting.** C carries sourced cost facts: a $5 first charge, an 18+ card, no published cost per play, and it needs gate 3 first |
| D2 | Recommended route | B | B | not. Same route |
| D3 | Cash-out and fee figures | "not checked" | $0.0038 per Earned Robux standard, $0.0054 for verified US 18+, a 30,000 minimum, age 13+, W-9/W-8, and 70% kept on in-game sales | **interesting.** Changes the profit maths |
| D4 | Median creator earnings | $1,550 for the 12 months to 2025-12-31 (Creator Hub) | ≈$1,500 for the 12 months to 2026-06-30 (press reports of the RDC disclosure) | **interesting.** Looks like a contradiction, but the periods differ |
| D5 | Audience mix | not checked | Q2 2026: 123M DAU, 57% age-checked, split 35% / 38% / 27%. Replaces Q1 | **interesting.** Changes fit and reach |
| D6 | Kids & Select gate | not checked | 250 unique plays in 60 days; the "Mild" label is only an inference | **interesting.** A reach risk that also affects order |
| D7 | Homepage thumbnail requirement | absent | Homepage recommendations need a custom thumbnail, and the cold-start plan has no thumbnail step | **interesting.** Changes the cold-start order |
| D8 | Discovery ranking signals | Lists bounce, play-through, play days and playtime. Clips and the four-player threshold are not signals | Not listed | **interesting.** Defines what B must measure |
| D9 | Creator Analytics benchmarks | "not checked" | Daily benchmarks against similar games exist, but they are comparisons, not pass marks | **interesting.** Partly revises no-performing-threshold |
| D10 | Engagement payouts | absent | Premium/Engagement payouts were replaced by Creator Rewards; no rate found | **interesting.** Affects profit |
| D11 | Git and tests | "unestablished" | The listing shows `tests/UnitTest/` and no `.git` | **interesting.** A rework trap |
| D12 | Build vs Studio edits | Not mentioned | Check/build overwrites the primitive place, so Studio-only edits are lost | **interesting.** A rework trap |
| D13 | Status conflict framing | Research doc vs the August "Milestone 0 complete" label | Research doc vs the 10-23 log on whether traversal code exists | not. Same conflict, seen from two angles. Both are kept |
| D14 | Length of B | "2–4 research days" plus dependencies | The journal calls Milestone 1 "a six-month path" | **interesting.** Changes B's cost |
| D15 | Minimum players per round | Minimum viable population not checked; four-player role takeover is a hypothesis | A round needs at least 5 (1 hunter, 4 spiders) | **interesting.** Possible contradiction on fit |
| D16 | Comparable game numbers | Forsaken 42,108; Steal From Forsakens 20 | Forsaken past 86K, Bite By Night 295K peak, Violence District 168K, Piggy 83K; MM2 trackers disagree; no spider heist game | **interesting.** An apparent contradiction on Forsaken |
| D17 | Independence of payout sources | not checked | Dexerto, TweakTown and IBTimes all echo one RDC disclosure; ROLearn's "85% under $100/mo" cites no source | **interesting.** Raises the risk of trusting desk profit claims |
| D18 | Persistence and hunter-priority conflicts | Persistence adds save risk; hunter priority sold before fairness is settled | Cites both sides: persistence vs "without a large … progression economy"; hunter priority decided in §8 but flagged in Product priorities | not. Same substance; Map 2 adds citations |
| D19 | Paid random items | absent | The plan sells none | not. No policy problem to fix |
| D20 | Tracker usability | Lists RoMonitor, Rolimons and Rotrends; pricing not checked | RoWatcher used; RoMonitor and Rolimons gave no usable data; Rotrends Pro price not found | not. Neither found pricing |
| D21 | First-hand failure reports | Uses the design doc's risks | DevForum reports `not found` | not. An absence |
| D22 | Token and time estimates | A: 12–20k tokens | A: 200–500K tokens | not. Unsourced estimates |

### Spot-checks

All of these are Roblox's own pages except where noted. I had no file access in this session, so claims about the local files (D11, D12, D14, D15) could not be re-read and stay as each map reported them.

- **D3: confirmed.** DevEx is 0.0038 standard and 0.0054 "for certain Earned Robux in eligible games" from US buyers verified 18+.
  - Balances earned before 2025-09-05 still cash out at the legacy 0.0035.
  - The minimum is 30,000 Earned Robux ($114). You must be 13+ with a W-9 or W-8 on file ([DevEx](https://create.roblox.com/docs/production/monetization/developer-exchange)).
  - Creators "generally earn 70%" of in-game Robux sales ([Monetize](https://create.roblox.com/docs/monetize)).
  - Which games count as "eligible" for 0.0054 was not checked `[unverified]`.
- **D4: both are right; no conflict.**
  - Creator Hub: median $1,550 for the 12 months to 2025-12-31; over 35,000 DevEx creators; top 1,000 averaged $1.3M ([Monetize](https://create.roblox.com/docs/monetize)).
  - Press reports of RDC: median about $1,500 for the 12 months to 2026-06-30; top 10 averaged $65.7M; top 1,000 averaged $1.4M; over 42,000 creators ([Dexerto](https://www.dexerto.com/roblox/robloxs-top-creators-average-65-7-million-a-year-but-most-make-far-less-3408675/), [IBTimes](https://www.ibtimes.co.uk/roblox-top-creators-devex-payouts-2026-1819403)).
  - The newer figure still reaches us only through the press.
- **D5: confirmed by the SEC exhibit.**
  - DAU grew 10% year on year to 123M.
  - 57% of global DAU are age-checked: 35% under 13, 38% aged 13–17, 27% 18+. The letter calls these "estimates derived from limited information."
  - DevEx fees were $363M for the quarter ([Q2 ex99.1](https://www.sec.gov/Archives/edgar/data/0001315098/000162828026051059/ex991-robloxq22026earnin.htm)).
  - This supersedes Q1. A Q3 2026 letter was not checked `[unverified]`.
- **D6: confirmed, with additions.**
  - The 250 plays must come from "highly engaged age-checked users" within 60 days.
  - Kids allows only Minimal and Mild labels. Select allows Minimal, Mild and Moderate (9+).
  - The **creator** must be age-checked, verified and using 2-Step Verification ([Kids & Select](https://create.roblox.com/docs/production/publishing/kids-and-select)).
  - The label this game would get is still `[unverified]`.
- **D7: confirmed, but narrower than Map 2 says.** The page reads: "A custom thumbnail is required for your game to receive impressions from homepage recommendations." It says nothing similar about search ([Discovery](https://create.roblox.com/docs/discovery)).
- **D8: confirmed, with an addition neither map had.** The ranked signals are:
  - play-through rate (the strongest signal)
  - first-play bounce
  - play days
  - playtime (capped at 60 minutes per user per day)
  - **intentional co-play days per user**
  - qualified sessions
  - spend days
  - Robux spent

  All are measured only on users who arrived from Recommended for You. Co-play favours the "with friends" framing ([Discovery](https://create.roblox.com/docs/discovery)).
- **D9: confirmed, with a traffic floor.**
  - Similar-game benchmarks cover retention, session time, ARPPU/ARPDAU/CVR and play-through rate. They are shown as a 50th–90th percentile band (the page's example is D1 retention of 12.11–18.73%) and update daily.
  - Peer games must have at least 100 DAU.
  - **To see all KPIs, your game needs more than 10 DAU and 10 play hours for 7 consecutive days** ([Analytics dashboard](https://create.roblox.com/docs/production/analytics/analytics-dashboard)).
- **D10: confirmed.** Engagement-Based Payouts was deprecated on 2025-07-24 and replaced by Creator Rewards. No rate is published ([Engagement payouts](https://create.roblox.com/docs/production/monetization/engagement-based-payouts)).
- **D1 (route C facts): confirmed.**
  - First-time card users are charged $5 when they submit a campaign.
  - Only users 18+ can add a card. Users 13+ can convert Robux to ad credit, irreversibly.
  - The Engagement objective says to "expect a higher cost per play."
  - No cost-per-play figure is published ([Ads Manager](https://create.roblox.com/docs/production/promotion/ads-manager)).
- **D16: resolved as timing, not conflict.**
  - RoWatcher shows an undated Forsaken snapshot of about 135,861 concurrent players, an all-time peak above 138,000, and a March 2026 spike past 86K ([RoWatcher news](https://rowatcher.com/news/forsaken-s-floral-update-drives-the-survival-horror-hit-past-86k-players), [RoWatcher](https://rowatcher.com/games/6331902150)).
  - Map 1's 42,108 is another moment in time.
  - The same tracker gives undated readings two to three times apart. That supports market-proof-gap.
- **D11, D12, D14, D15: `[unverified]` by me.**
  - D11: Map 2 says there is no `.git`; Map 1 says the state is unknown; the 10-21 log calls "no git" stale.
  - D12 and D14: Map 2 only.
  - D15: Map 2's "at least 5" may clash with Map 1's "four-player takeover" hypothesis. Both cite `GAME-DESIGN.md` §5 and §9.

---

## WHERE IT STANDS
- **Status:** the project is `status: parked`. "Milestone 1 begins a six-month path." (`roblox.md § (before the first heading)`)
- **August snapshot:** on 2026-08-17 there were "347 lines of Luau. No tests. No git repository." Milestone 0 was complete; Milestones 1–15 remain (`roblox.md § State`).
- **Latest log:** on 2026-10-23 the traversal code "now exists" but the project "stays parked", and check/build overwrites the primitive place (`roblox.md § Log`).
- **README:** the Phase 0 traversal spike is in progress. Build and type checks pass; live Rojo sync, save/reopen acceptance and the human camera-comfort test are pending (`README.md § Roblox Project`, `§ Getting it into Studio`).
- **Conflict on progress:** the production research, also dated 10-23, says "no source advancement into playable milestones was observed." That disagrees with both the log and the August "Milestone 0 complete" label (`PRODUCTION-AND-GROWTH-RESEARCH.md § Current evidence`).
- **Conflict on git:** the 10-21 log calls "no git" stale, but Map 2's listing shows `tests/UnitTest/` and no `.git` `[unverified]`.
- **Sign-off:** the Milestone 1 Definition of Done is still PROPOSED and unsigned (`roblox.md § Definition of Done`).
- **Market evidence:** none from play. No Robux prices are set (`GAME-DESIGN.md § 6`).

## THE MAP
```
                         ┌───────────────────────────────┐
   A. DESK MARKET SCAN ◄─┤  "How will Thieving Spiders    ├─► C. PAID TRAFFIC PILOT
   comparables, payout   │   perform, what could it earn, │   Ads Manager Plays, $5 first
   maths, policy, audience│   and what are the downsides?"│   charge, 18+ card; buys the
   (mostly done in this  │                                │   traffic floor analytics needs
    map; hypothesis only)│   Today: parked, phone camera  │   (needs gate 3; paid plays ≠
                         │   gate unproven, no playable   │    organic ranking)
                         │   loop, no prices              │
                         └───────────────┬───────────────┘
                                         │
                                         ▼
                          B. PROVE IT, THEN MEASURE IT
                          gate 0 open/sync/play → gate 1 phone camera go/no-go
                          → gate 2 mixed-device rounds → gate 3 onboarding
                          → gate 4 cohorts vs Creator Analytics benchmarks
                          (months; the only route to real demand data)
```

## ROUTES

**A. Desk market scan.** A written report covering comparables, payout maths, policy fit, audience mix and discovery signals. Most of these facts are now gathered and checked in this map.
- **What it can and can't show:** it can bound the upside and the downside. It cannot show demand, because no comparable's revenue is verifiable and no prices are set (`GAME-DESIGN.md § 6`; market-proof-gap).
- **Estimates:** hours to about 1 day; roughly 20–150K tokens (the two maps differ); about $0 [estimate].
- **Tools:** Creator Hub docs, SEC/IR letters, RoWatcher/Rotrends free views. RoMonitor and Rolimons gave no usable data.
- **Cost of adopting:** tracker snapshots are undated and disagree. The latest per-creator figures reach us only through press echoes.

**B. Prove it, then measure it.** Work through the gate table (`PRODUCTION-AND-GROWTH-RESEARCH.md § Development gates and spending`):
1. Gate 0: one more open/sync/play cycle works.
2. Gate 1: a phone and PC camera-comfort verdict. This is go/no-go.
3. Gate 2: both roles finish rounds on mixed devices.
4. Gate 3: new users understand the loop.
5. Gate 4: joins, completed rounds and D1/D7 cohorts.

Then read the funnel (join → controls → route → pickup → deposit → completion, split by role and device) against Creator Analytics' similar-game band.
- **Estimates:** weeks to reach gate 1, months to reach gate 4. The journal calls Milestone 1 a six-month path. Several million tokens; little cash [estimate].
- **Tools:** Rojo, Studio, Check.ps1, a physical phone, Creator Analytics.
- **Cost of adopting:**
  - Set up git and tests first.
  - Sign off the Definition of Done.
  - Stop making Studio-only edits, because the build overwrites them.
  - Instrument the funnel.
  - Benchmarks only appear after **more than 10 DAU and 10 play hours for 7 consecutive days**. Friends and testers have to supply that traffic, or C does.

**C. Paid traffic pilot.** Starts only after B passes gate 3. Run an Ads Manager "Plays" campaign to get D1/D7 cohorts and cost per D7-returning player sooner than organic traffic would (`PRODUCTION-AND-GROWTH-RESEARCH.md § Measurement and experiments`).
- **Estimates:** a $5 first charge. A test worth reading probably costs $100–$500 over 1–3 weeks `[unverified estimate]`. About 100K tokens.
- **Tools:** Ads Manager, Creator Analytics.
- **Cost of adopting:**
  - The card holder must be 18+.
  - Converting Robux to ad credit cannot be undone.
  - No cost-per-play figure is published, and Engagement campaigns cost more per play.
  - Discovery ranks only users who arrive organically from Recommended for You, so paid plays don't buy ranking.
  - The plan names no budget.

## VECTORS
| vector | A. Desk scan | B. Prove, then measure | C. Paid pilot |
|---|---|---|---|
| GROUND | Needs no build. The game is parked (`roblox.md § State`) | Traversal code exists, but the build overwrites the place (`roblox.md § Log`). The research doc disagrees (`§ Current evidence`) | Nothing playable to advertise yet |
| GATES | Nothing blocks it; the output is only a hypothesis | Gate 1 phone camera is go/no-go. The Definition of Done is unsigned (`roblox.md § The gate that matters`) | Needs gate 3 (`§ Development gates and spending`) |
| FIT | Q2 2026: 123M DAU; of the 57% age-checked, 35% under 13, 38% 13–17, 27% 18+ ([Q2 ex99.1](https://www.sec.gov/Archives/edgar/data/0001315098/000162828026051059/ex991-robloxq22026earnin.htm)). No paid random items in the plan | Design: 8 players, 1 hunter vs 4–7 spiders. Minimum round of 5 vs a four-player takeover hypothesis `[unverified]` (`GAME-DESIGN.md § 5`, `§ 9`). Kids & Select needs 250 engaged age-checked plays in 60 days and a Minimal/Mild label (Moderate blocks Kids); the label is `[unverified]` ([Kids & Select](https://create.roblox.com/docs/production/publishing/kids-and-select)) | 18+ card; 13+ to convert Robux ([Ads Manager](https://create.roblox.com/docs/production/promotion/ads-manager)) |
| SOURCES | First-party docs for payouts and policy. Comparable numbers come from undated trackers | Your own Creator Analytics is first-party | Ads Manager docs only; no cost per play |
| COST | About $0; hours to a day | Months of build; cash about $0 | $5 to start; real budget about $100–500 `[unverified]` |
| TOOLS | RoWatcher, Rotrends free tier, Creator Hub, SEC/IR letters | Rojo, Studio, Check.ps1, a phone, Creator Analytics | Ads Manager (Plays / Engagement / Earnings), Creator Analytics |
| PITFALLS | Median DevEx earner ≈ $1,500–1,550 a year; that figure covers only cashing-out creators ([Monetize](https://create.roblox.com/docs/monetize)). No first-hand DevForum failure reports found | Empty lobbies (server-fill-risk). Homepage recommendations need a custom thumbnail, and the cold-start plan has none ([Discovery](https://create.roblox.com/docs/discovery)) | Engagement objective costs more per play. Paid plays are not organic ranking |
| PRIOR ART | Forsaken readings range from 42K to 136K, with an all-time peak above 138K (undated). Bite By Night 295K peak, Violence District 168K, Piggy 83K. MM2 trackers disagree. No spider heist game found | "Roblox Spider" (giant-spider survival) exists; no numbers | not checked |
| PROOF | Can't prove performance | Funnel plus D1/D7 against the similar-game 50th–90th percentile band, updated daily. A comparison, not a pass mark ([Analytics](https://create.roblox.com/docs/production/analytics/analytics-dashboard)) | Cost per D7-returning player; no target set |
| INDEPENDENCE | Press reports echo one RDC disclosure. ROLearn's "85% under $100/mo" is unsourced `[unverified]` | Own data is independent of trackers; recruitment bias still applies | Whether paid players skew the organic D7 read `[unverified]` |
| REWORK TRAPS | The invoice economy may suppress spectacle (`GAME-DESIGN.md § Destruction`) | Git and tests state unclear. Full persistence (`§ 3`) vs a test "without a large … progression economy" (`§ Product priorities`). Studio edits lost on build | Buying traffic before the shape is settled: 1v4–7 PvP (`GAME-DESIGN.md § 4/5`) vs "you and your friends" (`§ Recommended direction`). Discovery's co-play signal favours the latter. Paid hunter priority is decided in `§ 8` but flagged in `§ Product priorities` |

**Profit maths that applies to every route.** These are cash-out values before taxes, ad spend or tools (cashout-is-not-profit).
- **Rates:** $0.0038 per Earned Robux as standard. $0.0054 for Robux from verified US 18+ buyers in eligible games ([DevEx](https://create.roblox.com/docs/production/monetization/developer-exchange)).
- **Minimum:** 30,000 Earned Robux ($114). You need to be 13+ with a W-9 or W-8.
- **Share:** creators keep about 70% of in-game Robux sales ([Monetize](https://create.roblox.com/docs/monetize)).
- **Worked example:** a 1,000-Robux pass yields 700 Earned Robux, which is ≈ **$2.66**, or ≈ $3.78 at the 18+ rate.
- **Creator Rewards** replaced Premium/Engagement payouts on 2025-07-24. No rate is published.
- **No prices set:** the design gives only relative prices, so gross revenue can't be modelled (`GAME-DESIGN.md § 6`).
- **Distribution:**
  - Median DevEx creator: $1,550 for calendar 2025 (Roblox), or ≈ $1,500 for the 12 months to 2026-06 (press reports of RDC).
  - Top 1,000 averaged $1.3–1.4M; the top 10 averaged $65.7M.
  - Only about 35–42K creators cash out at all.

## RECOMMENDED
**Route B, with C kept as its accelerator once gate 3 passes.**
- The phone-camera go/no-go could end the game before any market or profit number matters.
- Performance can only be shown by your own funnel and cohorts.
- Creator Analytics now gives a similar-game percentile band to read those cohorts against. It only unlocks after more than 10 DAU and 10 play hours for 7 consecutive days. That is exactly where C (or recruited friends) fits.
- A is mostly done in this map. Use it to set prices and a spending stop rule, not to forecast demand.

(`roblox.md § The gate that matters`; `PRODUCTION-AND-GROWTH-RESEARCH.md § Measurement and experiments`; [Analytics](https://create.roblox.com/docs/production/analytics/analytics-dashboard))

## SOURCES
Files:
- `../../~~vaults~~/engineering_Journal/Projects/roblox.md`
- `../../roblox/README.md`
- `../../roblox/docs/GAME-DESIGN.md`
- `../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md`
- `../../roblox` (listing, via Map 2)
- `C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Misc/Roblox-Market-Direction.md`

URLs:
- [Developer Exchange](https://create.roblox.com/docs/production/monetization/developer-exchange)
- [Monetize](https://create.roblox.com/docs/monetize)
- [Monetize experiences](https://create.roblox.com/docs/en-us/monetize-experiences)
- [Engagement-based payouts](https://create.roblox.com/docs/production/monetization/engagement-based-payouts)
- [Paid random items](https://create.roblox.com/docs/production/monetization/paid-random-items)
- [Subscriptions](https://create.roblox.com/docs/production/monetization/subscriptions)
- [Rewarded video ads](https://create.roblox.com/docs/production/promotion/rewarded-video-ads)
- [Content maturity](https://create.roblox.com/docs/production/promotion/content-maturity)
- [Kids and Select](https://create.roblox.com/docs/production/publishing/kids-and-select)
- [Ads Manager](https://create.roblox.com/docs/production/promotion/ads-manager)
- [Discovery](https://create.roblox.com/docs/discovery)
- [Discovery FAQ](https://create.roblox.com/docs/discovery-faq)
- [Analytics](https://create.roblox.com/docs/production/analytics)
- [Analytics dashboard](https://create.roblox.com/docs/production/analytics/analytics-dashboard)
- [Q2 2026 ex99.1](https://www.sec.gov/Archives/edgar/data/0001315098/000162828026051059/ex991-robloxq22026earnin.htm)
- [Q1 2026 ex99.1](https://www.sec.gov/Archives/edgar/data/0001315098/000162828026028882/ex991-q12026earningsshar.htm)
- [Dexerto](https://www.dexerto.com/roblox/robloxs-top-creators-average-65-7-million-a-year-but-most-make-far-less-3408675/)
- [IBTimes](https://www.ibtimes.co.uk/roblox-top-creators-devex-payouts-2026-1819403)
- [ROLearn](https://rolearn.dev/insights/roblox-creator-earnings-how-much-developers-make)
- [RoWatcher Forsaken](https://rowatcher.com/games/6331902150)
- [RoWatcher Forsaken news](https://rowatcher.com/news/forsaken-s-floral-update-drives-the-survival-horror-hit-past-86k-players)
- [RoWatcher MM2](https://rowatcher.com/games/66654135/murder-mystery-2/dying)
- [RoWatcher Bite By Night](https://rowatcher.com/games/8202280624)
- [RoWatcher Violence District](https://rowatcher.com/games/6739698191/cure-violence-district)
- [RoWatcher Piggy](https://rowatcher.com/games/1516533665/piggy-mr-stitchy/dying)
- [Forsaken](https://www.roblox.com/games/18687417158/Forsaken?placeId=18687417158&universeId=6331902150)
- [Steal From Forsakens](https://www.roblox.com/games/95108550811164/Steal-From-Forsakens)
- [Sportskeeda: Roblox Spider](https://www.sportskeeda.com/roblox-news/how-play-roblox-spider)
- [Rotrends DevForum](https://devforum.roblox.com/t/rotrends-%E2%80%93-analyze-trends-keywords-and-game-stats/3471292)
- [RoMonitor](https://romonitorstats.com)
- [Rolimons](https://www.rolimons.com/requestgame)
- [Rotrends](https://www.rotrends.com/game/66654135)

## CONCEPTS
```concepts
market-proof-gap: still holds — desk data are undated tracker snapshots and press echoes; only own play data shows demand. Source: PRODUCTION-AND-GROWTH-RESEARCH.md § Current evidence
traversal-feel-gate: phone/PC wall-ceiling camera comfort is go/no-go; Milestone 1 Definition of Done still PROPOSED and unsigned as of 2026-10-23. Source: roblox.md § The gate that matters
no-performing-threshold: files set no numeric target; Creator Analytics now shows a daily similar-game 50th–90th percentile band (comparison, not pass mark). Source: create.roblox.com analytics-dashboard
benchmark-traffic-floor: full Creator Analytics KPIs need >10 DAU and 10 play hours for 7 consecutive days; peer pool is games with ≥100 DAU. Source: create.roblox.com analytics-dashboard
devex-net-yield: 0.0038 USD per Earned Robux standard, 0.0054 for verified US 18+ buyers in eligible games, 0.0035 legacy pre-2025-09-05; 30,000 minimum; ~70% kept on in-game sales, so a 1,000-Robux pass ≈ $2.66. Source: create.roblox.com developer-exchange, monetize
cashout-is-not-profit: DevEx cash is before taxes, ad spend and tools; Creator Rewards has no published rate. Source: create.roblox.com engagement-based-payouts
comparable-revenue-unverified: no per-game revenue is verifiable; Roblox publishes only the distribution (median $1,550 CY2025; ≈$1,500 to 2026-06 via press). Source: create.roblox.com monetize; Dexerto
roblox-audience-mix: Q2 2026 supersedes Q1 — 123M DAU; of 57% age-checked, 35% under 13, 38% 13–17, 27% 18+. Source: SEC Q2 2026 ex99.1
kids-select-gate: Kids/Select reach needs 250 unique plays by highly engaged age-checked users in 60 days, a Minimal/Mild label (Moderate blocks Kids), and an age-checked, verified, 2SV creator. Source: create.roblox.com kids-and-select
server-fill-risk: 8-player 1v4–7 design; minimum round of 5 vs four-player takeover hypothesis unresolved. Source: GAME-DESIGN.md § 5, § 9
spectacle-economy-tension: charging the hunter for destruction may suppress the spectacle meant to get the game found. Source: GAME-DESIGN.md § Destruction
discovery-thumbnail-gap: homepage recommendations require a custom thumbnail; the cold-start plan has no thumbnail step. Source: create.roblox.com discovery; GAME-DESIGN.md § 9
co-play-signal: discovery ranks intentional co-play days per user, favouring the "with friends" heist framing over strangers-matchmade PvP. Source: create.roblox.com discovery
paid-plays-ranking-conflict: discovery signals count only organic Recommended-for-You arrivals; Ads Manager needs an 18+ card, publishes no cost per play, and charges $5 at first submission. Source: create.roblox.com discovery, ads-manager
```

## COVERAGE

Written by research/run.sh from the checked brief, not by a model. Every section of every source, and who read it in full.

| section | file | heading | chars | read by |
|---|---|---|---:|---|
| F1.S1 | ../../~~vaults~~/engineering_Journal/Projects/roblox.md | (before the first heading) | 228 | Worker A |
| F1.S2 | ../../~~vaults~~/engineering_Journal/Projects/roblox.md | roblox — Thievin' Spiders | 446 | Worker A |
| F1.S3 | ../../~~vaults~~/engineering_Journal/Projects/roblox.md | State | 528 | Worker A |
| F1.S4 | ../../~~vaults~~/engineering_Journal/Projects/roblox.md | The gate that matters | 413 | Worker A |
| F1.S5 | ../../~~vaults~~/engineering_Journal/Projects/roblox.md | Definition of Done — PROPOSED, needs your sign-off | 327 | Worker A |
| F1.S6 | ../../~~vaults~~/engineering_Journal/Projects/roblox.md | Park reason | 62 | Worker A |
| F1.S7 | ../../~~vaults~~/engineering_Journal/Projects/roblox.md | Log | 5468 | Worker A |
| F2.S1 | ../../roblox/README.md | Roblox Project | 587 | Worker A |
| F2.S2 | ../../roblox/README.md | Layout | 866 | Worker A |
| F2.S3 | ../../roblox/README.md | Where code goes | 696 | Worker A |
| F2.S4 | ../../roblox/README.md | Naming | 528 | Worker A |
| F2.S5 | ../../roblox/README.md | Getting it into Studio | 1268 | Worker A |
| F2.S6 | ../../roblox/README.md | Non-negotiables | 457 | Worker A |
| F3.S1 | ../../roblox/docs/GAME-DESIGN.md | Thievin' Spiders — Game Design | 128 | Worker A |
| F3.S2 | ../../roblox/docs/GAME-DESIGN.md | Lineage | 1451 | Worker A |
| F3.S3 | ../../roblox/docs/GAME-DESIGN.md | 1. The game in two sentences | 371 | Worker A |
| F3.S4 | ../../roblox/docs/GAME-DESIGN.md | 2. Core loop | 1164 | Worker A |
| F3.S5 | ../../roblox/docs/GAME-DESIGN.md | Escalation — Pest Control's arsenal grows *during* the round | 1149 | Worker A |
| F3.S6 | ../../roblox/docs/GAME-DESIGN.md | Destruction — the invoice, and why wrecking the house still costs you | 4975 | Worker A |
| F3.S7 | ../../roblox/docs/GAME-DESIGN.md | 3. Persistence | 779 | Worker A |
| F3.S8 | ../../roblox/docs/GAME-DESIGN.md | 4. Scope of the world | 473 | Worker A |
| F3.S9.1 | ../../roblox/docs/GAME-DESIGN.md | 5. Multiplayer shape (part 1/2) | 11980 | Worker B |
| F3.S9.2 | ../../roblox/docs/GAME-DESIGN.md | 5. Multiplayer shape (part 2/2) | 7489 | Worker B |
| F3.S10.1 | ../../roblox/docs/GAME-DESIGN.md | 6. Monetization (part 1/2) | 11989 | Worker B |
| F3.S10.2 | ../../roblox/docs/GAME-DESIGN.md | 6. Monetization (part 2/2) | 8017 | Worker B |
| F3.S11 | ../../roblox/docs/GAME-DESIGN.md | 7. Starting point | 78 | Worker A |
| F3.S12 | ../../roblox/docs/GAME-DESIGN.md | 8. Decisions & remaining questions | 4240 | Worker A |
| F3.S13 | ../../roblox/docs/GAME-DESIGN.md | 9. Cold start & discovery — the commercial risks | 4953 | Worker C |
| F3.S14 | ../../roblox/docs/GAME-DESIGN.md | 10. Still open ❓ | 311 | Worker A |
| F4.S1 | ../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md | Thievin’ Spiders — production, AI tooling and audience growth | 270 | Worker A |
| F4.S2 | ../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md | Recommended direction | 1009 | Worker A |
| F4.S3 | ../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md | Current evidence | 828 | Worker A |
| F4.S4 | ../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md | Product priorities | 1377 | Worker A |
| F4.S5 | ../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md | Core tool decisions | 1930 | Worker C |
| F4.S6 | ../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md | Modeling tools and asset pipeline | 4166 | Worker C |
| F4.S7 | ../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md | AI models, RAG and connections | 5151 | Worker C |
| F4.S8 | ../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md | Orchestration and runtime structure | 2300 | Worker C |
| F4.S9 | ../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md | Audience and advertising | 5878 | Worker B |
| F4.S10 | ../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md | Measurement and experiments | 3026 | Worker A |
| F4.S11 | ../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md | Development gates and spending | 1720 | Worker A |
| F4.S12 | ../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md | Next action and limits | 701 | Worker A |
| F5.S1 | listing of ../../roblox | (whole file) | 1720 | Worker A |

## YOUR CALL
You want to research how Thieving Spiders will perform, its potential profits and its downsides. Which route do you want to take?
- **A:** a desk market scan, mostly done above.
- **B:** prove the phone camera and the core loop first, then measure real players against Roblox's benchmarks.
- **C:** a paid traffic pilot once B passes gate 3.
