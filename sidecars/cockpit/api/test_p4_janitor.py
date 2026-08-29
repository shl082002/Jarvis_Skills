"""Phase 4a janitor schedule + tier-(a) invariant tests."""
from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from janitor import tick
from janitor_schedule import read_janitor, set_janitor
from store import connect
from work_orders import create_work_order, get_work_order, list_work_orders


class P4JanitorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.wr = Path(self.tmp.name)
        # Pretend butler binary exists for arm path resolution (we won't arm launchd in CI)
        bin_dir = self.wr / "bin"
        bin_dir.mkdir()
        (bin_dir / "janitor").write_text("#!/bin/bash\necho tick\n", encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_off_by_default(self) -> None:
        state = read_janitor(self.wr)
        self.assertFalse(state["on"])
        self.assertFalse(state["telegram_alerts"])
        self.assertEqual(state["interval_seconds"], 30)

    def test_tick_never_claims_queued(self) -> None:
        create_work_order(self.wr, kind="exam", status="queued", work_order_id="WO-Q")
        report = tick(self.wr)
        self.assertEqual(report["promoted"], [])
        self.assertEqual(report["claimed"], [])
        row = get_work_order(self.wr, "WO-Q")
        self.assertEqual(row["status"], "queued")
        self.assertIsNone(row.get("lease_holder"))

    def test_tick_reaps_without_promoting(self) -> None:
        create_work_order(self.wr, kind="internal", status="running", work_order_id="WO-X")
        past = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
        conn = connect(self.wr)
        conn.execute(
            "UPDATE work_orders SET lease_holder='ghost', lease_expires_at=? WHERE id=?",
            (past, "WO-X"),
        )
        conn.commit()
        conn.close()
        report = tick(self.wr)
        self.assertIn("WO-X", report["reaped"])
        self.assertEqual(report["promoted"], [])
        self.assertEqual(get_work_order(self.wr, "WO-X")["status"], "queued")
        running = list_work_orders(self.wr, status="running")
        self.assertEqual(running, [])

    def test_disarm_persists_off(self) -> None:
        # Force write without launchd by calling set_janitor(False) only
        out = set_janitor(self.wr, False, interval_seconds=30, telegram_alerts=False)
        self.assertFalse(out["on"])
        again = read_janitor(self.wr)
        self.assertFalse(again["on"])
        self.assertFalse(again["telegram_alerts"])


if __name__ == "__main__":
    unittest.main()
