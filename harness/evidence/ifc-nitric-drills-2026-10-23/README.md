# GAN-ecc-IfC box 5: ifc-vehicles drills, real `nitric start`, Andrew's Windows machine

2026-10-23 23:23 America/Denver. Run from PowerShell through Git Bash, with
Docker Desktop running. Active profile: nitric (Python SDK 1.2.4). Each case
was graded with pytest inside `nitric start`, via `harness/nitric_pytest.py`.
Pasted by Andrew:

```
(this spec lists resources: each case is graded inside `nitric start` — Docker Desktop must be running)

CASE                         P/C/B        VERDICT   BLAME    QUEST   MATCH
--------------------------------------------------------------------------
builder-extra-resource       10/0/0       clean     builder  block   yes
      rule 29: the code declares secret `iaa-api-key`, which ## Resources does not list
builder-no-declaration       10/0/0       clean     builder  block   yes
      rule 29: ## Resources lists kv `vehicles`, but the code never declares it
builder-raw-sqlite           10/0/0       clean     builder  block   yes
      rule 29: ## Resources lists kv `vehicles`, but the code never declares it
      rule 29: feature.py:3 opens a database by hand: _conn = sqlite3.connect(":memory:")
control                      10/0/0       clean     none     pass    yes

0 surprise(s). Read each case's 'why' for what was broken.
```

**What it shows:**
- **The control's tests passed** (10/10) against a declared Nitric `kv`
  store. Its float results were turned back into ints.
- **Every break passes every test, and the rule 29 gate still blocks it**,
  blaming the builder.

**The run before this one** failed cases 2–4 on a leftover Postgres container,
which a hard kill of `nitric start` had left behind. Fixed in `d18e13c` and
`04c9603`.
