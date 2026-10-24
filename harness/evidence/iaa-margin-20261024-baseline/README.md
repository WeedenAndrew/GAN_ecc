# iaa-margin — the v0 baseline on today's harness, 2026-10-24

LangGraph-Link DoD box 1. Run by Andrew on Windows, through Git Bash:

    & "C:\Program Files\Git\bin\bash.exe" harness/run.sh harness/specs/iaa-margin

| side | model | notes |
|---|---|---|
| tester | `claude -p`, claude-sonnet-5-5, medium | file and shell tools off, no MCP |
| builder | codex 0.164.0 (npm's), gpt-6.1-sol, medium, `sandbox: read-only` | its log (`impl/.err`) shows **no commands run**: it read nothing from disk |
| grader | plain pytest (`## Resources: none`), then `classify.py` | no model |

**Result:** `passed 33 / contract 0 / behaviour 0`, verdict *clean*.
`console.txt` is the full output; `report.xml` is the JUnit report.

## How it differs from the 2026-10-23 run

`evidence/iaa-margin-2026-10-23/` is an earlier finished run of the same
spec: 65/65, clean. It used codex 0.153.4 with gpt-6-astra, and the harness
of that day. Since then:
- rule 29's house rules go into both prompts;
- the models are pinned in `models.sh`;
- npm's codex is used.

So this run is the baseline for the harness as it now stands: one round, no
feedback, before v1's rounds exist.

**Correction:** the vault said the IAA run "has never finished"
(`Ideas/GAN-ecc-Stack-Analysis.md` § Before any of this). That was wrong by
2026-10-23. The research map and the LangGraph-Link draft repeated it; the
project note now says so.

**Prior tests on disk:** the 2026-10-23 tests sat in `evidence/` during this
run, readable by the builder's sandbox. Its log shows it ran no commands, so
it did not read them.
