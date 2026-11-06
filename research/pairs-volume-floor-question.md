# How should pairs_Tracker set its dollar-volume floor, and is gradient descent the right tool to find it

Andrew, 2026-11-06 05:36: "lets apply a deep research module and potentially
establish a refined calculations tool to find a good volume floor range
utilizing gradient decent".

The project is an eigenportfolio and mean-reversion watch: signals only, no
orders, no broker, no live money. Its signed Definition of Done (DRAFT 3, in
the attached note) picks one ETF from VPU, VDE, KRE and VNQ by a rule hashed
before any price is pulled. One gate is a dollar-volume floor. It must be set
by a method written and hashed first, computed only from data before Oct 2019,
and before the score that picks the ETF is computed, so the floor cannot be
tuned toward one fund. The spec has a cost rule (D17: expected reversion
capture above round-trip cost times at least 1.5, `Math_Spec_Draft.md` § 10)
and a free spread proxy (Corwin–Schultz, from daily highs and lows). Prices
come from a free daily source; no intraday or quote data.

What to answer, with sources:
1. Practice. How do published stat-arb and pairs studies set liquidity floors
   (dollar volume, market cap, price, Amihud illiquidity), at what levels, and
   why? Give the numbers and the papers (for example Avellaneda and Lee, GOPZ,
   Gatev, Goetzmann and Rouwenhorst, Do and Faff, Krauss).
2. The objective. What should a "good" floor optimise for a signals-only
   watch: cost against expected capture (D17), reliability of daily prices
   and of the spread proxy, keeping enough holdings (50 or more), or
   something else? Which objectives use only pre-Oct-2019 data and do not
   peek at the score or at test-period results?
3. The unit. Should the floor be a fund-level gate (the median holding's
   dollar volume) or a per-stock filter inside the chosen fund, or both? What
   does each do to the eigenportfolios and to survivorship?
4. Gradient descent. A floor is a threshold, so the objective is a step
   function with zero gradient almost everywhere. Is gradient descent
   appropriate? Compare it with a grid scan, bisection, and a smoothed
   (sigmoid) surrogate optimised by gradient descent. Which is exact, which is
   cheap, and which teaches the most? Say plainly if gradient descent is the
   wrong tool here.
5. Robustness. How should the result be reported as a range (for example the
   floors where the objective stays within a set distance of its best), and
   how sensitive is the ETF pick to where in that range the floor sits?
   Should dollar volume be deflated over time?
6. The tool. A short spec for a small calculation tool (Python, NumPy, on a
   laptop CPU) that computes the floor range from pre-Oct-2019 daily prices
   and volumes: inputs, objective, method, outputs, tests, and what it must
   never read.

Out of scope: choosing the ETF itself, the whole-market build, the
certifications, Phase 2, custom_Database, Studier.

file: ../../~~vaults~~/engineering_Journal/Projects/pairs_Tracker.md
file: ../../~~vaults~~/engineering_Journal/Misc/Pairs-ETF-Pick.md
file: ../../pairs_Tracker/Math_Spec_Draft.md
file: ../../pairs_Tracker/Spec_Addendum_R4_Draft.md
