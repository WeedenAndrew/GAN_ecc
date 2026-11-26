"""claude_usage.py JSON_PATH ANSWER_PATH — split `claude -p --output-format json` into the answer
and one usage line for run.log, in the same keys codex_usage gives ("in" counts cached input too).

Prints e.g. `in=81234 cached=60000 out=512 searches=1 pages=0 finds=0 mcp=0 cost=0.0123`, or
nothing when the output is not JSON (a stub agent, an older CLI): then the text is the answer as is.
"""
import json
import sys
from pathlib import Path

raw = Path(sys.argv[1]).read_text(encoding="utf-8", errors="replace")
answer = Path(sys.argv[2])
try:
    data = json.loads(raw.strip().splitlines()[-1] if raw.strip() else "")
except (ValueError, IndexError):
    data = None
if not isinstance(data, dict) or "result" not in data:
    answer.write_text(raw, encoding="utf-8")
    sys.exit(0)
answer.write_text(str(data.get("result") or ""), encoding="utf-8")
u = data.get("usage") or {}
inp = int(u.get("input_tokens") or 0)
read = int(u.get("cache_read_input_tokens") or 0)
made = int(u.get("cache_creation_input_tokens") or 0)
server = u.get("server_tool_use") or {}
print(f"in={inp + read + made} cached={read} out={int(u.get('output_tokens') or 0)} "
      f"searches={int(server.get('web_search_requests') or 0)} pages={int(server.get('web_fetch_requests') or 0)} "
      f"finds=0 mcp=0 cost={float(data.get('total_cost_usd') or 0):.4f}")
if data.get("is_error"):
    sys.exit(1)
