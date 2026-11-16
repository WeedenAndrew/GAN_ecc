# research/models.sh — the ONE pins file for research/run.sh (DoD box 3).
# Sourced by run.sh and by the stub suite. No env overrides, on purpose:
# what runs is what is written here.
#
#   strongest tier : planner (tool brief), synthesis, reader
#   cheapest tier  : workers (read, search, extract, compute)
#
# Pass a always runs. Pass b runs only with --pair, on the other CLI, from the
# same brief. The reader is a fresh session that wrote neither map.
# CLI is "claude" or "codex". Efforts: low | medium | high.

PLANNER_CLI=claude   PLANNER_MODEL=claude-opus-5-5    PLANNER_EFFORT=high

WORKER_A_CLI=claude  WORKER_A_MODEL=claude-haiku-5-5  WORKER_A_EFFORT=low
SYNTH_A_CLI=claude   SYNTH_A_MODEL=claude-opus-5-5    SYNTH_A_EFFORT=high

WORKER_B_CLI=codex   WORKER_B_MODEL=gpt-6-luna        WORKER_B_EFFORT=low
# 2026-11-16, Andrew: "change the codex overseer to be gpt 6 Astra on high" (pass b's synthesis).
# gpt-6-astra: OpenAI's model page lists efforts low to max; not on the deprecations page (read 2026-11-16).
SYNTH_B_CLI=codex    SYNTH_B_MODEL=gpt-6-astra        SYNTH_B_EFFORT=high

READER_CLI=claude    READER_MODEL=claude-opus-5-5     READER_EFFORT=high

# Most workers a brief may ask for. Extra worker sections are refused, not dropped.
MAX_WORKERS=4
