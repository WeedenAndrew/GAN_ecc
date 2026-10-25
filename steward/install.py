"""install.py — bring a codebase's venvs to their pins (Steward-Install).

This runs ONLY inside `harness/gan.sh <target>`: pointing GAN_ecc at a codebase
is the one thing that installs anything (Andrew, 2026-10-25: "ensure this only
runs when gan_ecc is pointed at it"). There is deliberately no command of its
own, no background process and no schedule.

When GAN_ecc is pointed at a target, before the plan is written:
  1. the target's venvs, and GAN_ecc's own harness venvs (the run uses them),
     are listed with the exact commands that bring each to its pins:
       - pip, and setuptools/wheel when present, upgraded in place first
       - a venv built from a requirements file: `pip install -r <file>`
       - a venv built by code: the pins its code installs (nitric_pytest.py's SDK_PIN)
  2. they run only on a yes;
  3. the steward then re-reads those venvs and says, per venv, either
     "at its pins, tooling current" or what is still wrong and why.
The plan is written afterwards, from the venvs as they now are.

It never changes a pin: that stays the job of a gated branch.
"""
from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import installed

TOOLING = ("pip", "setuptools", "wheel")


@dataclass
class Step:
    label: str                      # codebase/venv
    python: str
    commands: list[list[str]] = field(default_factory=list)
    skipped: str = ""               # why there is nothing to run


def steps_for(coverage: dict, names: list[str], base: Path, pins_of, lister=installed.read_venv) -> list[Step]:
    out = []
    for cb in coverage.get("codebase", []):
        if cb["name"] not in names:
            continue
        root = (base / cb["root"]).resolve()
        for venv in cb.get("venvs", []):
            label = f"{cb['name']}/{venv['name']}"
            py = installed.venv_python(root, venv.get("python", []))
            if not py:
                out.append(Step(label, "", skipped="no venv yet: it is made on first use, from its pins"))
                continue
            try:
                have = {installed.canon(p["name"]) for p in lister(py)}
            except Exception as e:  # noqa: BLE001
                out.append(Step(label, py, skipped=f"could not list its packages: {e}"))
                continue
            st = Step(label, py)
            tools = [t for t in TOOLING if t in have]
            if tools:
                st.commands.append([py, "-m", "pip", "install", "-q", "--disable-pip-version-check", "-U", *tools])
            for rel in venv.get("pins", []):
                if rel in cb.get("requirements", []):
                    st.commands.append([py, "-m", "pip", "install", "-q", "--disable-pip-version-check",
                                        "-r", str(root / rel)])
            code_pins = {n: v for n, (v, where) in pins_of(cb, root, venv).items()
                         if not any(where.startswith(f"{cb['name']}/{r}") for r in cb.get("requirements", []))}
            if code_pins:
                st.commands.append([py, "-m", "pip", "install", "-q", "--disable-pip-version-check",
                                    *[f"{n}=={v}" for n, v in sorted(code_pins.items())]])
            out.append(st)
    return out


def show(steps: list[Step]) -> str:
    lines = []
    for st in steps:
        lines.append(f"{st.label}:")
        if st.skipped:
            lines.append(f"  (nothing to run: {st.skipped})")
        for c in st.commands:
            lines.append("  " + " ".join(f'"{x}"' if " " in x else x for x in c))
    return "\n".join(lines)


def ask_yes(prompt: str, stream=None) -> bool:
    stream = stream or sys.stdin
    print(prompt, end="", flush=True)
    line = stream.readline()
    if not stream.isatty():
        print(line.strip())
    return line.strip().lower() in ("y", "yes")      # no answer at all (closed stdin) is a no


def run(steps: list[Step], runner=subprocess.run, env: dict | None = None) -> dict[str, list[str]]:
    """-> label -> what failed (empty: every command succeeded). A venv's later
    commands still run after one fails: each is reported on its own."""
    failed: dict[str, list[str]] = {}
    for st in steps:
        failed[st.label] = []
        for c in st.commands:
            p = runner(c, capture_output=True, text=True, timeout=1800, env=env)
            if p.returncode != 0:
                tail = (p.stderr or p.stdout or "").strip()[-400:]
                failed[st.label].append(f"`{' '.join(c[2:])}` exited {p.returncode}: {tail}")
    return failed


def verify(steps: list[Step], coverage: dict, base: Path, pins_of, net, failed: dict[str, list[str]] | None = None,
           lister=installed.read_venv) -> dict[str, str]:
    """The steward's own reading of each venv AFTER the install, per venv:
    "at its pins, tooling current", or what is still wrong and why. It reads the
    venv again rather than trusting pip's exit codes."""
    failed = failed or {}
    cbs = {cb["name"]: cb for cb in coverage.get("codebase", [])}
    latest: dict[str, str] = {}
    out = {}
    for st in steps:
        if st.skipped:
            out[st.label] = f"not installed: {st.skipped}"
            continue
        cbname, _, vname = st.label.partition("/")
        cb = cbs[cbname]
        venv = next(v for v in cb["venvs"] if v["name"] == vname)
        wrong = list(failed.get(st.label, []))
        try:
            have = {installed.canon(p["name"]): p["version"] for p in lister(st.python)}
        except Exception as e:  # noqa: BLE001
            out[st.label] = f"STILL WRONG: could not list its packages: {e}"
            continue
        for name, (ver, where) in sorted(pins_of(cb, (base / cb["root"]).resolve(), venv).items()):
            got = have.get(installed.canon(name))
            if got != ver:
                wrong.append(f"{name}: the pin ({where}) says {ver}, the venv holds {got or 'nothing'}")
        for t in TOOLING:
            if t not in have:
                continue
            try:
                latest.setdefault(t, net.json(f"https://pypi.org/pypi/{t}/json")["info"]["version"])
            except Exception as e:  # noqa: BLE001
                wrong.append(f"{t} {have[t]}: its latest release could not be read ({type(e).__name__}: {e})")
                continue
            if have[t] != latest[t]:
                wrong.append(f"{t}: {have[t]}, the latest is {latest[t]}")
        out[st.label] = "at its pins, tooling current" if not wrong else "STILL WRONG: " + "; ".join(wrong)
    return out
