"""Build and cache the pin map for harness specs."""
import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SPECS = ROOT / "harness" / "specs"
NAMESPACE = "gan-pins"
FILES = ("spec.md", "intake.md", "tools.json")


def spec_folder(spec):
    """Accept only one existing source folder, never an arbitrary reader path."""
    if not isinstance(spec, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,80}", spec):
        raise ValueError("spec must be a harness/specs folder name")
    folder = SPECS / spec
    if not folder.is_dir() or folder.resolve().parent != SPECS.resolve():
        raise ValueError("spec folder is missing or outside harness/specs")
    return folder


def entry(folder):
    folder = spec_folder(folder)
    name = folder.name
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], check=True,
                          capture_output=True, text=True).stdout.strip()
    result = {"at": datetime.now(timezone.utc).isoformat(), "head": head, "files": {}}
    for filename in FILES:
        path = folder / filename
        if not path.is_file():
            result["files"][filename] = {"status": "absent"}
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        rel = path.relative_to(ROOT).as_posix()
        tracked = subprocess.run(["git", "-C", str(ROOT), "ls-files", "--error-unmatch", "--", rel],
                                 capture_output=True, text=True).returncode == 0
        at_head = subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", f"HEAD:{rel}"],
                                 capture_output=True).returncode == 0
        if not tracked and not at_head:
            status = "untracked"
        else:
            diff = subprocess.run(["git", "-C", str(ROOT), "diff", "--quiet", "HEAD", "--", rel],
                                  capture_output=True)
            if diff.returncode not in (0, 1):
                raise RuntimeError("git diff could not determine pin status")
            status = "committed at HEAD unchanged" if diff.returncode == 0 else "changed since HEAD"
        result["files"][filename] = {"sha256": digest, "status": status}
    return name, result


def refresh(folder):
    sys.path.insert(0, str(ROOT.parent / "custom_Database" / "tools"))
    import cache_helper
    name, value = entry(folder)
    cache_helper.put(NAMESPACE, name, value)
    return name, value


def refresh_all():
    errors = []
    for folder in sorted(p for p in SPECS.iterdir() if p.is_dir()):
        try:
            refresh(folder.name)
        except Exception as error:
            errors.append(f"{folder.name}: {error}")
    if errors:
        raise RuntimeError("; ".join(errors))


def main():
    try:
        if sys.argv[1:] == ["--all"]:
            refresh_all()
        else:
            refresh(sys.argv[1])
    except Exception as error:
        # One diagnostic line, no check failure (including cache HTTP failures).
        reason = " ".join(str(error).split())
        print(f"WARNING: gan-pins refresh failed ({type(error).__name__}: {reason})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
