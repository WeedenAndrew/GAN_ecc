# models.sh — which model fills each role. Sourced by run.sh.
#
# Roles bind to positions, not to models (28-Gated-Loop-Engineering rule 5):
# changing a model is one line here, or one environment variable at run time,
#   TESTER_MODEL=claude-opus-5-5 bash run.sh specs/<name>
#
# Chosen 2026-10-23 for strong-but-efficient, from public data that day:
#   builder   gpt-6.1-sol      OpenAI's recommended Codex model since
#                              2026-09-29; ties gpt-6-astra on Terminal-Bench
#                              4.0 (58.2%) at one fifth of Astra's per-token
#                              price ($2/$10 vs $10/$50 per M tokens).
#   tester    claude-sonnet-5-5  61.8% on the same board vs Opus 5.5's 64.8%;
#                              Anthropic's own cost guidance: Sonnet handles
#                              most coding tasks and costs less than Opus.
#   reviewer  claude-opus-5-5  the higher tier, used once per round, after the
#                              verdict is recorded. NOT WIRED YET: no script
#                              runs the reviewer. Pinned here so it is chosen
#                              before it is built, not after.
#
# Effort is pinned too. Effort is where most hidden token spend lives.
#
# The reviewer may change these, sized to the project's scope — but only by
# proposal. It writes review/<spec>/models.proposed.sh, one line per change:
#
#   TESTER_EFFORT=high   # why: three behaviour failures on the merge rule
#
# and a human applies it with harness/models-apply.sh, which validates every
# line, shows the diff and asks. The reviewer cannot write this file
# (policy/scopes.json says why): it is sourced by run.sh, so an edit here is
# code the next round runs.
#
# How scope should move the settings, cheapest first:
#   small, pure, well-specified spec, clean verdict   keep, or lower effort
#   repeated BEHAVIOUR failures on one rule           raise that side's effort
#   repeated CONTRACT failures                        fix the spec, not the model
#   large or multi-module spec, effort already high   then raise the tier
# A tier change needs evidence from a recorded round, not a hunch.

BUILDER_MODEL="${BUILDER_MODEL:-gpt-6.1-sol}"
BUILDER_EFFORT="${BUILDER_EFFORT:-medium}"

TESTER_MODEL="${TESTER_MODEL:-claude-sonnet-5-5}"
TESTER_EFFORT="${TESTER_EFFORT:-medium}"

REVIEWER_MODEL="${REVIEWER_MODEL:-claude-opus-5-5}"
REVIEWER_EFFORT="${REVIEWER_EFFORT:-high}"
