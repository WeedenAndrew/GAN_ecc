"""DoD boxes 1 and 3: the detector and its verdicts, on recorded answers (no network)."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import detect  # noqa: E402

FIX = HERE / "fixtures"


class FixtureNet(detect.Net):
    def __init__(self, broken: set[str] = frozenset()):
        self.answers = json.loads((FIX / "net-2026-10-24.json").read_text())
        self.pages = {"anthropic": (FIX / "anthropic-deprecations.md").read_text(),
                      "openai": (FIX / "openai-deprecations.md").read_text()}
        self.broken = broken

    def json(self, url, accept="application/json"):
        if any(b in url for b in self.broken) or url not in self.answers:
            raise OSError(f"no answer for {url}")
        return self.answers[url]

    def text(self, url):
        if any(b in url for b in self.broken):
            raise OSError(f"no answer for {url}")
        return self.pages["anthropic" if "claude" in url else "openai"]


# A copy of today's pins (2026-10-24), as the covered codebases hold them.
TODAY = {
    "GAN_ecc/harness/requirements-rounds.txt": "# loop venv\nlanggraph==1.2.17\npytest\nkeyring==25.7.0\ncryptography==46.0.7\n",
    "GAN_ecc/harness/nitric_pytest.py": 'SDK_PIN = "nitric==1.2.4"\n',
    "GAN_ecc/harness/models.sh": 'BUILDER_MODEL="${BUILDER_MODEL:-gpt-6.1-sol}"\nTESTER_MODEL="${TESTER_MODEL:-claude-sonnet-5-5}"\n'
                                 'REVIEWER_MODEL="${REVIEWER_MODEL:-claude-opus-5-5}"\n',
    "GAN_ecc/research/models.sh": "WORKER_A_CLI=claude  WORKER_A_MODEL=claude-haiku-5-5  WORKER_A_EFFORT=low\n"
                                  "WORKER_B_CLI=codex   WORKER_B_MODEL=gpt-6-luna        WORKER_B_EFFORT=low\n",
    "docs_Chatbot/requirements.txt": "langgraph==1.2.17\nlangchain-core==1.7.0\npyyaml==6.0.3\npytest==9.1.1\nnitric==1.2.4\n",
    "docs_Chatbot/pins.toml": '[model]\nkind = "codex"\nid = "gpt-6-luna"\n',
    "custom_Database/requirements.txt": "nitric==1.2.4\npytest==9.1.1\n",
    "custom_Database/tools/nitric_pytest.py": 'SDK_PIN = "nitric==1.2.4"\n',
}


@pytest.fixture
def tree(tmp_path):
    for rel, text in TODAY.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    cov = detect.tomllib.loads((HERE / "coverage.toml").read_text())
    # TODAY is a snapshot of these three codebases only. A codebase registered later
    # (pairs_Tracker, 2026-11-13) has no copy here, so it gets its own test below.
    cov = detect.only(cov, ["GAN_ecc", "docs_Chatbot", "custom_Database"])
    return tmp_path / "GAN_ecc", cov


def run(tree, environ=None, net=None, warnings=None):
    base, cov = tree
    # Pins only: the installed-package checks have their own tests (test_installed.py).
    return detect.run(cov, detect.load_policy(), net or FixtureNet(), environ or {}, warnings, clis=False, base=base,
                      installed_lister=False)


def by(findings, name, codebase=None):
    return [f for f in findings if f.name == name and (codebase is None or f.codebase == codebase)]


def test_pairs_trackers_numpy_pin_is_read(tmp_path):
    """pairs_Tracker (registered 2026-11-13, numpy pinned 2026-11-14): its requirements.txt
    is read from its own folder, so the steward watches its one pin."""
    (tmp_path / "pairs_Tracker").mkdir()
    (tmp_path / "pairs_Tracker" / "requirements.txt").write_text("numpy==2.5.4\n")
    cov = detect.only(detect.tomllib.loads((HERE / "coverage.toml").read_text()), ["pairs_Tracker"])
    findings, problems = detect.collect(cov, {}, base=tmp_path / "GAN_ecc")
    assert problems == []
    assert [(f.codebase, f.kind, f.name, f.pinned, f.where) for f in findings] == \
        [("pairs_Tracker", "library", "numpy", "2.5.4", "pairs_Tracker/requirements.txt:1")]


# --- box 1: on today's pins it flags cryptography 46.0.7 and nothing current ---------------------

def test_todays_pins_flag_cryptography_and_nothing_current(tree):
    findings, problems = run(tree)
    assert problems == []
    not_current = [f for f in findings if f.verdict != "current"]
    assert [(f.name, f.pinned) for f in not_current] == [("cryptography", "46.0.7")], \
        [(f.name, f.verdict, f.why) for f in not_current]
    c = not_current[0]
    assert c.verdict == "out of support" and c.latest == "50.0.2"
    assert "7 known vulnerabilities" in c.why[0] and "GHSA-537c-gmf6-5ccf" in c.why[0]
    assert c.where == "GAN_ecc/harness/requirements-rounds.txt:5"
    # every pin and model was read: nothing silently skipped
    names = {(f.codebase, f.kind, f.name) for f in findings}
    for want in [("GAN_ecc", "library", "langgraph"), ("GAN_ecc", "library", "nitric"),
                 ("docs_Chatbot", "library", "langchain-core"), ("custom_Database", "library", "nitric"),
                 ("GAN_ecc", "model", "gpt-6.1-sol"), ("GAN_ecc", "model", "claude-haiku-5-5"),
                 ("GAN_ecc", "model", "gpt-6-luna"), ("docs_Chatbot", "model", "gpt-6-luna")]:
        assert want in names, want
    assert not by(findings, "pytest", "GAN_ecc")          # `pytest` with no == pin is not a pin


def test_a_replacement_column_is_never_read_as_deprecated(tree):
    """gpt-6-luna is a *replacement* on OpenAI's page: it must stay current."""
    findings, _ = run(tree)
    for f in by(findings, "gpt-6-luna"):
        assert f.verdict == "current", f.why


def test_the_model_in_effect_is_checked_not_the_file_text(tree):
    findings, _ = run(tree, environ={"TESTER_MODEL": "claude-sonnet-4-5-20250929"})
    f = by(findings, "claude-sonnet-4-5-20250929")[0]
    assert f.verdict == "deprecated (still works)" and f.breaks_at == "November 30, 2026"
    assert "overridden by the environment" in f.where and "claude-sonnet-5-5" in " ".join(f.why)
    assert not by(findings, "claude-sonnet-5-5", "GAN_ecc")


def test_a_retired_model_will_break(tree):
    findings, _ = run(tree, environ={"REVIEWER_MODEL": "claude-opus-4-1-20250805"})
    f = by(findings, "claude-opus-4-1-20250805")[0]
    assert f.verdict == "will break" and "requests fail" in f.why[0]


def test_a_deprecated_openai_model_is_found(tree):
    findings, _ = run(tree, environ={"BUILDER_MODEL": "gpt-5.1"})
    f = by(findings, "gpt-5.1")[0]
    assert f.verdict == "deprecated (still works)" and f.breaks_at == "Apr 1, 2027" and "gpt-6-sol" in f.why[0]


def test_a_source_that_does_not_answer_is_never_current(tree):
    findings, problems = run(tree, net=FixtureNet(broken={"langgraph", "anthropic", "claude.com"}))
    for f in by(findings, "langgraph"):
        assert f.verdict == "could not check"
    for f in findings:
        if f.kind == "model" and f.name.startswith("claude-"):
            assert f.verdict == "could not check"
    assert any("model page" in p for p in problems)


def test_md_tables_skip_the_separator_and_prose():
    t = detect.md_tables("intro | not a table\n\n| a | b |\n|---|:--:|\n| 1 | `x-1` |\n\nafter\n")
    assert t == [[["a", "b"], ["1", "`x-1`"]]]


# --- box 3: verdicts from written policy ---------------------------------------------------------

POL = detect.load_policy()


def lib(name="somepkg", pinned="1.2.0"):
    return detect.Finding("cb", "library", name, pinned, "x")


def facts(latest="1.2.0", vulns=(), yanked=False, status="active"):
    return {"latest": latest, "vulns": list(vulns), "yanked": yanked, "yanked_reason": "", "status": status}


W = [{"category": "DeprecationWarning", "message": "old", "where": "x:1", "origin": "o", "codebase": "cb"}]


@pytest.mark.parametrize("name,pinned,fx,warnings,verdict,breaks", [
    ("somepkg", "1.2.0", facts(), [], "current", ""),
    ("somepkg", "1.2.0", facts(latest="1.3.0"), [], "behind", ""),
    ("somepkg", "1.2.0", facts(latest="2.0.0"), [], "behind", ""),
    ("somepkg", "1.2.0", facts(vulns=[{"id": "GHSA-x", "fixed_in": ["1.2.1"]}]), [], "out of support", ""),
    ("somepkg", "1.2.0", facts(yanked=True), [], "out of support", ""),
    ("somepkg", "1.2.0", facts(status="archived"), [], "out of support", ""),
    ("somepkg", "1.2.0", facts(status="deprecated"), [], "out of support", ""),
    # no policy -> next-major: still works while the latest is 1.x, breaks once 2.0 is out
    ("somepkg", "1.2.0", facts(latest="1.9.0"), W, "deprecated (still works)", "2.0"),
    ("somepkg", "1.2.0", facts(latest="2.1.0"), W, "will break", "2.0"),
    # langchain-core: removal at 2.0 whatever the 1.x pin
    ("langchain-core", "1.7.0", facts(latest="1.9.0"), W, "deprecated (still works)", "2.0"),
    ("langchain-core", "1.7.0", facts(latest="2.0.0"), W, "will break", "2.0"),
    # cryptography x+3: a warning on 46 can mean removal at 47 at the earliest
    ("cryptography", "46.0.7", facts(latest="46.0.9"), W, "deprecated (still works)", "47.0"),
    ("cryptography", "46.0.7", facts(latest="50.0.2"), W, "will break", "47.0"),
    ("pytest", "9.1.1", facts(latest="10.0.0"), W, "will break", "10.0"),
])
def test_verdicts(name, pinned, fx, warnings, verdict, breaks):
    f = lib(name, pinned)
    detect.decide_library(f, fx, warnings, POL)
    assert (f.verdict, f.breaks_at) == (verdict, breaks), f.why


def test_every_verdict_is_one_of_the_five_plus_drifted_and_could_not_check():
    assert detect.VERDICTS == ["out of support", "drifted", "will break", "deprecated (still works)", "behind",
                               "current", "could not check"]


def test_a_package_without_a_rule_uses_the_cautious_default():
    assert POL["default"]["breaks"] == "next-major"
    assert "somepkg" not in POL.get("package", {})


def test_cli_verdicts():
    f = detect.Finding("(machine)", "cli", "codex", "0.164.0", "x", latest="0.165.1"); detect.decide_cli(f)
    assert f.verdict == "behind"
    f = detect.Finding("(machine)", "cli", "codex", "0.164.0", "x", latest="0.164.0"); detect.decide_cli(f)
    assert f.verdict == "current"
    f = detect.Finding("(machine)", "cli", "nitric", "", "x", latest="1.0"); detect.decide_cli(f)
    assert f.verdict == "could not check"


def test_github_latest_reads_the_tag():
    assert detect.latest_cli("github:nitrictech/cli", FixtureNet())[0] == "9.9.9"   # the made-up fixture tag
