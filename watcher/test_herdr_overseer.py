from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import herdr_overseer as run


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
