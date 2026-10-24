## Task
"Which infrastructure-from-code framework should GAN_ecc and my projects build with … What fits, what does switching language cost, and what breaks?"

## Worker briefs

### Worker A — GROUND, GATES, PROOF, REWORK TRAPS
- **Owns:** F1.*, F3.*, F4.*

- **Q1:** What exactly does rule 29 require, what is its confirmed scope (GAN_ecc, every code agent, iaa), and which costs has it already accepted, such as framework lock-in and limited language choice?
  - **Tools:** own sections
  - **Aim for:** F1.S2, F1.S3, F1.S4
  - **Start from:** F1.S2
  - **Stop when:** all three sections are read and quoted
- **Q2:** What does the plan say must happen before a real framework is chosen or takes effect? List every unchecked box and open Definition of Done item, with its date and who signed it.
  - **Tools:** own sections
  - **Aim for:** F1.S5, F3.S3, F3.S4
  - **Start from:** F1.S5
  - **Stop when:** every open item is listed
- **Q3:** How does the loop enforce rule 29 today? Cover the `## Resources` spec section, where the stand-in profile is used, and what the builder and the test writer each declare.
  - **Tools:** own sections
  - **Aim for:** F4.S10, F1.S6, F3.S2
  - **Start from:** F4.S10
  - **Stop when:** the enforcement path is described end to end
- **Q4:** PROOF: how is a round graded today (pytest, run commands, contract attribution in `classify.py`)? According to the Definition of Done, what would count as "done" once the stand-in profile is replaced by a real framework?
  - **Tools:** own sections
  - **Aim for:** F4.S2, F4.S7, F4.S8, F3.S3
  - **Start from:** F4.S7
  - **Stop when:** the grading commands and the done criteria are quoted
- **Q5:** REWORK TRAPS: which harness rules, commands or files assume Python or pytest, or that tests and implementation sit in separate directories (the isolation rule, `run/tests/`, `spec.md`-only work)? Which of these would break or need rewriting if the builder wrote TypeScript or Go, or used a framework-run test command?
  - **Tools:** own sections
  - **Aim for:** F4.S3, F4.S4, F4.S5, F4.S6, F4.S9
  - **Start from:** F4.S3
  - **Stop when:** each Python-specific assumption is listed with its section id

### Worker B — FIT, SOURCES, PRIOR ART, INDEPENDENCE
- **Owns:** F2.*, F5.S1

- **Q1:** What resource kinds, fields and constraints does the stand-in profile `ifc.json` define? What does the vault's reference note already say about vendors and open questions? Check whether each vendor claim in that note still holds.
  - **Tools:** own sections, then web search
  - **Aim for:** F5.S1, F2.S3, F2.S4, then each vendor's official docs
  - **Start from:** F5.S1
  - **Stop when:** the profile is summarised and each vendor claim is marked as holding, not holding, or not found (at most 4 fetches)
- **Q2:** Encore: which languages are supported today (TypeScript, Go, Python?) and at what maturity (GA, beta)? What is its licence, from the licence text itself? Can it be self-hosted without Encore Cloud? Which of the `ifc.json` resource kinds can it express?
  - **Tools:** web search, page fetch
  - **Aim for:** encore.dev/docs, the raw LICENSE file
  - **Start from:** https://encore.dev/docs and https://raw.githubusercontent.com/encoredev/encore/main/LICENSE
  - **Stop when:** at most 5 fetches
- **Q3:** SOURCES: which other infrastructure-from-code frameworks have a native Python SDK, or are otherwise candidates? Check at least Nitric, Modal, Winglang, Klotho, Ampt and SST. For each, give the language support, the licence (from its own text), the latest release date, and whether it is maintained or archived.
  - **Tools:** web search, page fetch
  - **Aim for:** official docs, GitHub releases via search, raw LICENSE files
  - **Start from:** "infrastructure from code framework Python SDK", https://nitric.io/docs, https://raw.githubusercontent.com/nitrictech/nitric/main/LICENSE
  - **Stop when:** at most 8 fetches
- **Q4:** FIT: for the top three candidates, map each `ifc.json` resource kind (from Q1) to the framework's primitive, or mark it as having none. Note Windows support and any Docker requirement for local runs.
  - **Tools:** page fetch
  - **Aim for:** each framework's primitives and install docs
  - **Start from:** each candidate's docs index
  - **Stop when:** a mapping table is complete, at most 6 fetches
- **Q5:** PRIOR ART and INDEPENDENCE: how have others driven these frameworks from LLM or code-generating agents, or graded them with automated tests? Look for vendor AI or MCP guidance and case studies. For each comparison article found, record who wrote it (vendor or independent) and flag where agreement between articles is just vendor material repeated.
  - **Tools:** web search
  - **Aim for:** vendor docs on AI or LLM use, independent write-ups
  - **Start from:** "Encore MCP server LLM", "Nitric vs Encore comparison"
  - **Stop when:** at most 5 fetches

### Worker C — COST, TOOLS, PITFALLS
- **Owns:** F6.*

- **Q1:** What would the iaa profit pipeline need from the framework once it runs as a service: scheduled collectors, storage, a database, secrets, model jobs? Which data-source constraints apply (authorised sources only, no bot-protected scraping)?
  - **Tools:** own sections
  - **Aim for:** F6.S2, F6.S3, F6.S4, F6.S5, F6.S7
  - **Start from:** F6.S2
  - **Stop when:** a list of needed resource kinds is drawn from the sections
- **Q2:** COST of switching language: for Encore TypeScript, Encore Go, and the best Python candidate, what is the test command, and can tests run without a cloud account or Docker? Does pytest survive as the grader, or does it have to be replaced (for example by `encore test` or vitest)?
  - **Tools:** web search, page fetch
  - **Aim for:** the official testing docs
  - **Start from:** "encore test docs", "nitric python testing"
  - **Stop when:** at most 5 fetches
- **Q3:** COST in money: what are the free and paid tiers of Encore Cloud and of the Nitric or Python candidate? What does self-hosting cost (own AWS or GCP account)? Note any per-seat or per-environment fees.
  - **Tools:** web search, page fetch
  - **Aim for:** the official pricing pages
  - **Start from:** https://encore.cloud/pricing, nitric.io pricing
  - **Stop when:** at most 4 fetches
- **Q4:** TOOLS: which adjacent tools come with each candidate (local dashboard or emulator, CLI, MCP server or LLM instructions file, Docker export or eject path)? What does each cost to adopt on Windows 11?
  - **Tools:** web search, page fetch
  - **Aim for:** the official docs
  - **Start from:** "encore local development dashboard windows", "nitric local emulator"
  - **Stop when:** at most 5 fetches
- **Q5:** PITFALLS: what failure reports exist from people who adopted or left these frameworks? Cover lock-in, ejecting, Windows bugs, missing resource types, Python SDK gaps and abandoned projects. Give each issue or thread with its date.
  - **Tools:** web search
  - **Aim for:** GitHub issue threads (found via search), HN or Reddit posts
  - **Start from:** "encore.dev migrate away", "site:github.com encoredev/encore issues windows", "nitric python issue"
  - **Stop when:** at most 6 fetches

## Known tool limits
- GitHub tree pages are robots-blocked for page fetch. Use the raw file URL (raw.githubusercontent.com), or search.
- Some sites return 403 on fetch but show their facts in search results (Sketchfab was one). Use search for those, and do not retry the fetch.
- Bot-protected sites (iaai.com was one) are never worked around. Report `not found` and name the site.
- Licence summaries are not quotable. Fetch the licence's own text.
- Workers have web search and page fetch only. Every file they need is already in FILES.
- Framework docs change quickly, and language support may differ by version. Record the version or date shown on each page.

## Not applicable
(none — all eleven vectors are assigned. No prior research overlaps: the PRIOR RESEARCH rows are about the Roblox market.)

## Sections not needed
(none)

## Return format, for every worker
```
Q1: <facts> — <URL, or path § heading (section id)>
Q2: <facts> — <URL, or path § heading (section id)>
Uncertain: <anything not verified>
```
`not found` beats a guess. Under about 400 words.
