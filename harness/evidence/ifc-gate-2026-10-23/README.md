# GAN-ecc-IfC boxes 1–4 — 2026-10-24 01:29 UTC, device VM (Linux, python 3.10.12, node v22.23.4)

## box 1 — scripts/ifc-rule-check.sh
FILE                                                           STATUS
GAN_ecc/AGENTS.md                                              has the rule
GAN_ecc/CLAUDE.md                                              has the rule
GAN_ecc/harness/AGENTS.md                                      has the rule
iaa_Profitability/AGENTS.md                                    has the rule
iaa_Profitability/CLAUDE.md                                    covered — points at its AGENTS.md, which has the rule
roblox/CLAUDE.md                                               has the rule
engineering_Journal/Instructions/22-Agent-Contract.md          has the rule
desk_Puff/                                                     no agent file — nothing to check (excluded by the DoD)

RULE 29: in front of every code agent.

## box 1 — scope-guard suite (no-import wall)
# tests 19
# pass 19
# fail 0

## boxes 2–3 — test-ifc-loop.sh
BOX 3 — both agents get the house rules with the spec
  ok   the round still grades as before: 4/1/2
  ok   the rule 29 gate ran and passed
  ok   tester prompt holds the house rules
  ok   tester prompt holds the spec's ## Resources
  ok   builder prompt holds the house rules
  ok   builder prompt holds the spec's ## Resources
  ok   the two house-rules blocks are identical
  ok   neither prompt holds the other side's output
BOX 2 — a spec without ## Resources is refused before any agent runs
  ok   run.sh exits 2 and says why
  ok   no agent was called
  ok   no run folder was made
  ok   quest.sh blocks it at step 2a

RESULT: 12 passed, 0 failed

## box 4 — unit tests
21 passed in 0.09s

## box 4 — drills/ifc-vehicles

CASE                         P/C/B        VERDICT   BLAME    QUEST   MATCH
--------------------------------------------------------------------------
builder-extra-resource       9/0/0        clean     builder  block   yes
      rule 29: the code declares topic `price-alerts`, which ## Resources does not list
builder-no-declaration       9/0/0        clean     builder  block   yes
      rule 29: ## Resources lists database `vehicles`, but the code never declares it
builder-raw-sqlite           9/0/0        clean     builder  block   yes
      rule 29: ## Resources lists database `vehicles`, but the code never declares it
      rule 29: feature.py:3 opens a database by hand: _conn = sqlite3.connect(":memory:")
control                      9/0/0        clean     none     pass    yes

BLAME none on a behaviour failure means the classifier cannot say whether
the code or the test is wrong. Spec anchors (quest step 3) are the fix.
0 surprise(s). Read each case's 'why' for what was broken.
## unchanged — drills/vincheck-normalize

CASE                         P/C/B        VERDICT   BLAME    QUEST   MATCH
--------------------------------------------------------------------------
builder-missing-alias        184/0/4      behaviour none     block   yes
builder-renamed              0/1/0        contract  builder  block   yes
builder-upper-median         183/0/5      behaviour none     block   yes
control                      188/0/0      clean     none     pass    yes
tester-invented-name         188/1/0      contract  tester   block   yes
tester-wrong-expectation     187/0/1      behaviour none     block   yes
weak-tests-broken-builder    9/0/0        clean     none     pass    yes — HOLE: wrong code passes

BLAME none on a behaviour failure means the classifier cannot say whether
the code or the test is wrong. Spec anchors (quest step 3) are the fix.
0 surprise(s). Read each case's 'why' for what was broken.
## Gated Quest dry run (wordcount stub is built to fail at 2b)
== gated quest: wordcount (dry run)
  0 preflight            python 3.10.12, node v22.23.4
  1 guard suite          pass
  1 stub baseline        4/1/2
  1 infra gate tests     21 passed
  2a infra gate          PASS — profile stand-in; resources: none; no hand-made infrastructure
  2b run verdict         FAIL — passed 4 / contract 1 / behaviour 2

QUEST: BLOCKED. Nothing was committed or pushed.
