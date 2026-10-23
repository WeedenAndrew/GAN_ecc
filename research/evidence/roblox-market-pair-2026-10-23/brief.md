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
