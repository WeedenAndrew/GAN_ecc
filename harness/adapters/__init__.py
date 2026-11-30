"""Load a language's JSON command contract without importing its implementation."""
from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess
import sys
import tomllib

HERE = Path(__file__).resolve().parent
REQUIRED = frozenset({"detect", "setup", "slice", "seams", "test", "compile",
                      "check", "literals", "mutants", "dead"})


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


def load(language="dart"):
    if not isinstance(language, str) or not re.fullmatch(r"[a-z][a-z0-9_]*", language):
        raise ValueError("invalid adapter language")
    adapter, manifest = _read(HERE / language)
    # The bundled adapters predate signing. New candidates remain probe-only
    # until Andrew's signing step provides a real admission mechanism.
    if language not in {"dart", "python"} or "status" in manifest:
        raise ValueError("unsigned or unapproved adapter refused; Andrew's signing step is required")
    return adapter
