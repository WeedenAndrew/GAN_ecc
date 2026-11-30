# Comparison: arm 2 and table run

All values below are read from each run copy rounds.json, ledger.txt or preflight.json.

| Metric | Arm 2: in-loop scanners | Table run |
|---|---|---|
| Verdict | PASS | PASS |
| Rounds to clean verdict | 1 | 1 |
| Tests passed / total | 379 / 379 | 395 / 395 |
| tester prompt tokens (house / spec / other / total) | house 169, spec 1381, other 36, total 1586 | house 169, spec 1381, other 36, total 1586 |
| tester agent input (all) | 7379 | 7379 |
| tester of it cached | 7377 | 7377 |
| tester agent output | 4540 | 5641 |
| builder prompt tokens (house / spec / other / total) | house 169, spec 1381, other 730, total 2280 | house 169, spec 1381, other 34, total 1584 |
| builder agent input (all) | 11110 | 10408 |
| builder of it cached | 4864 | 4864 |
| builder agent output | 445 | 384 |
| reviewer prompt tokens (house / spec / other / total) | other 557, total 557 | other 557, total 557 |
| reviewer agent input (all) | 22123 | 22123 |
| reviewer of it cached | 22121 | 22121 |
| reviewer agent output | 611 | 616 |
| tester tools: skills | [] | [] |
| tester tools: MCP servers | [] | [] |
| tester tools: note size (chars) | 0 | 0 |
| builder tools: skills | find-skills | [] |
| builder tools: MCP servers | [] | [] |
| builder tools: note size (chars) | 2915 | 0 |
| reviewer tools: skills | not listed | not listed |
| reviewer tools: MCP servers | not listed | not listed |
| reviewer tools: note size (chars) | not listed | not listed |
| Tools source | not stated in preflight.json | tools.json |
