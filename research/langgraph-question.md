# Should GAN_ecc's orchestration move to LangGraph, and how without breaking isolation

I want cleaner, easier agent handling for GAN_ecc: the multi-round loop, human
sign-off gates, resuming after a crash, and later one pipeline from research
to a pushed branch. The vault's earlier call was to revisit LangGraph only if
rounds need checkpointed resume. The agents must stay CLI subprocesses (no
API keys), the builder must never see the tests, including through a
checkpoint on disk, and rule 29 (infrastructure from code, Nitric) applies.
What does adopting it take, what breaks, and is there a smaller way?

file: ../../~~vaults~~/engineering_Journal/Ideas/LangGraph-Orchestration.md
file: ../../~~vaults~~/engineering_Journal/Ideas/GAN-ecc-Stack-Analysis.md
file: ../BUILD-V1.md
file: ../harness/AGENTS.md
file: ../harness/run.sh
file: run.sh
