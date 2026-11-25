# How should a deprecation steward keep every codebase off deprecated things

Andrew, 2026-10-24: "lets expand the upgrade steward to anything deprecated".
It began as LangGraph only: "scan any update that comes in from langgraph
apply the update and then from there be able to apply sufficient
documentation for updates that need to be made to the harness".

I want one agent role that notices when something my codebases depend on
is deprecated or superseded:
- a pinned library (langgraph, langchain-core, the Nitric SDK, pytest,
  cryptography, keyring);
- a CLI (the Nitric CLI, codex, claude);
- a model name in a pins file.

It should apply the update and write down what else has to change in the
harness and its docs.

Constraints:
- updates go through GAN_ecc's own loop and gates, never straight to main;
- nothing is deployed, and `nitric up` is banned;
- rule 29 (infrastructure from code) applies;
- the agents stay CLI subprocesses with no API keys;
- network_Basilisk is off-limits.

What it needs to answer:
- Where do deprecation signals actually come from for these? Changelogs,
  release notes, runtime DeprecationWarnings, advisories, `pip`'s own
  reports, model retirement notices.
- How does it tell "deprecated, still works" from "removed, will break"?
- Which codebases does it cover first?
- Is there a smaller way than a full agent?

file: ../../~~vaults~~/engineering_Journal/Ideas/LangGraph-Orchestration.md
file: ../../~~vaults~~/engineering_Journal/Ideas/Docs-Chatbot-Plan.md
file: ../harness/AGENTS.md
file: ../harness/requirements-rounds.txt
file: ../harness/models.sh
file: ../../docs_Chatbot/requirements.txt
file: ../../docs_Chatbot/pins.toml
file: ../../custom_Database/requirements.txt
