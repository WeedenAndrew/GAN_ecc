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

# 2026-11-17, Andrew: "let switch to entire codex runs", keeping the planner
# (1 planner + 4 workers + 1 overview). Pass a is Codex, so a run makes no Claude
# call. The old Claude pass-a pins are kept in test/pair-pins.sh for the pair tests.
# 2026-11-18, Andrew: "reduce the model usage ... I'm not trying to burn through
# tokens": the planner and the overview drop from high to medium effort.
# 2026-11-18, Andrew: "apply both model changes": planner and overview move to
# gpt-6.2-astra (released 2026-11-17), BUT Codex refused it on 2026-11-18 13:38: "not supported when
# using Codex with a ChatGPT account" (not rolled out to this account yet); gpt-6.2-sol was refused
# the same way at 13:39. Back on gpt-6-astra until 6.2 reaches the account.
PLANNER_CLI=codex    PLANNER_MODEL=gpt-6-astra        PLANNER_EFFORT=medium

WORKER_A_CLI=codex   WORKER_A_MODEL=gpt-6-luna        WORKER_A_EFFORT=low
SYNTH_A_CLI=codex    SYNTH_A_MODEL=gpt-6-astra        SYNTH_A_EFFORT=medium

WORKER_B_CLI=codex   WORKER_B_MODEL=gpt-6-luna        WORKER_B_EFFORT=low
# 2026-11-16, Andrew: "change the codex overseer to be gpt 6 Astra on high" (pass b's synthesis).
# gpt-6-astra: OpenAI's model page lists efforts low to max; not on the deprecations page (read 2026-11-16).
SYNTH_B_CLI=codex    SYNTH_B_MODEL=gpt-6-astra        SYNTH_B_EFFORT=high

# Pass b and the reader run only with --pair. While pass a and pass b share a CLI,
# run.sh ignores --pair and runs one pass (with a note): a pair needs two CLIs.
READER_CLI=claude    READER_MODEL=claude-opus-5-5     READER_EFFORT=high

# Most workers a brief may ask for. Extra worker sections are refused, not dropped.
# Pythons tried, in order, for a question with "tool: fetch" (the first that can
# import mcp_server_fetch is used). Andrew installed it with pip on 2026-11-18.
# Only interpreters already on the PC: "py -3.x" for a version that is not
# installed can make the Python install manager offer to download it.
FETCH_PYTHONS=("py" "$HOME/AppData/Local/Python/pythoncore-3.15-64/python.exe" "$HOME/AppData/Local/Programs/Python/Python312/python.exe" "$HOME/miniconda3/python.exe")
MAX_WORKERS=4
