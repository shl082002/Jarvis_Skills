"""Phase 4c digest tests."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from digest import compose, format_markdown, ruling_queue, write_inbox
from store import connect
from work_orders import create_work_order


class P4DigestTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.wr = Path(self.tmp.name)
        (self.wr / "inbox").mkdir()
        (self.wr / "HANDOVER.md").write_text(
            "# HANDOVER\n## 3. Next first task\n1. Ship phase 4\n",
            encoding="utf-8",
        )
        (self.wr / "TRACKER.md").write_text(
            "# TRACKER\n## NOW\n- T-1 · item\n## AWAITING\n- T-2 · grant push\n",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_ruling_queue_from_tracker(self) -> None:
        items = ruling_queue(self.wr)
        self.assertTrue(any("T-2" in i["text"] for i in items))

    def test_compose_has_night_and_services(self) -> None:
        conn = connect(self.wr)
        conn.execute(
            "INSERT OR REPLACE INTO meta(key, value) VALUES ('last_janitor_at', '2026-08-31T00:00:00+00:00')"
        )
        conn.commit()
        conn.close()
        data = compose(self.wr)
        self.assertEqual(data["night"]["last_janitor_at"], "2026-08-31T00:00:00+00:00")
        self.assertIn("Ship phase 4", data["next_task"])

    def test_write_inbox(self) -> None:
        path = write_inbox(self.wr)
        self.assertTrue(path.is_file())
        text = path.read_text(encoding="utf-8")
        self.assertIn("Morning digest", text)
        self.assertIn("Ruling queue", text)

    def test_blocked_work_order_in_ruling_queue(self) -> None:
        create_work_order(
            self.wr,
            kind="exam",
            status="blocked_on_founder",
            work_order_id="WO-BLOCK",
            employee="friday",
        )
        items = ruling_queue(self.wr)
        self.assertTrue(any("WO-BLOCK" in i["text"] for i in items))


if __name__ == "__main__":
    unittest.main()
