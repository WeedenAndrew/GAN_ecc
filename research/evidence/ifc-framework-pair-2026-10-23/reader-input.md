ROLE: reader

You are the final reader of a pair run, on the strongest model tier, in a
fresh session. You wrote neither map. Two independent passes answered the
same QUESTION from the same BRIEF. The brief was shared, so it shaped what
was asked, not what was found. The maps are labelled Map 1 and Map 2, and
their order means nothing. Product names that could show who wrote a map
were replaced with `[model]`, outside URLs.

An interesting difference was defined before either map was read:
- a different recommended route; or
- a sourced fact that changes a route's cost, risk or order, and is missing
  from the other map; or
- a contradiction on a sourced fact.

Do this, in order:
1. Under `## DIFFERENCES`, list every difference between the maps before
   classifying any of them.
2. Mark each one `interesting` or `not`, with the reason, by the definition
   above.
3. Spot-check contested claims against their sources with web search or page
   fetch. Keep conflicts visible: say which source supports which side. Mark
   anything still unresolved `[unverified]`.
4. Then write one merged map in the same structure as the inputs:
   WHERE IT STANDS, THE MAP, ROUTES, VECTORS, RECOMMENDED, SOURCES, CONCEPTS
   (the fenced `concepts` block; reuse names from KNOWN CONCEPTS first), and
   end with `## YOUR CALL`. Ask which route, in the asker's own words, and
   stop.

Do not write a COVERAGE section; the script adds it. Do not build, install
or adopt anything. Do not say which model, product or vendor you are.


# QUESTION

# Which infrastructure-from-code framework should GAN_ecc and my projects build with

Rule 29 is in force: every agent that writes code declares its infrastructure
in the code that uses it. GAN_ecc's loop enforces it against a stand-in
profile. I need to pick the real framework the loop will build against, and
that the iaa profit pipeline will be built in once it runs as a service.
GAN_ecc's builder writes Python and is graded with pytest today. I looked
briefly at Encore. What fits, what does switching language cost, and what
breaks?

file: ../../~~vaults~~/engineering_Journal/Instructions/29-Infrastructure-From-Code.md
file: ../../~~vaults~~/engineering_Journal/Ideas/Infrastructure-From-Code.md
file: ../../~~vaults~~/engineering_Journal/Projects/GAN-ecc-IfC.md
file: ../harness/AGENTS.md
file: ../policy/ifc.json
file: ../../iaa_Profitability/CONTEXT.md

# BRIEF (shared by both passes)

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


# Map 1

## WHERE IT STANDS

- Rule 29 requires typed infrastructure declarations beside application code, provisioning from those declarations, and real local behavior; undeclared resources are defects. — `../../~~vaults~~/engineering_Journal/Instructions/29-Infrastructure-From-Code.md § The rule`
- It covers GAN_ecc’s builder and tester and every code-generating agent; existing projects migrate when chosen. — `../../~~vaults~~/engineering_Journal/Instructions/29-Infrastructure-From-Code.md § Scope — confirmed by Andrew, 2026-10-23`
- Framework structure, restricted language choice, reduced resource control and migration work are already accepted costs. — `../../~~vaults~~/engineering_Journal/Instructions/29-Infrastructure-From-Code.md § Costs this rule accepts`
- Today, specs declare `## Resources`; `ifc_check.py` checks declarations against the stand-in profile before grading, with another check at Gated Quest step 2a. — `../harness/AGENTS.md § Infrastructure from code (rule 29) — common to both sides of the loop`
- The builder and tester currently emit Python; grading and contract attribution depend on pytest output. — `../harness/AGENTS.md § If you are writing implementation`; `§ If you are writing tests`; `§ Contract attribution`
- Andrew’s signed 2026-10-23 DoD still requires this research map, his framework selection in his own words, the real profile and successful drills; the first real framework build belongs to the next DoD. — `../../~~vaults~~/engineering_Journal/Projects/GAN-ecc-IfC.md § Definition of Done — signed by Andrew, 2026-10-23`

## THE MAP

```text
                         +-----------------------+
                         | R1: Encore TypeScript  |
                         +-----------^-----------+
                                     |
+--------------------+    +----------+-----------+    +--------------------+
| R2: Nitric Python   |<---| GAN_ecc + my projects |--->| R3: Encore Go      |
+--------------------+    +----------------------+    +--------------------+
```

## ROUTES

Estimates below cover framework evaluation, profile replacement and harness adaptation through drills; they exclude building the iaa service. These are planning estimates, not measured results. [unverified]

iaa needs scheduled collectors, raw-file storage, a database, credentials and model jobs. Authorized data access remains a separate unresolved dependency. — `../../iaa_Profitability/CONTEXT.md § User decisions`; `§ Next step`; `§ Open questions`; `§ Data-source check — 2026-10-17`

1. **R1 — Encore TypeScript.** Scope: adopt Encore declarations and migrate generated implementation/tests to TypeScript; Encore documents primitives covering the profile’s seven resource kinds, although language-specific parity was not checked. — [Encore docs](https://encore.dev/docs); `../policy/ifc.json § (whole file)`  
   **Estimated tokens / time / money:** 40–100k / 4–10 engineer-days / local setup expenditure unknown. [unverified] Encore Starter is free; Pro lists $49/member/month, $99 per AWS/GCP environment and $2.50 per resource per environment, plus cloud-provider charges. — [Pricing](https://encore.dev/pricing)  
   **Tools and adoption cost:** Encore CLI/dashboard, a TypeScript test runner such as Vitest, and `encore test`; rewrite Python-only agent instructions and adapt grading, report attribution and potentially test layout. Encore uses MPL 2.0. — [CLI](https://encore.dev/docs/cli/cli-reference); [LICENSE](https://raw.githubusercontent.com/encoredev/encore/main/LICENSE); `../harness/AGENTS.md § If you are writing tests`; `§ If you are writing implementation`; `§ Contract attribution`; `§ The isolation rule — the only one that really matters`

2. **R2 — Nitric Python.** Scope: retain the builder’s language and evaluate Nitric’s Python declarations against the real profile; Python is listed as “Full Support,” but complete resource coverage was not established. — [Languages](https://nitric.io/docs/reference/languages); `../policy/ifc.json § (whole file)`  
   **Estimated tokens / time / money:** 20–70k / 2–7 engineer-days / platform, licence and deployment costs unknown. [unverified]  
   **Tools and adoption cost:** Nitric CLI, local resource emulation and dashboard; `nitric start` supports local development. Adoption still requires a declaration checker/profile change and proof that resource-backed Python tests satisfy the harness; pytest integration, Windows compatibility and SDK gaps were not verified. — [Local development](https://nitric.io/docs/get-started/foundations/projects/local-development); `../harness/AGENTS.md § Infrastructure from code (rule 29) — common to both sides of the loop` [unverified]

3. **R3 — Encore Go.** Scope: adopt Encore and move generated implementation/tests to Go, using `encore test ./...`. — [FAQ](https://encore.dev/docs/faq); [CLI](https://encore.dev/docs/cli/cli-reference)  
   **Estimated tokens / time / money:** 50–120k / 5–12 engineer-days / local setup expenditure unknown. [unverified] Published Encore cloud fees are the same as R1. — [Pricing](https://encore.dev/pricing)  
   **Tools and adoption cost:** Encore CLI/dashboard and Go testing; rewrite Python-only instructions, grading/report integration and any conflicting layout assumptions. Self-hosting is supported, but operating the resulting infrastructure remains an adoption responsibility. — [CLI](https://encore.dev/docs/cli/cli-reference); [Self-host build](https://encore.dev/docs/self-host/build); `../harness/AGENTS.md § If you are writing tests`; `§ If you are writing implementation`; `§ Contract attribution`; `§ The isolation rule — the only one that really matters` [unverified]

## VECTORS

| Vector | R1 — Encore TypeScript | R2 — Nitric Python | R3 — Encore Go |
|---|---|---|---|
| GROUND | Changes today’s Python output contract. — `../harness/AGENTS.md § If you are writing implementation` | Preserves the current implementation language. — [Languages](https://nitric.io/docs/reference/languages); `../harness/AGENTS.md § If you are writing implementation` | Changes today’s Python output contract. — `../harness/AGENTS.md § If you are writing implementation` |
| GATES | Andrew selects; replace profile; run drills. — `GAN-ecc-IfC.md § Definition of Done — signed by Andrew, 2026-10-23` | Same selection/profile/drill gate. — `GAN-ecc-IfC.md § Definition of Done — signed by Andrew, 2026-10-23` | Same selection/profile/drill gate. — `GAN-ecc-IfC.md § Definition of Done — signed by Andrew, 2026-10-23` |
| FIT | Encore documents database, topic, cron, bucket, cache, secret and API; TypeScript-specific parity not checked. — [Docs](https://encore.dev/docs) | Python supported; seven-kind mapping not checked. — [Languages](https://nitric.io/docs/reference/languages) | Encore documents all seven kinds; Go-specific parity not checked. — [Docs](https://encore.dev/docs) |
| SOURCES | Official docs and MPL licence checked; latest release/maintenance not checked. — [FAQ](https://encore.dev/docs/faq); [LICENSE](https://raw.githubusercontent.com/encoredev/encore/main/LICENSE) | Official Python support checked; licence, latest release and maintenance not checked. — [Languages](https://nitric.io/docs/reference/languages) | Official docs and MPL licence checked; latest release/maintenance not checked. — [FAQ](https://encore.dev/docs/faq); [LICENSE](https://raw.githubusercontent.com/encoredev/encore/main/LICENSE) |
| COST | Language/harness migration plus optional platform and cloud fees. — `../harness/AGENTS.md § Contract attribution`; [Pricing](https://encore.dev/pricing) | Smaller language disruption is plausible; integration and money costs remain unverified. [unverified] | Language/harness migration plus optional platform and cloud fees. — `../harness/AGENTS.md § Contract attribution`; [Pricing](https://encore.dev/pricing) |
| TOOLS | CLI/dashboard; package test script through `encore test`; Docker export available. — [CLI](https://encore.dev/docs/cli/cli-reference); [Self-host build](https://encore.dev/docs/self-host/build) | CLI/dashboard and local emulator without containerization. — [Local development](https://nitric.io/docs/get-started/foundations/projects/local-development) | CLI/dashboard; `encore test ./...`; Docker export available. — [CLI](https://encore.dev/docs/cli/cli-reference); [Self-host build](https://encore.dev/docs/self-host/build) |
| PITFALLS | Windows daemon restart failure reported Aug. 13, 2026; migration-away concerns are anecdotal. — [Issue #2530](https://github.com/encoredev/encore/issues/2530); [Discussion](https://www.reddit.com/r/golang/comments/1ix8auv/anyone_using_encoredev_to_deploy_go_in_production/) | Python SDK gaps, Windows failures and exit costs not checked sufficiently. [unverified] | Same reported Encore Windows issue and anecdotal exit concerns. — [Issue #2530](https://github.com/encoredev/encore/issues/2530); [Discussion](https://www.reddit.com/r/golang/comments/1ix8auv/anyone_using_encoredev_to_deploy_go_in_production/) |
| PRIOR ART | Agent-generated infrastructure and independent grading examples: not checked. | Agent-generated infrastructure and independent grading examples: not checked. | Agent-generated infrastructure and independent grading examples: not checked. |
| PROOF | Local tests need no cloud account; Docker requirements and GAN_ecc integration remain unverified. — [Testing](https://encore.dev/docs/platform/deploy/troubleshooting) [unverified] | Local development documented; pytest command, resource fidelity and end-to-end grading not checked. — [Local development](https://nitric.io/docs/get-started/foundations/projects/local-development) | Local tests need no cloud account; Docker requirements and GAN_ecc integration remain unverified. — [Testing](https://encore.dev/docs/platform/deploy/troubleshooting) [unverified] |
| INDEPENDENCE | Capability/pricing evidence is vendor-authored; Reddit supplies anecdotes, not comparative validation. — [Docs](https://encore.dev/docs); [Discussion](https://www.reddit.com/r/golang/comments/1ix8auv/anyone_using_encoredev_to_deploy_go_in_production/) | Evidence supplied is vendor documentation; independent validation not checked. — [Languages](https://nitric.io/docs/reference/languages) | Same vendor-heavy evidence and limited independent anecdotes. — [Docs](https://encore.dev/docs); [Discussion](https://www.reddit.com/r/golang/comments/1ix8auv/anyone_using_encoredev_to_deploy_go_in_production/) |
| REWORK TRAPS | Adapt Python prompts, pytest XML attribution and possibly directory layout; preserve tester isolation. — `../harness/AGENTS.md § Contract attribution`; `§ If you are writing tests`; `§ The isolation rule — the only one that really matters` | Existing fake database `.put/.get/.keys` contract cannot be assumed portable. — `../policy/ifc.json § (whole file)` [unverified] | Adapt Python prompts, pytest XML attribution and possibly directory layout; preserve tester isolation. — `../harness/AGENTS.md § Contract attribution`; `§ If you are writing tests`; `§ The isolation rule — the only one that really matters` |

**Documentation conflict:** Encore’s FAQ lists TypeScript and Go, while its Python page advertises beta support. Python therefore deserves a follow-up evaluation, but the supplied evidence does not establish it as a dependable way to retain today’s harness. — [FAQ](https://encore.dev/docs/faq); [Python beta](https://encore.dev/py) [unverified]

SST, Wing, Klotho, Ampt and Shuttle remain unverified alternatives in the reference note; this research does not establish their current suitability. — `../../~~vaults~~/engineering_Journal/Ideas/Infrastructure-From-Code.md § What it is, from the sources`

## RECOMMENDED

**R1 — Encore TypeScript.** It has the strongest documented resource fit in this research, and Rule 29 already accepts restricted language choice and migration work; Nitric’s complete fit remains unchecked. — [Encore docs](https://encore.dev/docs); `../../~~vaults~~/engineering_Journal/Instructions/29-Infrastructure-From-Code.md § Costs this rule accepts` [unverified]

## SOURCES

File paths used:

- `../../~~vaults~~/engineering_Journal/Instructions/29-Infrastructure-From-Code.md`
- `../../~~vaults~~/engineering_Journal/Ideas/Infrastructure-From-Code.md`
- `../../~~vaults~~/engineering_Journal/Projects/GAN-ecc-IfC.md` — also cited above as `GAN-ecc-IfC.md`
- `../harness/AGENTS.md`
- `../policy/ifc.json`
- `../../iaa_Profitability/CONTEXT.md`

URLs used:

- [Encore documentation](https://encore.dev/docs)
- [Encore FAQ](https://encore.dev/docs/faq)
- [Encore Python beta](https://encore.dev/py)
- [Encore licence text](https://raw.githubusercontent.com/encoredev/encore/main/LICENSE)
- [Encore CLI reference](https://encore.dev/docs/cli/cli-reference)
- [Encore testing troubleshooting](https://encore.dev/docs/platform/deploy/troubleshooting)
- [Encore self-host build](https://encore.dev/docs/self-host/build)
- [Encore pricing](https://encore.dev/pricing)
- [Encore Windows issue #2530](https://github.com/encoredev/encore/issues/2530)
- [Encore user discussion, February 24, 2025](https://www.reddit.com/r/golang/comments/1ix8auv/anyone_using_encoredev_to_deploy_go_in_production/)
- [Nitric language support](https://nitric.io/docs/reference/languages)
- [Nitric local development](https://nitric.io/docs/get-started/foundations/projects/local-development)

## CONCEPTS

```concepts
declarations-are-the-contract: Rule 29 requires application-owned declarations and local behavior. — ../../~~vaults~~/engineering_Journal/Instructions/29-Infrastructure-From-Code.md § The rule
framework-choice-gate: Andrew’s selection, the real profile and successful drills precede completion; a first real build is separate. — ../../~~vaults~~/engineering_Journal/Projects/GAN-ecc-IfC.md § Definition of Done — signed by Andrew, 2026-10-23
language-switch-reaches-grading: TypeScript or Go changes agent output instructions and pytest-dependent attribution. — ../harness/AGENTS.md § If you are writing implementation; § Contract attribution
python-support-is-not-profile-fit: Nitric lists full Python support, but complete resource and grading compatibility remain unverified. — https://nitric.io/docs/reference/languages [unverified]
encore-python-maturity-conflict: The FAQ lists TypeScript/Go while the Python page advertises beta. — https://encore.dev/docs/faq ; https://encore.dev/py
authorized-data-gate: iaa source permissions, exports and costs remain unresolved independently of framework choice. — ../../iaa_Profitability/CONTEXT.md § Data-source check — 2026-10-17
```

## YOUR CALL

Which infrastructure-from-code framework should GAN_ecc and your projects build with: Encore TypeScript, Nitric Python, or Encore Go?

# Map 2

## WHERE IT STANDS
- Rule 29 is in force. Every database, topic, cron job, bucket, cache, secret and API endpoint is declared as a typed object in the app's own language, and a framework provisions from those declarations. `../../~~vaults~~/engineering_Journal/Instructions/29-Infrastructure-From-Code.md § The rule` (F1.S2)
- The scope binds every code-generating agent on any harness, as Andrew stated on 2026-10-23. Existing code moves only when a project chooses to move it. `…/29-Infrastructure-From-Code.md § Scope — confirmed by Andrew, 2026-10-23` (F1.S3)
- The rule already accepts these costs: the framework dictates the app's structure, few languages are well supported, and migration is real work. Lock-in is not named as a cost. `…/29-Infrastructure-From-Code.md § Costs this rule accepts` (F1.S4)
- Box 5 is the only open box: "The framework is Andrew's pick, from research". That pick's profile must replace the one in `policy/ifc.json`. `../../~~vaults~~/engineering_Journal/Projects/GAN-ecc-IfC.md § Definition of Done` (F3.S3); `§ Log` (F3.S4)
- The DoD leaves several things out: moving off Python/pytest, multi-file builds, real provisioning, migration, and the first real framework build. `…/GAN-ecc-IfC.md § Definition of Done` (F3.S3)
- Grading today works like this: `classify.py` parses pytest's `report.xml` into contract, behaviour and pass. `ifc_check.py` blocks a round before grading. The v1 loop is "not implemented". `../harness/AGENTS.md § Contract attribution` (F4.S8); `§ Infrastructure from code (rule 29)` (F4.S10); `§ Running it` (F4.S7)

## THE MAP
```
                         ┌────────────────────────────┐
   A: Encore TypeScript ─┤                            ├─ B: Nitric Python
   (TS/Go only; MPL-2.0; │   Pick the real IfC        │  (Py SDK; Apache-2.0;
    grader → vitest /    │   framework for GAN_ecc    │   pytest + classify.py
    encore test; rewrite │   (replaces the stand-in   │   survive; Docker needed;
    classify.py + rules) │   profile in ifc.json)     │   kind fit not mapped)
                         │   + iaa pipeline service   │
                         └─────────────┬──────────────┘
                                       │
                         C: Hold the stand-in, close the gaps first
                            (add bucket/cache/api syntax, map kinds for
                             Encore + Nitric, check Modal/Wing/maintenance)
```

## ROUTES
**A — Encore TypeScript (Encore.ts)**
- **Scope:** the builder writes TypeScript and the grader moves from pytest to `encore test`/Vitest (https://encore.dev/docs/ts/develop/testing.md). `classify.py`, the stub fixtures and the tester/implementer rules get rewritten (`../harness/AGENTS.md § Contract attribution`, `§ If you are writing tests`, `§ Running it`). This falls outside the signed DoD, which leaves out moving off Python/pytest (`…/GAN-ecc-IfC.md § Definition of Done`).
- **Estimates [unverified]:** tokens ~1–3M for the grader and rules rewrite plus re-running the drills. Time ~1–2 weeks. Money: $0 on the Free plan "subject to Fair Use limits". More than 2 cloud environments needs Pro (https://encore.dev/docs/platform/management/billing). Pro at $49/user/month comes from a third party only [unverified]. If self-hosted, the AWS/GCP bill is paid directly (same page).
- **Tools:** the `encore` CLI (Windows: `iwr https://encore.dev/install.ps1 | iex`), Docker for `encore run` (https://encore.dev/docs/ts/install), the local dev dashboard (https://encore.dev/docs/dev-dash, from a search snippet only), and `encore build docker` to eject (https://encore.dev/docs/migrate-away.md).
- **Adoption cost:** a Node/TS toolchain, Docker Desktop on Windows 11, and a new language for the iaa pipeline. Lock-in is described by the vendor only: "<1% Encore-specific" (https://encore.dev/docs/migrate-away.md).

**B — Nitric Python**
- **Scope:** the builder stays on Python, so pytest and `classify.py` survive by default (inference from https://nitric.io/docs plus `../harness/AGENTS.md § What this directory is`). The `ifc.json` profile would be swapped for Nitric's declaration syntax. This fits inside the current DoD scope (`…/GAN-ecc-IfC.md § Definition of Done`).
- **Estimates [unverified]:** tokens ~0.3–1M for the profile swap, regexes and drills. Time ~3–7 days. Money: the framework is free under Apache-2.0 (https://raw.githubusercontent.com/nitrictech/nitric/main/LICENSE). Cloud costs go to the provider (third-party claim, [unverified]). No official pricing page was found.
- **Tools:** the `nitric` CLI, `nitric start` as a local emulator with a dashboard, and Docker, Buildx and Git as prerequisites (https://nitric.io/docs/installation). The Python SDK may need 3.11+ (from a snippet, [unverified]).
- **Adoption cost:** on Windows the CLI is installed from manually downloaded release binaries, plus Docker (https://nitric.io/docs/installation). There is no official Nitric test command, so the pytest fixtures would have to emulate resources [unverified]. The SDK is described as "early stage" with possible breaking changes (https://libraries.io/pypi/nitric, undated).

**C — Hold the stand-in and close the gaps first**
- **Scope:** add syntax and declare regexes for `bucket`, `cache` and `api` to the stand-in (`../policy/ifc.json § (whole file)`). Then run a second research pass on the unchecked work: the kind mapping, PRIOR ART, Modal, Winglang and maintenance status.
- **Estimates [unverified]:** tokens ~0.2–0.5M, time 1–2 days, money $0.
- **Tools:** the existing harness, `ifc_check.py`, and `research/run.sh` (`…/GAN-ecc-IfC.md § Definition of Done`).
- **Adoption cost:** none new. Box 5 stays open and the iaa service stays blocked in the meantime.

## VECTORS
| vector | A: Encore TS | B: Nitric Python | C: Hold stand-in |
|---|---|---|---|
| GROUND | Rule 29 is in force; box 5 is open (F1.S2, F3.S3) | Same ground | Same ground; the stand-in is the active profile (`../policy/ifc.json`) |
| GATES | Box 5 needs Andrew's pick. The DoD leaves out moving off Python/pytest, so a new DoD is needed (F3.S3) | Box 5 only; stays inside DoD scope (F3.S3) | Box 5 stays open (F3.S4) |
| FIT | database, topic and api shown; cron, bucket, cache and secret not verified (https://encore.dev/blog/what-is-infrastructure-from-code) | not checked (Worker B Q4 not done) | The stand-in has no syntax for bucket, cache or api, which the iaa pipeline needs (`../policy/ifc.json`; `../../iaa_Profitability/CONTEXT.md § Data-source check — 2026-10-17`) |
| SOURCES | Docs name only TS and Go (https://encore.dev/docs). **Conflict:** the vault note says Encore "links Python and Rust variants" (F2.S3), but Encore's blog says Python support is "more limited today" | JS, TS, Python, Go and Dart supported (https://nitric.io/docs); latest release date not found | Klotho sunset not found; Winglang LICENSE returned 404; Modal not checked |
| COST | Free plan has fair-use limits; Pro needed for more than 2 environments (billing docs). **Conflict:** third parties give 1M vs 10M free tracing events [unverified] | Free under Apache-2.0; no pricing page; cloud bill only [unverified] | ~$0 [unverified] |
| TOOLS | CLI, dev dashboard, Docker, `encore build docker` eject; no MCP/LLM file found | CLI, `nitric start` emulator and dashboard, Docker plus Buildx; no MCP/LLM file found | Existing harness only |
| PITFALLS | Issues page cache dates from ~mid-2024 and shows no Windows issue. Stale | SDK "early stage" (libraries.io, undated). 1.16.1 GCP fix on 2024-11-29 (safetycli). ~44 open issues (AlternativeTo, undated) | Delay holds back the iaa service |
| PRIOR ART | not checked | not checked | n/a |
| PROOF | No done criteria written for a real framework (F3.S3). Grader and `--stub` 4/1/2 must be rebuilt (F4.S7) | No done criteria written (F3.S3). pytest + `classify.py` remain the proof path (F4.S6) | Drills at 9/0/0 already pass (F3.S3) |
| INDEPENDENCE | The lock-in claim comes from a vendor page only (https://encore.dev/docs/migrate-away.md). No independent comparison was found | No independent source beyond aggregators | n/a |
| REWORK TRAPS | `classify.py`, Python exception-type logic, "Print only Python", and the stub fixtures all break (F4.S2, F4.S4, F4.S5, F4.S7, F4.S8, F4.S9) | Only the `ifc.json` profile and forbidden-code regexes change; Python assumptions hold (F4.S2–S9) | None new; adds stand-in kinds that get replaced later |

## RECOMMENDED
**B — Nitric Python.** It is the only checked candidate with a Python SDK. That keeps pytest and `classify.py` as the grader, and the signed DoD assumes that grader (`…/GAN-ecc-IfC.md § Definition of Done`). The other routes would need a new DoD and a grader rewrite (`../harness/AGENTS.md § Contract attribution`). One condition comes first: the `ifc.json` kind mapping and Nitric's maintenance status were never checked, so they must be verified before box 5 is signed.

## SOURCES
- ../../~~vaults~~/engineering_Journal/Instructions/29-Infrastructure-From-Code.md
- ../../~~vaults~~/engineering_Journal/Ideas/Infrastructure-From-Code.md
- ../../~~vaults~~/engineering_Journal/Projects/GAN-ecc-IfC.md
- ../harness/AGENTS.md
- ../policy/ifc.json
- ../../iaa_Profitability/CONTEXT.md
- https://encore.dev/docs
- https://encore.dev/blog/what-is-infrastructure-from-code
- https://raw.githubusercontent.com/encoredev/encore/main/LICENSE
- https://encore.dev/docs/ts/develop/testing.md
- https://encore.dev/docs/ts/install
- https://encore.dev/docs/platform/management/billing
- https://encore.dev/pricing (linked, not fetched)
- https://encore.dev/docs/dev-dash
- https://encore.dev/docs/migrate-away.md
- https://redirect.github.com/encoredev/encore/issues
- https://nitric.io/docs
- https://nitric.io/docs/installation
- https://raw.githubusercontent.com/nitrictech/nitric/main/LICENSE
- https://libraries.io/pypi/nitric
- https://data.safetycli.com/changelogs/nitric
- https://alternativeto.net/software/nitric/about
- https://raw.githubusercontent.com/sst/sst/dev/LICENSE
- https://raw.githubusercontent.com/winglang/wing/main/LICENSE
- https://github.com/getampt/docs/blob/main/runtime.md

## CONCEPTS
```concepts
ifc-python-grader-lock: classify.py parses pytest report.xml and Python exception types, so any non-Python framework means rewriting the grader
dod-excludes-language-switch: the signed GAN-ecc-IfC DoD leaves out moving off Python/pytest and the first real framework build
encore-no-python: Encore docs name only TypeScript and Go; the vault note's Python claim is contradicted by Encore's own page
stand-in-gate-gaps: ifc.json lists bucket, cache and api as kinds with no syntax or declare regex, so ifc_check cannot enforce them
ifc-fit-unmapped: no candidate has been mapped against all seven ifc.json kinds; Encore covers database, topic and api, the rest are unverified
nitric-docker-dependency: Nitric local runs need Docker, Buildx and Git; on Windows the CLI comes from manually downloaded release binaries
iaa-ifc-needs: the iaa service needs cron collectors, a bucket, a database, secrets and compute jobs, with authorised sources only and no bot-protected scraping
```

## YOUR CALL
Which infrastructure-from-code framework should GAN_ecc and your projects build with: A (Encore TypeScript), B (Nitric Python), or C (hold the stand-in and close the gaps first)?


# KNOWN CONCEPTS

benchmark-traffic-floor cashout-is-not-profit co-play-signal comparable-revenue-unverified devex-net-yield discovery-thumbnail-gap kids-select-gate market-proof-gap no-performing-threshold paid-plays-ranking-conflict roblox-audience-mix server-fill-risk spectacle-economy-tension traversal-feel-gate 
