"""Steward-Installed DoD boxes 1-2: what each venv really holds, drifted pins,
vulnerable pulled-in packages (who pulled them in, can they move), and the
report cleanups. Recorded PyPI answers, a fake venv lister: no network, no venvs."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import detect  # noqa: E402
import installed  # noqa: E402

FIX = HERE / "fixtures"
NET = json.loads((FIX / "net-2026-10-24.json").read_text())
PROTOBUF = json.loads((FIX / "pypi-protobuf-4.23.3.json").read_text())
NITRIC_LATEST = json.loads((FIX / "pypi-nitric-latest.json").read_text())      # recorded 2026-10-25


class Net(detect.Net):
    def __init__(self, extra=None):
        self.extra = extra or {}
        self.asked = []

    def json(self, url, accept="application/json"):
        self.asked.append(url)
        if url in self.extra:
            return self.extra[url]
        if url == "https://pypi.org/pypi/protobuf/4.23.3/json":
            return PROTOBUF
        if url == "https://pypi.org/pypi/nitric/json":
            return NITRIC_LATEST
        if url in NET:
            return NET[url]
        return {"info": {"version": "0", "yanked": False}, "vulnerabilities": []}   # clean, for this test

    def text(self, url):
        return ""


def pkg(name, version, *requires):
    return {"name": name, "version": version, "requires": list(requires)}


# What Andrew's venvs held on 2026-10-25, cut down to what matters here.
NITRIC_VENV = [pkg("nitric", "1.2.4", "asyncio", "protobuf==4.23.3", "betterproto==2.0.0b6",
                   'pytest==7.3.2; extra == "dev"'),
               pkg("protobuf", "4.23.3"), pkg("betterproto", "2.0.0b6"), pkg("pytest", "9.1.1")]
ROUNDS_VENV = [pkg("langgraph", "1.2.17"), pkg("keyring", "25.7.0"), pkg("cryptography", "50.0.2", "cffi>=2.0"),
               pkg("cffi", "2.1.1"), pkg("pytest", "9.1.1")]


@pytest.fixture
def tree(tmp_path):
    base = tmp_path / "GAN_ecc"
    files = {
        "harness/requirements-rounds.txt": "langgraph==1.2.17\npytest\nkeyring==25.7.0\ncryptography==50.0.2\n",
        "harness/nitric_pytest.py": 'SDK_PIN = "nitric==1.2.4"\n',
        "harness/.venv-rounds/bin/python": "", "harness/.venv-nitric/bin/python": "",
    }
    for rel, text in files.items():
        p = base / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text)
    cov = {"codebase": [{
        "name": "GAN_ecc", "root": ".", "requirements": ["harness/requirements-rounds.txt"],
        "pin_patterns": [{"file": "harness/nitric_pytest.py", "regex": 'SDK_PIN = "(?P<pin>[^"]+)"'}],
        "venvs": [{"name": "rounds", "python": ["harness/.venv-rounds/bin/python"], "pins": ["harness/requirements-rounds.txt"]},
                  {"name": "nitric", "python": ["harness/.venv-nitric/bin/python"], "pins": ["harness/nitric_pytest.py"]}],
    }]}
    return base, cov


def run(tree, venvs, net=None):
    base, cov = tree
    lister = lambda py: venvs["rounds" if ".venv-rounds" in py else "nitric"]   # noqa: E731
    return detect.run(cov, detect.load_policy(), net or Net(), {}, None, clis=False, base=base, installed_lister=lister)


def find(findings, name, kind=None):
    hits = [f for f in findings if f.name == name and (kind is None or f.kind == kind)]
    assert len(hits) == 1, [(f.kind, f.name, f.verdict) for f in findings]
    return hits[0]


def test_a_venv_that_still_holds_the_old_version_is_drifted(tree):
    """2026-10-25: the pin said 50.0.2; until reinstalled, the venv held 46.0.7."""
    old = [p if p["name"] != "cryptography" else pkg("cryptography", "46.0.7") for p in ROUNDS_VENV]
    findings, problems = run(tree, {"rounds": old, "nitric": NITRIC_VENV})
    d = [f for f in findings if f.verdict == "drifted"]
    assert [(f.name, f.pinned, f.latest) for f in d] == [("cryptography", "50.0.2", "46.0.7")]
    assert "GAN_ecc/rounds holds 46.0.7" in d[0].why[0]
    # and the version the venv really holds is checked too: 46.0.7's vulnerabilities
    v = [f for f in findings if f.name == "cryptography" and f.kind == "dependency"]
    assert v and v[0].verdict == "out of support" and "7 known vulnerabilities" in v[0].why[0]


def test_a_pin_that_is_not_installed_at_all_is_drifted(tree):
    findings, _ = run(tree, {"rounds": [p for p in ROUNDS_VENV if p["name"] != "keyring"], "nitric": NITRIC_VENV})
    f = [f for f in findings if f.verdict == "drifted"]
    assert [(x.name, x.latest) for x in f] == [("keyring", "")] and "not have it installed" in f[0].why[0]


def test_protobuf_is_flagged_pulled_in_by_nitric_and_blocked(tree):
    findings, problems = run(tree, {"rounds": ROUNDS_VENV, "nitric": NITRIC_VENV})
    f = find(findings, "protobuf", "dependency")
    assert f.verdict == "out of support" and f.pinned == "4.23.3" and f.blocked is True
    why = " | ".join(f.why)
    assert "4 known vulnerabilities" in why and "GHSA-8qvm-5x2c-j2w7" in why
    assert "pulled in by nitric → protobuf" in why
    assert "nitric 1.2.4 requires protobuf==4.23.3" in why
    assert "BLOCKED: the first fixed version is 5.29.6" in why       # 5.29.6 fixes both issues; 4.25.8 fixes one
    # and it says why it is a hard block: nitric's LATEST release still requires the old one
    assert "even its latest release, 1.2.4, requires protobuf==4.23.3" in why
    # the clean installed packages are not findings: only what is not fine shows up
    assert not [x for x in findings if x.kind == "dependency" and x.name in ("betterproto", "cffi", "pytest")]


def test_a_vulnerable_dependency_its_parent_lets_move_can_move(tree):
    venv = ROUNDS_VENV + [pkg("foo", "1.0"), pkg("barlib", "2.0", "foo>=1.0")]
    net = Net({"https://pypi.org/pypi/foo/1.0/json": {"info": {"yanked": False},
                                                       "vulnerabilities": [{"id": "GHSA-test", "fixed_in": ["1.2"]}]}})
    findings, _ = run(tree, {"rounds": venv, "nitric": NITRIC_VENV}, net)
    f = find(findings, "foo", "dependency")
    assert f.blocked is False and f.latest == "1.2" and "can move: foo==1.2" in " ".join(f.why)


def test_a_dependency_that_can_move_only_with_its_parents_says_so(tree):
    """opentelemetry-api, 2026-10-25: pinned ==1.27.0 by opentelemetry-sdk 1.27.0, whose latest allows the fix."""
    venv = ROUNDS_VENV + [pkg("otel-api", "1.27.0"), pkg("otel-sdk", "1.27.0", "otel-api==1.27.0"),
                          pkg("toplib", "1.0", "otel-sdk")]
    net = Net({"https://pypi.org/pypi/otel-api/1.27.0/json": {"info": {"yanked": False},
               "vulnerabilities": [{"id": "GHSA-otel", "fixed_in": ["1.40.0"]}]},
               "https://pypi.org/pypi/otel-sdk/json": {"info": {"version": "1.45.1", "requires_dist": ["otel-api==1.45.1"]}}})
    findings, _ = run(tree, {"rounds": venv, "nitric": NITRIC_VENV}, net)
    f = find(findings, "otel-api", "dependency")
    assert f.blocked is False and "can move only together with its parents" in " ".join(f.why)
    assert "otel-sdk (pulled in) 1.27.0 → 1.45.1" in " ".join(f.why)


def test_an_extra_only_requirement_is_not_a_parent():
    assert installed.parse_requirement('pytest==7.3.2; extra == "dev"') is None
    assert installed.parse_requirement("protobuf==4.23.3") == ("protobuf", "==4.23.3")
    assert installed.parse_requirement("Typing_Extensions (>=4.0)") == ("typing-extensions", ">=4.0")


def test_fixing_versions_needs_a_fix_for_every_vulnerability():
    assert installed.fixing_versions(PROTOBUF["vulnerabilities"])[0] == "5.29.6"


def test_one_package_in_several_venvs_is_one_finding(tree):
    base, cov = tree
    (base.parent / "docs_Chatbot/.venv/bin").mkdir(parents=True)
    (base.parent / "docs_Chatbot/.venv/bin/python").write_text("")
    (base.parent / "docs_Chatbot/requirements.txt").write_text("nitric==1.2.4\n")
    cov["codebase"].append({"name": "docs_Chatbot", "root": "../docs_Chatbot", "requirements": ["requirements.txt"],
                            "venvs": [{"name": "venv", "python": [".venv/bin/python"], "pins": ["requirements.txt"]}]})
    lister = lambda py: ROUNDS_VENV if ".venv-rounds" in py else NITRIC_VENV   # noqa: E731
    net = Net()
    findings, _ = detect.run(cov, detect.load_policy(), net, {}, None, clis=False, base=base, installed_lister=lister)
    f = find(findings, "protobuf", "dependency")
    assert f.where == "GAN_ecc/nitric; docs_Chatbot/venv"
    assert net.asked.count("https://pypi.org/pypi/protobuf/4.23.3/json") == 1     # asked once, not per venv


def test_a_venv_not_made_yet_is_reported_not_skipped(tree):
    base, cov = tree
    (base / "harness/.venv-nitric/bin/python").unlink()
    findings, problems = run(tree, {"rounds": ROUNDS_VENV, "nitric": NITRIC_VENV})
    assert any("GAN_ecc/nitric: no venv yet" in p for p in problems)


# --- report cleanups (box 2) ---------------------------------------------------------------------

def test_the_same_pin_from_two_files_is_one_row():
    a = detect.Finding("custom_Database", "library", "nitric", "1.2.4", "custom_Database/requirements.txt:1", verdict="current")
    b = detect.Finding("custom_Database", "library", "nitric", "1.2.4", "custom_Database/tools/nitric_pytest.py", verdict="current")
    rows = detect.merge_rows([a, b])
    assert len(rows) == 1 and rows[0].where == "custom_Database/requirements.txt:1; custom_Database/tools/nitric_pytest.py"


def test_the_same_warning_in_several_venvs_is_one_entry():
    w = {"category": "DeprecationWarning", "message": "utcfromtimestamp() is deprecated", "origin": "dependency protobuf",
         "codebase": "x"}
    g = detect.group_warnings({"protobuf": [dict(w, where="docs/.venv/x.py:93"), dict(w, where="cdb/.venv-nitric/x.py:93")]})
    assert len(g["protobuf"]) == 1 and g["protobuf"][0]["places"] == ["docs/.venv/x.py:93", "cdb/.venv-nitric/x.py:93"]
    md = detect.report_md([], [], {"protobuf": [dict(w, where="a:1"), dict(w, where="b:2")]}, "t")
    assert md.count("utcfromtimestamp") == 1 and "  - a:1" in md and "  - b:2" in md


def test_the_lister_runs_in_the_venvs_own_python():
    pkgs = installed.read_venv(sys.executable)
    names = {installed.canon(p["name"]) for p in pkgs}
    assert "pytest" in names and all("version" in p and "requires" in p for p in pkgs)
