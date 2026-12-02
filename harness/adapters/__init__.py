"""Load a language's JSON command contract without importing its implementation.

Admission (2026-12-01): a real run loads an adapter only when its hash, sha256 over
adapter.toml and every file its commands run, is listed for that language in
approved-adapters.txt. That ledger is written only by watcher/approve-adapter.cmd,
gan-approvals sign_adapter, or Claude in Andrew's main chat on his quoted approval;
this module only reads it. probe.py reads candidates through _read, never load().
"""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tomllib

HERE = Path(__file__).resolve().parent
REQUIRED = frozenset({"detect", "setup", "slice", "seams", "test", "compile",
                      "check", "literals", "mutants", "dead"})
# Version-1 compatible additions: an adapter may expose any of these; detect
# reports which ones through the "jobs" field (README, "Optional jobs").
OPTIONAL = frozenset({"packages", "assets", "migrate"})
LEDGER = "approved-adapters.txt"
# Evidence and fixtures sit beside an adapter but are never run by its commands.
NOT_RUN = frozenset({"probe.json", "probe-runs", "research-question.md", "research-map.md",
                     "__pycache__"})


@dataclass(frozen=True)
class Adapter:
    root: Path
    commands: dict

    def call(self, job, **request):
        if job not in self.commands:
            raise ValueError(f"adapter has no command: {job}")
        # The command runs elsewhere; relative paths belong to its caller.
        for field in ("project", "report"):
            if field in request:
                request[field] = str(Path(request[field]).resolve())
        args = [arg.replace("{python}", sys.executable).replace("{adapter}", str(self.root))
                for arg in self.commands[job]]
        result = subprocess.run(args, cwd=self.root, input=json.dumps(request),
                                capture_output=True, text=True, encoding="utf-8",
                                errors="replace", timeout=1200)
        try:
            response = json.loads(result.stdout)
        except ValueError as exc:
            raise RuntimeError(f"adapter {self.root.name}/{job} returned no JSON: "
                               + result.stderr[-2000:]) from exc
        if not isinstance(response, dict):
            raise RuntimeError("adapter response must be an object")
        if result.returncode:
            error = response.get("error", {})
            if not isinstance(error, dict):
                raise RuntimeError("adapter error must be an object")
            if error.get("type") == "TimeoutExpired":
                raise subprocess.TimeoutExpired(error.get("cmd"), error.get("timeout"))
            kind = {"ValueError": ValueError, "OSError": OSError}.get(error.get("type"), RuntimeError)
            raise kind(error.get("message") or result.stderr or f"adapter {job} failed")
        if "error" in response:
            raise RuntimeError("successful adapter response contains an error")
        return response


def _read(root):
    """Validate command syntax without admitting a candidate to real runs."""
    root = Path(root).resolve(strict=True)
    manifest = tomllib.loads((root / "adapter.toml").read_text(encoding="utf-8"))
    commands = manifest.get("commands", {})
    if (type(manifest.get("version")) is not int or manifest["version"] != 1
            or not isinstance(commands, dict) or not REQUIRED <= commands.keys()):
        raise ValueError("adapter needs version 1 and every required command")
    if not all(isinstance(args, list) and args
               and all(isinstance(arg, str) and arg for arg in args)
               for args in commands.values()):
        raise ValueError("adapter commands must be nonempty argv arrays")
    return Adapter(root, commands), manifest


def _hashed(root, commands):
    """(name, path) for adapter.toml and every file the commands can run, sorted.

    Every file in the adapter directory counts (a command may import its
    neighbours), except retained evidence, fixtures and caches; files outside
    it count when a command names them directly."""
    root = Path(root).resolve()
    files = {}
    for path in root.rglob("*"):
        parts = path.relative_to(root).parts
        if (path.is_file() and not any(p in NOT_RUN or re.fullmatch(r"attempt-\d+", p) for p in parts)
                and path.suffix not in {".pyc", ".md"}):
            files[path.relative_to(root).as_posix()] = path
    for args in commands.values():
        for arg in args:
            if arg.startswith("{"):
                continue  # {python} is the harness interpreter; {adapter}/x is inside root
            candidate = Path(arg)
            if candidate.is_absolute() and candidate.is_file():
                files.setdefault(candidate.resolve().as_posix(), candidate.resolve())
    files["adapter.toml"] = root / "adapter.toml"
    return sorted(files.items())


def digest(root):
    """The adapter's admission hash; any one-byte change to a hashed file changes it."""
    adapter, _ = _read(root)
    h = hashlib.sha256()
    for name, path in _hashed(adapter.root, adapter.commands):
        data = path.read_bytes()
        h.update(name.encode("utf-8") + b"\0" + str(len(data)).encode() + b"\0" + data)
    return h.hexdigest()


def admission(language, sha, ledger=None):
    """The ledger line admitting this language at this hash, or None."""
    path = Path(ledger) if ledger else HERE / LEDGER
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return None
    for line in lines:
        fields = line.split()
        if len(fields) >= 2 and not line.startswith("#") and fields[0] == sha and fields[1] == language:
            return line
    return None


def load(language="dart"):
    if not isinstance(language, str) or not re.fullmatch(r"[a-z][a-z0-9_]*", language):
        raise ValueError("invalid adapter language")
    adapter, manifest = _read(HERE / language)
    # Real runs need Andrew's signature on this exact hash; probe.py alone
    # reads unsigned candidates (through _read).
    sha = digest(adapter.root)
    if not admission(language, sha):
        raise ValueError(f"unsigned or changed adapter refused for real runs: {language} {sha}; "
                         "Andrew's signature is required (watcher/approve-adapter.cmd)")
    return adapter
