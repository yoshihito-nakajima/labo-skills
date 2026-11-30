from contextlib import closing, redirect_stdout
from datetime import datetime, timedelta, timezone
import json
from io import StringIO
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/long-run-rounds/scripts"))
import codex_round_metrics as metrics
import wait_codex_worker as wait


class RoundBudgetTest(unittest.TestCase):
    def test_live_policy_supersedes_stale_argument_only_for_selected_thread(self):
        with tempfile.TemporaryDirectory() as directory:
            policy = Path(directory) / "policy.json"
            self.assertEqual(wait.effective_stop_at(policy, "run", 0), 0)
            policy.write_text('{"run": 81}')
            self.assertEqual(wait.effective_stop_at(policy, "run", 0), 81)
            self.assertEqual(wait.effective_stop_at(policy, "other", 20), 20)
            policy.write_text('{"run": 75.0}')
            self.assertEqual(wait.effective_stop_at(policy, "run", 0), 75)
            policy.write_text('{"run": null}')
            with self.assertRaises(ValueError):
                wait.effective_stop_at(policy, "run", None)

    def test_wait_stops_at_current_policy_threshold(self):
        with tempfile.TemporaryDirectory() as directory:
            policy = Path(directory) / "policy.json"
            policy.write_text('{"run": 75}')
            db = sqlite3.connect(":memory:")
            db.execute("CREATE TABLE thread_goals (thread_id, status)")
            db.execute("INSERT INTO thread_goals VALUES ('run', 'active')")
            now = datetime.now(timezone.utc)
            with patch.object(wait, "connect", return_value=db), \
                    patch.object(wait, "weekly_policy_path", return_value=policy), \
                    patch.object(wait, "usage_paths", return_value=()), \
                    patch.object(wait, "worker_rollout", return_value=Path("worker.jsonl")), \
                    patch.object(wait, "weekly_usage", return_value=(75, now, now + timedelta(days=1))):
                code, message = wait.wait_for_boundary("run", "worker", 0, 1, set())
            self.assertEqual(code, 3)
            self.assertEqual(message, "WEEKLY_STOP worker=worker remaining=75% stop_at=75%")

    def test_wait_without_worker_uses_live_policy_without_intermediate_output(self):
        now = datetime.now(timezone.utc)
        reset = now + timedelta(days=1)
        db = unittest.mock.MagicMock()
        db.execute.return_value.fetchone.return_value = ("active",)
        out = StringIO()
        with patch.object(wait, "connect", return_value=db), \
                patch.object(wait, "weekly_policy_path", return_value=None), \
                patch.object(wait, "usage_paths", return_value=()), \
                patch.object(wait, "weekly_usage", side_effect=[(51, now, reset), (35, now, reset)]), \
                patch.object(wait, "effective_stop_at", return_value=35), \
                patch.object(wait, "worker_rollout") as worker, \
                patch.object(wait.time, "sleep") as sleep, redirect_stdout(out):
            code, message = wait.wait_for_boundary("run", None, 50, 900, set())
        self.assertEqual((code, message), (3, "WEEKLY_STOP remaining=35% stop_at=35%"))
        worker.assert_not_called()
        sleep.assert_called_once_with(30)
        self.assertEqual(out.getvalue(), "")

    def test_wait_without_worker_returns_when_goal_pauses(self):
        db = unittest.mock.MagicMock()
        db.execute.return_value.fetchone.return_value = ("paused",)
        with patch.object(wait, "connect", return_value=db), \
                patch.object(wait, "weekly_policy_path", return_value=None), \
                patch.object(wait, "usage_paths", return_value=()), \
                patch.object(wait, "weekly_usage") as usage:
            code, message = wait.wait_for_boundary("run", None, 35, 900, set())
        self.assertEqual((code, message), (5, "GOAL_INACTIVE goal=paused"))
        usage.assert_not_called()

    def test_metrics_deduplicate_usage_and_count_compaction(self):
        now = datetime.now(timezone.utc)
        with tempfile.TemporaryDirectory() as directory:
            history = Path(directory) / "run.jsonl"
            usage = {"timestamp": now.isoformat(), "type": "token_usage_record", "payload": {
                "response_id": "r", "usage": {"input_tokens": 900, "cached_input_tokens": 600}}}
            compaction = {"timestamp": now.isoformat(), "type": "compacted", "payload": {}}
            history.write_text("".join(json.dumps(x) + "\n" for x in (usage, usage, compaction)))
            with patch.object(metrics, "threads", return_value=[("run", str(history), None)]):
                report = metrics.collect("run", now, now + timedelta(minutes=1), Path(directory))
            self.assertEqual(report["usage"]["parent"]["fresh_input"], 300)
            self.assertEqual(report["usage"]["parent"]["calls"], 1)
            self.assertEqual(report["parent_context"]["median_input"], 900)
            self.assertEqual(report["parent_tools"]["compactions"], 1)
            self.assertEqual(len(metrics.compact(report).splitlines()), 4)

    def test_weekly_probe_displays_mismatch_and_uses_effective_policy(self):
        now = datetime.now(timezone.utc)
        args = ["wait", "--thread", "12345678-1234-4234-8234-123456789abc",
                "--weekly-remaining", "--expect-stop-at-remaining", "75"]
        for effective, code in ((0, 0), (75, 3)):
            with self.subTest(effective=effective):
                out = StringIO()
                with patch.object(sys, "argv", args), patch.object(wait, "usage_paths", return_value=()), \
                        patch.object(wait, "weekly_policy_path", return_value=None), \
                        patch.object(wait, "effective_stop_at", return_value=effective), \
                        patch.object(wait, "weekly_usage", return_value=(71, now, now + timedelta(days=1))), \
                        redirect_stdout(out), self.assertRaises(SystemExit) as finish:
                    wait.main()
                self.assertEqual(finish.exception.code, code)
                self.assertIn(f"stop_at={effective}%", out.getvalue())
                self.assertEqual("policy_mismatch=yes expected_stop_at=75%" in out.getvalue(), effective == 0)


if __name__ == "__main__":
    unittest.main()
