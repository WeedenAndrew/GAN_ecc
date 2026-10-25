"""Token-Ledger, the parts that need no agent: rows, parts, and the CLIs' JSON.

    python -m pytest harness/test_ledger.py -q
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ledger  # noqa: E402
import rounds  # noqa: E402

HOUSE = "House rules: standard library only."
SPEC = "# Feature: x\n\n## Contract\n\n- **Module:** `feature`\n"
WORDS = lambda s: len(s.split())          # a stand-in counter: these tests check the arithmetic, not a tokenizer


def test_round1_prompts_split_into_house_spec_and_other():
    p = rounds.build_prompt(HOUSE, SPEC)
    r = ledger.row(1, "builder", "build", p, HOUSE, SPEC, count=WORDS)
    assert r["chars"] == {"house": len(HOUSE), "spec": len(SPEC), "other": len(p) - len(HOUSE) - len(SPEC),
                          "total": len(p)}
    assert r["tokens"]["total"] == WORDS(p) and r["tokens"]["counter"] == "o200k_base"
    assert r["reported"] == "not reported"


def test_a_fix_prompt_counts_the_previous_code_as_its_own_part():
    prev = "def f():\n    return 1\n"
    fb = [{"name": "test_one", "type": "AssertionError", "message": "f returns two"}]
    p = rounds.fix_prompt(HOUSE, SPEC, 2, prev, fb, None)
    r = ledger.row(2, "builder", "fix", p, HOUSE, SPEC, prev.rstrip(), count=WORDS)
    assert r["chars"]["previous_code"] == len(prev.rstrip())
    assert sum(v for k, v in r["chars"].items() if k != "total") == r["chars"]["total"] == len(p)
    assert "test_one" not in json.dumps(r), "a row holds numbers, never prompt text"


def test_a_part_that_is_not_in_the_prompt_is_not_counted():
    r = ledger.row(1, "tester", "tests", "just this", HOUSE, SPEC, count=WORDS)
    assert set(r["chars"]) == {"other", "total"}


def test_no_counter_says_not_counted_instead_of_failing(monkeypatch):
    monkeypatch.setattr(ledger, "_counter", None)
    monkeypatch.setattr(ledger, "_counter_error", "ModuleNotFoundError: No module named 'tiktoken'")
    r = ledger.row(1, "tester", "tests", rounds.tests_prompt(HOUSE, SPEC), HOUSE, SPEC)
    assert r["tokens"].startswith("not counted: ModuleNotFoundError"), r["tokens"]
    assert r["chars"]["total"] > 0


def test_claude_json_is_unwrapped_to_its_result_and_usage():
    out = json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "def test_x():\n    pass\n",
                      "usage": {"input_tokens": 12, "cache_read_input_tokens": 3, "output_tokens": 40,
                                "server_tool_use": {"web_search_requests": 0}}, "total_cost_usd": 0.01})
    text, usage = ledger.unwrap(out)
    assert text == "def test_x():\n    pass\n"
    assert usage == {"input_tokens": 12, "cache_read_input_tokens": 3, "output_tokens": 40, "total_cost_usd": 0.01}


def test_codex_jsonl_is_unwrapped_to_the_last_message_and_summed_usage():
    events = [{"type": "thread.started", "thread_id": "t"},
              {"type": "turn.completed", "usage": {"input_tokens": 100, "cached_input_tokens": 50, "output_tokens": 5}},
              {"type": "item.completed", "item": {"id": "a", "type": "agent_message", "text": "draft"}},
              {"type": "item.completed", "item": {"id": "b", "type": "agent_message", "text": "def f():\n    return 2\n"}},
              {"type": "turn.completed", "usage": {"input_tokens": 10, "cached_input_tokens": 0, "output_tokens": 20}}]
    text, usage = ledger.unwrap("\n".join(json.dumps(e) for e in events) + "\n")
    assert text == "def f():\n    return 2\n"
    assert usage == {"input_tokens": 110, "cached_input_tokens": 50, "output_tokens": 25}


def test_plain_output_is_returned_unchanged_with_no_usage():
    for out in ("def f():\n    return 1\n", "{not json", '{"a": 1}\n'):
        assert ledger.unwrap(out) == (out, None)


def test_codex_json_commands_are_listed_as_builder_actions():
    lines = [json.dumps({"type": "item.started", "item": {"type": "command_execution", "command": "echo hi"}}),
             json.dumps({"type": "item.completed", "item": {"type": "command_execution", "command": "echo hi"}}),
             json.dumps({"type": "item.completed", "item": {"type": "web_search", "query": "pytest"}}),
             json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": "x"}})]
    assert ledger.codex_json_actions("\n".join(lines)) == ["exec: echo hi", "web search: pytest"]


def test_the_table_totals_by_role_and_part():
    rows = [ledger.row(1, "tester", "tests", rounds.tests_prompt(HOUSE, SPEC), HOUSE, SPEC, count=WORDS),
            ledger.row(1, "builder", "build", rounds.build_prompt(HOUSE, SPEC), HOUSE, SPEC, count=WORDS,
                       reported={"input_tokens": 999, "output_tokens": 9})]
    t = ledger.table(rows)
    assert "999" in t and f"tester: house {WORDS(HOUSE)}, spec {WORDS(SPEC)}" in t, t


# Recorded on Andrew's machine, 2026-10-25: claude 2.1.309, `claude -p --output-format json`.
CLAUDE_SAMPLE = ('{"duration_api_ms":1698,"stop_reason":"end_turn","session_id":"4ae96a48-7937-46e0-a039-c4587c95e90d",'
    '"total_cost_usd":0.06636210000000001,"usage":{"input_tokens":2,"cache_creation_input_tokens":16226,'
    '"cache_read_input_tokens":14141,"output_tokens":4,"output_tokens_details":{"thinking_tokens":0},'
    '"server_tool_use":{"web_search_requests":0,"web_fetch_requests":0},"service_tier":"standard",'
    '"cache_creation":{"ephemeral_1h_input_tokens":16226,"ephemeral_5m_input_tokens":0},"inference_geo":"global",'
    '"iterations":[{"input_tokens":2,"output_tokens":4,"cache_read_input_tokens":14141,'
    '"cache_creation_input_tokens":16226,"cache_creation":{"ephemeral_5m_input_tokens":0,'
    '"ephemeral_1h_input_tokens":16226},"type":"message"}],"speed":"standard","fallback_credit":null},'
    '"modelUsage":{"claude-sonnet-5-5":{"inputTokens":2,"outputTokens":4,"cacheReadInputTokens":14141,'
    '"cacheCreationInputTokens":16226}},"permission_denials":[],"terminal_reason":"completed","is_error":false,'
    '"num_turns":1,"subtype":"success","api_error_status":null,"result":"ok","type":"result","duration_ms":4658}')

# Recorded the same day: codex-cli 0.153.4, `codex exec --json`, a run the account refused.
CODEX_FAILED_SAMPLE = "\n".join([
    '{"type":"thread.started","thread_id":"01a17300-d4de-7cd0-ba63-6a110c787f19"}',
    '{"type":"item.completed","item":{"id":"item_0","type":"error","message":"Model metadata for `gpt-6.1-sol` not found."}}',
    '{"type":"turn.started"}',
    '{"type":"error","message":"model_not_found"}',
    '{"type":"turn.failed","error":{"message":"model_not_found"}}'])


def test_the_real_claude_sample_gives_its_text_and_flat_usage():
    text, usage = ledger.unwrap(CLAUDE_SAMPLE + "\n")
    assert text == "ok"
    assert usage == {"input_tokens": 2, "cache_creation_input_tokens": 16226, "cache_read_input_tokens": 14141,
                     "output_tokens": 4, "total_cost_usd": 0.06636210000000001}


def test_a_failed_codex_run_gives_no_code_rather_than_its_json():
    assert ledger.unwrap(CODEX_FAILED_SAMPLE) == ("", None)
    assert ledger.codex_json_actions(CODEX_FAILED_SAMPLE) == []


def test_agent_input_adds_claudes_cache_fields_but_not_codexs():
    _, claude = ledger.unwrap(CLAUDE_SAMPLE)
    assert ledger.agent_input(claude) == (2 + 16226 + 14141, 16226 + 14141)
    assert ledger.agent_input({"input_tokens": 24763, "cached_input_tokens": 24448, "output_tokens": 122}) == (24763, 24448)
    assert ledger.agent_input({}) == (None, None)
    row = ledger.row(1, "tester", "tests", "x", HOUSE, SPEC, count=WORDS, reported=claude)
    assert "30369" in ledger.table([row])


# Recorded on Andrew's machine, 2026-10-25: codex-cli 0.164.0 (npm's copy, as rounds.sh uses),
# `codex exec --json`, asked to answer "ok" and then run `echo hi`.
CODEX_SAMPLE = "\n".join([
    '{"type":"thread.started","thread_id":"01a1730c-0b05-7bc0-a8dd-13d136ea6649"}',
    '{"type":"turn.started"}',
    '{"type":"item.completed","item":{"id":"item_0","type":"agent_message","text":"ok\\n"}}',
    '{"type":"item.started","item":{"id":"item_1","type":"command_execution","command":"\\"C:\\\\\\\\Program Files\\\\\\\\PowerShell\\\\\\\\7\\\\\\\\pwsh.exe\\" -Command \'echo hi\'","aggregated_output":"","exit_code":null,"status":"in_progress"}}',
    '{"type":"item.completed","item":{"id":"item_1","type":"command_execution","command":"\\"C:\\\\\\\\Program Files\\\\\\\\PowerShell\\\\\\\\7\\\\\\\\pwsh.exe\\" -Command \'echo hi\'","aggregated_output":"hi\\r\\n","exit_code":0,"status":"completed"}}',
    '{"type":"item.completed","item":{"id":"item_2","type":"agent_message","text":"ok"}}',
    '{"type":"turn.completed","usage":{"input_tokens":35711,"cached_input_tokens":31104,"cache_write_input_tokens":0,"output_tokens":41,"reasoning_output_tokens":0}}'])


def test_the_real_codex_sample_gives_its_last_message_usage_and_the_command():
    text, usage = ledger.unwrap(CODEX_SAMPLE + "\n")
    assert text == "ok"
    assert usage == {"input_tokens": 35711, "cached_input_tokens": 31104, "cache_write_input_tokens": 0,
                     "output_tokens": 41, "reasoning_output_tokens": 0}
    assert ledger.agent_input(usage) == (35711, 31104)
    acts = ledger.codex_json_actions(CODEX_SAMPLE)
    assert len(acts) == 1 and acts[0].startswith("exec: ") and "echo hi" in acts[0], acts
