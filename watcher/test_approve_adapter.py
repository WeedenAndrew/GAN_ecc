"""approve_adapter / sign_adapter mirror approve_job / sign_job: exact hash or refuse."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

import approvals_mcp as am
import approve_adapter as aa

WATCHER = Path(__file__).resolve().parent


@pytest.fixture
def home(tmp_path, monkeypatch):
    root = tmp_path / "adapters"
    shutil.copytree(aa.adapters.HERE / "dart", root / "dart", ignore=shutil.ignore_patterns("probe-runs"))
    monkeypatch.setattr(aa.adapters, "HERE", root)
    return root


def test_sign_refuses_a_mismatched_hash_and_signs_the_shown_one(home):
    sha = aa.adapters.digest(home / "dart")
    assert aa.sign_adapter("dart", "0" * 64, "ok").startswith("REFUSED: the adapter's hash is now")
    assert not (home / aa.adapters.LEDGER).exists(), "a refusal writes nothing"
    out = aa.sign_adapter("dart", sha, "Andrew approved with approve-adapter.cmd")
    assert out.startswith("signed: " + sha + "  dart  ")
    assert aa.adapters.load("dart").root.name == "dart"
    assert aa.sign_adapter("dart", sha, "again").startswith("already signed")
    assert len((home / aa.adapters.LEDGER).read_text().splitlines()) == 1


def test_sign_refuses_bad_names_and_quotes(home):
    sha = aa.adapters.digest(home / "dart")
    assert aa.sign_adapter("../dart", sha, "ok").startswith("REFUSED: bad adapter language")
    assert aa.sign_adapter("missing", sha, "ok").startswith("REFUSED: no adapter")
    assert aa.sign_adapter("dart", sha, 'say "yes"').startswith("REFUSED")


def test_mcp_sign_adapter_records_andrews_words(home):
    sha = aa.adapters.digest(home / "dart")
    assert am.sign_adapter("dart", "f" * 64, "yes sign it").startswith("REFUSED")
    out = am.sign_adapter("dart", sha, "yes sign it")
    assert out.startswith("signed:") and "Andrew in the Overseer chat: 'yes sign it'" in out


def mcp(*args):
    req = "\n".join(json.dumps(r) for r in (
        {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
         "params": {"name": "sign_adapter", "arguments": {"language": "nope", "expected_sha": "0", "andrew_words": "x"}}})) + "\n"
    out = subprocess.run([sys.executable, str(WATCHER / "approvals_mcp.py"), *args], input=req,
                         capture_output=True, text=True, timeout=60).stdout.splitlines()
    return [json.loads(line)["result"] for line in out]


def test_mcp_serves_sign_adapter_only_to_the_claude_overseer():
    listed, called = mcp()
    assert "sign_adapter" in [t["name"] for t in listed["tools"]]
    assert called["isError"] and "REFUSED" in called["content"][0]["text"]
    listed, called = mcp("--fix-only")
    assert [t["name"] for t in listed["tools"]] == ["sign_fix"]
    assert called["content"][0]["text"] == "Tool unavailable"


def test_sign_adapter_is_never_pre_allowed():
    text = (WATCHER / "start-herdr-claude.ps1").read_text(encoding="utf-8")
    assert "sign_adapter" not in text and "mcp__gan-approvals__*" not in text


def test_approve_adapter_cmd_is_crlf_and_signs_the_shown_hash():
    raw = (WATCHER / "approve-adapter.cmd").read_bytes()
    assert b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b"")
    text = raw.decode()
    assert "choice /c YN" in text and "--sign %SHA%" in text
