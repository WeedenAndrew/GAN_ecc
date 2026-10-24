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
