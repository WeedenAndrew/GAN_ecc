Q1: Rule 29 says every database, queue or topic, scheduled job, bucket, cache, secret and API endpoint is declared as a typed object in the app's own language, next to the code that uses it. A framework provisions from those declarations. No separate infra codebase or console clicks. Undeclared resources do not exist. Local runs use the same declarations. Unexpressible settings go to environment level with a one-line reason. Deleting a data-holding declaration needs Andrew's explicit yes and a verified backup, per 21-Ask-First. Specs name resources in plain words. — `29-Infrastructure-From-Code.md` § The rule (F1.S2)
Q1 (scope): Andrew, 2026-10-23: "I want to implement this with gan_ecc and across all agents that will be generating code". It binds every code-generating agent on any harness, for code that uses infrastructure. Engine-hosted game code, desktop apps and one-off scripts are bound but have nothing to declare. Existing code moves only when a project chooses. — `29-Infrastructure-From-Code.md` § Scope (F1.S3)
Q1 (costs accepted): the framework dictates app structure and few languages are well supported. Less per-resource control. Easiest on new projects; migration is real work. The owner must still understand what was provisioned. Lock-in is not named as such; the nearest item is "dictates the app's structure". Tool-specific limits live in `Infrastructure-From-Code`, which I was not given. — `29-Infrastructure-From-Code.md` § Costs this rule accepts (F1.S4)

Q2: Unchecked boxes and open DoD items:
- Box 5, "The framework is Andrew's pick, from research". Run `research/run.sh --pair research/ifc-framework-question.md`, then Andrew picks in his own words. That pick's profile must be the one in `policy/ifc.json` that the drills run against. Unsigned, undated. The log says "pending: Andrew's research run", dated 2026-10-23. — `GAN-ecc-IfC.md` § Definition of Done (F3.S3); `GAN-ecc-IfC.md` § Log (F3.S4)
- The DoD excludes the first real framework build. That is the next DoD, after this one. — `GAN-ecc-IfC.md` § Definition of Done (F3.S3)
- All three F1.S5 items are ticked, dated 2026-10-23, and the rule is in force. Open note: revisit the word "opinionated" once the gate is built. — `29-Infrastructure-From-Code.md` § Before it takes effect (F1.S5)
- The DoD header reads "signed by Andrew, 2026-10-23". Boxes 1–4 are ticked, evidence in commit `47ae666` (local). — `GAN-ecc-IfC.md` § Definition of Done (F3.S3)

Q3: Enforcement path:
1. `run.sh` refuses any spec without `## Resources`, before any agent runs. Each line is `` - <kind> `<name>` — <plain words> `` or `none`. — `harness/AGENTS.md` § Infrastructure from code (F4.S10)
2. The builder and the tester each get the house-rules block (`policy/house-rules.md`, plus the active profile's declaration syntax from `policy/ifc.json`) with the spec. — `harness/AGENTS.md` § Infrastructure from code (F4.S10)
3. Declarations: the builder declares in code (GAN_ecc `AGENTS.md`). The tester tests the local derivation and flags undeclared infrastructure (GAN_ecc `CLAUDE.md`). — `GAN-ecc-IfC.md` § Definition of Done (F3.S3)
4. After the build and before grading, `ifc_check.py` blocks the round, blaming the builder, if the code has infra files or direct cloud calls (list in `policy/ifc.json`), or if a `## Resources` item has no matching declaration. The Gated Quest re-checks at step 2a. — `harness/AGENTS.md` § Infrastructure from code (F4.S10); `GAN-ecc-IfC.md` § Definition of Done (F3.S3)
5. Each agent file carries the rule block, checked by `scripts/ifc-rule-check.sh`. — `29-Infrastructure-From-Code.md` § Where it is enforced (F1.S6)
- "Stand-in profile": none of my sections use this term. They name `policy/ifc.json` as the active profile. Whether it is the stand-in is not in my sections. — not found in my sections

Q4: Grading today:
- Round 1 runs `python classify.py report.xml specs/wordcount/spec.md`. The `--stub` self-test must report exactly `passed 4 / contract 1 / behaviour 2`, verified 2026-08-18. — `harness/AGENTS.md` § Running it (F4.S7); `harness/AGENTS.md` § Contract attribution (F4.S8)
- The classifier buckets pytest results into contract, behaviour and pass. A contract failure is an exception type of import or name error (the test never ran). A behaviour failure is an assertion error. — `harness/AGENTS.md` § What this directory is (F4.S6); `harness/AGENTS.md` § v1 (F4.S2)
- Attribution: a Contract name the implementation omits is the builder's fault. An undeclared name the tester imports is the tester's fault. Anything else is charged to nobody. — `harness/AGENTS.md` § Contract attribution (F4.S8)
- Done criteria for a real framework: none written. The DoD excludes moving off Python and pytest, multi-file builds, real provisioning and migration. The DoD's boxes 1–4 pass on drills (three builds at 9/0/0, gate blocks each). — `GAN-ecc-IfC.md` § Definition of Done (F3.S3)

Q5: Python-specific assumptions:
- Tester and implementer rules say "Print only Python" and "import exactly the module path". — `harness/AGENTS.md` § If you are writing tests (F4.S4); § If you are writing implementation (F4.S5)
- The `run/tests/` and `run/impl/` split is path-based and survives a language change. Go's convention puts `_test.go` beside the code (inference, not in my sections), so the split would need rewriting. — `harness/AGENTS.md` § The isolation rule (F4.S3)
- `classify.py` parses pytest's `report.xml` and needs the spec argument. A framework test command would emit different output, so classification breaks. — `harness/AGENTS.md` § Contract attribution (F4.S8); § What this directory is (F4.S6)
- Exception-type logic names Python errors (ImportError, AssertionError, NameError). The "pytest's generated value comparison" leak rule and the "authored assertion message" wording are pytest-specific. — `harness/AGENTS.md` § v1 (F4.S2)
- The honesty rule cites Python `ImportError`s that pytest reports as failures. — `harness/AGENTS.md` § Honesty rules (F4.S9)
- The `--stub` 4/1/2 count is tied to Python stub fixtures. — `harness/AGENTS.md` § Running it (F4.S7)

Uncertain: Whether the stand-in profile is `policy/ifc.json`. The text of `policy/ifc.json`, `ifc_check.py`, `house-rules.md` and `Infrastructure-From-Code` was not provided. Go and TypeScript test layout is from general knowledge, not the sections.

From my sections:
- The v1 loop is not implemented; the docs say "do not describe the loop as working." — `harness/AGENTS.md` § Running it (F4.S7)
- Boxes 1–4 are committed locally in `47ae666`, not pushed. — `GAN-ecc-IfC.md` § Definition of Done (F3.S3)
- Rule blocks in `roblox/CLAUDE.md` and `iaa_Profitability/AGENTS.md` are uncommitted, as those files are untracked. Andrew decides. — `GAN-ecc-IfC.md` § Log (F3.S4)
- GAN_ecc's agent files cannot import another instruction file, so the rule is written in each file's own words. — `GAN-ecc-IfC.md` § Project (F3.S2)
- Round 1's v0 result must be recorded before any feedback flows. It is the spec-quality number. — `harness/AGENTS.md` § v1 (F4.S2)
