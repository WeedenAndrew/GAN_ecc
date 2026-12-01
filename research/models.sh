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
# 2026-11-26 2:01 AM, Andrew: "also apply the model changes to the codex side of the research run":
# planner and pass-a overview drop one tier, Astra -> 6.1 Sol (the middle tier, about 1/5 of Astra's
# token price; the GAN builder already runs it on this account). Pass b's overview stays Astra high.
# 2026-11-26 2:12 AM, Andrew: "reduce them back down to luna and establish the planner on astra".
# 2026-11-26 4:21 AM, Andrew: "yes establish sol on medium" (Astra was ~70% of a fresh run).
# 2026-11-30 10:51 AM, Andrew: "switch all applicable sol applications to 6.2 Sol": planner and
# overview move to gpt-6.2-sol on the newer CLI (research/runs/_tools/codex-cli-0.172.0); if that CLI
# is missing and CODEX_BIN was not given, they fall back to 6.1 Sol (the PATH CLI rejects 6.2).
PLANNER_CLI=codex    PLANNER_MODEL=gpt-6.2-sol        PLANNER_EFFORT=medium

# 2026-11-26 2:09 AM, Andrew: "remove the pin establish it as 6.1 sol high, and the workers as Terra
# medium or less": workers move Luna -> gpt-6.1-terra (the medium model, released 2026-10-26) at low.
WORKER_A_CLI=codex   WORKER_A_MODEL=gpt-6-luna        WORKER_A_EFFORT=low
# 2026-11-26 2:14 AM, Andrew: "remove the pin and reduce it down to a single model, and just change
# the single pass to a high model across the board": one overview model, 6.1 Sol on high. Pass b has
# no pins of its own any more: run.sh copies pass a's into WORKER_B_* and SYNTH_B_*, so a run is
# always one pass (the old 2026-11-16 Astra-high pass-b pin is gone). Pair tests keep test/pair-pins.sh.
SYNTH_A_CLI=codex    SYNTH_A_MODEL=gpt-6.2-sol        SYNTH_A_EFFORT=high
if [ -z "${CODEX_BIN:-}" ]; then
  _research_codex_62="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/runs/_tools/codex-cli-0.172.0/node_modules/@openai/codex-win32-x64/vendor/x86_64-pc-windows-msvc/bin/codex.exe"
  if [ -x "$_research_codex_62" ]; then CODEX_BIN="$_research_codex_62"
  else PLANNER_MODEL=gpt-6.1-sol; SYNTH_A_MODEL=gpt-6.1-sol; fi
  unset _research_codex_62
fi

# Pass b and the reader run only with --pair. While pass a and pass b share a CLI,
# run.sh ignores --pair and runs one pass (with a note): a pair needs two CLIs.
READER_CLI=claude    READER_MODEL=claude-opus-5-5     READER_EFFORT=high

# Most workers a brief may ask for. Extra worker sections are refused, not dropped.
# Pythons tried, in order, for a question with "tool: fetch" (the first that can
# import mcp_server_fetch is used). Andrew installed it with pip on 2026-11-18.
# Only interpreters already on the PC: "py -3.x" for a version that is not
# installed can make the Python install manager offer to download it.
FETCH_PYTHONS=("py" "$HOME/AppData/Local/Python/pythoncore-3.15-64/python.exe" "$HOME/AppData/Local/Programs/Python/Python312/python.exe" "$HOME/miniconda3/python.exe")
MAX_WORKERS=6   # /deep-research fold (2026-11-25): the planner asks for 3 to 6 workers
