"""Steward-Install, the drill (DoD box 2): a throwaway venv holding an OLD version
under a NEWER pin is brought to the pin by `gan.sh <target>`'s install step, the
steward re-reads it, and the plan written afterwards reads it as not drifted.

A real venv and a real pip, but offline: the two versions of the package are
wheels made here, and the requirements file points pip at them (--no-index).
"""
from __future__ import annotations

import base64
import hashlib
import io
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "steward")]
import gan  # noqa: E402
import install  # noqa: E402
import installed  # noqa: E402
import test_installed as TI  # noqa: E402   (its recorded-PyPI Net)


def wheel(folder: Path, name: str, version: str) -> Path:
    """A minimal pure-Python wheel: one module, METADATA, WHEEL, RECORD."""
    di = f"{name}-{version}.dist-info"
    files = {f"{name}.py": f'VERSION = "{version}"\n',
             f"{di}/METADATA": f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n",
             f"{di}/WHEEL": "Wheel-Version: 1.0\nGenerator: test_install\nRoot-Is-Purelib: true\nTag: py3-none-any\n"}
    rec = []
    for k, v in files.items():
        h = base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).rstrip(b"=").decode()
        rec.append(f"{k},sha256={h},{len(v.encode())}")
    files[f"{di}/RECORD"] = "\n".join(rec + [f"{di}/RECORD,,"]) + "\n"
    out = folder / f"{name}-{version}-py3-none-any.whl"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for k, v in files.items():
            z.writestr(k, v)
    out.write_bytes(buf.getvalue())
    return out


def venv_py(v: Path) -> Path:
    return v / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


class Net(TI.Net):
    """Recorded PyPI, plus 'latest' for the tooling: whatever the drill venv
    holds is the latest, since the drill is offline and cannot upgrade it."""
    def __init__(self, tooling):
        super().__init__({f"https://pypi.org/pypi/{t}/json": {"info": {"version": v, "yanked": False},
                                                               "vulnerabilities": []} for t, v in tooling.items()})


class Answer(io.StringIO):
    def isatty(self):
        return False


@pytest.fixture
def drill(tmp_path, monkeypatch):
    wheels = tmp_path / "wheels"
    wheels.mkdir()
    wheel(wheels, "gan_drill_pkg", "1.0")
    wheel(wheels, "gan_drill_pkg", "2.0")
    repo = tmp_path / "target"
    repo.mkdir()
    req = repo / "requirements.txt"
    req.write_text(f"--no-index\n--find-links {wheels.as_posix()}\ngan_drill_pkg==2.0\n")
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "b"],
                   check=True)
    v = repo / ".venv"
    subprocess.run([sys.executable, "-m", "venv", str(v)], check=True, capture_output=True)
    py = venv_py(v)
    # the OLD version, under the newer pin
    subprocess.run([str(py), "-m", "pip", "install", "-q", "--disable-pip-version-check", "--no-index",
                    "--find-links", str(wheels), "gan_drill_pkg==1.0"], check=True)
    have = {installed.canon(p["name"]): p["version"] for p in installed.read_venv(str(py))}
    assert have["gan-drill-pkg"] == "1.0"
    coverage = {"codebase": [{"name": "drill", "root": str(repo), "requirements": ["requirements.txt"],
                              "python": ["$HOST_PYTHON"],
                              "venvs": [{"name": "venv", "python": [".venv/Scripts/python.exe", ".venv/bin/python"],
                                         "pins": ["requirements.txt"]}]}]}
    tooling = {t: have[t] for t in install.TOOLING if t in have}
    # offline: the tooling upgrade finds nothing newer than the wheels folder holds
    env = dict(os.environ, PIP_NO_INDEX="1", PIP_FIND_LINKS=str(wheels))
    return {"repo": repo, "py": py, "coverage": coverage, "net": Net(tooling), "env": env, "tmp": tmp_path}


def plan(d):
    p = gan.make_plan("drill", d["coverage"], base=Path("/"), net=d["net"], scan=False,
                      reports=d["tmp"] / "no-reports", plans=d["tmp"] / "plans", environ={})
    import json
    return json.loads(p.read_text())


def test_before_the_install_the_plan_reads_the_venv_as_drifted(drill):
    assert [x["name"] for x in plan(drill)["drifted"]] == ["gan-drill-pkg"]


def test_the_install_step_brings_the_old_version_to_the_pin_and_the_plan_reads_it_as_not_drifted(drill, capsys):
    result = gan.install_step("drill", drill["coverage"], base=Path("/"), net=drill["net"],
                              stdin=Answer("y\n"), env=drill["env"])
    out = capsys.readouterr().out
    assert "pip install -q --disable-pip-version-check -U pip" in out, "the tooling command is listed first"
    assert "-r " in out and "requirements.txt" in out, "the reinstall from the requirements file is listed"
    assert result == {"drill/venv": "at its pins, tooling current"}
    have = {installed.canon(p["name"]): p["version"] for p in installed.read_venv(str(drill["py"]))}
    assert have["gan-drill-pkg"] == "2.0"
    assert plan(drill)["drifted"] == []


def test_without_a_yes_nothing_is_installed_and_the_steward_says_what_is_wrong(drill, capsys):
    for answer in ("\n", "n\n", ""):          # Enter, a no, and a closed stdin are all a no
        result = gan.install_step("drill", drill["coverage"], base=Path("/"), net=drill["net"],
                                  stdin=Answer(answer), env=drill["env"])
        assert result["drill/venv"].startswith("STILL WRONG: gan_drill_pkg: the pin"), result
    assert "not run" in capsys.readouterr().out
    have = {installed.canon(p["name"]): p["version"] for p in installed.read_venv(str(drill["py"]))}
    assert have["gan-drill-pkg"] == "1.0"


def test_a_failed_command_is_reported_with_why(drill):
    (drill["repo"] / "requirements.txt").write_text(
        (drill["repo"] / "requirements.txt").read_text().replace("==2.0", "==9.9"))
    result = gan.install_step("drill", drill["coverage"], base=Path("/"), net=drill["net"],
                              stdin=Answer("y\n"), env=drill["env"])
    assert "STILL WRONG" in result["drill/venv"] and "exited 1" in result["drill/venv"], result


def test_a_code_built_venv_gets_the_pin_its_code_installs(tmp_path):
    root = tmp_path / "cb"
    (root / "tools" / ".venv-nitric" / "bin").mkdir(parents=True)
    (root / "tools" / ".venv-nitric" / "bin" / "python").write_text("")
    (root / "tools" / "nitric_pytest.py").write_text('SDK_PIN = "nitric==1.2.4"\n')
    cov = {"codebase": [{"name": "cb", "root": str(root), "requirements": ["requirements.txt"],
                         "pin_patterns": [{"file": "tools/nitric_pytest.py", "regex": 'SDK_PIN = "(?P<pin>[^"]+)"'}],
                         "venvs": [{"name": "tools-nitric", "python": ["tools/.venv-nitric/bin/python"],
                                    "pins": ["tools/nitric_pytest.py"]}]}]}
    steps = install.steps_for(cov, ["cb"], Path("/"), gan.detect.venv_pins,
                              lister=lambda py: [TI.pkg("pip", "25.2"), TI.pkg("nitric", "1.2.4")])
    assert [c[3:] for c in steps[0].commands] == [
        ["install", "-q", "--disable-pip-version-check", "-U", "pip"],
        ["install", "-q", "--disable-pip-version-check", "nitric==1.2.4"]]


def test_only_the_target_and_gan_ecc_are_touched():
    cov = {"codebase": [{"name": n, "root": "/nowhere-" + n, "venvs": [{"name": "v", "python": ["x"], "pins": []}]}
                        for n in ("GAN_ecc", "custom_Database", "docs_Chatbot")]}
    labels = [s.label for s in install.steps_for(cov, ["GAN_ecc", "custom_Database"], Path("/"), gan.detect.venv_pins)]
    assert labels == ["GAN_ecc/v", "custom_Database/v"]


def test_there_is_no_standalone_install_command():
    src = (HERE.parent / "steward" / "install.py").read_text(encoding="utf-8")
    assert "__main__" not in src and "argparse" not in src, "install.py runs only from gan.sh <target>"
    users = [p.relative_to(HERE.parent).as_posix() for p in HERE.parent.rglob("*.py")
             if re.search(r"^\s*(import install|from install import)\b(?!ed)", p.read_text(encoding="utf-8", errors="ignore"), re.M)
             and not p.name.startswith("test_") and ".venv" not in p.parts]
    assert users == ["harness/gan.py"], users
