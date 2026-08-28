"""Phase 2 substrate tests."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from brain import recall, reindex
from dispatch import deploy_run, read_dispatch, write_dispatch
from dispatch_queue import consume_dispatch, list_dispatches
from janitor import tick
from store import connect, consume_approval, open_approval, pending_approval
from tracker_sync import export_tracker, tracker_is_stale
from work_orders import claim_work_order, create_work_order, get_work_order, reap_expired_leases


class P2SubstrateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.wr = Path(self.tmp.name)
        (self.wr / "MODE.md").write_text("mode: build\n", encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_dispatch_queue_survives_overwrite(self) -> None:
        write_dispatch(self.wr, {"action": "deploy", "task_id": "T-1", "n": 1})
        write_dispatch(self.wr, {"action": "deploy", "task_id": "T-2", "n": 2})
        rows = list_dispatches(self.wr, unconsumed_only=True)
        self.assertEqual(len(rows), 2)
        latest = read_dispatch(self.wr)
        self.assertEqual(latest["task_id"], "T-2")
        consumed = consume_dispatch(self.wr, rows[0]["id"])
        self.assertIsNotNone(consumed)
        after = read_dispatch(self.wr)
        self.assertEqual(after["task_id"], "T-1")

    def test_work_order_atomic_claim(self) -> None:
        create_work_order(self.wr, kind="exam", status="queued", work_order_id="WO-1", exam_id="EX-1")
        create_work_order(self.wr, kind="exam", status="queued", work_order_id="WO-2", exam_id="EX-2")
        first = claim_work_order(self.wr, holder="friday", kind="exam")
        second = claim_work_order(self.wr, holder="edith", kind="exam")
        self.assertEqual(first["id"], "WO-1")
        self.assertEqual(first["status"], "running")
        self.assertEqual(second["id"], "WO-2")

    def test_lease_reap(self) -> None:
        wo = create_work_order(self.wr, kind="internal", status="running", work_order_id="WO-R")

        past = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
        conn = connect(self.wr)
        conn.execute(
            "UPDATE work_orders SET lease_holder='ghost', lease_expires_at=? WHERE id=?",
            (past, wo["id"]),
        )
        conn.commit()
        conn.close()
        reaped = reap_expired_leases(self.wr)
        self.assertIn("WO-R", reaped)
        row = get_work_order(self.wr, "WO-R")
        self.assertEqual(row["status"], "queued")

    def test_push_grant_approval(self) -> None:
        row = open_approval(self.wr, kind="pre_push", reason="push jarvis/p2")
        self.assertEqual(row["status"], "pending")
        pending = pending_approval(self.wr, kind="pre_push")
        self.assertIsNotNone(pending)
        consumed = consume_approval(self.wr, kind="pre_push")
        self.assertEqual(consumed["status"], "consumed")
        self.assertIsNone(pending_approval(self.wr, kind="pre_push"))

    def test_push_grant_db_then_file_consume(self) -> None:
        """Simulates guard-push consume order: DB first, then PUSH_GRANT file."""
        row = open_approval(self.wr, kind="pre_push", reason="push feat-x")
        grant = self.wr / "run" / "PUSH_GRANT"
        grant.parent.mkdir(parents=True, exist_ok=True)
        grant.write_text("push feat-x\n", encoding="utf-8")
        consumed = consume_approval(self.wr, kind="pre_push")
        self.assertIsNotNone(consumed)
        self.assertEqual(consumed["id"], row["id"])
        self.assertEqual(consumed["status"], "consumed")
        self.assertIsNotNone(consumed["consumed_at"])
        grant.unlink()
        self.assertFalse(grant.exists())
        self.assertIsNone(pending_approval(self.wr, kind="pre_push"))

    def test_hook_consume_marks_approval_consumed(self) -> None:
        """Live hook path: granted push consumes control.db approval + file token."""
        kit = Path(__file__).resolve().parents[3]
        hook = kit / "hooks" / "guard-push-ssh.sh"
        root = Path(tempfile.mkdtemp(prefix="push-grant-hook-"))
        try:
            wr = root / ".jarvis"
            wr.mkdir(parents=True)
            (wr / "kit").symlink_to(kit)
            row = open_approval(wr, kind="pre_push", reason="hook dual consume")
            grant = wr / "run" / "PUSH_GRANT"
            grant.parent.mkdir(parents=True, exist_ok=True)
            grant.write_text("hook dual consume\n", encoding="utf-8")
            payload = json.dumps(
                {"tool_input": {"command": "git push origin feat-x"}, "cwd": "/nonexistent"}
            )
            proc = subprocess.run(
                ["bash", str(hook)],
                input=payload,
                capture_output=True,
                text=True,
                env={**os.environ, "CLAUDE_PROJECT_DIR": str(root)},
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr or proc.stdout)
            self.assertFalse(grant.exists(), msg="PUSH_GRANT file must be consumed")
            self.assertIsNone(pending_approval(wr, kind="pre_push"))
            conn = connect(wr)
            try:
                status = conn.execute(
                    "SELECT status FROM approvals WHERE id = ?", (row["id"],)
                ).fetchone()[0]
            finally:
                conn.close()
            self.assertEqual(status, "consumed")
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_brain_recall(self) -> None:
        doc = self.wr / "memory-test.md"
        doc.write_text("Phase 2 substrate dispatch queue brain recall", encoding="utf-8")
        n = reindex(self.wr, kit_root=None, project_root=self.wr.parent)
        self.assertGreaterEqual(n, 1)
        hits = recall(self.wr, "dispatch queue")
        self.assertTrue(hits)

    def test_tracker_stale_detection(self) -> None:
        from store import create_task

        create_task(self.wr, title="Seed", lane="now")
        export_tracker(self.wr)
        self.assertFalse(tracker_is_stale(self.wr))
        path = self.wr / "TRACKER.md"
        path.write_text(path.read_text() + "\n- manual edit\n", encoding="utf-8")
        self.assertTrue(tracker_is_stale(self.wr))

    def test_janitor_tick(self) -> None:
        report = tick(self.wr)
        self.assertIn("reaped", report)
        self.assertIn("stale_tracker", report)

    def test_deploy_writes_dispatch_queue(self) -> None:
        from store import create_task

        t = create_task(self.wr, title="Deploy me", lane="now")
        deploy_run(self.wr, task_id=t["id"], agent_id="dum-e")
        rows = list_dispatches(self.wr)
        self.assertEqual(rows[0]["action"], "deploy")


if __name__ == "__main__":
    unittest.main()
