Q1: Status, dated by source, with the sources disagreeing.
- Journal frontmatter: `status: parked`, reason "Milestone 1 begins a six-month path" — ../../~~vaults~~/engineering_Journal/Projects/roblox.md § (before the first heading) (F1.S1)
- Journal State, written 2026-08-17: "347 lines of Luau. No tests. No git repository." Milestone 0 complete, Milestones 1–15 remain — ../../~~vaults~~/engineering_Journal/Projects/roblox.md § State (F1.S3)
- Log 2026-10-21: "Existing journal claims about absent Git initialization are stale; no playable milestone was recertified" — ../../~~vaults~~/engineering_Journal/Projects/roblox.md § Log (F1.S7)
- Log 2026-10-23: "roblox stays parked, and Doing is Deep-Research's until it ships"; traversal implementation "now exists" but the check/build path overwrites the primitive place — ../../~~vaults~~/engineering_Journal/Projects/roblox.md § Log (F1.S7)
- README, current: "Phase 0 verification and the local traversal spike are in progress… Build and Roblox-aware type checking pass. Live Rojo sync and save/reopen acceptance remain pending." — ../../roblox/README.md § Roblox Project (F2.S1)
- Production research, 2026-10-23: "no source advancement into playable milestones was observed" — ../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md § Current evidence (F4.S3)
- Newest is the 2026-10-23 log and README. The 2026-10-23 production research conflicts with them on whether traversal exists. Its date within the day is not given.
- Line count and tests: the file listing has `tests/UnitTest/` and `tools/Check-Traversal.luau`, and no `.git` entry — ../../roblox (listing) (F5.S1)

Q2: Gates and proof.
- Phone wall/ceiling camera is the highest-risk unproven item and Milestone 1; 1a is a go/no-go — ../../~~vaults~~/engineering_Journal/Projects/roblox.md § The gate that matters (F1.S4)
- Milestone 1 DoD is "PROPOSED, needs your sign-off": git init, over-scaled room wall/ceiling traversal, legible camera, playable on phone, 1a "you play it and say whether it feels good" — ../../~~vaults~~/engineering_Journal/Projects/roblox.md § Definition of Done (F1.S5). No sign-off recorded in my sections.
- Gate evidence to proceed: 0 "Another open/sync/play cycle works"; 1 "Real phone/PC comfort verdict; reproducible defects"; 1b existing phase acceptance retained; 2 "Both roles complete mixed-device rounds"; 3 "New users understand loop; no blocking round/device/save defects"; 4 "Relevant joins/completed rounds and return cohorts"; 5 "Mature cohorts justify continuing; stop rule enforced" — ../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md § Development gates and spending (F4.S11)
- Traversal acceptance needs PC and physical-phone checks — ../../roblox/README.md § Roblox Project (F2.S1)
- Open decisions: timeout outcomes, hunter preparation/deployable rules, initial ability count, bot-to-human handover — ../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md § Current evidence (F4.S3); revive rules — ../../roblox/docs/GAME-DESIGN.md § 10. Still open ❓ (F3.S14). A performance prototype is required before committing to destruction — ../../roblox/docs/GAME-DESIGN.md § 8. Decisions & remaining questions (F3.S12)

Q3: Performance metrics and thresholds.
- Funnel: join → controls ready → movement route → first pickup → first deposit → round finished; hunter gets its own funnel; next-round entry recorded separately — ../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md § Measurement and experiments (F4.S10)
- Other metrics in F4.S10: D1/D7 cohorts, time to first meaningful action, disconnect reasons, rematch by role/device, cost per D7-returning new player (no numeric target).
- No numeric performing threshold in the files. F4.S10 says "Avoid fabricated universal 'good retention' percentages… Derive pilot targets from actual baseline/player evidence." Still holds.
- Roblox benchmarks, per create.roblox.com/docs/en-us/production/analytics/analytics-dashboard: retention, average session time, ARPPU, ARPDAU, conversion rate and play-through rate are compared to similar games, updated daily. The page sets no numeric targets. Its Day 1 range (12.11%–18.73%) is an example output.
- Benchmarks are comparisons, not thresholds. Roblox's own retention page says to first bring D1 retention and session time to benchmark levels. So "no performing threshold" holds, but Creator Analytics now supplies percentile comparisons. The "market-proof-gap" holds: nothing in the benchmarks substitutes for your own play data.

Q4: Rework traps.
- Hunter count: F3.S8 says "one server = one house = one match, ~8 players" (1 hunter, 7 spiders). F4.S2 is "you and your friends" with no hunter count. The 1v4–7 phrase is not in my sections. Conflict stands — ../../roblox/docs/GAME-DESIGN.md § 4. Scope of the world (F3.S8) vs ../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md § Recommended direction (F4.S2)
- Invoice vs spectacle: GAME-DESIGN flags the trap itself, saying the economy can "quietly delete the thing that gets the game found" — ../../roblox/docs/GAME-DESIGN.md § Destruction (F3.S6). F4.S2 keeps the expensive miss as the hook and F4.S4 keeps the invoice as a Pest Control input — ../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md § Product priorities (F4.S4)
- Persistence: F3.S7 saves XP, currency, gear, cosmetics, company record. F4.S4 says test "without a large cosmetic catalogue or progression economy" — ../../roblox/docs/GAME-DESIGN.md § 3. Persistence (F3.S7) vs F4.S4. Player data is the highest-risk system, to be designed before building on it — ../../roblox/README.md § Non-negotiables (F2.S6)
- Git/tests: F1.S3 says no tests and no git; F5.S1 shows a tests folder but no `.git`. Without reproducible builds, market-test results can't be replicated — ../../roblox/docs/PRODUCTION-AND-GROWTH-RESEARCH.md § Development gates and spending (F4.S11), gate 0.
- Studio edits: "changes made only in Studio can be replaced by the next sync/build" — ../../roblox/README.md § Getting it into Studio (F2.S5). This is a rework trap for any Studio-authored art.

Uncertain:
- Current line count, and whether a `.git` exists in the real project (listing shows none).
- The "1v4–7" text is not in my sections.
- Benchmark scorecards at 100+ DAU and "not a direct discovery signal" appear only in search snippets; the fetched page gave no scorecard threshold and did not address discovery.
- Whether Milestone 1 DoD was signed off after 2026-10-23: no record in my sections.

From my sections:
- Check.ps1 overwrites the primitive place, so Studio-only art is lost on rebuild — ../../~~vaults~~/engineering_Journal/Projects/roblox.md § Log, 2026-10-23 (F1.S7)
- The premade-spider route departs from "one original low-poly spider" — ../../roblox/docs/DEVELOPMENT-PLAN.md line 111 (F1.S7)
- Hand-built houses are listed as open in F3.S8 and decided in F3.S12 decision 6 — ../../roblox/docs/GAME-DESIGN.md § 4 (F3.S8)
- Paid hunter priority is decided in F3.S12 decision 3 but F4.S4 says to reconsider it — ../../roblox/docs/GAME-DESIGN.md § Decisions (F3.S12)
