"""Shared by the stubs: the n-th value of a comma list in an env var, counted per name in STUB_RECORD."""
import os
from pathlib import Path


def nth(name: str, env: str, default: str) -> str:
    rec = Path(os.environ.get("STUB_RECORD", "."))
    counter = rec / f"{name}.count"
    n = int(counter.read_text()) if counter.exists() else 0
    counter.write_text(str(n + 1))
    seq = [x.strip() for x in os.environ.get(env, "").split(",") if x.strip()]
    if not seq:
        return default
    return seq[n] if n < len(seq) else seq[-1]
