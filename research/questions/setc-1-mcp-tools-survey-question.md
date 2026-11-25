# Set C: which MCP servers and tools would make Andrew's Codex-only research runs and his GAN_ecc harness work better, and how would each be checked before it is trusted?

Andrew, 2026-11-17 22:19: "lets switch to entire codex runs and then afterwards apply a search for efficient mcp servers and tools for work and or potential harness work alongside it". Since then, his research runner (`GAN_ecc/research/`, attached README and limits) runs on the Codex CLI alone: one pass of 1 planner (gpt-6-astra, high), up to 4 workers (gpt-6-luna, low, with `--search`) and 1 overview (gpt-6-astra, high). Each agent starts in an empty folder in a read-only sandbox, with web search and page fetch only. His GAN_ecc harness builds code in rounds (a tester, a builder and a reviewer) and gates it on the target project's test suite. He works alone, on a Windows 11 PC, with PowerShell and Git Bash, and prefers free tools.

Known limits from his runs so far (see limits.md): PDFs often come back as unreadable binary (papers by McLean–Pontiff, LRV and others); some sites return 403 or time out (Norgate, S&P DJI, CME pages); GitHub tree pages are blocked; licence summaries are not quotable. His trading research needs papers, exchange rulebooks, regulator pages, provider terms and pricing pages, and public data documentation (FRED, EIA, CFTC, SEC).

**Hard limit:** install nothing, run nothing, and download no market data. Describe each tool only from its own documentation, repository, licence and issue tracker.

What to answer, from primary sources first (the tool's repository, licence file, docs and release notes), with the date each was read:

1. **What Codex CLI supports, as of now.** How the Codex CLI configures MCP servers (config file, transport, per-server tool approval), whether MCP tools work under `codex exec` in a read-only sandbox, with `--search`, and in non-interactive runs; and what changes in the runner's command line (`run.sh`'s codex call) each would need.
2. **For research runs:** candidates for reading papers and PDFs (arXiv, Semantic Scholar, OpenAlex, SSRN or NBER access, PDF-to-text), fetching hard pages (a headless-browser fetch, a cache or archive reader), regulatory and data documentation (SEC EDGAR, FRED, CFTC, EIA), and citation checking. For each: maintainer, licence, cost, Windows install, the data it can reach and its terms, and its rate limits.
3. **For harness work:** candidates for code search, repository and test running, GitHub (read-only), documentation lookup for Python libraries, and static analysis, that the tester, builder or reviewer could use. Say where a tool would weaken the harness's isolation (a tester who can see the builder's code, or the reverse) and rule it out if so.
4. **Safety:** prompt injection through fetched content, credential handling, write access, and network reach for each; which can run read-only; and what a minimal, safe allowlist would be.
5. **Checking a tool before trusting it:** a smoke test for each that proves it works and returns what it claims, without touching market data; and, for a tool that finds a candidate trading edge, how the edge would then be re-verified independently (a second source, a signed test run once).
6. **Ranking:** at most eight tools, ranked by value per unit of setup cost and risk, with the first three to adopt and the exact config lines they need.

Out of scope: installing or running anything; naming trades; telling Andrew to trade.

file: C:/Users/andre/Desktop/projects/GAN_ecc/research/README.md
file: C:/Users/andre/Desktop/projects/GAN_ecc/research/limits.md
file: C:/Users/andre/Desktop/projects/GAN_ecc/research/models.sh
