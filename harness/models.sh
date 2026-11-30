# models.sh — which model fills each role. Sourced by run.sh.
#
# Roles bind to positions, not to models (28-Gated-Loop-Engineering rule 5):
# changing a model is one line here, or one environment variable at run time,
#   TESTER_MODEL=claude-opus-5-5 bash run.sh specs/<name>
#
# Builder: GPT-6.2 Sol on the verified local Codex CLI. GPT-6.1 Sol
# remains the portable fallback. Explicit pins still support matched comparisons.
# Tester and independent second reading: Sonnet 5.5.
# Reviewer: Opus 5.5, after the verdict, for proposals only.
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

_gan_requested_builder="${BUILDER_MODEL:-}"
BUILDER_MODEL="${BUILDER_MODEL:-gpt-6.2-sol}"
if [[ "$BUILDER_MODEL" == gpt-6.2-* && -z "${CODEX_BIN:-}" ]]; then
  _gan_models_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  _gan_codex="${_gan_models_dir%/*}/research/runs/_tools/codex-cli-0.172.0/node_modules/@openai/codex-win32-x64/vendor/x86_64-pc-windows-msvc/bin/codex.exe"
  if [[ -x "$_gan_codex" && "$_gan_codex" != *[[:space:]]* ]]; then
    CODEX_BIN="$_gan_codex"
  elif [[ -z "$_gan_requested_builder" && "$BUILDER_MODEL" == gpt-6.2-sol ]]; then
    # The old CLI can reject 6.2. Preserve explicit model and CLI overrides.
    BUILDER_MODEL=gpt-6.1-sol
  fi
  unset _gan_models_dir _gan_codex
fi
unset _gan_requested_builder
BUILDER_EFFORT="${BUILDER_EFFORT:-medium}"

TESTER_MODEL="${TESTER_MODEL:-claude-sonnet-5-5}"
TESTER_EFFORT="${TESTER_EFFORT:-medium}"

REVIEWER_MODEL="${REVIEWER_MODEL:-claude-opus-5-5}"
# 2026-11-30 10:44 AM, Andrew: "replace the reviewer effort to auto not high always": auto passes no
# --effort, so Claude Code picks the effort for each review itself.
REVIEWER_EFFORT="${REVIEWER_EFFORT:-auto}"
