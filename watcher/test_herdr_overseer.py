from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import herdr_overseer as run


class CodexLaunchTest(unittest.TestCase):
    approved = {
        "gan-memory": {
            # Andrew 2026-12-03: "yes stage a3 with the commit". Match the exact read-only list.
            "harness", "harness_section", "pins", "symbols", "fsdag", "skills", "skill",
            "lookup_stats", "cold_index", "cold_get", "find_solution", "journal_index",
            "journal", "find_spec", "spec", "spec_index", "find_note",
        },
        "gan-watcher": {"watcher_status", "list_schedules", "check_result"},
        "linux-vm": {"linux_status"},
        "gan-approvals": {"sign_fix"},
        "gan-staging": set(),
    }

    def setUp(self):
        self.args = run.native_args("codex")
        self.overrides = [
            self.args[index + 1] for index, arg in enumerate(self.args) if arg == "-c"
        ]
        self.config = dict(override.split("=", 1) for override in self.overrides)

    def test_codex_preapproves_only_the_allowlist(self):
        expected = [
            f'mcp_servers.{server}.tools.{tool}.approval_mode="approve"'
            for server, tools in self.approved.items()
            for tool in tools
        ]
        actual = [override for override in self.overrides if ".tools." in override]
        self.assertCountEqual(actual, expected)
        self.assertNotIn("default_tools_approval_mode", " ".join(self.args))

    def test_codex_keeps_launch_restrictions_with_on_request_approval(self):
        for flag, value in (
            ("--ask-for-approval", "on-request"), ("--sandbox", "read-only"),
            ("--disable", "hooks"), ("--model", "gpt-6.2-sol"),
        ):
            self.assertEqual(self.args.count(flag), 1)
            self.assertEqual(self.args[self.args.index(flag) + 1], value)
        self.assertNotIn("never", self.args)
        self.assertEqual(Path(self.args[0]), run.REPO / (
            "research/runs/_tools/codex-cli-0.172.0/node_modules/@openai/codex-win32-x64/"
            "vendor/x86_64-pc-windows-msvc/bin/codex.exe"
        ))
        self.assertEqual(json.loads(self.config["mcp_servers.gan-approvals.args"])[1:], ["--fix-only"])
        self.assertEqual(json.loads(self.config["mcp_servers.gan-watcher.args"])[1:], ["--planner"])
        self.assertEqual(json.loads(self.config["mcp_servers.linux-vm.args"])[1:], ["--status-only"])

    def test_approved_tools_are_in_the_launched_catalogs(self):
        request = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}) + "\n"
        # The bridge's registered command uses the same watcher venv as gan-memory.
        bridge_command = self.config["mcp_servers.gan-memory.command"]
        for server, approved in self.approved.items():
            with self.subTest(server=server):
                prefix = f"mcp_servers.{server}"
                command = json.loads(self.config.get(f"{prefix}.command", bridge_command))
                args = json.loads(self.config[f"{prefix}.args"])
                result = subprocess.run(
                    [command, *args], input=request, capture_output=True, text=True,
                    check=True, timeout=15,
                )
                exposed = {tool["name"] for tool in json.loads(result.stdout)["result"]["tools"]}
                self.assertLessEqual(approved, exposed)
                if server == "gan-memory":
                    self.assertEqual(approved, exposed)


class GateTest(unittest.TestCase):
    def test_inherited_lock_survives_launcher_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "herdr-overseer.lock"
            with run.ProviderGate(path) as owner:
                self.assertIsNotNone(owner.handle)
                with run.ProviderGate(path) as peer:
                    self.assertIsNone(peer.handle)
                child = owner.start([sys.executable, "-c", "import time; time.sleep(3)"], tmp)
            try:
                with run.ProviderGate(path) as peer:
                    self.assertIsNone(peer.handle)
                child.wait(timeout=8)
                with run.ProviderGate(path) as peer:
                    self.assertIsNotNone(peer.handle)
            finally:
                if child.poll() is None:
                    child.terminate()
                    child.wait()

    def test_quota_is_provider_specific_and_expires(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "overview-data.json"
            path.write_text(json.dumps({"quotas": [{
                "provider": "anthropic",
                "windows": [{"used_percent": 100, "resets_at": "2030-01-02T00:00:00+00:00"}],
            }]}))
            before = datetime(2030, 1, 1, tzinfo=timezone.utc)
            after = datetime(2030, 1, 3, tzinfo=timezone.utc)
            self.assertEqual(run.quota_reset(path, "anthropic", before).day, 2)
            self.assertIsNone(run.quota_reset(path, "anthropic", after))
            self.assertIsNone(run.quota_reset(path, "openai-codex", before))

    def test_journal_task_change_and_project_completion(self):
        with tempfile.TemporaryDirectory() as tmp:
            journal = Path(tmp)
            resume = journal / "_Resume.md"
            board = journal / "_Board.md"
            resume.write_text('---\nwip: "[[Project]]"\nnext_action: "first"\n---\n')
            board.write_text('## Doing (max 1)\n\n**[[Project]]** doing\n\n## Shipped\n\n- [[Project]] older release\n')
            self.assertEqual(run.journal_scope(journal), ("[[Project]]", "first", False))
            resume.write_text('---\nwip: "[[Project]]"\nnext_action: "second"\n---\n')
            self.assertEqual(run.journal_scope(journal), ("[[Project]]", "second", False))
            board.write_text('## Doing (max 1)\n\n## Shipped\n\n- [[Project]] shipped\n')
            self.assertEqual(run.journal_scope(journal), ("[[Project]]", "second", True))
            resume.write_text('---\nwip: ')
            self.assertIsNone(run.journal_scope(journal))

    def child(self):
        child = Mock()
        child.poll.return_value = None
        child.wait.side_effect = [subprocess.TimeoutExpired("test", 5), 0]
        return child

    def test_rollover_and_completion_close_idle_native_chat(self):
        for finished, expected, status in [(False, "next", "idle"), (True, "finished", "done")]:
            child = self.child()
            child.poll.side_effect = [None, None, 0]
            scope = ("Project", "second", finished)
            with patch.object(run, "journal_scope", return_value=scope), patch.object(run, "quota_reset", return_value=None), patch.object(run, "pane_info", return_value={"agent": "codex", "agent_status": status}), patch.object(run, "herdr", side_effect=["› Ask Codex to do anything\n GPT-6.2-Sol", ""]):
                self.assertEqual(run.monitor(child, "pane", "codex", ("Project", "first", False)), (expected, scope))
            child.terminate.assert_not_called()

    def test_usage_notice_closes_and_draft_is_not_treated_as_empty(self):
        self.assertFalse(run.empty_prompt("❯ my draft\n──────────", "claude"))
        self.assertFalse(run.empty_prompt("›\n my draft\n GPT-6.2-Sol", "codex"))
        child = self.child()
        scope = ("Project", "first", False)
        with patch.object(run, "journal_scope", return_value=scope), patch.object(run, "quota_reset", return_value=None), patch.object(run, "pane_info", return_value={"agent": "claude", "agent_status": "blocked"}), patch.object(run, "herdr", return_value="⎿ You've hit your limit · resets 10pm"):
            self.assertEqual(run.monitor(child, "pane", "claude", scope), ("limit", None))
        child.terminate.assert_called_once()


if __name__ == "__main__":
    unittest.main()


import pytest  # noqa: E402

ov = run


# 2026-12-01 (job prefill-and-reopen): Claude was killed at the 1:16 AM usage limit and left the pane's console
# in raw mode with encoded keys; the standby prompt then ignored every Enter until a bare LF was sent.
class FakeConsole:
    def __init__(self, mode):
        self.mode, self.set = mode, []

    def GetStdHandle(self, n):
        return 7

    def GetConsoleMode(self, handle, ref):
        ref._obj.value = self.mode
        return 1

    def SetConsoleMode(self, handle, mode):
        self.set.append(mode)
        self.mode = mode
        return 1


def test_restore_terminal_turns_line_input_echo_back_on_and_plain_keys():
    import io
    out, console = io.StringIO(), FakeConsole(0x0001 | 0x0200)      # raw: no line, no echo, VT input
    assert ov.restore_terminal(out, console) == 0x0007
    assert console.set == [0x0007]
    assert "\x1b[<10u" in out.getvalue() and "\x1b[?9001l" in out.getvalue() and "\x1b[>4;0m" in out.getvalue()


def test_restore_terminal_leaves_a_cooked_console_alone():
    import io
    console = FakeConsole(0x01E7)
    assert ov.restore_terminal(io.StringIO(), console) == 0x01E7 and console.set == []


@pytest.mark.parametrize("raw, answer", [
    ("", ""), ("\x1b[13u", ""), ("\x1b[13;28;13;1;0;1_\x1b[13;28;13;0;0;1_", ""), ("\r\r", ""),
    (" Q ", "q"), ("\x1b[113uq", "q"), ("plan it", "plan it"),
])
def test_an_encoded_enter_at_standby_is_enter(raw, answer):
    assert ov.standby_answer(raw) == answer
