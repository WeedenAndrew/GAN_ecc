# v1 — iterative rounds with a frozen test ratchet

> Supersedes the single-shot flow in `BUILD-V0.md`. v0 ran once and stopped.
> v1 loops. The loop is where gaming gets in, so most of this file is about
> what is **not** allowed to flow between rounds.

---

## The proposal, and the hole in it

> *Generate tests first, then the codebase, then regenerate the tests that
> failed while keeping or expanding the others.*

Two of those three are right. The middle one inverts.

**Right: tests first.** Already the order — phase A before phase B. Making it
explicit is good.

**Right, and the strongest idea here: keep the passing tests.** A test that has
passed should never be regenerated, weakened, or deleted. That is a ratchet, and
it is the actual anti-gaming mechanism.

**Wrong: regenerating tests that failed.** A test failed *because of what the
implementation did*. Regenerating it feeds implementation behaviour back into
the test author. The new test will pass — not because the code got correct, but
because the test moved.

That is not a defence against gaming. It is the shortest path to it.

## What the failure kind already tells you

`classify.py` separates the two cases, and they have opposite remedies.

| Failure | Meaning | What regenerates |
|---|---|---|
| **BEHAVIOUR** | test ran, answer was wrong | **the code.** Never the test. |
| **CONTRACT** — tester invented a name | tester broke a stated rule | **the test**, from the spec alone |
| **CONTRACT** — spec was vague | the spec is the defect | **halt.** A human edits `spec.md`. |

The attribution added in `classify.py` distinguishes the two CONTRACT cases
mechanically: is the missing name declared in the Contract section or not.

**A behaviour failure never regenerates a test.** That single rule is what keeps
the loop honest.

---

## The rounds

```
  round 1     tester  <- spec.md                 (no other input, ever)
              builder <- spec.md                 (no other input)
              classify

  round N     PASSING TESTS ARE FROZEN
              behaviour failures  -> builder regenerates code
              tester-fault contract -> tester rewrites only that test, from spec
              spec-fault contract   -> HALT
              classify
```

### The freeze

Once a test passes, it is locked:

- It is not regenerated.
- It is not deleted.
- It is not modified.
- If it later fails, that is a **regression**, and the builder cannot resolve it
  by touching the test.

Tests only ever get added. The suite ratchets up.

This is the mechanism that makes iteration safe. Without it, "regenerate what
failed" converges on an empty test suite that passes.

### The information budget

What crosses between rounds is the whole design. Everything else is theatre.

**The builder may see, on a behaviour failure:**
- the failing test's name
- the assertion message

**The builder may never see:**
- test source
- the test file
- any other test's existence

Names and assertion messages restate the spec's requirement. Test source reveals
*how it is checked*, which is what lets an implementation special-case its way
to green.

**The tester may never see:** the implementation, its output, or any failure
message. On a tester-fault contract failure it is told only which name it
invented, and rewrites from `spec.md`.

### Termination

- **Pass** — every test green, zero contract failures.
- **Halt** — a spec-fault contract failure. Human edits the spec; the run restarts.
- **Stall** — the same behaviour failure survives two consecutive builder
  rounds. Stop. The implementation cannot get there from this spec, and a third
  attempt is the model guessing.
- **Cap** — 5 rounds. A loop with no ceiling is a bill, not an experiment.

---

## What v1 measures, and what it stops measuring

**v0 measured spec quality.** Two independent readings of one document, compared.
Disagreement meant the spec was ambiguous. That is a clean, honest signal and it
only works because nothing flows between the sides.

**v1 measures whether a spec is implementable.** The moment failure information
reaches the builder, the two sides are no longer independent, and the
spec-ambiguity reading is gone.

That is a real loss, and it is a fair trade for a pipeline that finishes. But it
should be a decision rather than something that erodes quietly.

**Keep both.** Round 1 is still a v0 run — record its result before any feedback
flows. That number is the spec-quality measurement. Everything after is the
implementability measurement.

---

## Open, honestly

**A wrong test that passes is now permanent.** The freeze protects a correct
test and an incorrect one identically. Nothing in the loop can remove it — only
a human editing `spec.md` and restarting.

That is the cost of the ratchet, and the alternative is worse.

Mitigation: review round 1's tests before entering round 2. That is the only
point where a bad test is cheap to remove.
