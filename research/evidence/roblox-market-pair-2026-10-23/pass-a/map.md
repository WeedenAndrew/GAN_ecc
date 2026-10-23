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
