## DIFFERENCES

| # | Difference | Map 1 | Map 2 | Class | Reason |
|---|---|---|---|---|---|
| D1 | Recommended route | R1 Encore TypeScript | B Nitric Python | **interesting** | Different recommended route |
| D2 | Route set | Includes Encore Go | Includes "hold the stand-in, close the gaps first" | **interesting** | Each map has a route the other lacks |
| D3 | Signed DoD scope | Lists only the DoD's required items | DoD leaves out moving off Python/pytest, so a TS/Go route needs a new DoD | **interesting** | Sourced fact that changes the gates for R1/R3; missing from Map 1 |
| D4 | Stand-in profile gaps | Profile has "seven resource kinds" | `bucket`, `cache`, `api` have no syntax or declare regex in `ifc.json` | **interesting** | Changes the cost of replacing the profile; it is the reason for Route C |
| D5 | Encore resource fit | All seven kinds documented | Only database, topic and api shown; the rest not verified | **interesting** | Contradiction on a sourced fact |
| D6 | Encore Python | Python page advertises "beta"; FAQ lists TS/Go | "Encore no Python"; vault note contradicted | **interesting** | Contradiction on a sourced fact |
| D7 | Encore Pro price | $49/member, $99/env, $2.50/resource, from the official page | $49 only from a third party [unverified]; tracing 1M vs 10M conflict | **interesting** | Contradiction on a cost fact |
| D8 | Nitric and Docker | Local emulator "without containerization" | Docker, Buildx and Git are prerequisites | **interesting** | Contradiction that changes Windows adoption cost |
| D9 | Encore Windows pitfall | Issue #2530, 13 Aug 2026 | Issues page stale, no Windows issue found | **interesting** | Contradiction on a sourced risk fact |
| D10 | Nitric licence | Not checked | Apache-2.0 from the licence text | **interesting** | Sourced fact on cost and risk, missing from Map 1 |
| D11 | Nitric maturity | Not checked | SDK "early stage" (libraries.io, undated); 1.16.1 fix dated 2024-11-29 | **interesting** | Changes R2 risk; missing from Map 1 |
| D12 | Encore needs Docker locally | Unverified | Docker needed for `encore run` | **interesting** | Changes Windows cost for R1/R3 |
| D13 | Encore eject path | Docker export via self-host build | `encore build docker`; vendor says "<1% Encore-specific" | not | Same fact; Map 2 adds only a vendor quote |
| D14 | Specific rework traps | pytest XML attribution, Python prompts, layout | Also exception-type logic, "Print only Python", stub fixtures 4/1/2 | not | Same direction, Map 2 more detailed; doesn't change the order |
| D15 | Effort estimates | 40–120k tokens, 2–12 days | 0.2–3M tokens, 1 day to 2 weeks | not | Both unsourced [unverified] estimates, not sourced facts |
| D16 | Nitric Windows install | Not checked | Manual binary download on Windows | not | Small adoption detail; doesn't change route order |
| D17 | iaa needs | Collectors, storage, DB, credentials, model jobs | Same, plus "authorised sources only" | not | Same list |
| D18 | Today's grading | pytest attribution | Adds "v1 loop not implemented", drills 9/0/0 | not | Background detail; affects no route's order |

## Spot-checks

- **D5 Encore fit.** Map 1 is right. The Encore.ts docs list `SQLDatabase`, `Topic`, `Bucket`, `CacheCluster`, `CronJob`, `secret` and APIs. Caching works in TS (in-memory Redis locally). — https://encore.dev/docs/ts
- **D6 Encore Python.** Both maps are partly right. The page is headed "Encore.py: Python Infrastructure SDK in **Private Beta**". It is invite-only, "for teams already running Python on AWS or GCP", with no GA date. So Python exists, but you can't count on it today. — https://encore.dev/py
- **D7 Pricing.** Map 1 is right. Starter is free. Pro is $49 per member per month, $99 per AWS/GCP environment per month and $2.50 per resource per environment per month, with 20M tracing events. Starter gets 1M tracing events. Fair Use per app is 100k requests/day, 1 GB DB, 1 GB object storage, and crons at most hourly. That resolves Map 2's 1M vs 10M question as 1M on Starter. — https://encore.dev/pricing
- **D8 Nitric Docker.** Both maps are right on different points. The install page lists Git, Docker and Docker Buildx as prerequisites "to retrieve plugins, containerize, and deploy". The local-dev page says "`start` runs your code without containerization". So `nitric start` doesn't need containers, but installing and deploying expects Docker. Whether `nitric start` works with no Docker installed at all is still [unverified]. — https://nitric.io/docs/installation ; https://nitric.io/docs/get-started/foundations/projects/local-development
- **D9 Windows issue.** Map 1 is right; Map 2's issues-page cache was stale. #2530, opened 13 Aug 2026 on Windows 11 Pro build 26200 with Encore v1.58.0, reports the daemon crashing on `encored.sock`. That is the same Windows build as this machine. The maintainer closed it on 16 Aug 2026 as hard to act on, saying Encore "works fine for many Windows users". No fix was named. — https://github.com/encoredev/encore/issues/2530
- **D10 Nitric licence.** Confirmed Apache License 2.0. — https://raw.githubusercontent.com/nitrictech/nitric/main/LICENSE
- **D11 Nitric maintenance.** Nitric is actively maintained: v1.28.1 shipped on 17 Oct 2026. The 2024 date Map 2 cited is old, and the "early stage" label is undated. Nitric's docs (last updated 17 Oct 2026) list APIs, Schedules, Topics, Queues, Buckets, KV Stores, SQL Databases, Secrets and Batch jobs. **There is no cache primitive**; a KV store is the nearest match. — https://github.com/nitrictech/nitric/releases/tag/v1.28.1 ; https://nitric.io/docs
- **D12 Encore Docker.** Confirmed. "Make sure [Docker is] running … so Encore can provision PostgreSQL for you locally." `encore test` sets up its infrastructure automatically "in test mode" and recommends Vitest. Whether `encore test` needs Docker is [unverified]. — https://encore.dev/docs/ts/install ; https://encore.dev/docs/ts/develop/testing
- **D3, D4 (file facts).** I couldn't re-read the local files in this session, so both stay as Map 2 reported them [unverified by the reader]. Map 1 doesn't contradict either one.

---

## WHERE IT STANDS

- Rule 29 is in force. Every database, topic, cron job, bucket, cache, secret and API is declared as a typed object beside the code, and the framework provisions from those declarations. Undeclared resources count as defects. — `../../~~vaults~~/engineering_Journal/Instructions/29-Infrastructure-From-Code.md § The rule` (F1.S2)
- It applies to every code-generating agent, GAN_ecc's builder and tester included. Existing projects migrate only when they choose to. — `…/29-Infrastructure-From-Code.md § Scope — confirmed by Andrew, 2026-10-23` (F1.S3)
- Costs already accepted: the framework dictates structure, few languages are well supported, and migration is real work. Lock-in is not named. — `…/29-Infrastructure-From-Code.md § Costs this rule accepts` (F1.S4)
- Box 5, "The framework is Andrew's pick, from research", is open. The pick's profile replaces `policy/ifc.json` and the drills must pass. The signed DoD leaves out moving off Python/pytest and the first real framework build [unverified by reader]. — `../../~~vaults~~/engineering_Journal/Projects/GAN-ecc-IfC.md § Definition of Done — signed by Andrew, 2026-10-23` (F3.S3); `§ Log` (F3.S4)
- Enforcement today: specs declare `## Resources`, and `ifc_check.py` checks them against the stand-in before grading. The stand-in has no syntax for `bucket`, `cache` or `api` [unverified by reader]. — `../harness/AGENTS.md § Infrastructure from code (rule 29)` (F4.S10); `../policy/ifc.json`
- Grading is Python-bound: `classify.py` parses pytest's `report.xml` and Python exception types, and the agents are told "Print only Python". — `../harness/AGENTS.md § Contract attribution` (F4.S8); `§ If you are writing implementation`; `§ If you are writing tests`
- iaa will need cron collectors, a raw-file bucket, a database, secrets and model/batch jobs. It may use authorised sources only, with no bot-protected scraping, and access to its data is a separate open gate. — `../../iaa_Profitability/CONTEXT.md § User decisions`; `§ Data-source check — 2026-10-17`

## THE MAP

```text
                         ┌──────────────────────────────┐
  R1 Encore TypeScript ──┤ Pick the real IfC framework  ├── R2 Nitric Python
  (7/7 kinds; MPL-2.0;   │ for GAN_ecc + iaa service    │  (Py SDK; Apache-2.0;
   grader → encore test/ │ (replaces stand-in ifc.json; │   v1.28.1 2026-10-17;
   Vitest; new DoD)      │  box 5 of the signed DoD)    │   6/7 kinds — no cache;
                         └───┬───────────────────┬──────┘   pytest survives)
                             │                   │
         R3 Encore Go ───────┘                   └─── R4 Hold the stand-in, close gaps
         (7 kinds; encore test ./...;                 (add bucket/cache/api syntax;
          same harness rewrite as R1)                  spike a pytest fixture before picking)

  Watch item: Encore.py — private beta, invite-only, no GA date (encore.dev/py)
```

## ROUTES

Estimates are planning guesses, not measurements. The two maps disagreed by an order of magnitude on tokens [unverified].

**R1 — Encore TypeScript**
- **Scope:** the builder and tester write TypeScript, and grading moves to `encore test` with Vitest. `classify.py`, the exception-type logic, the stub fixtures and the "Print only Python" rules all get rewritten. This falls outside the signed DoD, so it needs a new one [unverified by reader]. — https://encore.dev/docs/ts/develop/testing ; `../harness/AGENTS.md § Contract attribution`
- **Fit:** all seven `ifc.json` kinds have Encore.ts primitives. — https://encore.dev/docs/ts
- **Estimates [unverified]:** tokens from ~100k to 3M, time 1–2 weeks. Money: Starter is $0 but capped by Fair Use (crons at most hourly, 1 GB DB). Pro is $49 per member/month, $99 per environment/month and $2.50 per resource per environment/month, plus the AWS/GCP bill. — https://encore.dev/pricing
- **Tools:** the `encore` CLI (`iwr https://encore.dev/install.ps1 | iex`), Docker Desktop for local Postgres, the local dashboard, and `encore build docker` to eject. Licence MPL-2.0. — https://encore.dev/docs/ts/install ; https://raw.githubusercontent.com/encoredev/encore/main/LICENSE
- **Risk:** Windows daemon crash #2530, reported on this same Windows build, closed with no fix. The lock-in claim ("<1% Encore-specific") comes from the vendor only. — https://github.com/encoredev/encore/issues/2530 ; https://encore.dev/docs/migrate-away.md

**R2 — Nitric Python**
- **Scope:** the builder stays on Python, so pytest and `classify.py` stay as the grader. Replace `ifc.json` with Nitric's declaration syntax and regexes. This fits inside the current DoD [unverified by reader]. — https://nitric.io/docs ; `…/GAN-ecc-IfC.md § Definition of Done`
- **Fit:** APIs, Schedules, Topics, Buckets, SQL Databases and Secrets all map. **Cache has no primitive**, so it maps to a KV store or gets dropped. Batch jobs cover iaa's model runs. — https://nitric.io/docs (updated 2026-10-17)
- **Estimates [unverified]:** tokens ~0.3–1M, time 3–7 days. The framework is free under Apache-2.0; you pay only the cloud bill, and no pricing page was found. — https://raw.githubusercontent.com/nitrictech/nitric/main/LICENSE
- **Tools:** the `nitric` CLI (manual binaries on Windows), `nitric start` running "without containerization" with a dashboard, and Docker, Buildx and Git as install/deploy prerequisites. — https://nitric.io/docs/installation ; https://nitric.io/docs/get-started/foundations/projects/local-development
- **Risk:** no official test command and no pytest guidance, so whether pytest fixtures can talk to `nitric start` is unproven [unverified]. The SDK's "early stage" label is undated, while v1.28.1 shipped on 2026-10-17. — https://github.com/nitrictech/nitric/releases/tag/v1.28.1 ; https://libraries.io/pypi/nitric

**R3 — Encore Go**
- **Scope:** same as R1, but in Go, graded with `encore test ./...`. Same grader rewrite and the same need for a new DoD. — https://encore.dev/docs/faq ; https://encore.dev/docs/cli/cli-reference
- **Estimates [unverified]:** tokens 50k–3M, 1–2.5 weeks. Fees are the same as R1. — https://encore.dev/pricing
- **Tools and risk:** same as R1 (CLI, Docker, #2530). Self-hosting is supported, but running the resulting infrastructure is on you. — https://encore.dev/docs/self-host/build

**R4 — Hold the stand-in and close the gaps first**
- **Scope:** add `bucket`, `cache` and `api` syntax and regexes to the stand-in. Spike one pytest round against `nitric start`, and check Encore.py access and Encore's MCP/LLM guidance (PRIOR ART was never checked). — `../policy/ifc.json`
- **Estimates [unverified]:** tokens ~0.2–0.5M, 1–2 days, $0.
- **Cost:** box 5 stays open and the iaa service stays blocked meanwhile.

## VECTORS

| Vector | R1 Encore TS | R2 Nitric Python | R3 Encore Go | R4 Hold stand-in |
|---|---|---|---|---|
| GROUND | Breaks today's Python output contract (F4.S9) | Keeps it | Breaks it | Unchanged |
| GATES | Box 5, plus a new DoD for leaving Python/pytest [unverified by reader] (F3.S3) | Box 5 only | Same as R1 | Box 5 stays open (F3.S4) |
| FIT | 7/7 — https://encore.dev/docs/ts | 6/7, no cache — https://nitric.io/docs | 7 kinds; Go parity not checked | Stand-in lacks bucket/cache/api syntax |
| SOURCES | MPL-2.0; Python only as a private beta — https://encore.dev/py | Apache-2.0; v1.28.1 2026-10-17 | Same as R1 | Winglang licence 404; Modal, Klotho, Ampt, SST not checked |
| COST | Free with Fair Use; Pro $49/member + $99/env + $2.50/resource | Framework $0; cloud bill only | Same as R1 | $0 |
| TOOLS | CLI, dashboard, Docker for Postgres, `encore build docker` | CLI, `nitric start` (no containers), Docker/Buildx for install and deploy | Same as R1 | Existing harness |
| PITFALLS | #2530 Windows daemon crash, closed 2026-08-16 with no fix | No pytest guidance; SDK "early stage" (undated) | #2530; anecdotal exit worries (Reddit, 2025-02-24) | Delays iaa |
| PRIOR ART | not checked | not checked | not checked | Could be checked here |
| PROOF | `encore test` sets up test infra itself; stub 4/1/2 must be rebuilt (F4.S7) | pytest + `classify.py` stay the proof path, if fixtures work [unverified] | Same as R1 | Drills 9/0/0 already pass (F3.S3) |
| INDEPENDENCE | Lock-in and fit claims come from vendor pages | Vendor docs plus aggregators only | Vendor plus one Reddit thread | n/a |
| REWORK TRAPS | `classify.py`, exception logic, "Print only Python", stub fixtures, possibly test layout (F4.S2–S9) | `ifc.json` profile and forbidden-code regexes; the fake DB `.put/.get/.keys` contract may not carry over | Same as R1 | Stand-in kinds get thrown away later |

## RECOMMENDED

**R2 — Nitric Python, with one spike first.**
- It is the only maintained, permissively licensed candidate that is checked to have a Python SDK. That keeps pytest and `classify.py` as the grader and keeps the work inside the signed DoD.
- Encore TS has the cleaner fit (7/7 against 6/7). But it forces a grader rewrite and a new DoD, and it has an open-ended Windows daemon report on your exact build.
- Before signing box 5:
  1. Decide how `cache` maps (KV store or dropped).
  2. Prove that one pytest round runs against `nitric start` on Windows 11.

If the spike fails, fall back to R1. Keep Encore.py as a watch item. — https://nitric.io/docs ; https://github.com/nitrictech/nitric/releases/tag/v1.28.1 ; `…/GAN-ecc-IfC.md § Definition of Done`

## SOURCES

Files:
- `../../~~vaults~~/engineering_Journal/Instructions/29-Infrastructure-From-Code.md`
- `../../~~vaults~~/engineering_Journal/Ideas/Infrastructure-From-Code.md`
- `../../~~vaults~~/engineering_Journal/Projects/GAN-ecc-IfC.md`
- `../harness/AGENTS.md`
- `../policy/ifc.json`
- `../../iaa_Profitability/CONTEXT.md`

URLs:
- https://encore.dev/docs
- https://encore.dev/docs/ts
- https://encore.dev/docs/faq
- https://encore.dev/py
- https://encore.dev/pricing
- https://encore.dev/docs/ts/install
- https://encore.dev/docs/ts/develop/testing
- https://encore.dev/docs/cli/cli-reference
- https://encore.dev/docs/self-host/build
- https://encore.dev/docs/migrate-away.md
- https://encore.dev/docs/platform/management/billing
- https://encore.dev/blog/what-is-infrastructure-from-code
- https://raw.githubusercontent.com/encoredev/encore/main/LICENSE
- https://github.com/encoredev/encore/issues/2530
- https://www.reddit.com/r/golang/comments/1ix8auv/anyone_using_encoredev_to_deploy_go_in_production/
- https://nitric.io/docs
- https://nitric.io/docs/installation
- https://nitric.io/docs/get-started/foundations/projects/local-development
- https://nitric.io/docs/reference/languages
- https://raw.githubusercontent.com/nitrictech/nitric/main/LICENSE
- https://github.com/nitrictech/nitric/releases/tag/v1.28.1
- https://libraries.io/pypi/nitric
- https://raw.githubusercontent.com/winglang/wing/main/LICENSE
- https://raw.githubusercontent.com/sst/sst/dev/LICENSE

## CONCEPTS

```concepts
declarations-are-the-contract: Rule 29 requires typed, app-owned infrastructure declarations with real local behaviour. — ../../~~vaults~~/engineering_Journal/Instructions/29-Infrastructure-From-Code.md § The rule
framework-choice-gate: Box 5 needs Andrew's pick, the real profile and passing drills; the first real build belongs to the next DoD. — ../../~~vaults~~/engineering_Journal/Projects/GAN-ecc-IfC.md § Definition of Done
dod-excludes-language-switch: The signed DoD leaves out moving off Python/pytest, so TS or Go routes need a new DoD. — …/GAN-ecc-IfC.md § Definition of Done [unverified by reader]
ifc-python-grader-lock: classify.py parses pytest report.xml and Python exception types, so a non-Python framework means rewriting the grader. — ../harness/AGENTS.md § Contract attribution
stand-in-gate-gaps: ifc.json lists bucket, cache and api with no syntax or declare regex, so ifc_check cannot enforce them. — ../policy/ifc.json [unverified by reader]
encore-full-kind-fit: Encore.ts has primitives for all seven ifc.json kinds, cache included. — https://encore.dev/docs/ts
nitric-no-cache-primitive: Nitric maps six of seven kinds; there is no cache primitive, KV store is the nearest match. — https://nitric.io/docs
encore-python-private-beta: Encore.py exists only as an invite-only private beta for teams already on AWS/GCP, with no GA date. — https://encore.dev/py
nitric-docker-split: nitric start runs without containers, but install and deploy list Docker, Buildx and Git as prerequisites. — https://nitric.io/docs/installation ; https://nitric.io/docs/get-started/foundations/projects/local-development
encore-windows-daemon-risk: Issue #2530 (Win11 build 26200, v1.58.0) daemon crash was closed without a fix. — https://github.com/encoredev/encore/issues/2530
iaa-ifc-needs: iaa needs cron collectors, a bucket, a database, secrets and batch jobs, from authorised sources only. — ../../iaa_Profitability/CONTEXT.md § Data-source check — 2026-10-17
authorized-data-gate: iaa's data-source permissions remain open whichever framework is chosen. — ../../iaa_Profitability/CONTEXT.md § Data-source check — 2026-10-17
```

## COVERAGE

Written by research/run.sh from the checked brief, not by a model. Every section of every source, and who read it in full.

| section | file | heading | chars | read by |
|---|---|---|---:|---|
| F1.S1 | ../../~~vaults~~/engineering_Journal/Instructions/29-Infrastructure-From-Code.md | 29 — Infrastructure from code | 449 | Worker A |
| F1.S2 | ../../~~vaults~~/engineering_Journal/Instructions/29-Infrastructure-From-Code.md | The rule | 1553 | Worker A |
| F1.S3 | ../../~~vaults~~/engineering_Journal/Instructions/29-Infrastructure-From-Code.md | Scope — confirmed by Andrew, 2026-10-23 | 888 | Worker A |
| F1.S4 | ../../~~vaults~~/engineering_Journal/Instructions/29-Infrastructure-From-Code.md | Costs this rule accepts | 483 | Worker A |
| F1.S5 | ../../~~vaults~~/engineering_Journal/Instructions/29-Infrastructure-From-Code.md | Before it takes effect | 743 | Worker A |
| F1.S6 | ../../~~vaults~~/engineering_Journal/Instructions/29-Infrastructure-From-Code.md | Where it is enforced | 462 | Worker A |
| F2.S1 | ../../~~vaults~~/engineering_Journal/Ideas/Infrastructure-From-Code.md | (before the first heading) | 149 | Worker B |
| F2.S2 | ../../~~vaults~~/engineering_Journal/Ideas/Infrastructure-From-Code.md | Infrastructure from code — the reference behind [[29-Infrastructure-From-Code]] | 144 | Worker B |
| F2.S3 | ../../~~vaults~~/engineering_Journal/Ideas/Infrastructure-From-Code.md | What it is, from the sources | 1986 | Worker B |
| F2.S4 | ../../~~vaults~~/engineering_Journal/Ideas/Infrastructure-From-Code.md | Open | 287 | Worker B |
| F3.S1 | ../../~~vaults~~/engineering_Journal/Projects/GAN-ecc-IfC.md | (before the first heading) | 250 | Worker A |
| F3.S2 | ../../~~vaults~~/engineering_Journal/Projects/GAN-ecc-IfC.md | GAN-ecc-IfC — the infrastructure-from-code rule, built into GAN_ecc and every code agent | 1471 | Worker A |
| F3.S3 | ../../~~vaults~~/engineering_Journal/Projects/GAN-ecc-IfC.md | Definition of Done — signed by Andrew, 2026-10-23 | 3027 | Worker A |
| F3.S4 | ../../~~vaults~~/engineering_Journal/Projects/GAN-ecc-IfC.md | Log | 1013 | Worker A |
| F4.S1 | ../harness/AGENTS.md | Harness agent rules | 417 | Worker A |
| F4.S2 | ../harness/AGENTS.md | v1 — rounds, and what may cross between them | 2742 | Worker A |
| F4.S3 | ../harness/AGENTS.md | The isolation rule — the only one that really matters | 440 | Worker A |
| F4.S4 | ../harness/AGENTS.md | If you are writing tests | 405 | Worker A |
| F4.S5 | ../harness/AGENTS.md | If you are writing implementation | 284 | Worker A |
| F4.S6 | ../harness/AGENTS.md | What this directory is | 373 | Worker A |
| F4.S7 | ../harness/AGENTS.md | Running it | 863 | Worker A |
| F4.S8 | ../harness/AGENTS.md | Contract attribution | 1007 | Worker A |
| F4.S9 | ../harness/AGENTS.md | Honesty rules | 367 | Worker A |
| F4.S10 | ../harness/AGENTS.md | Infrastructure from code (rule 29) — common to both sides of the loop | 636 | Worker A |
| F5.S1 | ../policy/ifc.json | (whole file) | 3468 | Worker B |
| F6.S1 | ../../iaa_Profitability/CONTEXT.md | Project context | 62 | Worker C |
| F6.S2 | ../../iaa_Profitability/CONTEXT.md | User decisions | 1156 | Worker C |
| F6.S3 | ../../iaa_Profitability/CONTEXT.md | Current state | 537 | Worker C |
| F6.S4 | ../../iaa_Profitability/CONTEXT.md | Next step | 502 | Worker C |
| F6.S5 | ../../iaa_Profitability/CONTEXT.md | Open questions | 491 | Worker C |
| F6.S6 | ../../iaa_Profitability/CONTEXT.md | Canonical records | 313 | Worker C |
| F6.S7 | ../../iaa_Profitability/CONTEXT.md | Data-source check — 2026-10-17 | 4558 | Worker C |

## YOUR CALL

Which infrastructure-from-code framework should GAN_ecc and your projects build with: R1 Encore TypeScript, R2 Nitric Python (after the pytest-on-`nitric start` spike), R3 Encore Go, or R4 hold the stand-in and close the gaps first?
