"""A pytest plugin: record every deprecation-type warning a test run raises.

Loaded by steward/warnscan.py through PYTEST_ADDOPTS ("-p steward_warnings
-W always"), so a codebase's own test command runs unchanged. It writes one
JSON line per warning to $STEWARD_WARN_LOG. It never changes a test's result.

Deprecation-type means: DeprecationWarning, PendingDeprecationWarning,
FutureWarning, or any warning class (or base class) whose name contains
"Deprecat" or "RemovedIn". That last rule is what catches cryptography's
CryptographyDeprecationWarning, a UserWarning subclass, and pytest's
PytestRemovedInXWarning.

Who owns it is worked out here, in the test's own environment (its venv):
  - a file inside site-packages belongs to the installed distribution whose
    RECORD lists that file. Not the top-level folder's name: `google/`
    holds both protobuf and googleapis-common-protos (found 2026-10-25,
    when protobuf's warning was pinned on googleapis-common-protos);
  - a warning raised from Python's import machinery ("<frozen importlib...>")
    has no file of its own, so the module its message names is looked up
    instead (e.g. "Type google._upb._message.X ..." -> protobuf).
"""
import json
import os
import re

_NAME = re.compile(r"Deprecat|RemovedIn")
_BUILTIN = (DeprecationWarning, PendingDeprecationWarning, FutureWarning)
_OWNERS = None


def is_deprecation(category) -> bool:
    try:
        mro = category.__mro__
    except AttributeError:
        return False
    return issubclass(category, _BUILTIN) or any(_NAME.search(c.__name__) for c in mro)


def _norm(p: str) -> str:
    return os.path.normcase(os.path.abspath(p))


def owners() -> dict:
    """file path -> distribution name, from every installed distribution's
    file list (its RECORD). Built once per test process, on the first warning."""
    global _OWNERS
    if _OWNERS is None:
        from importlib.metadata import distributions
        out = {}
        for d in distributions():
            name = (d.metadata["Name"] or "").lower()
            for f in d.files or []:
                out[_norm(str(d.locate_file(f)))] = name
        _OWNERS = out
    return _OWNERS


def owner_of(path: str, table=None):
    """The distribution that installed `path`, else the site-packages folder name, else None."""
    t = owners() if table is None else table
    hit = t.get(_norm(path))
    if hit:
        return hit
    parts = re.split(r"[\\/]", path)
    for marker in ("site-packages", "dist-packages"):
        if marker in parts and parts.index(marker) + 1 < len(parts):
            return re.sub(r"\.py$", "", parts[parts.index(marker) + 1]).lower()
    return None


def named_module_file(message: str):
    """For a warning with no real file: the file of the module its message names."""
    import importlib.util
    for dotted in re.findall(r"\b[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+", message):
        parts = dotted.split(".")
        for n in range(len(parts), 0, -1):
            try:
                spec = importlib.util.find_spec(".".join(parts[:n]))
            except (ImportError, ValueError, AttributeError):
                spec = None
            if spec and spec.origin and os.path.isfile(spec.origin):
                return spec.origin
    return None


def pytest_warning_recorded(warning_message, when, nodeid, location):
    log = os.environ.get("STEWARD_WARN_LOG")
    if not log or not is_deprecation(warning_message.category):
        return
    filename = str(warning_message.filename)
    message = str(warning_message.message)
    real = os.path.isfile(filename)
    via = "file"
    target = filename if real else named_module_file(message)
    if not real:
        via = "named in the message" if target else "no file"
    dist = owner_of(target) if target else None
    rec = {"category": warning_message.category.__name__,
           "bases": [c.__name__ for c in warning_message.category.__mro__[1:4]],
           "message": message[:500], "filename": filename, "lineno": warning_message.lineno,
           "real_file": real, "owner_file": target, "via": via,
           "when": when, "nodeid": nodeid, "dist": dist}
    with open(log, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
