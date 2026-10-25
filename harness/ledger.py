"""ledger.py — where the prompt tokens go (Token-Ledger).

One row per agent call, numbers only, never prompt text:

    {"round": 2, "role": "builder", "call": "fix",
     "chars":  {"house": 717, "spec": 8464, "previous_code": 6120, "other": 610, "total": 15911},
     "tokens": {"house": 160, "spec": 2104, "previous_code": 1730, "other": 140, "total": 4130,
                "counter": "o200k_base"},
     "reported": {"input_tokens": ..., "output_tokens": ..., ...} | "not reported"}

`chars` and `tokens` describe the prompt GAN_ecc builds (rounds.py). The parts
are the house rules, the spec, the previous code (a builder's fix round only)
and "other": the instructions and the round's feedback, i.e. whatever is left.
`tokens` is counted locally with OpenAI's o200k_base tokenizer (tiktoken), the
family the builder's model uses. Claude's tokenizer is not available locally,
so for the tester these are an estimate; per part, they do not add up exactly
to `total`, which is counted on the whole prompt.

`reported` is what the agent's own CLI says it used. Those numbers include
each CLI's own system prompt and tools, which the prompt above never shows.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

COUNTER_NAME = "o200k_base"
_counter = None
_counter_error = ""


def counter():
    """The local token counter, or None (and why) when tiktoken or its
    vocabulary cannot be loaded. Never raises: a run is not stopped because
    a measurement is missing; the row says "not counted" instead."""
    global _counter, _counter_error
    if _counter is None and not _counter_error:
        # tiktoken downloads its vocabulary once and caches it; by default under
        # the system temp folder, which the drills replace per case. A fixed,
        # gitignored folder in the harness keeps it to one download per machine.
        os.environ.setdefault("TIKTOKEN_CACHE_DIR", str(Path(__file__).resolve().parent / ".tiktoken-cache"))
        try:
            import tiktoken
            enc = tiktoken.get_encoding(COUNTER_NAME)
            _counter = lambda s: len(enc.encode(s, disallowed_special=()))
        except Exception as exc:  # noqa: BLE001 - no tiktoken, or its vocabulary not reachable
            _counter_error = f"{type(exc).__name__}: {str(exc)[:200]}"
    return _counter


def split(prompt: str, house: str, spec: str, previous_code: str = "") -> dict[str, str]:
    """The prompt's parts. A part is counted only if it really is in the prompt."""
    parts = {}
    rest = prompt
    for name, text in (("house", house), ("spec", spec), ("previous_code", previous_code)):
        if text and text in rest:
            parts[name] = text
            rest = rest.replace(text, "", 1)
    parts["other"] = rest
    return parts


def row(rnd: int, role: str, call: str, prompt: str, house: str, spec: str, previous_code: str = "",
        reported: dict | None = None, count=None) -> dict:
    parts = split(prompt, house, spec, previous_code)
    chars = {k: len(v) for k, v in parts.items()}
    chars["total"] = len(prompt)
    count = count if count is not None else counter()
    if count is None:
        tokens = f"not counted: {_counter_error or 'no counter'}"
    else:
        tokens = {k: count(v) for k, v in parts.items()}
        tokens["total"] = count(prompt)
        tokens["counter"] = COUNTER_NAME
    return {"round": rnd, "role": role, "call": call, "chars": chars, "tokens": tokens,
            "reported": reported if reported else "not reported"}


# --- what the agents' own CLIs report ---------------------------------------------------------

def _ints(d: dict) -> dict:
    """Only the numbers: usage objects can carry nested detail; keep flat counts."""
    return {k: v for k, v in d.items() if isinstance(v, int) and not isinstance(v, bool)}


def unwrap(stdout: str) -> tuple[str, dict | None]:
    """An agent's stdout -> (its text, its own usage report or None).

    - `claude -p --output-format json`: one JSON object; the text is `result`,
      the usage is `usage` (and `total_cost_usd` when present).
    - `codex exec --json`: JSON lines; the text is the last `agent_message`
      item, the usage is the sum of every `turn.completed` event's `usage`.
    - anything else (plain text, a stub agent): returned as it is, no usage.
    """
    s = stdout.strip()
    try:
        obj = json.loads(s) if s.startswith("{") else None
    except ValueError:
        obj = None
    if isinstance(obj, dict) and obj.get("type") == "result" and "result" in obj:
        usage = _ints(obj.get("usage") or {})
        if isinstance(obj.get("total_cost_usd"), (int, float)):
            usage["total_cost_usd"] = obj["total_cost_usd"]
        return str(obj.get("result") or ""), usage or None
    events = []
    for line in s.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            events.append(json.loads(line))
        except ValueError:
            continue
    events = [e for e in events if isinstance(e, dict)]
    if any(str(e.get("type", "")).startswith(("thread.", "turn.", "item.")) for e in events):
        text, usage = None, {}
        for e in events:
            item = e.get("item") or {}
            if e.get("type") == "item.completed" and item.get("type") in ("agent_message", "assistant_message"):
                text = item.get("text", "")
            if e.get("type") == "turn.completed":
                for k, v in _ints(e.get("usage") or {}).items():
                    usage[k] = usage.get(k, 0) + v
        # A Codex run that failed (`turn.failed`, an `error` event) has no message:
        # its JSON is not code, so the loop gets nothing rather than the JSON.
        return (text or ""), usage or None
    return stdout, None


def codex_json_actions(stdout: str) -> list[str]:
    """Commands, web searches, MCP calls and patches in `codex exec --json`
    output, as ratchet.codex_actions finds them in the human output."""
    out = []
    for line in stdout.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if not isinstance(e, dict) or e.get("type") != "item.completed":
            continue
        item = e.get("item") or {}
        kind = item.get("type")
        if kind == "command_execution":
            out.append("exec: " + str(item.get("command", ""))[:300])
        elif kind == "web_search":
            out.append("web search: " + str(item.get("query", ""))[:300])
        elif kind == "mcp_tool_call":
            out.append("mcp: " + str(item.get("tool", ""))[:300])
        elif kind == "file_change":
            out.append("apply patch")
    return out


def agent_input(rep: dict) -> tuple[int | None, int | None]:
    """(all input tokens the agent's model read, of which cached).
    Claude reports the uncached part as `input_tokens` and the rest in two
    cache fields; Codex's `input_tokens` already includes `cached_input_tokens`."""
    if "input_tokens" not in rep:
        return None, None
    if "cache_read_input_tokens" in rep or "cache_creation_input_tokens" in rep:
        cached = rep.get("cache_read_input_tokens", 0) + rep.get("cache_creation_input_tokens", 0)
        return rep["input_tokens"] + cached, cached
    return rep["input_tokens"], rep.get("cached_input_tokens", 0)


def table(rows: list[dict]) -> str:
    """A plain-text summary: tokens by agent call, then totals by role and by part."""
    lines = ["round  role     call        our prompt chars  our prompt tokens  agent input (all)  of it cached  agent output"]
    tot: dict = {}
    for r in rows:
        tk = r["tokens"]["total"] if isinstance(r["tokens"], dict) else "-"
        rep = r["reported"] if isinstance(r["reported"], dict) else {}
        rin, cached = agent_input(rep)
        rout = rep.get("output_tokens", "-")
        lines.append(f"{r['round']:>5}  {r['role']:<7}  {r['call']:<10}  {r['chars']['total']:>16}  "
                     f"{tk!s:>17}  {('-' if rin is None else rin)!s:>17}  {('-' if cached is None else cached)!s:>12}  "
                     f"{rout!s:>12}")
        if isinstance(r["tokens"], dict):
            for k, v in r["tokens"].items():
                if k != "counter":
                    tot.setdefault(r["role"], {}).setdefault(k, 0)
                    tot[r["role"]][k] += v
    for role, parts in tot.items():
        lines.append(f"{role}: " + ", ".join(f"{k} {v}" for k, v in parts.items()))
    return "\n".join(lines)
