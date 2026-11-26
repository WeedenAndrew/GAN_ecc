"""Check a claude preflight run (stream-json) reached the research cache.

Usage: claude_preflight.py STREAM.jsonl TOOL [TOOL...]
Prints one line: 'ok ...' or 'fail <reason> ...'; exits 0 only when ok.
ok means: the research_cache server reported 'connected' at init, every named
tool was in the tool list, and the prior_findings call came back without error.
"""
import json, sys


def main(path, want):
    init, called, errored, cost, tin = None, False, None, 0.0, 0
    uses = {}
    for line in open(path, encoding='utf-8', errors='replace'):
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get('type') == 'system' and ev.get('subtype') == 'init':
            init = ev
        msg = ev.get('message') or {}
        for part in msg.get('content') or [] if isinstance(msg.get('content'), list) else []:
            if part.get('type') == 'tool_use' and str(part.get('name', '')).endswith('prior_findings'):
                uses[part.get('id')] = True
            if part.get('type') == 'tool_result' and part.get('tool_use_id') in uses:
                called = True
                if part.get('is_error'):
                    errored = str(part.get('content'))[:160]
        if ev.get('type') == 'result':
            cost = ev.get('total_cost_usd') or 0.0
            u = ev.get('usage') or {}
            tin = sum(u.get(k) or 0 for k in ('input_tokens', 'cache_read_input_tokens', 'cache_creation_input_tokens'))
    if init is None:
        return 'fail no init event (not stream-json, or claude did not start)', 1
    tools = init.get('tools') or []
    servers = {s.get('name'): s.get('status') for s in init.get('mcp_servers') or []}
    tail = f"server={servers.get('research_cache', 'absent')} tools={len(tools)} in={tin} cost={cost:.4f}"
    missing = [t for t in want if t not in tools]
    if servers.get('research_cache') != 'connected':
        return f'fail research_cache not connected {tail}', 1
    if missing:
        return f"fail missing {','.join(missing)} {tail}", 1
    if not called:
        return f'fail prior_findings never called {tail}', 1
    if errored:
        return f'fail prior_findings errored: {errored} {tail}', 1
    return f'ok {tail}', 0


if __name__ == '__main__':
    text, rc = main(sys.argv[1], sys.argv[2:])
    print(text)
    sys.exit(rc)
