# Is network_Basilisk's plan realistic for one student, and is Phase 1 the right first step

Andrew, 2026-11-11: a reality check of network_Basilisk (Obsidian Sentinel)
before writing its Phase 1 Definition of Done. The project is a **defensive**
vulnerability-discovery and evidence-correlation platform: it runs
established security tools against **authorized targets only** and normalises
their output into an Obsidian knowledge graph with provenance. It is
explicitly not an exploitation framework. Andrew is one student on a Windows
11 PC (i5, 64 GB RAM, RTX 2080), working on it part time.

Phase 0 is built and committed (48e7698): `scope.py` (default deny, deny beats
allow, live authorization, the cloud metadata address always refused,
hostnames refused, allowlists broader than /16 rejected), `audit.py`
(append-only JSONL, fsynced per record), `cli.py` (`doctor`), 17 tests. The
plan's own estimate is 24-32 weeks. The proposed Phase 1: one nmap adapter
behind a replaceable boundary, one authorized scan producing evidence records
in a vault, `doctor` still passing.

What to answer, as of November 2026, with sources:
1. The plan. Is 24-32 weeks realistic for one part-time student? Which
   milestones in the roadmap are the long poles, and which could be cut
   without losing the point (traceable evidence from authorized scans)?
2. Phase 1. Is "one nmap adapter, one authorized scan, evidence in a vault"
   the right first slice? What would a defensive-tooling engineer put in it or
   take out? How do existing open-source tools parse and normalise nmap's
   XML output, and which parsing pitfalls are known?
3. The guard and the log. Against published guidance on authorization and
   scope for security testing (for example NIST SP 800-115, PTES or OWASP
   testing guides), what do `scope.py` and `audit.py` still miss? Name each
   gap and its source; do not suggest anything that widens what may be
   scanned.
4. A lab. What is a safe, legal lab Andrew owns where Phase 1 can be proved
   (for example local virtual machines or containers on his own PC), and what
   does each cost in setup and RAM?
5. Overlap. What already does this (evidence from scanners into a knowledge
   base or graph, with provenance), and what does this project add that they
   do not? Licences of the closest ones.
6. Effort. A rough, sourced effort for Phase 1 alone.

Out of scope: anything offensive (exploits, payloads, evasion, scanning
networks he does not own), pairs_Tracker, GAN_ecc, the certifications.

file: C:/Users/andre/Desktop/projects/~~vaults~~/engineering_Journal/Projects/network_Basilisk.md
file: C:/Users/andre/Desktop/projects/network_Basilisk/Project_Plan_Draft.md
file: C:/Users/andre/Desktop/projects/network_Basilisk/obsidian_Sentinal.md
file: C:/Users/andre/Desktop/projects/network_Basilisk/src/sentinel/scope.py
file: C:/Users/andre/Desktop/projects/network_Basilisk/src/sentinel/audit.py
file: C:/Users/andre/Desktop/projects/network_Basilisk/src/sentinel/cli.py
file: C:/Users/andre/Desktop/projects/network_Basilisk/tests/test_scope.py
