"""DoD box 4: a hit becomes an UPDATE NOTE and a steward branch, never main."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import note  # noqa: E402

DOCS_CHATBOT = Path(os.environ.get("GAN_DOCS_CHATBOT", HERE.parent.parent / "docs_Chatbot"))
sys.path.insert(0, str(DOCS_CHATBOT))
from docs_chat.models import StubChatModel  # noqa: E402

FIX = HERE / "fixtures"
CL = "https://cryptography.io/en/latest/changelog/"
FINDING = {"codebase": "GAN_ecc", "kind": "library", "name": "cryptography", "pinned": "46.0.7",
           "where": "GAN_ecc/harness/requirements-rounds.txt:7", "latest": "50.0.2", "verdict": "out of support",
           "why": ["7 known vulnerabilities in 46.0.7 (GHSA-537c-gmf6-5ccf, ...)"],
           "sources": ["https://pypi.org/pypi/cryptography/46.0.7/json"], "breaks_at": ""}


class Net:
    def __init__(self, changelog=True):
        self.changelog = changelog
        self.texts = []

    def json(self, url, accept="application/json"):
        assert url == "https://pypi.org/pypi/cryptography/json", url
        return {"info": {"version": "50.0.2", "project_urls": {"changelog": CL} if self.changelog else {}}}

    def text(self, url):
        self.texts.append(url)
        return (FIX / "cryptography-CHANGELOG.rst").read_text()


def test_between_takes_only_the_versions_in_the_jump():
    part = note.between((FIX / "cryptography-CHANGELOG.rst").read_text(), "50.0.2", "46.0.7")
    assert part.startswith("50.0.2 - 2026-09-30")
    assert "32-bit Windows has been removed" in part        # 49.0.0, inside the jump
    assert "46.0.7 - 2026-04-07" not in part                # the version we already have
    assert "51.0.0" not in part                             # unreleased, past the target


def test_the_note_is_facts_then_one_model_call_from_fetched_notes_only(tmp_path):
    (tmp_path / "harness").mkdir()
    (tmp_path / "harness" / "sealed.py").write_text("import keyring\nfrom cryptography.fernet import Fernet, InvalidToken\n")
    reply = ("### WHAT CHANGED\nDSA deprecated (" + CL + ").\nSee also https://example.com/blog for more.\n"
             "### DOES OUR CODE NEED TO CHANGE\nNo: harness/sealed.py:2 uses Fernet only (" + CL + ").\n"
             "### WHAT ELSE TO UPDATE\nNothing.")
    model = StubChatModel(replies=[reply])
    text, meta = note.write_note(FINDING, "50.0.2", {"name": "GAN_ecc"}, tmp_path, Net(), model, "stub", "2026-10-24")
    assert len(model.calls) == 1 and meta["model_called"]
    prompt = model.calls[0]["prompt"]
    assert f"=== RELEASE NOTES: {CL} ===" in prompt and "50.0.2 - 2026-09-30" in prompt
    assert "harness/sealed.py:2: from cryptography.fernet import Fernet, InvalidToken" in prompt
    assert "46.0.7 - 2026-04-07" not in prompt
    # facts come from the report, before the model's section
    assert text.index("## The facts") < text.index("## What changed")
    assert "`cryptography==46.0.7` → `cryptography==50.0.2`" in text and "7 known vulnerabilities" in text
    # the unfetched link is removed and listed
    assert meta["flagged"] == ["https://example.com/blog"]
    assert "https://example.com/blog for more" not in text and "[unverified: not fetched]" in text


def test_no_release_notes_means_no_model_call(tmp_path):
    model = StubChatModel(replies=["never"])
    text, meta = note.write_note(FINDING, "50.0.2", {"name": "GAN_ecc"}, tmp_path, Net(changelog=False), model,
                                 "stub", "2026-10-24")
    assert model.calls == [] and not meta["model_called"]
    assert "no model was asked" in text


# --- the branch: built from HEAD, main and the working folder untouched -----------------------------

def git(repo, *a):
    return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    (r / "harness").mkdir(parents=True)
    (r / "harness" / "requirements-rounds.txt").write_text("langgraph==1.2.17\ncryptography==46.0.7\n")
    git(tmp_path, "init", "-q", "-b", "main", str(r))
    git(r, "-c", "user.name=t", "-c", "user.email=t@t", "add", "-A")
    git(r, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base")
    return r


def test_pin_branch_changes_one_line_on_a_new_branch_only(repo):
    os.environ.setdefault("GIT_AUTHOR_NAME", "t"); os.environ.setdefault("GIT_AUTHOR_EMAIL", "t@t")
    os.environ.setdefault("GIT_COMMITTER_NAME", "t"); os.environ.setdefault("GIT_COMMITTER_EMAIL", "t@t")
    main_before = git(repo, "rev-parse", "main")
    (repo / "harness" / "requirements-rounds.txt").write_text("langgraph==1.2.17\ncryptography==46.0.7\n# my edit\n")
    c = note.pin_branch(repo, "harness/requirements-rounds.txt", 2, "cryptography==46.0.7", "cryptography==50.0.2",
                        "steward/cryptography-50.0.2", "steward: cryptography 46.0.7 -> 50.0.2\n")
    assert git(repo, "rev-parse", "main") == main_before                       # main untouched
    assert git(repo, "branch", "--show-current") == "main"                     # still on main
    assert "# my edit" in (repo / "harness" / "requirements-rounds.txt").read_text()   # working folder untouched
    assert git(repo, "show", "steward/cryptography-50.0.2:harness/requirements-rounds.txt") == \
        "langgraph==1.2.17\ncryptography==50.0.2"
    diff = git(repo, "diff", "--stat", "main", "steward/cryptography-50.0.2")
    assert "1 file changed, 1 insertion(+), 1 deletion(-)" in diff
    # byte for byte: only the pin changed, every line ending kept as HEAD has it
    old = subprocess.run(["git", "-C", str(repo), "show", "main:harness/requirements-rounds.txt"], capture_output=True).stdout
    new = subprocess.run(["git", "-C", str(repo), "show", "steward/cryptography-50.0.2:harness/requirements-rounds.txt"],
                         capture_output=True).stdout
    assert new == old.replace(b"cryptography==46.0.7", b"cryptography==50.0.2")
    with pytest.raises(RuntimeError, match="already exists"):
        note.pin_branch(repo, "harness/requirements-rounds.txt", 2, "cryptography==46.0.7", "cryptography==50.0.2",
                        "steward/cryptography-50.0.2", "again\n")


def test_pin_branch_keeps_crlf_endings(repo):
    (repo / "harness" / "win.txt").write_bytes(b"a==1.0\r\ncryptography==46.0.7\r\nb==2.0\r\n")
    git(repo, "-c", "core.autocrlf=false", "-c", "user.name=t", "-c", "user.email=t@t", "add", "harness/win.txt")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "crlf")
    os.environ.setdefault("GIT_AUTHOR_NAME", "t"); os.environ.setdefault("GIT_AUTHOR_EMAIL", "t@t")
    os.environ.setdefault("GIT_COMMITTER_NAME", "t"); os.environ.setdefault("GIT_COMMITTER_EMAIL", "t@t")
    note.pin_branch(repo, "harness/win.txt", 2, "cryptography==46.0.7", "cryptography==50.0.2", "steward/w", "m\n")
    new = subprocess.run(["git", "-C", str(repo), "show", "steward/w:harness/win.txt"], capture_output=True).stdout
    assert new == b"a==1.0\r\ncryptography==50.0.2\r\nb==2.0\r\n"


def test_pin_branch_refuses_a_pin_that_is_not_committed(repo):
    with pytest.raises(RuntimeError, match="does not hold"):
        note.pin_branch(repo, "harness/requirements-rounds.txt", 1, "cryptography==46.0.7", "cryptography==50.0.2",
                        "steward/x", "m\n")


def test_the_gate_runs_on_the_branch_in_a_worktree(repo):
    os.environ.setdefault("GIT_AUTHOR_NAME", "t"); os.environ.setdefault("GIT_AUTHOR_EMAIL", "t@t")
    os.environ.setdefault("GIT_COMMITTER_NAME", "t"); os.environ.setdefault("GIT_COMMITTER_EMAIL", "t@t")
    note.pin_branch(repo, "harness/requirements-rounds.txt", 2, "cryptography==46.0.7", "cryptography==50.0.2",
                    "steward/cryptography-50.0.2", "m\n")
    check = ["$HOST_PYTHON", "-c",
             "import pathlib,sys; t=pathlib.Path('harness/requirements-rounds.txt').read_text(); "
             "sys.exit(0 if 'cryptography==50.0.2' in t else 1)"]
    ok, log = note.run_gate(repo, "steward/cryptography-50.0.2", {"gate": [check]})
    assert ok, log                                          # it ran against the branch's file, not main's
    bad = ["$HOST_PYTHON", "-c", "import sys; sys.exit(3)"]
    ok, log = note.run_gate(repo, "steward/cryptography-50.0.2", {"gate": [bad, check]})
    assert not ok and "exit 3" in log and log.count("$ ") == 1   # stops at the first failure
    assert git(repo, "worktree", "list").count("\n") == 0        # the worktree is gone again


# --- the whole command: merge is suggested only after a passing gate --------------------------------

def setup_main(tmp_path, repo, gate_exit, monkeypatch):
    os.environ.setdefault("GIT_AUTHOR_NAME", "t"); os.environ.setdefault("GIT_AUTHOR_EMAIL", "t@t")
    os.environ.setdefault("GIT_COMMITTER_NAME", "t"); os.environ.setdefault("GIT_COMMITTER_EMAIL", "t@t")
    report = tmp_path / "report.json"
    report.write_text(json.dumps({"findings": [dict(FINDING, where="GAN_ecc/harness/requirements-rounds.txt:2")]}))
    cov = tmp_path / "coverage.toml"
    gate = f'[["$HOST_PYTHON", "-c", "import sys; sys.exit({gate_exit})"]]'
    cov.write_text(f'[[codebase]]\nname = "GAN_ecc"\nroot = "{repo.as_posix()}"\ngate = {gate}\n'
                   f'[[codebase]]\nname = "docs_Chatbot"\nroot = "{repo.as_posix()}"\n')
    monkeypatch.setattr(note, "docs_chatbot_model", lambda root: (None, "stub"))
    monkeypatch.setattr(note, "write_note", lambda *a, **k: ("# NOTE\n", {"flagged": []}))
    monkeypatch.setattr(note, "HERE", tmp_path)
    return ["--report", str(report), "--pick", "cryptography", "--coverage", str(cov)]


def written(tmp_path):
    return next((tmp_path / "notes").glob("*.md")).read_text()


def test_a_failed_gate_never_suggests_merging(tmp_path, repo, monkeypatch):
    args = setup_main(tmp_path, repo, 1, monkeypatch)
    assert note.main(args + ["--branch", "--gate"]) == 0
    t = written(tmp_path)
    assert "## Gate: FAILED" in t and "Do not merge" in t and "merge --no-ff" not in t


def test_a_passed_gate_suggests_the_merge(tmp_path, repo, monkeypatch):
    args = setup_main(tmp_path, repo, 0, monkeypatch)
    assert note.main(args + ["--branch", "--gate"]) == 0
    t = written(tmp_path)
    assert "## Gate: PASSED" in t and "merge --no-ff steward/cryptography-50.0.2" in t


def test_rerun_the_gate_or_rebuild_an_existing_branch(tmp_path, repo, monkeypatch):
    args = setup_main(tmp_path, repo, 0, monkeypatch)
    assert note.main(args + ["--branch"]) == 0
    first = git(repo, "rev-parse", "steward/cryptography-50.0.2")
    assert "The gate has not run" in written(tmp_path)
    assert note.main(args + ["--branch"]) == 2                     # refuses to overwrite
    assert note.main(args + ["--gate"]) == 0                       # the gate alone, on the existing branch
    assert "## Gate: PASSED" in written(tmp_path)
    (repo / "harness" / "fix.txt").write_text("a harness fix on main\n")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "add", "-A")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "fix on main")
    assert note.main(args + ["--branch", "--replace", "--gate"]) == 0
    assert git(repo, "rev-parse", "steward/cryptography-50.0.2") != first
    assert git(repo, "show", "steward/cryptography-50.0.2:harness/fix.txt") == "a harness fix on main"
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "merge", "-q", "--no-ff", "-m", "m", "steward/cryptography-50.0.2")
    assert note.main(args + ["--branch", "--replace"]) == 2         # a merged branch is never replaced


# --- pulled-in packages (Steward-Installed box 2) ------------------------------------------------------

BLOCKED = {"codebase": "GAN_ecc", "kind": "dependency", "name": "protobuf", "pinned": "4.23.3",
           "where": "GAN_ecc/nitric; docs_Chatbot/venv", "latest": "5.29.6", "verdict": "out of support",
           "why": ["4 known vulnerabilities in 4.23.3 (GHSA-8qvm-5x2c-j2w7, GHSA-7gcm-g887-7qv7, PYSEC-2026-1806, PYSEC-2026-1805)",
                   "pulled in by nitric → protobuf", "nitric 1.2.4 requires protobuf==4.23.3",
                   "BLOCKED: the first fixed version is 5.29.6. nitric 1.2.4 (pinned) requires protobuf==4.23.3, "
                   "and even its latest release, 1.2.4, requires protobuf==4.23.3"],
           "sources": [], "breaks_at": "", "blocked": True, "moves": {}}


def dep_setup(tmp_path, repo, finding, monkeypatch, gate_exit=0):
    os.environ.setdefault("GIT_AUTHOR_NAME", "t"); os.environ.setdefault("GIT_AUTHOR_EMAIL", "t@t")
    os.environ.setdefault("GIT_COMMITTER_NAME", "t"); os.environ.setdefault("GIT_COMMITTER_EMAIL", "t@t")
    report = tmp_path / "report.json"
    report.write_text(json.dumps({"findings": [finding]}))
    cov = tmp_path / "coverage.toml"
    cov.write_text(
        f'[[codebase]]\nname = "GAN_ecc"\nroot = "{repo.as_posix()}"\nrequirements = ["harness/requirements-rounds.txt"]\n'
        f'gate = [["$HOST_PYTHON", "-c", "import sys; sys.exit({gate_exit})"]]\n'
        'venvs = [ { name = "rounds", python = ["x"], pins = ["harness/requirements-rounds.txt"] }, '
        '{ name = "nitric", python = ["y"], pins = ["harness/nitric_pytest.py"] } ]\n')
    monkeypatch.setattr(note, "HERE", tmp_path)
    return ["--report", str(report), "--pick", finding["name"], "--coverage", str(cov)]


def test_a_blocked_dependency_gets_options_and_no_branch(tmp_path, repo, monkeypatch, capsys):
    args = dep_setup(tmp_path, repo, BLOCKED, monkeypatch)
    assert note.main(args + ["--branch"]) == 0
    t = written(tmp_path)
    assert "BLOCKED" in t and "No branch is made" in t
    assert "1. **Wait for nitric**" in t and "2. **Override at our own risk" in t and "3. **Move off nitric" in t
    assert "https://osv.dev/vulnerability/GHSA-8qvm-5x2c-j2w7" in t
    assert not git(repo, "branch", "--list", "steward/*")
    assert "no branch is made" in capsys.readouterr().out


def test_a_movable_dependency_gets_constraint_pins_on_a_branch(tmp_path, repo, monkeypatch):
    movable = dict(BLOCKED, name="opentelemetry-api", pinned="1.27.0", latest="1.45.1", blocked=False,
                   where="GAN_ecc/rounds; GAN_ecc/nitric",
                   why=["1 known vulnerabilities in 1.27.0 (GHSA-xcq7-p3pf-p88h)", "can move only together with its parents"],
                   moves={"opentelemetry-api": "1.45.1", "opentelemetry-sdk": "1.45.1"})
    args = dep_setup(tmp_path, repo, movable, monkeypatch)
    assert note.main(args + ["--branch", "--gate"]) == 0
    t = written(tmp_path)
    new = git(repo, "show", "steward/opentelemetry-api-1.45.1:harness/requirements-rounds.txt")
    assert new.startswith("langgraph==1.2.17\ncryptography==46.0.7\n")           # the old lines untouched
    assert "opentelemetry-api==1.45.1   # steward: constraint" in new and "opentelemetry-sdk==1.45.1" in new
    assert "### Gate: PASSED" in t and "merge --no-ff steward/opentelemetry-api-1.45.1" in t
    # the nitric venv is built by code (SDK_PIN), so that part goes to the run's plan, not a pin line
    assert "**Needs a code change**" in t and "GAN_ecc/harness/nitric_pytest.py" in t
