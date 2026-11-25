# Set C2: which tools and runner changes would make Andrew's research runs retrieve more, more cheaply, and go deeper, and which would help his harness work?

Andrew, 2026-11-17 23:29: "lets explore more tools for more effficient retrieval and research alongside deeper runs and or tooling". His research runner (`GAN_ecc/research/`, README attached) is Codex-only: one planner (gpt-6-astra, high), up to 4 workers (gpt-6-luna, low, web search and page fetch) and one overview (gpt-6-astra, high), each in an empty folder in a read-only sandbox. After each map, research trailing queues one follow-up on its recommended route. Real data is touched only by separately signed data runs. Set C (both maps attached) found: the first single Codex pass was thin, and its workers skipped whole topics; its follow-up shortlisted MCP Fetch, arXiv MCP servers, SEC's data.sec.gov API, an EDGAR metadata wrapper and FRED's API, all from documentation only. Known failures in his runs: binary or unreadable PDFs (finance papers on SSRN, NBER and publisher sites), 403s and timeouts (Norgate, S&P DJI, CME pages), blocked GitHub tree pages, licence text that cannot be quoted. He works alone on Windows 11, with Git Bash and PowerShell, and prefers free tools.

**Hard limit:** open, download or compute no market data or data series. Install and run nothing. Describe each tool from its own repository, licence, documentation and issue tracker, with the date each was read.

What to answer:

1. **Retrieval beyond set C's shortlist.** Free or cheap tools that fix the failures above, each with maintainer, licence, cost, Windows install, rate limits and terms:
   - open-access paper finders: Unpaywall, OpenAlex, Semantic Scholar, CORE, Crossref;
   - PDF-to-text: GROBID, PyMuPDF, pdftotext/poppler, marker or docling;
   - headless-browser fetch: a Playwright MCP server;
   - archives: the Wayback Machine availability API and archive.today;
   - search APIs Codex could call besides its built-in search: Brave, Exa, Tavily, Kagi.
   Say which are MCP servers, which are CLIs, and which only an API.
2. **Efficiency.** Ways to spend fewer calls and seconds per useful finding: a local cache of fetched pages shared across runs (and what it does to isolation between runs); a per-run source budget; reusing earlier maps' sources (the concept index in `concepts.md`); and deduplicating fetches across workers.
3. **Depth.** Runner changes that deepen a run without a second CLI: raising worker effort; a planner rule that every numbered question gets an owner; a verification worker that re-checks the overview's key claims against their URLs; a second trailing step only for "[unverified]" claims. For each: the extra calls, what it buys, and how a test would show it worked (for example, fewer [unverified] tags and more primary sources on the same question).
4. **Harness tooling.** Beyond set C's harness picks (Ruff, GitHub MCP read-only, Context7): tools that help a tester, builder or reviewer (type checkers, coverage, mutation testing, dependency audits), and which would break the harness's isolation between roles.
5. **Wiring.** How a tool would be switched on for one stage only, for example research workers through per-call `codex exec -c` settings, without touching the user-wide Codex config the GAN harness also reads; how MCP tool approval behaves under `codex exec`; and what to do when it fails.
6. **Ranking.** At most eight changes or tools, ranked by value per unit of setup cost and risk, with the first three to adopt, what each needs, and a smoke test for each that touches no market data.

Out of scope: trading, markets, prices; installing or running anything.

file: C:/Users/andre/Desktop/projects/GAN_ecc/research/README.md
file: C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Misc/SetC-MCP-Tools-Survey.md
file: C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Misc/SetC-MCP-Tools-Survey-Followup.md
