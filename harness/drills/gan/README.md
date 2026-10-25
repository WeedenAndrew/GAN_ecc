# The gan.sh drill (Steward-Installed box 4)

`test_gan.py` builds a small target codebase in a temporary folder, with:
- a pinned package to move (`cryptography==46.0.7`, out of support);
- a deprecated call in its own code (`datetime.datetime.utcnow()` in `clock.py`);
- its own tests.

It makes the plan with `--scan`, then writes one spec against it (wordcount,
with `## Target` and `## Steward`). ONE run must come out as ONE branch
holding the pin move, the fixed `clock.py` and the spec's module, with the
gate passed and `main` untouched.

`agents/` holds the stub agents: `tester_1.py` and `builder_1.py` for the
spec, and `fix_clock.py` for the fix round.
