Q1: Current numbers for 4 of 5 comparables, from tracker snapshots with conflicting dates. Flee the Facility and main Piggy have no current figure.
- Murder Mystery 2: 998K concurrent, 7-day avg 524K, 30-day avg 269K, all-time peak 1.4M on 2026-08-16, 30-day change +175.9%. A search snippet of the same tracker gave 433K and −37.7%, so the snapshot dates differ. — https://rowatcher.com/games/66654135/murder-mystery-2/dying
- Forsaken (8 survivors vs 1 killer): surged past 86K after its v4.0.0 update on March 18. A separate source gives an all-time peak above 138K. — https://rowatcher.com/news/forsaken-s-floral-update-drives-the-survival-horror-hit-past-86k-players
- Bite By Night (asymmetric): 88,596 concurrent (stats box says 0 online), all-time peak 295K (April 2026), CCU +29.7% in 24h. Snapshot time unknown. — https://rowatcher.com/games/8202280624
- Violence District (asymmetric): article says 28,674 concurrent, peak 86,675, no dates. Sidebar says 38K online, peak 168K (May 2026). Sidebar is likely newer. — https://rowatcher.com/games/6739698191/cure-violence-district
- Piggy [MR. STITCHY] (a variant, not the main Piggy): 9K online, 7-day avg 19K, peak 83K on 2026-10-17, +139.1% 30-day. Main Piggy: not found. — https://rowatcher.com/games/1516533665/piggy-mr-stitchy/dying
- Spider game: "Roblox Spider" is an asymmetric giant-spider survival game. No numbers found. No "spider heist" game found. — https://www.sportskeeda.com/roblox-news/how-play-roblox-spider

Q2: Only one revenue-type figure is official, and it is a payout figure, not game revenue.
- Roblox, via RDC (12 months to 2026-06-30): ~$1.7B DevEx total (+~50% YoY). Top 10 creators averaged $65.7M (prior $33.9M), top 100 averaged $10.8M, top 1,000 averaged $1.4M. Median of 42,000+ participants ~$1,500. Roblox did not name the top 10. The press cites Roblox's figures; I found no Roblox primary release. Dexerto, TweakTown and IBTimes all echo one disclosure, so they are not independent confirmations. — https://www.dexerto.com/roblox/robloxs-top-creators-average-65-7-million-a-year-but-most-make-far-less-3408675/ ; https://www.ibtimes.co.uk/roblox-top-creators-devex-payouts-2026-1819403
- ROLearn tracker model, unattributed tier table: ~85% of developers earn under $100/month; ~10% $100–1,000; ~3–4% $1,000–10,000; 0.5–1% $10,000–100,000; under 0.1% above $100,000. The article gives no source for these shares. — https://rolearn.dev/insights/roblox-creator-earnings-how-much-developers-make
- Per-game revenue (e.g., Adopt Me $50–80M+): ROLearn's estimate from CCU data, not official, not attributed to a developer. Not verified.

Q3: No first-hand failure reports found. Two searches of DevForum and general web returned no DevForum thread on empty servers, hunter-queue imbalance, mobile camera, or cold-start discovery. The only camera report is an itch.io playtest log, not Roblox. Not found: any reports to compare against F3.S13 §9.1 (cold start/bot takeover).

Q4: Documented signals, by priority. — https://create.roblox.com/docs/discovery
- Most important: play-through rate from Recommended for You; first-play bounce (<60s, 61–180s); play days per user (day 1, 2–7, 8–28); playtime per user (capped 60 min/user/day).
- Important: intentional co-play days, qualified play sessions per user, spend days per user, Robux per user.
- Cold start: no dedicated section. Homepage impressions require a custom thumbnail. New games are tested with new-user cohorts first. Metrics are per-user averages, so small games are not penalised for size.
- Match to F3.S13: partial. F3.S13 §9.1–9.2 has no thumbnail or play-through plan. Its "playable at one concurrent player" claim has no source. Bot-filled slots don't fit the per-user organic metrics; whether they affect them is unverified.

Q5: Tools, as far as sources reached.
- Creator Analytics (Roblox, own game): DAU, new users, session time, D1/D7/D30 retention, payer conversion, ARPPU, daily Robux revenue, play-through from recommendations. Benchmark scorecards vs similar games. Price not stated; some features need analytics permission. — https://create.roblox.com/docs/production/analytics
- Rotrends (Super Biz): tracks CCU for 90,000+ experiences, daily trending lists; core features free, Pro adds metrics/export. Pro price not found. — https://devforum.roblox.com/t/rotrends-%E2%80%93-analyze-trends-keywords-and-game-stats/3471292
- RoMonitor: 320.98K visits/month (Semrush). Site fetch showed only the title; no measures, source or pricing found. — https://romonitorstats.com
- Rolimons: item-trading/limited prices only in results. Game tracking and pricing not found.
- F4.S5–S8: no measurement or analytics tool is named. The only quantified-testing items are the Studio test and log checks.

Uncertain:
- Snapshot dates for all tracker figures are unclear. The conflicts above are unresolved.
- Roblox's RDC release itself was not reached. All payout figures rest on press reports.
- No Piggy or Flee the Facility current numbers; no DevForum reports.
- RoMonitor and Rolimons pricing unknown.

From my sections:
- Roblox discovery gives homepage impressions only to games with a custom thumbnail, and F3.S13 has no thumbnail step. — F3.S13 § 9. Cold start & discovery (F3.S13)
- Roblox's per-user discovery metrics (play-through, bounce, co-play) are not addressed by F3.S13's bot-filled-slot plan. — F3.S13 § 9.1 Cold start (F3.S13)
