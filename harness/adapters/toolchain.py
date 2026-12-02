"""Per-language toolchain: read adapter.toml's [toolchain], check it, and provision safely.

Plan item 2 (docs/plans/universal-language-adapter-2026-12-01.md):
- the adapter's setup job provisions project-local dependencies only (venv, node_modules,
  cargo target dir, dotnet local tools, dart pub get);
- a missing system toolchain is installed only inside the isolated gan-lab WSL VM
  (`wsl.exe -d gan-lab --exec ...`), after its isolation check passes;
- on Windows, nothing is installed: provision reports what is missing and the gan-lab command.

    [toolchain]
    tool = "dart"                     # name shown in reports
    version = ">=3.5.0 <4.0.0"        # the pin, reported beside the found version
    check = ["dart", "--version"]     # argv; {python} is the harness interpreter
    cache_dir = ".dart_tool"          # project-relative cache the setup job fills
    env = {}                          # extra environment for the check and the project jobs
    [toolchain.install]
    gan-lab = ["bash", "-lc", "..."]  # the only install key; there is no Windows install

Every runner is injectable (tests use stubs); nothing here runs a shell on Windows.
"""
from __future__ import annotations

from pathlib import Path, PurePosixPath
import os
import shutil
import subprocess
import sys
import tomllib

DISTRO = "gan-lab"
INSTALL_KEYS = frozenset({DISTRO})


def read(root):
    """The validated [toolchain] table of the adapter at root, or None when it has none."""
    manifest = tomllib.loads((Path(root) / "adapter.toml").read_text(encoding="utf-8"))
    table = manifest.get("toolchain")
    if table is None:
        return None

    def argv(value, what):
        if not (isinstance(value, list) and value and all(isinstance(a, str) and a for a in value)):
            raise ValueError(f"[toolchain] {what} must be a nonempty argv array")
        return value

    if not isinstance(table, dict) or not isinstance(table.get("tool"), str) or not table["tool"]:
        raise ValueError("[toolchain] needs tool")
    if not isinstance(table.get("version"), str) or not table["version"].strip():
        raise ValueError("[toolchain] needs a version pin")
    argv(table.get("check"), "check")
    cache = table.get("cache_dir", "")
    if not isinstance(cache, str) or (cache and (PurePosixPath(cache).is_absolute() or ".." in cache.split("/")
                                                 or ":" in cache or "\\" in cache)):
        raise ValueError("[toolchain] cache_dir must be project-relative")
    env = table.get("env", {})
    if not isinstance(env, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in env.items()):
        raise ValueError("[toolchain] env must map names to strings")
    install = table.get("install", {})
    if not isinstance(install, dict) or not set(install) <= INSTALL_KEYS:
        raise ValueError("[toolchain] install may name only gan-lab; Windows installs are never allowed")
    for key, value in install.items():
        argv(value, "install." + key)
    return {"tool": table["tool"], "version": table["version"], "check": table["check"],
            "cache_dir": cache, "env": env, "install": install}


def _argv(args, root):
    out = [a.replace("{python}", sys.executable).replace("{adapter}", str(root)) for a in args]
    found = shutil.which(out[0])
    return [found or out[0]] + out[1:]


def status(root, runner=subprocess.run, lab=False):
    """Run the check argv locally, or inside gan-lab when lab. -> {tool, version, found, output}."""
    table = read(root)
    if table is None:
        return {"tool": None, "version": None, "found": True, "output": "no [toolchain] declared"}
    check = (["wsl.exe", "-d", DISTRO, "--exec", *[a.replace("{python}", "python3") for a in table["check"]]]
             if lab else _argv(table["check"], root))
    try:
        result = runner(check, capture_output=True, text=True, encoding="utf-8",
                        errors="replace", timeout=120, env=dict(os.environ, **table["env"]))
        found, output = result.returncode == 0, (result.stdout + result.stderr).strip()[-500:]
    except (OSError, subprocess.TimeoutExpired) as exc:
        found, output = False, str(exc)
    return {"tool": table["tool"], "version": table["version"], "found": found, "output": output}


def lab_isolation():
    """'' when gan-lab's drives are unmounted and interop is off (watcher/linux_vm_mcp.py)."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "watcher"))
    import linux_vm_mcp
    return linux_vm_mcp.isolation()


def provision(root, *, platform=None, runner=subprocess.run, isolation=lab_isolation, install=False):
    """Report the toolchain state; install a missing one only inside gan-lab, and only on request.

    platform: "windows" (default on Windows) never installs; "gan-lab" may, when install=True.
    -> {tool, version, found, missing, platform, install_argv, installed, message}"""
    platform = platform or ("windows" if os.name == "nt" else "linux")
    state = status(root, runner, lab=platform == DISTRO)
    table = read(root) or {"install": {}}
    command = table["install"].get(DISTRO)
    lab = ["wsl.exe", "-d", DISTRO, "--exec", *command] if command else None
    out = dict(state, missing=[] if state["found"] else [state["tool"]], platform=platform,
               install_argv=lab, installed=False)
    if state["found"]:
        out["message"] = f"{state['tool']} present"
        return out
    if platform != DISTRO or not install:
        out["message"] = (f"{state['tool']} {state['version']} is missing on {platform}; nothing was installed. "
                          + ("Install it only inside the gan-lab VM: " + " ".join(lab) if lab
                             else "The adapter declares no gan-lab install."))
        return out
    if not lab:
        raise ValueError(f"{state['tool']} is missing and the adapter declares no gan-lab install")
    problem = isolation()
    if problem:
        raise RuntimeError("gan-lab is not isolated; refusing to install: " + problem)
    result = runner(lab, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800)
    out["installed"] = result.returncode == 0
    out["message"] = f"gan-lab install exit {result.returncode}: " + (result.stdout + result.stderr)[-1000:]
    return out


def setup(adapter, project, **options):
    """Toolchain first, then the adapter's own project-local setup job. Never installs on Windows."""
    state = provision(adapter.root, **options)
    if state["missing"] and not state["installed"]:
        return {"toolchain": state, "setup": None}
    return {"toolchain": state, "setup": adapter.call("setup", project=str(project))}
