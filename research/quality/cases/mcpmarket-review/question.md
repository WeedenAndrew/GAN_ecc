# mcpmarket-servers-review-20261126

Andrew asked for this on 2026-11-26 4:09 AM ("I'm giving you a list of urls to mcpmarket I want you to also review them to see if we can do something similarly to how we plotted the researcher ... if anything else is interesting or may help in alternative ways such as in researcher, curating roblox games for ugc potential profits or optimizing token usages"). He is one developer on a Windows home PC running GAN_ecc (the attached README): a builder/tester/reviewer loop, a research runner (planner -> workers -> one overview, with a custom cache that cut one run from 178k to 65k tokens), a universal watcher, and scanners that pick skills and MCP servers before a run.

The comparison he means by "how we plotted the researcher": we took /deep-research's ideas (its split into 3-6 researchers, one gap round, source checks) into our own runner while keeping our cache. Never suggest copying someone's code: take the concept and build our own, unless a server is meant to be installed and used as-is.

**Hard limit:** read only public pages: each server's mcpmarket page and its linked repository README or docs. Install nothing, run nothing, sign up for nothing.

1. https://mcpmarket.com/server/openspec : what it does, how it works, licence, and whether its idea fits GAN_ecc's spec pipeline (/grill-me -> spec_check -> loop). Use as-is, take the concept, or skip.
2. https://mcpmarket.com/server/trendradar : the same, judged as a research-runner input (trend sources) and for spotting Roblox UGC and game trends.
3. https://mcpmarket.com/server/penpot-3 : the same, judged for producing app UI and art assets (Goblin-Flip, a Flutter game).
4. https://mcpmarket.com/server/context-mode : the same, judged for cutting the tokens an agent's tool output costs. Compare its method with our cache (prior_findings, cached_fetch, cached_chunks) and say whether it would add savings on top.
5. https://mcpmarket.com/server/superpowers : the same, judged against our skills and the skills-scanner.
6. https://mcpmarket.com/server/ruflo : the same, judged against our orchestration (the universal watcher, builder/tester split).
7. https://mcpmarket.com/server/cognee : the same, judged as agent memory compared with our concept index and cache.
8. https://mcpmarket.com/server/codebase-memory : the same, judged against our codebase-chunker (code chunked by content hash into the cache, BM25 search).
9. From those pages and their nearby listings only: name up to three other servers that would help with research, with curating Roblox games or UGC items for profit potential, or with cutting token usage. For each: the URL, one line on what it does, and why it fits.

Deliver one line per question with its source and a verdict (use as-is / take the concept / skip), then a short ranked list of what to adopt first.

file: C:/Users/andre/Desktop/projects/GAN_ecc/README.md
