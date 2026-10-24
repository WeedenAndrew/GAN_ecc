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
