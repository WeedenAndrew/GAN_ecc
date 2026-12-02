"""Andrew's approval for a language adapter: appends its hash to harness/adapters/approved-adapters.txt.

Plan: docs/plans/universal-language-adapter-2026-12-01.md, item 1 (Andrew 2026-12-01 10:49 PM).
The ledger is written only by approve-adapter.cmd (Andrew double-clicks, reads, presses Y), by
sign_adapter on gan-approvals (Claude Overseer, behind its manual permission prompt), or by Claude
in Andrew's main chat on his quoted approval. The harness only reads it (adapters.load).

    approve_adapter.py LANG                 show the hashed files and the hash; changes nothing
    approve_adapter.py LANG --sign SHA      sign, refused unless the hash is still SHA
"""
import datetime
from pathlib import Path
import sys

HARNESS = Path(__file__).resolve().parent.parent / "harness"
sys.path.insert(0, str(HARNESS))
import adapters  # noqa: E402


def ledger():
    return adapters.HERE / adapters.LEDGER


def show(language):
    root = adapters.HERE / language
    adapter, manifest = adapters._read(root)
    lines = [f"adapter {language}: {root}", f"status in adapter.toml: {manifest.get('status', '(none)')}",
             "hashed files:"]
    lines += [f"  {name}" for name, _ in adapters._hashed(adapter.root, adapter.commands)]
    sha = adapters.digest(root)
    lines.append(f"sha256: {sha}")
    existing = adapters.admission(language, sha, ledger())
    lines.append("already admitted: " + existing if existing else "not admitted at this hash")
    return sha, "\n".join(lines)


def sign_adapter(language, expected_sha, note):
    """Append one ledger line. Refuses a bad name, a hash mismatch or a note with double quotes."""
    import re
    if not isinstance(language, str) or not re.fullmatch(r"[a-z][a-z0-9_]*", language):
        return "REFUSED: bad adapter language"
    if not (adapters.HERE / language / "adapter.toml").is_file():
        return f"REFUSED: no adapter named {language}"
    note = " ".join(str(note or "").split())
    if not note or '"' in note:
        return "REFUSED: the approval note must be nonempty and without double quotes"
    try:
        sha = adapters.digest(adapters.HERE / language)
    except (ValueError, OSError) as exc:
        return f"REFUSED: adapter cannot be read: {exc}"
    if sha != str(expected_sha or "").strip().lower():
        return f"REFUSED: the adapter's hash is now {sha}, not {expected_sha}; show Andrew the current files and hash"
    existing = adapters.admission(language, sha, ledger())
    if existing:
        return "already signed: " + existing
    line = f"{sha}  {language}  {datetime.datetime.now():%Y-%m-%d %H:%M} ({note})"
    with open(ledger(), "a", encoding="utf-8", newline="\n") as f:
        f.write(line + "\n")
    return "signed: " + line


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    language = argv[0]
    if len(argv) == 1:
        try:
            print(show(language)[1])
        except (ValueError, OSError) as exc:
            print(f"REFUSED: {exc}")
            return 1
        return 0
    if len(argv) == 3 and argv[1] == "--sign":
        out = sign_adapter(language, argv[2], "Andrew approved with approve-adapter.cmd")
        print(out)
        return 1 if out.startswith("REFUSED") else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
