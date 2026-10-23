## DIFFERENCES

1. **Which route is recommended.** Map 1 recommends R2, gated validation. Map 2 recommends A, a desk study. The two maps cover the same ground but pick different first moves.
2. **Which routes exist.** Map 2 has a route B, a signal test: clips of the climbing test, a public place, a thumbnail test and capped ads. Map 1 has nothing that goes public before the build.
3. **How the testing route is costed.** Map 1's R2 counts only research time "after a testable round exists" and calls the build a separate dependency it hasn't estimated. Map 2's C counts the build as part of the route: it reverses the park decision, Milestone 1 alone takes weeks, and the full path is the journal's "six-month path".
4. **Platform audience.** Map 2 gives 132M daily players in Q1 2026, with age-checked users split 36% under 13, 38% aged 13–17 and 26% 18+. Map 1 says these figures weren't verified.
5. **Kids/Select requirements.** Map 2 lists them all: a trial limited to 16+ players, an ID or face age check, 2-Step Verification, the maturity questionnaire, and Premium/Plus or a refundable fee. Map 1 just says "account/publication prerequisites".
6. **Ad funding.** Map 2 says a first-time card user is charged $5 and any unused balance is refunded. Map 1 says no general minimum was established.
7. **Effect of ads on free discovery.** Map 1 cites a DevForum report that ad traffic drags down the engagement numbers discovery uses. Map 2 cites Roblox's discovery doc, which says players from ads don't count toward ranking.
8. **Empty-server risk.** Map 1 cites a developer whose players left before their first round. Map 2 cites a matchmaking bug that creates 1-player servers. Each map lacks the other's source.
9. **Peer benchmarks need 100+ daily players.** Only Map 2 has this.
10. **DevEx details.** Map 1 gives the $0.0038 rate since Sept 5, 2025. Map 2 gives 10,000 Robux = $38 and adds the cash-out minimums (age 13+, 30,000 earned Robux).
11. **How revenue is shown.** Map 1 has a monthly scenario table. Map 2 shows what 1,000 Robux spent pays out and gives ~$13.11 bookings per daily player per quarter.
12. **Similar games.** Map 2 finds that Ratty Catty is a Steam game, not a Roblox one. It adds Forsaken ~136k concurrent (undated), Piggy 14.1B visits (from a tracker), Kill It With Fire and Burglin' Gnomes (1,799 reviews). Map 1 gives Hide and Seek Extreme and Forsaken pages only.
13. **Testing tools and copying.** Only Map 2 has these: thumbnail personalization exists, there's no A/B test at experience level, icon A/B isn't supported, and a DMCA counter-notice restores content in ~14 business days.
14. **Token and time estimates.** Map 1 puts R1 at 8–15k tokens. Map 2 puts A at 150–300k. Neither is sourced.
15. **Repo-state conflicts.** Map 1: the older research says scaffold, the README says traversal. Map 2: the journal says "no tests/git", but the log and listing disagree.
16. **Money-rule traps.** Both cover paid random items. Map 2 adds that subscriptions mustn't pressure players, the PvP-tool rules weren't found, and "paid hunter priority" is already flagged for a rethink.
17. **Content maturity.** Map 2 says the game probably rates Mild, by inference, and flames aren't covered. Map 1 says to take the questionnaire rather than guess. Both reach the same conclusion.
18. **Damage economy.** Map 2 quotes the design's guards (payout never below ~40%, XP never deducted). Map 1 names the same tension.
19. **Is the genre rising or saturated?** Both leave it unresolved.

### Classification

| # | Verdict | Reason |
|---|---|---|
| 1 | **interesting** | The recommended routes differ. |
| 2 | **interesting** | One map has a route the other lacks. |
| 3 | **interesting** | The build is in Map 2's cost and outside Map 1's, so the route Map 1 recommends looks much cheaper than it is. |
| 4 | **interesting** | Most age-checked players are under 18, and under-16s sit behind the Kids/Select gate, so the gate's risk applies to most of the audience. |
| 5 | **interesting** | A subscription or fee, an age check and the questionnaire all come before reaching under-16s. That changes cost and order. |
| 6 | **interesting** | It sets the minimum cash outlay for B. |
| 7 | **interesting** | Two sources disagree on a sourced fact. |
| 8 | **interesting** | Each map is missing a sourced risk to round-based play that the other has. |
| 9 | **interesting** | Invited playtests alone can't produce peer benchmarks, which changes how R2/C proves anything. |
| 10 | not | Same rate in both. The 30,000 minimum is a small add-on. |
| 11 | not | The arithmetic is consistent: 50,000 × 0.7 × 0.0038 = $133; 1,731 ÷ 132 = 13.11. |
| 12 | not | Neither map finds verified revenue for any similar game. The Ratty Catty fix and review counts don't move a route. |
| 13 | not | Only matters to B, so it's covered by #2. |
| 14 | not | Not sourced. |
| 15 | not | Internal files only; no route changes. |
| 16–19 | not | The two maps agree in substance. |

### Spot-checks

| Claim | Result |
|---|---|
| Kids/Select: 250 plays from highly engaged age-checked players in 60 days (#5) | **Confirmed.** The page also says: the trial is 16+ only; age check by face (under 18) or ID (18+); 2FA; the questionnaire result must be Minimal, Mild or Moderate; Plus/Premium for 2 consecutive months or a refundable fee (amount not stated, refunded after 90 days); expedited review costs 50,000 Robux. "Highly engaged" means account age, playtime in your game and a purchase anywhere on Roblox in the last 60 days. [Kids/Select](https://create.roblox.com/docs/production/publishing/kids-and-select) |
| 132M daily players; 36/38/26 age split (#4) | **Confirmed**, but the split covers age-checked users only. That's 51% of daily players worldwide and 65% in the US. Bookings were $1,731M. No ABPDAU, device mix or regional bookings are given. [Q1 2026 letter](https://www.sec.gov/Archives/edgar/data/0001315098/000162828026028882/ex991-q12026earningsshar.htm) |
| $5 first ad charge, unused balance refunded (#6) | **Confirmed** for first-time card users. There's also a $1 card hold, a 1-credit minimum on ad credits, card use is 18+, and converting Robux is 13+ and can't be undone. The Plays, Earnings (Limited) and Engagement objectives all still exist. [Ads Manager](https://create.roblox.com/docs/production/promotion/ads-manager) |
| Ads vs free ranking (#7) | **Conflict stands.** [Roblox's doc](https://create.roblox.com/docs/discovery) says engagement from ad-acquired players isn't counted in Recommended-for-You ranking, and that ad signals can speed up consideration. [A DevForum report from 29 Aug 2026](https://devforum.roblox.com/t/sponsored-ads-traffic-degrades-the-engagement-metrics-used-for-discovery-causing-paid-acquisition-to-harm-organic-ranking/4838351) shows ad-heavy periods with playtime of ~11–12 vs 28–30 min and D1 of ~3% vs 5–8%. It's one developer, self-reported, correlation only. Staff "assigned for review" on 31 Aug, and nothing has been resolved. **[unverified]** which one holds in practice. |
| 1-player servers (#8) | **Confirmed** as reported on 6 Oct 2025. Staff assigned it for investigation and closed it as a duplicate. I found no confirmed fix. [Thread](https://devforum.roblox.com/t/roblox-is-creating-1-player-servers-over-filling-existing-ones-harming-interaction/3981365) |
| Players leaving before their first round (#8) | Not opened. The thread title says "72.69%" for one game. **[unverified]** beyond the title. |
| 100+ daily players for benchmarks; no numeric pass mark (#9) | **Confirmed.** [Analytics](https://create.roblox.com/docs/production/analytics) |
| DevEx (#10) | **Confirmed:** $0.0038 standard since 5 Sept 2025 10am PT, $0.0035 legacy. Not in either map: a **higher $0.0054 rate** applies to passes, products, subscriptions and private servers bought by US players verified as 18+. Minimums: age 13+, 30,000 earned Robux, verified email, W-9/W-8. [DevEx](https://create.roblox.com/docs/production/monetization/developer-exchange) |
| Ratty Catty (#12) | **Confirmed** as a 2017 Steam game: cat vs dormouse stealing food. [Steam](https://store.steampowered.com/app/610380/Ratty_Catty) |
| Burglin' Gnomes (#12) | The 10 Jun 2026 release is **confirmed**. Review counts depend on when the page was captured: 1,799 in Map 2, ~3.2k–4.4k now. [IsThereAnyDeal](https://isthereanydeal.com/product/019898d7-a6dc-70c2-ab32-8b3830ee1033/) |
| Maturity (#17) | Mild covers unrealistic violence, and Minimal/Mild can reach Kids (5–8) and Select (9–15). Moderate covers realistic non-graphic violence and reaches Select and 16+ but **not Kids**. Fire isn't named. The label also drives Home and Charts recommendations by age group. [Content maturity](https://create.roblox.com/docs/production/promotion/content-maturity) |

---

## WHERE IT STANDS
- **The project is parked.** Andrew chose a premade spider. The phone/PC feel check (Milestone 1a, go/no-go) still comes first. — `../../~~vaults~~/engineering_Journal/Projects/roblox.md`
- **What exists:** a local Studio traversal test (floor → wall → ceiling, detach and recover). There's no replicated spider, no scoring and no multiplayer round. Live sync and save/reopen checks are still pending. — `../../roblox/README.md`
- **Money ideas on paper:** cosmetics first, spider-side sidegrades, no selling cooldowns or charges, gamepass tools on the loadout screen. "Paid hunter priority" is flagged for a rethink. — `GAME-DESIGN.md` §3/§5/§5a, `PRODUCTION-AND-GROWTH-RESEARCH.md`
- **The design's own trap:** if damage cuts the payout, players learn to play carefully and the chaos worth clipping disappears. Proposed guards: payout never below ~40%, XP never deducted. — `GAME-DESIGN.md` §Destruction
- **Not read:** §6 (monetization) and §9.3 (discovery) of `GAME-DESIGN.md` were cut off, and `DEVELOPMENT-PLAN.md` / `BUILD-ORDER.md` weren't supplied. Nothing here relies on them.
- **No evidence about this game's players or revenue exists.** No similar Roblox game has a revenue figure from its creator or Roblox's investor reports. Piggy and Forsaken numbers are tracker echoes.

## THE MAP
```
                         ┌──────────────────────────────┐
   A ─ DESK STUDY ◄──────┤  THIEVIN' SPIDERS            │
   public data only:     │  how will it perform?        │
   platform & audience,  │  what could it earn?         │
   payout chain,         │  what are the downsides?     │
   similar games,        │  [parked · feel check open]  │
   downside register     └──────┬───────────────┬───────┘
                                │               │
            B ─ SIGNAL TEST ◄───┘               └───► C ─ GATE FIRST
            clips of climbing test →            feel check → one-room round →
            public place + thumbnail            private mixed-device playtests →
            personalization → capped ads        D1/D7 + session time
            (publishes pre-gate)                (peer benchmarks only at 100+ DAU)
                                │               │
                     all meet at: Kids/Select gate · 70% share · DevEx $0.0038
```

## ROUTES

**A — Desk study (public data, no build)**
- **Scope:** one document covering:
  - platform size and audience;
  - the payout chain from Robux spent to cash;
  - a table of similar games;
  - a downside register: server fill, ads, copying, maturity, money rules.
  - Revenue is shown as sensitivity only, never as a forecast.
- **Tokens / time / money:** the two maps estimated 8–15k and 150–300k tokens, 1–2 sessions, $0. All of these are unsourced estimates.
- **Tools:** Roblox SEC filings, create.roblox.com docs, public game pages, Google Trends.
  - Rolimons names no operator and no method ([rolimons.com](https://www.rolimons.com/)).
  - RoMonitor is a Chrome extension; its price and method weren't found ([Chrome store](https://chrome.google.com/webstore/detail/romonitor-stats-roblox-st/ednkdolfafcikdchfnffkecohpnifogc)).
- **Payout arithmetic:** buyer Robux × 70% × $0.0038, before any costs ([earning](https://create.roblox.com/docs/production/earning-on-roblox), [DevEx](https://create.roblox.com/docs/production/monetization/developer-exchange)).

| Illustrative month: 10,000 players, 500 Robux per buyer `[unverified assumptions]` | Buyer spend | Earned (70%) | Cash at $0.0038 |
|---|---:|---:|---:|
| 1% buy | 50,000 | 35,000 | $133 |
| 3% buy | 150,000 | 105,000 | $399 |
| 5% buy | 250,000 | 175,000 | $665 |

  The 1% case only just clears the **30,000 earned-Robux** cash-out minimum. US purchases by verified 18+ players earn $0.0054 instead, but most of the audience is under 18. None of this is profit until art, ads, tools and your time are subtracted.
- **Limit:** it can say what's plausible, not how this game will perform.

**B — Signal test (put the concept in front of players now)**
- **Scope:** organic clips of the climbing test → a public place with 2–5 thumbnails under thumbnail personalization, which measures qualified play-through ([thumbnails](https://create.roblox.com/docs/production/publishing/thumbnails)) → a capped Ads Manager trial.
- **Tokens / time / money:** ~100–200k tokens and 2–4 weeks (estimate). Ads ~$5–100: the first card charge is $5, a $1 card hold applies, and unused balance is refunded ([Ads Manager](https://create.roblox.com/docs/production/promotion/ads-manager)). A blog's figure of 4–12 Robux per visit is `[unverified]`.
- **Costs:**
  - It publishes an unproven build before the feel check, which exposes the concept to copying. DMCA counter-notices restore content in ~14 business days ([DMCA](https://create.roblox.com/docs/production/publishing/dmca-guidelines)).
  - It skips the order set in the earlier research, where ads come after stable onboarding.
  - Whether ad traffic affects free ranking is **disputed**: the doc says it's excluded, a developer report says it hurts.
  - Under-16s are unreachable until the Kids/Select gate is met.
  - Thumbnail play-through measures clicks, not whether players come back.

**C — Gate first (performance is measured, not predicted)**
- **Scope:** unpark Milestone 1:
  - the phone + PC feel check;
  - a one-room round with steal, chase and an expensive miss;
  - private mixed-device playtests;
  - then Creator Hub D1/D7/D30 retention and session time.
- **Tokens / time / money:**
  - Milestone 1 takes weeks; the full path is the journal's "six-month path".
  - ~$0 until assets or ads.
  - Tokens run into the millions over the full path (estimate).
  - Research and test windows after a playable round: ~2–4 weeks (estimate).
- **Costs:**
  - It reverses the park decision.
  - **Peer benchmarks only appear at 100+ daily players**, so small invited playtests give absolute numbers with no Roblox pass mark ([analytics](https://create.roblox.com/docs/production/analytics)).
  - 1 hunter vs 4–7 spiders needs full servers.

## VECTORS

| Vector | A — Desk study | B — Signal test | C — Gate first |
|---|---|---|---|
| GROUND | Reads docs only; build state doesn't matter (`roblox.md`) | Only the local climbing test exists to show (`README.md`) | Starts from the traversal test plus the pending premade-spider import (`roblox.md` 2026-10-23) |
| GATES | Reports the gates; doesn't pass any | Kids/Select: 250 highly engaged plays in 60 days (16+ trial), face/ID check, 2FA, questionnaire result Minimal/Mild/Moderate, 2 months of Plus/Premium or a refundable fee ([Kids/Select](https://create.roblox.com/docs/production/publishing/kids-and-select)) | Feel check 1a first, then the same gate. Cash-out needs age 13+ and 30,000 earned Robux ([DevEx](https://create.roblox.com/docs/production/monetization/developer-exchange)) |
| FIT | 132M DAU in Q1 2026. Age-checked users (51% of DAU) are 36% under 13, 38% 13–17, 26% 18+. Device mix not published ([Q1 letter](https://www.sec.gov/Archives/edgar/data/0001315098/000162828026028882/ex991-q12026earningsshar.htm)) | Cartoon squashing probably Mild (inference). Moderate would lose Kids (5–8) but keep Select (9–15). Fire isn't named ([maturity](https://create.roblox.com/docs/production/promotion/content-maturity)) | Mobile and PC are equal targets; fit is tested in play (`PRODUCTION-AND-GROWTH-RESEARCH.md`) |
| SOURCES | Strong for platform facts (SEC, docs); weak for similar games (trackers, wiki) | Official docs for the tools; ad results from Roblox's own posts and single-developer reports | First-party analytics once there's traffic |
| COST | 1,000 Robux spent ≈ $2.66 cash. ~$13.11 bookings per DAU per quarter (arithmetic, not a company figure). Scenario table above | ~$5–100 cap (estimate). Robux → ad credit can't be undone | Weeks to months of build; $0 cash until art or ads |
| TOOLS | Trackers with no stated method; free Google Trends | Thumbnail personalization; no experience-level A/B; icon A/B unsupported ([thread](https://devforum.roblox.com/t/icon-ab-testing/3274267)) | Studio, Rojo, Luau tooling (already installed), physical phone, Creator Hub analytics |
| PITFALLS | Paid random items need PolicyService/odds checks; subscriptions mustn't pressure players; PvP-advantage sale rules not found ([monetization](https://create.roblox.com/docs/production/monetization), [paid random items](https://create.roblox.com/docs/production/monetization/paid-random-items)) | Ad traffic vs free ranking is **contested**: the [doc](https://create.roblox.com/docs/discovery) says excluded; a [26 Aug 2026 report](https://devforum.roblox.com/t/sponsored-ads-traffic-degrades-the-engagement-metrics-used-for-discovery-causing-paid-acquisition-to-harm-organic-ranking/4838351) says it degrades. Copying risk | Server fill: a [1-player server bug](https://devforum.roblox.com/t/roblox-is-creating-1-player-servers-over-filling-existing-ones-harming-interaction/3981365) (Oct 2025, under investigation); a [developer losing players before round 1](https://devforum.roblox.com/t/is-my-game-so-bad-that-7269-of-players-leave-before-they-get-into-their-first-round/3549078) `[unverified detail]`; bot fallback unproven |
| PRIOR ART | Hide and Seek Extreme (Tim7775, 2015; stats conflict between sources); Forsaken ~136k concurrent, undated; Piggy 14.1B visits (tracker); Ratty Catty is a [2017 Steam game](https://store.steampowered.com/app/610380/Ratty_Catty), not Roblox; genre rising vs saturated **not checked** | Influences: Kill It With Fire (tinyBuild, 2020; sequel 25 Nov 2025); Burglin' Gnomes (10 Jun 2026, Very Positive, ~1.8k–4.4k reviews depending on capture date) | Use their readability and role patterns as references; the theft/invoice loop is what's new |
| PROOF | Shows plausibility only; no similar game's revenue is verified | Clicks, not retention | The only route that measures this game. No numeric pass mark; benchmarks need 100+ DAU |
| INDEPENDENCE | Piggy/Forsaken figures are tracker echoes | Ad-uplift figures are Roblox's own and undated ([post](https://devforum.roblox.com/t/more-ads-manager-upgrades/3659656)) | Your own data; small invited samples need wider confirmation |
| REWORK TRAPS | Loadout-screen gamepass tools may clash with PvP fairness; paid hunter priority is already flagged; §6 unread | Early publish fixes a first impression and a thumbnail before the feel check | The damage-economy trap must be tuned in the first playable round; imported-art overwrite and camera comfort are still open |

## RECOMMENDED
**A — Desk study now. C only if you later unpark and the feel check passes.** A answers the profits-and-downsides half of your question without unparking or publishing. Its main finding is already visible: no similar game has verified revenue, so this game's performance can only be measured, and measuring means C. Even C gives no benchmark comparison until it reaches 100+ daily players.

B is the weakest choice for now. It publishes before the gate, and its ad step depends on a ranking effect that is still disputed.

## SOURCES
- `../../~~vaults~~/engineering_Journal/Projects/roblox.md`; `../../roblox/README.md`; `../../roblox/docs/GAME-DESIGN.md` (excerpt; §6 and §9.3 missing); `../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md` (excerpt); listing of `../../roblox`
- https://create.roblox.com/docs/production/publishing/kids-and-select (fetched 2026-10-23)
- https://www.sec.gov/Archives/edgar/data/0001315098/000162828026028882/ex991-q12026earningsshar.htm (fetched 2026-10-23)
- https://www.sec.gov/Archives/edgar/data/1315098/000131509826000024/rblx-20251231.htm
- https://create.roblox.com/docs/production/earning-on-roblox; https://create.roblox.com/docs/production/monetization/developer-exchange (fetched 2026-10-23)
- https://create.roblox.com/docs/production/monetization; https://create.roblox.com/docs/production/monetization/paid-random-items
- https://create.roblox.com/docs/production/promotion/content-maturity (fetched 2026-10-23)
- https://create.roblox.com/docs/production/promotion/ads-manager (fetched 2026-10-23); https://create.roblox.com/docs/discovery (fetched 2026-10-23)
- https://create.roblox.com/docs/production/analytics (fetched 2026-10-23); https://create.roblox.com/docs/production/analytics/analytics-dashboard
- https://create.roblox.com/docs/production/publishing/thumbnails; https://create.roblox.com/docs/production/publishing/dmca-guidelines
- https://devforum.roblox.com/t/sponsored-ads-traffic-degrades-the-engagement-metrics-used-for-discovery-causing-paid-acquisition-to-harm-organic-ranking/4838351
- https://devforum.roblox.com/t/roblox-is-creating-1-player-servers-over-filling-existing-ones-harming-interaction/3981365
- https://devforum.roblox.com/t/is-my-game-so-bad-that-7269-of-players-leave-before-they-get-into-their-first-round/3549078
- https://devforum.roblox.com/t/more-ads-manager-upgrades/3659656; https://devforum.roblox.com/t/icon-ab-testing/3274267
- https://www.roblox.com/games/205224386/Hide-and-Seek-Extreme; https://www.roblox.com/games/18687417158/Forsaken; https://rowatcher.com/games/6331902150; https://rowatcher.com/games/1516533665/piggy; https://roblox.fandom.com/wiki/Player:Tim7775/Hide_and_Seek_Extreme; https://profitable.app/roblox/games/hide-and-seek-extreme
- https://store.steampowered.com/app/610380/Ratty_Catty; https://isthereanydeal.com/product/019898d7-a6dc-70c2-ab32-8b3830ee1033/; https://www.gematsu.com/2025/11/kill-it-with-fire-2-launches-november-25; https://www.pcgamesn.com/kill-it-with-fire/free-steam-demo
- https://www.rolimons.com/; https://chrome.google.com/webstore/detail/romonitor-stats-roblox-st/ednkdolfafcikdchfnffkecohpnifogc; https://support.google.com/trends/answer/4365533

## CONCEPTS
```concepts
traversal-feel-gate: phone/PC wall-ceiling camera feel is still the go/no-go that decides whether any market number matters. Source: ../../~~vaults~~/engineering_Journal/Projects/roblox.md
market-proof-gap: the supplied research establishes a product hypothesis, not measured demand; only play data can show performance. Source: ../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md
devex-net-yield: creators keep 70% of in-experience Robux sales; standard DevEx $0.0038 (since 2025-09-05), so 1,000 Robux spent ≈ $2.66; $0.0054 only for US 18+-verified buyers; cash-out needs 30,000 earned Robux. Source: https://create.roblox.com/docs/production/monetization/developer-exchange
cashout-is-not-profit: payout arithmetic excludes art, ads, tools and labour, and rests on unverified spend assumptions. Source: https://create.roblox.com/docs/production/earning-on-roblox
kids-select-gate: under-16 reach needs 250 highly engaged age-checked plays in 60 days (16+ trial), face/ID check, 2FA, a Minimal/Mild/Moderate rating, and Plus/Premium or a refundable fee. Source: https://create.roblox.com/docs/production/publishing/kids-and-select
roblox-audience-mix: Q1 2026 had 132M DAU; age-checked users (51% of DAU) were 36% under 13, 38% 13–17, 26% 18+; device mix unpublished. Source: https://www.sec.gov/Archives/edgar/data/0001315098/000162828026028882/ex991-q12026earningsshar.htm
comparable-revenue-unverified: no creator- or IR-stated revenue exists for Piggy or similar games; tracker figures are echoes. Source: https://rowatcher.com/games/1516533665/piggy
paid-plays-ranking-conflict: Roblox says ad-acquired engagement is excluded from ranking; a 2026 developer report says ad traffic degrades discovery metrics; unresolved. Sources: https://create.roblox.com/docs/discovery ; https://devforum.roblox.com/t/sponsored-ads-traffic-degrades-the-engagement-metrics-used-for-discovery-causing-paid-acquisition-to-harm-organic-ranking/4838351
no-performing-threshold: Roblox defines D1/D7/D30 and session time but gives no numeric pass mark; peer benchmarks need 100+ DAU. Source: https://create.roblox.com/docs/production/analytics
server-fill-risk: 1-vs-4–7 rounds need full servers; platform matchmaking has produced 1-player servers, and players leave before round one. Source: https://devforum.roblox.com/t/roblox-is-creating-1-player-servers-over-filling-existing-ones-harming-interaction/3981365
spectacle-economy-tension: penalising property damage teaches careful play and removes the clip-worthy chaos. Source: ../../roblox/docs/GAME-DESIGN.md
```

## YOUR CALL
For your Roblox market research into how Thieving Spiders will perform, what profits it could make and what the downsides are, which route do you want: **A** (desk study), **B** (signal test) or **C** (gate first)?
