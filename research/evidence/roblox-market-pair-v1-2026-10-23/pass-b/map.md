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
