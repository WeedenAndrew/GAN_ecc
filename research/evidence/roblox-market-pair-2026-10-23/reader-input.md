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

Do not build, install or adopt anything. Do not say which model, product or
vendor you are.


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

## Files to read first
1. `../../~~vaults~~/engineering_Journal/Projects/roblox.md`: the newest handoff is the 2026-10-23 log. The project is parked. Andrew chose a premade spider, and the feel gate is still in force.
2. `../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md`: earlier audience, ads and discovery findings. Treat these as prior research to re-check, not to redo.
3. `../../roblox/docs/GAME-DESIGN.md`: the loop, the invoice economy and the monetization intent. The supplied text is cut off before §6 and §9.3, so say so instead of guessing at them.
4. `../../roblox/README.md`: current build state.

`DEVELOPMENT-PLAN.md`, `BUILD-ORDER.md` and `RESEARCH-SOURCES.json` appear in the listing, but their text is not supplied. Do not cite them as read.

## Worker briefs

### Worker A — GROUND, GATES, FIT, REWORK TRAPS
- **Q1:** From the files alone: what exists, what is unproven, and what monetization ideas are stated (cosmetics first, spider-side sidegrades, no cooldown or charge sales, gamepass tools on the loadout screen)?
  - **Tools:** none; use the file text only
  - **Aim for:** the files above
  - **Start from:** the State and Log sections of `roblox.md`, and §5 of `GAME-DESIGN.md`
  - **Stop when:** 0 fetches
- **Q2:** Does the Kids/Select rule still read "250 unique plays from highly engaged age-checked players in 60 days"? Are there any new fees or prerequisites?
  - **Tools:** page fetch
  - **Aim for:** Roblox's own doc page
  - **Start from:** https://create.roblox.com/docs/production/publishing/kids-and-select
  - **Stop when:** 2 fetches
- **Q3:** What are Roblox's latest figures for DAU, age split (under-13 vs 13+), device mix (mobile share), regional bookings and average bookings per DAU?
  - **Tools:** web search, page fetch
  - **Aim for:** the latest shareholder letter or 10-Q
  - **Start from:** https://ir.roblox.com
  - **Stop when:** 3 fetches
- **Q4:** Which Content Maturity label would cartoon bug-squashing, flame tools and fire hazards get? What does that label do to audience reach and discovery?
  - **Tools:** page fetch
  - **Aim for:** Roblox's content maturity docs
  - **Start from:** https://create.roblox.com/docs/production/promotion/content-maturity
  - **Stop when:** 3 fetches
- **Q5:** Which Roblox monetization rules could force a rework of the design's plan? Check paid random items, game passes vs developer products, subscriptions, regional or price optimization, and selling PvP tools.
  - **Tools:** page fetch
  - **Aim for:** the docs under create.roblox.com/docs/production/monetization
  - **Start from:** https://create.roblox.com/docs/production/monetization
  - **Stop when:** 3 fetches

### Worker B — PRIOR ART, SOURCES, INDEPENDENCE
- **Q1:** Which Roblox experiences come closest to this game? Look at tiny creatures vs one big hunter in a house (try Ratty Catty and Hide and Seek Extreme) and 1-vs-N asymmetric games (Piggy, Flee the Facility, Forsaken, Survive the Killer). For each, give the creator, launch date, visits, current players and favourites.
  - **Tools:** web search, page fetch
  - **Aim for:** each game's own roblox.com page
  - **Start from:** search `"Ratty Catty" roblox`
  - **Stop when:** 6 fetches
- **Q2:** Is the asymmetric genre on Roblox rising or saturated in 2025–2026?
  - **Tools:** web search, page fetch
  - **Aim for:** Roblox's charts page
  - **Start from:** https://www.roblox.com/charts, then search `Forsaken roblox peak concurrent`
  - **Stop when:** 4 fetches
- **Q3:** For *Kill It With Fire* and *Burglin' Gnomes*: release date, price, review count, and any sales figure the publisher has stated.
  - **Tools:** web search, page fetch
  - **Aim for:** the Steam store pages and publisher statements
  - **Start from:** search `Kill It With Fire Steam`
  - **Stop when:** 3 fetches
- **Q4:** For each revenue figure found for a comparable game (for example Piggy's earnings), trace where it came from: the creator, Roblox IR, or an estimate site. Flag figures that are only echoes.
  - **Tools:** web search
  - **Aim for:** the original interview or statement
  - **Start from:** search `MiniToon Piggy revenue interview`
  - **Stop when:** 4 fetches
- **Q5:** Who runs the third-party Roblox stats sites (RoMonitor, Rolimons), and what method do they say they use for their estimates?
  - **Tools:** web search
  - **Aim for:** each site's own about or methodology page
  - **Start from:** search `RoMonitor Stats methodology`
  - **Stop when:** 3 fetches

### Worker C — COST, TOOLS
These workers run on the cheap tier. Report how many fetches you used.
- **Q1:** What is the current DevEx rate, and what are the eligibility minimums? What share does a creator keep on passes and products? Is it still Premium Payouts, or has Creator Rewards replaced it?
  - **Tools:** page fetch
  - **Aim for:** Roblox's help and docs pages
  - **Start from:** https://create.roblox.com/docs/production/earning-on-roblox
  - **Stop when:** 3 fetches
- **Q2:** What has Roblox published about how creator earnings are spread: the total paid out, and how many creators earn more than $10k and more than $1M?
  - **Tools:** web search, page fetch
  - **Aim for:** the 10-K or Roblox's newsroom or RDC posts
  - **Start from:** search `Roblox creators earned 2025 developer exchange`
  - **Stop when:** 4 fetches
- **Q3:** How are Ads Manager campaigns priced: the billing model, minimum spend, and how they are funded? Do the Plays, Earnings and Engagement objectives still exist?
  - **Tools:** page fetch
  - **Aim for:** the Ads Manager docs
  - **Start from:** https://create.roblox.com/docs/production/promotion/ads-manager
  - **Stop when:** 3 fetches
- **Q4:** What market-research tools are there (Creator Hub analytics, RoMonitor, Rolimons, Google Trends)? For each, give its price and what it measures.
  - **Tools:** web search
  - **Aim for:** each tool's pricing page
  - **Start from:** search `RoMonitor Stats pricing`
  - **Stop when:** 4 fetches

### Worker D — PITFALLS, PROOF
- **Q1:** Find failure reports from Roblox developers who launched asymmetric or round-based games: empty servers, low server fill, or an unbalanced solo role.
  - **Tools:** web search
  - **Aim for:** DevForum threads
  - **Start from:** search `devforum asymmetric game no players`
  - **Stop when:** 5 fetches
- **Q2:** What do developers report about sponsored-ad results (cost per play, poor conversion), 2025–2026?
  - **Tools:** web search
  - **Aim for:** DevForum threads
  - **Start from:** search `devforum sponsored ads results 2025`
  - **Stop when:** 4 fetches
- **Q3:** How much of a risk is copying or leaking of games on Roblox, and how do Roblox's takedown and IP reporting work?
  - **Tools:** web search, page fetch
  - **Aim for:** Roblox's help pages
  - **Start from:** search `Roblox DMCA copied experience`
  - **Stop when:** 3 fetches
- **Q4:** What retention and engagement benchmarks does Roblox publish (D1/D7, playtime, peer benchmarks)? Which ones would count as "performing"?
  - **Tools:** page fetch
  - **Aim for:** the analytics docs
  - **Start from:** https://create.roblox.com/docs/production/analytics
  - **Stop when:** 3 fetches
- **Q5:** What official tools can test demand cheaply before a full build: thumbnail and experience A/B testing, and private tests?
  - **Tools:** web search, page fetch
  - **Aim for:** Roblox docs
  - **Start from:** search `create.roblox.com experiments A/B testing thumbnails`
  - **Stop when:** 3 fetches

## Known tool limits
- GitHub tree pages are robots-blocked for page fetch. Use the raw file URL, or search.
- Some sites return 403 on fetch but show their facts in search results (Sketchfab was one). Use search for those, and do not retry the fetch.
- Bot-protected sites (iaai.com was one) are never worked around. Report `not found` and name the site. SteamDB, RoMonitor or Rolimons may be bot-protected the same way; treat them identically.
- Licence summaries are not quotable. Fetch the licence's own text.
- Workers have web search and page fetch only. Every file they need is already in FILES.
- Roblox rates and policies change over time (DevEx, payouts, ads). Give every figure with the date it was published.
- If fetching Reddit or DevForum fails, use the search snippets.

## Not applicable
None. All eleven vectors are assigned.

## Return format, for every worker
```
Q1: <facts> — <URL or file path>
Q2: <facts> — <URL or file path>
Uncertain: <anything not verified>
```
`not found` beats a guess. Under about 400 words.


# Map 1

## WHERE IT STANDS

- **Parked; premade spider chosen.** Animation changes remain unscoped, and the PC/phone feel gate remains in force. `../../~~vaults~~/engineering_Journal/Projects/roblox.md`
- **Movement experiment exists:** floor/wall/ceiling checks reportedly pass; human comfort, live sync and save/reopen acceptance remain pending. `../../roblox/README.md`
- **Evidence conflict:** earlier research describes an unimplemented scaffold; the README reports subsequent traversal work. Neither establishes a complete multiplayer game. `../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md`; `../../roblox/README.md`
- **Market hook is a hypothesis:** tiny cooperative thieves versus destructive Pest Control; cosmetics and spider sidegrades are stated ideas. Supplied design stops before §6 and §9.3. `../../roblox/docs/GAME-DESIGN.md`
- **Commercial performance is unproven:** no measured player funnel or project revenue is supplied; latest platform demographic figures were not verified by the workers. `../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md`; [Roblox IR][IR]

## THE MAP

Proposed research routes—not commitments to production. [unverified]

```text
 [R1: Desk underwriting] <---- [ THIEVIN' SPIDERS ] ----> [R2: Gated validation]
   Comparables                     Market                  Desk underwriting
   Revenue scenarios               Profits                 + private playtests
   Downside review                 Downsides               + measured cohorts
```

## ROUTES

**R1 — Desk underwriting.** Review comparable demand, audience restrictions, monetization rules and revenue sensitivities; produce a decision about whether further validation deserves your time. It cannot establish this game’s retention or sales without player evidence. [Growth][G]

**Estimates:** 8,000–15,000 tokens / 1–2 working days / $0 incremental research spend, excluding your time. [unverified] **Tools:** official documentation, public experience pages, free Creator Hub Analytics and Google Trends; tracker pricing and methodology remain unverified. [Analytics events][AE], [Trends][T], [RoMonitor][RM] **Adoption cost:** reading and manual comparison; no new subscription assumed. [unverified]

The useful financial calculation is **buyer Robux spent × creator share × applicable DevEx rate**, followed by deductions for expenses. Workers report a 70% share on your own in-experience passes/products and a standard $0.0038 DevEx rate for eligible earnings from September 5, 2025; the calculation below excludes special rates and Creator Rewards. [Monetization][M], [DevEx][E]

| Illustrative monthly scenario | Buyer spending | Standard-rate cash-out before expenses |
|---|---:|---:|
| 10,000 monthly players; 1% buy; 500 Robux per buyer [unverified] | 50,000 Robux | $133 |
| Same audience; 3% buy [unverified] | 150,000 Robux | $399 |
| Same audience; 5% buy [unverified] | 250,000 Robux | $665 |

These are arithmetic sensitivities using the cited share/rate, **not predictions**; audience size, purchase rate and spending are all unverified. Development, art, acquisition, support and your labor still need cost estimates before calling any payout profit. [M][M], [E][E]; [unverified]

**R2 — Gated market validation.** Start with R1, then use invited tests when a complete small round exists; measure comprehension, both roles, rematches and return visits before considering capped acquisition. This follows the existing research’s sequence and preserves the phone/PC gate. [Growth][G], [Journal][J]

**Estimates:** 20,000–40,000 tokens / 2–4 weeks of research and test windows **after a testable round exists** / $0–$250 for optional recruiting or later traffic. [unverified] Creating that missing round is a separate, currently unestimated production dependency. [README][R]; [unverified] **Tools:** existing Studio workflow, invited playtest access, Creator Hub funnels/cohorts; Ads Manager only after useful repeat-play evidence. [README][R], [Playtests][P], [Analytics][A], [Growth][G] **Adoption cost:** instrumentation, recruiting, device testing and interpretation; dollar and labor costs remain unverified. [unverified] Ad credits introduce an irreversible funding conversion; a general campaign minimum was not established by the worker. [Ads Manager][AD]

## VECTORS

| Vector | R1 — Desk underwriting | R2 — Gated validation |
|---|---|---|
| **GROUND** | Underwrites an early project, not an operating business. [README][R], [Growth][G] | Missing multiplayer loop is a dependency before meaningful round tests. [README][R] |
| **GATES** | Check audience access: Kids/Select documentation includes 250 qualifying unique plays within 60 days plus account/publication prerequisites. [Eligibility][K] | Preserve physical-phone and PC acceptance; verify questionnaire-based maturity rather than assigning a label from the pitch. [Journal][J], [Maturity][CM] |
| **FIT** | Theft, scale and destructive misses give a differentiated pitch; demand remains hypothetical. [Design][D], [Growth][G] | Test whether both roles deliver that pitch and players voluntarily rematch. [Growth][G] |
| **SOURCES** | Official policies and experience snapshots; latest platform demographics not verified. [IR][IR], [Forsaken][F] | Adds first-party behavioral evidence, segmented by acquisition source. [Analytics][A], [Growth][G] |
| **COST** | Standard-rate example yields $133–$665 monthly before expenses under unverified assumptions. [M][M], [E][E] | Measures whether retained-player value can justify acquisition; prototype and labor costs remain unestimated. [Growth][G]; [unverified] |
| **TOOLS** | Free analytics/search-interest tools; RoMonitor pricing and estimate methodology not verified. [AE][AE], [T][T], [RM][RM] | Existing Studio plus invited testers and analytics; ad funding adds cash exposure. [R][R], [P][P], [AD][AD] |
| **PITFALLS** | Popular comparable games do not establish this project’s likely earnings; verified comparable revenue was not found. [F][F], [Hide and Seek Extreme][H]; [unverified] | Empty-server departures and weak ad engagement are documented anecdotes, not population-wide rates. [Lobby report][L], [Ad report][AR] |
| **PRIOR ART** | Hide and Seek Extreme and Forsaken establish adjacent hunting/asymmetry audiences; genre growth versus saturation remains unresolved. [H][H], [F][F], [Charts][C] | Use their role/readability patterns as test references, while testing this game’s distinct theft/invoice loop. [D][D], [H][H], [F][F] |
| **PROOF** | A sourced scenario model can expose required scale; it cannot prove retention. [G][G] | Compare D1, D7 and session behavior with available peer benchmarks; Roblox supplies no universal success threshold. [Dashboard][B], [A][A] |
| **INDEPENDENCE** | Official pages describe their own platform; third-party tracker methodology was not verified. [RM][RM], [C][C] | Separates pitch claims from observed player behavior; small invited samples still need broader confirmation. [G][G]; [unverified] |
| **REWORK TRAPS** | Full monetization sections are missing; paid-tool fairness remains unresolved. Random paid rewards add odds/restriction requirements. [D][D], [G][G], [Random items][RI] | Imported-art overwrite risk, unaccepted camera comfort and an invoice economy that discourages spectacle can force rework. [J][J], [R][R], [D][D] |

## RECOMMENDED

**R2 — Gated market validation**, because the decisive uncertainty is whether players enjoy and return to both roles on phone and PC; comparable popularity and payout arithmetic cannot answer that. [Growth][G], [README][R]

## SOURCES

- [Project journal][J] — `../../~~vaults~~/engineering_Journal/Projects/roblox.md`
- [README][R] — `../../roblox/README.md`
- [Game design, supplied excerpt][D] — `../../roblox/docs/GAME-DESIGN.md`
- [Earlier production and growth research, supplied excerpt][G] — `../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md`
- [Roblox investor relations][IR]
- [Monetization overview][M]; [DevEx][E]; [Paid random items][RI]
- [Kids/Select eligibility][K]; [Content maturity][CM]
- [Hide and Seek Extreme][H]; [Forsaken][F]; [Roblox charts][C]
- [Analytics][A]; [Analytics dashboard and benchmarks][B]; [Analytics event types][AE]
- [Private playtest access][P]; [Ads Manager][AD]
- [Google Trends help][T]; [RoMonitor][RM]
- [Developer report: departures before first round][L]; [Developer report: sponsored-ad engagement][AR]

[J]: ../../~~vaults~~/engineering_Journal/Projects/roblox.md
[R]: ../../roblox/README.md
[D]: ../../roblox/docs/GAME-DESIGN.md
[G]: ../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md
[IR]: https://ir.roblox.com
[M]: https://create.roblox.com/docs/monetize-experiences
[E]: https://create.roblox.com/docs/production/monetization/developer-exchange
[RI]: https://create.roblox.com/docs/production/monetization/paid-random-items
[K]: https://create.roblox.com/docs/production/publishing/kids-and-select
[CM]: https://create.roblox.com/docs/production/promotion/content-maturity
[H]: https://www.roblox.com/games/205224386/Hide-and-Seek-Extreme
[F]: https://www.roblox.com/games/18687417158/Forsaken
[C]: https://www.roblox.com/charts?SortFilter=1&nl=true
[A]: https://create.roblox.com/docs/production/analytics
[B]: https://create.roblox.com/docs/production/analytics/analytics-dashboard
[AE]: https://create.roblox.com/docs/production/analytics/event-types
[P]: https://create.roblox.com/docs/production/publishing/publish-games-and-places
[AD]: https://create.roblox.com/docs/production/promotion/ads-manager
[T]: https://support.google.com/trends/answer/4365533
[RM]: https://romonitorstats.com/
[L]: https://devforum.roblox.com/t/is-my-game-so-bad-that-7269-of-players-leave-before-they-get-into-their-first-round/3549078
[AR]: https://devforum.roblox.com/t/sponsored-ads-traffic-degrades-the-engagement-metrics-used-for-discovery-causing-paid-acquisition-to-harm-organic-ranking/4838351

## CONCEPTS

```concepts
market-proof-gap: The supplied research establishes a product hypothesis, not measured demand. Source: ../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md
cashout-is-not-profit: Standard-rate cash-out arithmetic excludes expenses and depends on unverified player-spending assumptions. Sources: https://create.roblox.com/docs/production/monetization/developer-exchange ; https://create.roblox.com/docs/monetize-experiences
dual-platform-feel-gate: Phone and PC acceptance remain required despite reported traversal checks. Source: ../../roblox/README.md
empty-server-risk: A developer reports substantial departures before first-round entry; this is anecdotal evidence. Source: https://devforum.roblox.com/t/is-my-game-so-bad-that-7269-of-players-leave-before-they-get-into-their-first-round/3549078
spectacle-economy-tension: Penalizing property damage can suppress the destructive play intended to generate entertaining clips. Source: ../../roblox/docs/GAME-DESIGN.md
```

## YOUR CALL

For your Roblox market research into how Thieving Spiders will perform, its potential profits and its downsides, which route do you want: **R1, desk underwriting**, or **R2, gated market validation**?

# Map 2

## WHERE IT STANDS
- The project is parked. Andrew chose a premade spider over the plan's original one, and the phone/PC feel check (Milestone 1a, go/no-go) is still the first step — `../../~~vaults~~/engineering_Journal/Projects/roblox.md`
- A local traversal test runs in Studio: floor → wall → ceiling, detach and recover. There is no replicated spider and no scoring. Live Rojo sync and save/reopen checks are still pending — `../../roblox/README.md`
- **Conflict:** the journal's State section says "No tests. No git repository", but its 2026-10-21 log calls the git claim stale, and the listing shows `tests/` — `roblox.md`, listing of `../../roblox`
- Money ideas on paper: cosmetics first, spider-side sidegrades, no cooldown or charge sales, gamepass tools shown on the loadout screen. "Paid hunter priority" is flagged for a rethink — `../../roblox/docs/GAME-DESIGN.md` §3/§5/§5a, `../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md`
- The design's own warning: if property damage cuts the payout, players learn to play carefully, and that deletes the funny, clip-worthy chaos. Proposed guards: payout never drops below ~40%, and XP is never deducted — `GAME-DESIGN.md` §Destruction
- §6 (monetization) and §9.3 (discovery) of `GAME-DESIGN.md` were cut off before they reached me, and `DEVELOPMENT-PLAN.md` / `BUILD-ORDER.md` were not read. Nothing here relies on them.

## THE MAP
```
                         ┌──────────────────────────────┐
   A ─ DESK STUDY ◄──────┤  THIEVIN' SPIDERS            │
   public data only:     │  market research:            │
   platform size,        │  how will it perform?        │
   payout maths,         │  how much could it make?     │
   similar games,        │  what are the downsides?     │
   downside list         │                              │
                         │  [parked · feel check open]  │
                         └──────┬───────────────┬───────┘
                                │               │
                 B ─ SIGNAL TEST ▼               ▼ C ─ GATE FIRST
                 clips of the existing          build the feel check +
                 climbing test → thumbnail      one-room round → private
                 test → small capped ads        playtests → Creator Hub
                 (needs a public place)         numbers once 100+ DAU
                                │               │
                                └──── all three meet at ────┘
                                  the Kids/Select gate and the 70% share /
                                  DevEx rate
```

## ROUTES

**A — Desk study (public data, no build)**
- **Scope:** Turn the workers' findings into one document:
  - platform size and audience;
  - the payout chain from Robux spent to cash (DevEx);
  - a table of similar games;
  - a downside list (fill risk, ads, copying, maturity label, money rules).
  - Revenue appears as an illustration only, never a forecast.
- **Tokens / time / money:** ~150–300k tokens, 1–2 sessions, $0 (all estimates).
- **Tools:** web search and page fetch; Roblox IR / SEC filings; create.roblox.com docs; third-party trackers (RoWatcher, Rolimons, RoMonitor).
- **What adopting them costs:**
  - The trackers name no operator and no method (https://www.rolimons.com/), or have no method page found (RoMonitor).
  - No similar game has a verified revenue figure; Piggy numbers are tracker echoes (https://rowatcher.com/games/1516533665/piggy).
  - The result can say what is plausible, not how this game will perform.

**B — Signal test (put the concept in front of players now)**
- **Scope:**
  - Short organic clips of the existing climbing test.
  - Then a public place with 2–5 thumbnails under Roblox's thumbnail personalization, which measures qualified play-through rate (https://create.roblox.com/docs/production/publishing/thumbnails).
  - Then a capped Ads Manager trial.
- **Tokens / time / money:** ~100–200k tokens, 2–4 weeks, ~$5–100 in ads (all estimates).
  - The first card charge is $5, unused balance refunded (https://create.roblox.com/docs/production/promotion/ads-manager).
  - A third-party blog's 4–12 Robux per visit is `[unverified]` (https://rowatcher.com/news/roblox-ads-in-2026-the-break-even-math-small-devs-ignore).
- **Tools:** Creator Hub publishing, thumbnail personalization, Ads Manager, Shorts/TikTok/Reels.
- **What adopting them costs:**
  - Publishing before the feel check exposes an unproven build and makes the concept copyable.
  - Paid ads now skip the stage order in `PRODUCTION-AND-GROWTH-RESEARCH.md`, which puts ads after stable onboarding.
  - Bought plays do not buy organic ranking (same doc, citing https://create.roblox.com/docs/discovery).
  - Players under 16 stay out of reach until the Kids/Select gate is met.

**C — Gate first (performance is measured, not predicted)**
- **Scope:** Unpark Milestone 1:
  - phone + PC feel check;
  - one-room round with steal, chase and an expensive miss;
  - private mixed-device playtests;
  - then Creator Hub D1/D7 retention and session time.
- **Tokens / time / money:** milestone 1 alone is weeks; the full path is the "six-month path" the journal names. Money ~$0 until assets or ads; tokens in the millions over the path (estimates). Sources: `roblox.md`; https://create.roblox.com/docs/production/analytics.
- **Tools:** Studio, Rojo, Luau tooling (already installed per `../../roblox/README.md`), physical phone, Creator Hub analytics.
- **What adopting them costs:**
  - Reverses the park decision (`roblox.md`).
  - "Similar games" benchmark scorecards only appear at 100+ DAU, and Roblox publishes no numeric "performing" threshold (https://create.roblox.com/docs/production/analytics).

## VECTORS

| Vector | A — Desk study | B — Signal test | C — Gate first |
|---|---|---|---|
| GROUND | Reads design and research docs only; the build state is irrelevant (`roblox.md`) | Only the local climbing test exists to show; no scoring (`README.md`) | Starts from the climbing test plus a pending premade-spider import (`roblox.md` 2026-10-23) |
| GATES | None to pass; just reports them | Kids/Select: 250 highly engaged plays in 60 days (16+ during trial), ID or face age check, 2-Step Verification, maturity questionnaire, Premium/Plus or refundable fee (https://create.roblox.com/docs/production/publishing/kids-and-select) | Feel check 1a first (`roblox.md`); then the same Kids/Select gate; cash-out needs age 13+ and 30,000 earned Robux (https://create.roblox.com/docs/production/earning-on-roblox) |
| FIT | 132M DAU in Q1 2026; age-checked users are 36% under 13, 38% 13–17, 26% 18+; device mix not found (https://www.sec.gov/Archives/edgar/data/0001315098/000162828026028882/ex991-q12026earningsshar.htm) | Cartoon squashing probably rates Mild, but that is inference; flame tools are not addressed (https://create.roblox.com/docs/production/promotion/content-maturity) | Mobile and PC are equal targets already (`PRODUCTION-AND-GROWTH-RESEARCH.md`); fit gets tested in play |
| SOURCES | Strong for platform facts (SEC, docs); weak for similar games (trackers, wiki) | Official docs for the tools; ad performance only from Roblox's own posts | First-party analytics once there is traffic |
| COST | Creators keep 70% of Robux sales; 10,000 Robux = $38 (earning-on-roblox URL). So 1,000 Robux spent → 700 kept → ~$2.66 cash (arithmetic). Worker estimate: ~$13.11 bookings per DAU per quarter, not a company figure | ~$5–100 ad cap `[estimate]`; billing by card, ad credits or one-way Robux conversion (ads-manager URL) | Weeks to months of build `[estimate]`; $0 cash until art or ads |
| TOOLS | Trackers: Rolimons has no named operator or method (https://www.rolimons.com/); RoMonitor is a Chrome extension by Silicon Digital Group Ltd, price not found (https://chrome.google.com/webstore/detail/romonitor-stats-roblox-st/ednkdolfafcikdchfnffkecohpnifogc); Google Trends not checked | Thumbnail personalization; there is no experience-level A/B test, and icon A/B is unsupported (https://devforum.roblox.com/t/icon-ab-testing/3274267) | Creator Hub D1/D7/D30 retention, session time, benchmarks at 100+ DAU (analytics URL) |
| PITFALLS | Money traps: random paid rewards need PolicyService checks; subscriptions must not pressure users; rules on selling PvP-advantage items not found (https://create.roblox.com/docs/production/monetization) | Zero impressions reported despite max bids (ads-manager docs snippet); copying risk, and a DMCA counter-notice restores content within ~14 business days (https://create.roblox.com/docs/production/publishing/dmca-guidelines) | 1 hunter vs 4–7 spiders needs full servers; Roblox staff are investigating 1-player servers being created (https://devforum.roblox.com/t/roblox-is-creating-1-player-servers-over-filling-existing-ones-harming-interaction/3981365); bot fallback still unproven (`PRODUCTION-AND-GROWTH-RESEARCH.md`) |
| PRIOR ART | Hide and Seek Extreme (Tim7775, 2015; visits and favourites conflict between sources) (https://roblox.fandom.com/wiki/Player:Tim7775/Hide_and_Seek_Extreme, https://profitable.app/roblox/games/hide-and-seek-extreme); Piggy 14.1B visits (tracker); Forsaken ~136k concurrent, undated (https://rowatcher.com/games/6331902150); "Ratty Catty" is a 2017 Steam game, not Roblox; Flee the Facility and Survive the Killer not found | Influences: Kill It With Fire (tinyBuild, 2020, 813 reviews; sequel 25 Nov 2025) (https://www.pcgamesn.com/kill-it-with-fire/free-steam-demo, https://www.gematsu.com/2025/11/kill-it-with-fire-2-launches-november-25); Burglin' Gnomes (Fobri, 10 Jun 2026, Very Positive from 1,799 reviews) (https://www.instant-gaming.com/en/21663-buy-burglin-gnomes-pc-steam/) | Same comparables; whether the genre is rising or saturated was **not checked** (charts not fetched) |
| PROOF | Can only show plausibility; no comparable revenue was verified | Thumbnail play-through measures clicks, not retention | Only route that measures this game; Roblox publishes no numeric pass mark (analytics URL) |
| INDEPENDENCE | Piggy and Forsaken figures are tracker echoes; no revenue from a creator or IR (Worker 2) | The −44% cost per play / +89% qualified play-through figures are Roblox's own, undated (https://devforum.roblox.com/t/more-ads-manager-upgrades/3659656) | Your own analytics; independent of third parties |
| REWORK TRAPS | Gamepass tools on the loadout screen may clash with PvP fairness; paid hunter priority already flagged (`GAME-DESIGN.md` §5a, `PRODUCTION-AND-GROWTH-RESEARCH.md`) | Publishing early locks in a first impression and a thumbnail before the feel check | The damage-economy trap must be tuned in the first playable round (`GAME-DESIGN.md` §Destruction) |

## RECOMMENDED
**A — Desk study.** It is the only route that answers your profits-and-downsides question without unparking the project or publishing an unproven build, and the workers have already gathered most of its inputs. Its own limit (no similar game has a verified revenue figure) is itself the main finding: how the game performs can only be measured after the feel check.

## SOURCES
- `../../~~vaults~~/engineering_Journal/Projects/roblox.md`
- `../../roblox/README.md`
- `../../roblox/docs/GAME-DESIGN.md`
- `../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md`
- listing of `../../roblox`
- https://create.roblox.com/docs/production/publishing/kids-and-select
- https://www.sec.gov/Archives/edgar/data/0001315098/000162828026028882/ex991-q12026earningsshar.htm
- https://www.sec.gov/Archives/edgar/data/1315098/000131509826000024/rblx-20251231.htm
- https://create.roblox.com/docs/production/promotion/content-maturity
- https://create.roblox.com/docs/production/monetization
- https://create.roblox.com/docs/production/earning-on-roblox
- https://create.roblox.com/docs/production/promotion/ads-manager
- https://create.roblox.com/docs/production/analytics
- https://create.roblox.com/docs/production/publishing/thumbnails
- https://create.roblox.com/docs/production/publishing/dmca-guidelines
- https://create.roblox.com/docs/discovery
- https://roblox.fandom.com/wiki/Player:Tim7775/Hide_and_Seek_Extreme
- https://profitable.app/roblox/games/hide-and-seek-extreme
- https://rowatcher.com/games/1516533665/piggy
- https://rowatcher.com/games/6331902150
- https://rowatcher.com/news/roblox-ads-in-2026-the-break-even-math-small-devs-ignore
- https://www.pcgamesn.com/kill-it-with-fire/free-steam-demo
- https://www.pcgamesn.com/kill-it-with-fire-2/steam-release
- https://www.gematsu.com/2025/11/kill-it-with-fire-2-launches-november-25
- https://www.instant-gaming.com/en/21663-buy-burglin-gnomes-pc-steam/
- https://www.rolimons.com/
- https://cw.semrush.com/website/romonitorstats.com/overview
- https://chrome.google.com/webstore/detail/romonitor-stats-roblox-st/ednkdolfafcikdchfnffkecohpnifogc
- https://chrome.google.com/webstore/detail/oifhhghkjjhnhonfghmdmkjbomnhblbf
- https://blog.nitropay.com/publisher-showcase-rolimons/
- https://devforum.roblox.com/t/roblox-is-creating-1-player-servers-over-filling-existing-ones-harming-interaction/3981365
- https://devforum.roblox.com/t/more-ads-manager-upgrades/3659656
- https://devforum.roblox.com/t/questions-about-dmca/3074659
- https://devforum.roblox.com/t/icon-ab-testing/3274267

## CONCEPTS
```concepts
devex-net-yield: creators keep 70% of in-experience Robux sales and 10,000 Robux cash out at $38, so 1,000 Robux spent ≈ $2.66 to the creator
kids-select-gate: under-16 reach needs 250 highly engaged age-checked plays in 60 days plus ID, 2-Step Verification, a maturity questionnaire and Premium/Plus or a refundable fee
comparable-revenue-unverified: no creator- or IR-stated revenue exists for Piggy or similar games; tracker figures are echoes
roblox-audience-mix: Q1 2026 had 132M DAU; age-checked users were 36% under 13, 38% 13–17, 26% 18+; device mix not published in the letter
paid-plays-not-ranking: sponsored plays do not feed organic Home ranking; keep paid and organic cohorts separate
no-performing-threshold: Roblox defines D1/D7 and session time but publishes no numeric pass mark; peer benchmarks need 100+ DAU
server-fill-risk: 1-vs-4–7 rounds need full servers, and platform matchmaking itself can produce 1-player servers
traversal-feel-gate: phone/PC wall-ceiling camera feel is still the go/no-go that decides whether any market number matters
```

## YOUR CALL
To review how Thievin' Spiders will perform, and see the potential profits and the downsides: which route do you want, A (desk study), B (signal test) or C (gate first)?


# KNOWN CONCEPTS

(none yet)
