"""A pytest plugin: record every deprecation-type warning a test run raises.

Loaded by steward/warnscan.py through PYTEST_ADDOPTS ("-p steward_warnings
-W always"), so a codebase's own test command runs unchanged. It writes one
JSON line per warning to $STEWARD_WARN_LOG. It never changes a test's result.

Deprecation-type means: DeprecationWarning, PendingDeprecationWarning,
FutureWarning, or any warning class (or base class) whose name contains
"Deprecat" or "RemovedIn". That last rule is what catches cryptography's
CryptographyDeprecationWarning, a UserWarning subclass, and pytest's
PytestRemovedInXWarning.
"""
import json
import os
import re

_NAME = re.compile(r"Deprecat|RemovedIn")
_BUILTIN = (DeprecationWarning, PendingDeprecationWarning, FutureWarning)


def is_deprecation(category) -> bool:
    try:
        mro = category.__mro__
    except AttributeError:
        return False
    return issubclass(category, _BUILTIN) or any(_NAME.search(c.__name__) for c in mro)


def _dist(filename: str):
    """The installed distribution that owns a file in site-packages, read in
    the test's own environment (its venv), or None."""
    parts = re.split(r"[\\/]", filename)
    for marker in ("site-packages", "dist-packages"):
        if marker in parts and parts.index(marker) + 1 < len(parts):
            top = re.sub(r"\.py$", "", parts[parts.index(marker) + 1])
            try:
                from importlib.metadata import packages_distributions
                d = packages_distributions().get(top)
                return (d[0] if d else top).lower()
            except Exception:
                return top.lower()
    return None


def pytest_warning_recorded(warning_message, when, nodeid, location):
    log = os.environ.get("STEWARD_WARN_LOG")
    if not log or not is_deprecation(warning_message.category):
        return
    rec = {"category": warning_message.category.__name__,
           "bases": [c.__name__ for c in warning_message.category.__mro__[1:4]],
           "message": str(warning_message.message)[:500],
           "filename": str(warning_message.filename), "lineno": warning_message.lineno,
           "when": when, "nodeid": nodeid, "dist": _dist(str(warning_message.filename))}
    with open(log, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
