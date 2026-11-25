# Data run 1: on real public data, which tools would let Andrew's research runs go deeper, judged by actually trying to read the data?

data-run: yes
trail: no

Andrew, 2026-11-17 23:23: "can we create a seprate signed run to work with real data and just see what tools could apply deeper research". This is that run, DRAFTED by Claude and not yet signed. It runs only after Andrew signs it. The research runner is Codex-only: one planner, up to 4 workers with web search and page fetch, and one overview, each in an empty folder in a read-only sandbox. Set C's follow-up map (attached) ranked candidate tools from their documentation only: MCP Fetch first, then arXiv MCP servers, SEC's free data.sec.gov API (10 requests a second, declared User-Agent), an EDGAR metadata wrapper, SEC-API.io (paid) and FRED's official API (needs a key). This run checks those claims against real retrieval attempts.

## The data this run may touch (and nothing else)

data: SEC data.sec.gov JSON (submissions and companyfacts) for Apple (CIK 0000320193) and Microsoft (CIK 0000789019), and one 10-K document of each from EDGAR
data: FRED series UNRATE and CPIAUCSL (monthly), through their public FRED pages and fredgraph.csv links
data: the full text of two finance papers earlier runs could not read as PDFs: McLean and Pontiff 2016 (Journal of Finance, "Does Academic Research Destroy Stock Return Predictability?") and Lustig, Roussanov and Verdelhan 2011 (Review of Financial Studies, "Common Risk Factors in Currency Markets"), from free author, SSRN or NBER copies
data: NYMEX Rulebook chapter 309 (Micro WTI Crude Oil futures) and chapter 150 (NY Harbor ULSD futures), the rule text only

**Hard limit:** touch nothing that is not on a `data:` line above. In particular, open or compute no price, rate, return or position series for energy futures, currencies, short-term interest rates, crypto, US or other stocks, VIX or any commodity; no EIA file; no CFTC report; no FRED series other than the two above. These belong to trials Andrew may sign later, and seeing them would spoil those trials. Compute no trading statistic of any kind. Install and run nothing.

## What to answer

For each `data:` line, actually try to retrieve it with the tools you have (web search and page fetch), then answer:

1. **What came back:** whether the retrieval worked, what format it came in (HTML, JSON, CSV, PDF text), and whether it was complete or truncated. Quote a few lines, enough to prove what was read (for the data series, only the first and last few rows, with no analysis).
2. **What failed and why:** blocked, timed out, a binary PDF, too long, needs a key or a User-Agent, or not found. Name the exact URL tried.
3. **Which tool would have done better**, judged against what happened: MCP Fetch (paged and raw fetching), an arXiv or paper-text tool, SEC's API with a declared User-Agent, FRED's API with a key, or another tool you name. For each, its maintainer, licence and cost from its own repository or page, and how it would be switched on for research workers only, through per-call `codex exec -c` settings rather than the user-wide Codex config, which the GAN harness also uses.
4. **Ranking:** at most five tools, ranked by how much each fixes the failures actually seen here, against its setup cost and risk (prompt injection from fetched text, keys, network reach). For the top one, the exact per-call setting it would need, and a smoke test that proves it works without touching any data outside this list.

Out of scope: trading, prices, returns, signals, or any judgement about any market. Installing or running anything.

file: C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Misc/SetC-MCP-Tools-Survey-Followup.md
file: C:/Users/andre/Desktop/projects/GAN_ecc/research/README.md

signed: Andrew, 2026-11-17 23:37 (America/Denver), in chat: "signed"
