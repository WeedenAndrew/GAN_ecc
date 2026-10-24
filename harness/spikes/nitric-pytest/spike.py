#!/usr/bin/env python3
"""spike.py — GAN-ecc-IfC box 5 spike: does pytest work against `nitric start`?

Run it from anywhere, with any Python 3:   python harness/spikes/nitric-pytest/spike.py

What it does, in order (each step reported, the run stops at the first failure):
  1  find a Python 3.11-3.13 (the Nitric SDK needs 3.11+; 3.14 changed asyncio)
  2  find the Nitric CLI (`nitric version`), and check Docker's engine is running
  3  make .venv-spike here and install the pinned SDK + pytest
  4  write nitric.yaml: one service, services/run_tests.py, started with that venv
  5  run `nitric start --no-browser` headless; the service runs pytest inside it
  6  wait for spike-out/done.json, then stop `nitric start`
  7  write spike-result.md — paste that file back into the chat

It never runs `nitric up`, never deploys, and uses no cloud account. The key-
value store is local files, but `nitric start` always starts a local Postgres
container too, so Docker Desktop must be running. The first run downloads that
image: give it time (set SPIKE_TIMEOUT=900 if needed).
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import signal
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "spike-out"
VENV = HERE / ".venv-spike"
SDK_PIN = "nitric==1.2.4"          # the version whose source was read on 2026-10-23
TIMEOUT_S = int(os.environ.get("SPIKE_TIMEOUT", "240"))
WIN = os.name == "nt"
lines: list[str] = []


def say(step: str, status: str, detail: str = "") -> None:
    row = f"| {step} | {status} | {detail.replace('|', '/')} |"
    lines.append(row)
    print(f"  {step:<28} {status:<5} {detail}")


def finish(verdict: str, extra: str = "") -> None:
    md = [f"# Nitric pytest spike — {verdict}", "",
          f"{time.strftime('%Y-%m-%d %H:%M')} · {platform.platform()} · runner python {platform.python_version()}", "",
          "| step | status | detail |", "|---|---|---|", *lines, "", extra]
    (HERE / "spike-result.md").write_text("\n".join(md), encoding="utf-8")
    print(f"\nSPIKE: {verdict}\nWrote {HERE / 'spike-result.md'} — paste it into the chat.")
    sys.exit(0 if verdict == "PASS" else 1)


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    """Never raises on a hang or a missing program: returns a failed result
    whose stderr says what happened, so every step can report it."""
    assert "up" not in cmd[1:2], "this spike never runs `nitric up`"
    try:
        return subprocess.run(cmd, capture_output=True, text=True, **kw)
    except subprocess.TimeoutExpired as e:
        return subprocess.CompletedProcess(cmd, 124, "", f"timed out after {e.timeout:.0f}s: {' '.join(cmd)}")
    except OSError as e:
        return subprocess.CompletedProcess(cmd, 127, "", f"could not start {cmd[0]}: {e}")


def find_python() -> list[str] | None:
    cands = [["py", "-3.13"], ["py", "-3.12"], ["py", "-3.11"]] if WIN else []
    cands += [["python3.13"], ["python3.12"], ["python3.11"], [sys.executable], ["python3"], ["python"]]
    for c in cands:
        if not shutil.which(c[0]):
            continue
        try:
            r = run(c + ["-c", "import sys; print('%d.%d' % sys.version_info[:2])"], timeout=20)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if r.returncode == 0:
            major, minor = map(int, r.stdout.strip().split("."))
            if major == 3 and 11 <= minor <= 13:
                return c
    return None


def venv_python() -> Path:
    return VENV / ("Scripts/python.exe" if WIN else "bin/python")


CONTAINER = "nitric-nitric-pytest-spike-local-sql"   # named by the CLI: pkg/cloud/sql/sql.go


def remove_container() -> None:
    """Remove ONLY this spike's own Postgres container, by exact name."""
    q = run(["docker", "ps", "-aq", "--filter", f"name=^/{CONTAINER}$"], timeout=60)
    if q.returncode == 0 and q.stdout.strip():
        run(["docker", "rm", "-f", CONTAINER], timeout=120)


def stop(proc: subprocess.Popen) -> None:
    """Interrupt first, so `nitric start` stops (and auto-removes) its Postgres
    container; hard-kill only as a last resort, then remove the container by name."""
    if proc.poll() is None:
        try:
            if WIN:
                os.kill(proc.pid, signal.CTRL_BREAK_EVENT)
            else:
                os.killpg(proc.pid, signal.SIGINT)
            proc.wait(30)
        except (OSError, subprocess.TimeoutExpired):
            pass
    if proc.poll() is None:
        if WIN:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
        else:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                pass
    remove_container()


def main() -> None:
    print("== nitric pytest spike")
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()

    # 1 python
    py = find_python()
    if not py:
        say("1 python 3.11-3.13", "FAIL", "none found. Install Python 3.12 (python.org), then rerun.")
        finish("FAIL at 1")
    say("1 python 3.11-3.13", "ok", " ".join(py))

    # 2 nitric CLI, docker
    nitric = shutil.which("nitric")
    if not nitric:
        say("2 nitric CLI", "FAIL", "not on PATH. Install per https://nitric.io/docs/installation, open a new terminal, rerun.")
        finish("FAIL at 2")
    v = run([nitric, "version"], timeout=30)
    say("2 nitric CLI", "ok" if v.returncode == 0 else "FAIL", (v.stdout or v.stderr).strip().splitlines()[-1:][0] if (v.stdout or v.stderr).strip() else f"exit {v.returncode}")
    if v.returncode != 0:
        finish("FAIL at 2")
    # `nitric start` always starts a local Postgres container (CLI source:
    # pkg/cloud/sql/sql.go), so Docker's engine must be RUNNING, not just installed.
    if not shutil.which("docker"):
        say("2 docker engine", "FAIL", "docker not on PATH. Install Docker Desktop, start it, rerun."); finish("FAIL at 2")
    d = run(["docker", "info", "--format", "{{.ServerVersion}}"], timeout=60)
    if d.returncode == 124:
        say("2 docker engine", "FAIL", "`docker info` did not answer in 60s: the engine is still starting, or stuck. "
            "Open Docker Desktop, wait for 'Engine running', check `docker info` answers in a few seconds, rerun.")
        finish("FAIL at 2", "## docker info\n\n```\n" + d.stderr + "\n```")
    if d.returncode != 0 or not d.stdout.strip():
        say("2 docker engine", "FAIL", "Docker is installed but its engine is not running. Start Docker Desktop, wait for 'Engine running', rerun.")
        finish("FAIL at 2", "## docker info\n\n```\n" + (d.stderr or d.stdout).strip()[-1500:] + "\n```")
    say("2 docker engine", "ok", f"server {d.stdout.strip()} (nitric start pulls postgres:17.6 on first run)")

    # 3 venv + SDK
    if not venv_python().exists():
        r = run(py + ["-m", "venv", str(VENV)], timeout=180)
        if r.returncode != 0:
            say("3 venv", "FAIL", r.stderr.strip()[-300:]); finish("FAIL at 3")
    r = run([str(venv_python()), "-m", "pip", "install", "-q", "--disable-pip-version-check", SDK_PIN, "pytest"], timeout=600)
    if r.returncode != 0:
        say("3 install SDK", "FAIL", r.stderr.strip()[-400:]); finish("FAIL at 3")
    pv = run([str(venv_python()), "-c", "import importlib.metadata as m, sys; print(sys.version.split()[0], m.version('nitric'), m.version('pytest'))"], timeout=60)
    say("3 venv + SDK", "ok", f"python, nitric, pytest = {pv.stdout.strip()}")

    # 4 nitric.yaml — the start command is split on plain spaces, so the path must have none
    vp = venv_python().as_posix()
    if " " in vp:
        say("4 nitric.yaml", "FAIL", f"venv path has a space, which nitric's start command cannot take: {vp}"); finish("FAIL at 4")
    (HERE / "nitric.yaml").write_text(
        "name: nitric-pytest-spike\nservices:\n  - match: services/*.py\n"
        f"    start: {vp} $SERVICE_PATH\n", encoding="utf-8")
    say("4 nitric.yaml", "ok", f"start: {vp} $SERVICE_PATH")

    # 5-6 nitric start, headless, wait for the service to finish pytest
    remove_container()   # a leftover from an earlier, hard-killed run would block the name
    log = open(OUT / "nitric-start.log", "w", encoding="utf-8", errors="replace")
    kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if WIN else {"start_new_session": True}
    t0 = time.time()
    proc = subprocess.Popen([nitric, "start", "--no-browser"], cwd=HERE, stdin=subprocess.DEVNULL,
                            stdout=log, stderr=subprocess.STDOUT, **kw)
    done = OUT / "done.json"
    while time.time() - t0 < TIMEOUT_S and not done.exists() and proc.poll() is None:
        time.sleep(1)
    time.sleep(2)
    stop(proc); log.close()
    tail = "\n".join((OUT / "nitric-start.log").read_text(encoding="utf-8", errors="replace").splitlines()[-40:])
    if not done.exists():
        why = f"nitric start exited with {proc.returncode}" if proc.poll() is not None and time.time() - t0 < TIMEOUT_S else f"no result after {TIMEOUT_S}s"
        say("5 nitric start + service", "FAIL", why)
        finish("FAIL at 5", "## Last 40 lines of `nitric start`\n\n```\n" + tail + "\n```")
    res = json.loads(done.read_text())
    say("5 nitric start + service", "ok", f"service got SERVICE_ADDRESS={res.get('service_address')} in {int(time.time() - t0)}s")
    if "error" in res:
        say("6 pytest inside nitric", "FAIL", "pytest did not run")
        finish("FAIL at 6", "## Error\n\n```\n" + res["error"][-3000:] + "\n```\n\n## Last 40 lines of `nitric start`\n\n```\n" + tail + "\n```")

    # 7 results
    rep = OUT / "report.xml"
    counts = "no report.xml"
    failures = []
    if rep.exists():
        root = ET.parse(rep).getroot()
        suite = root if root.tag == "testsuite" else root.find("testsuite")
        counts = f"{suite.get('tests')} tests, {suite.get('failures')} failed, {suite.get('errors')} errors, {suite.get('skipped')} skipped"
        for tc in suite.iter("testcase"):
            for bad in list(tc.findall("failure")) + list(tc.findall("error")):
                detail = ((bad.get("message") or "") + "\n" + (bad.text or "")).strip()
                failures.append(f"### `{tc.get('name')}`\n\n```\n{detail[-1500:]}\n```")
    ok = res.get("pytest_exit") == 0
    say("6 pytest inside nitric", "ok" if ok else "FAIL", f"exit {res.get('pytest_exit')}; {counts}")
    findings = (OUT / "findings.json").read_text() if (OUT / "findings.json").exists() else "{}"
    extra = ("## Findings (facts for custom_Database and the gate profile)\n\n```json\n" + findings + "\n```\n"
             + ("\n## Failures\n\n" + "\n".join(failures) + "\n" if failures else "")
             + "\n## Last 40 lines of `nitric start`\n\n```\n" + tail + "\n```")
    finish("PASS" if ok else "FAIL at 6", extra)


if __name__ == "__main__":
    main()
