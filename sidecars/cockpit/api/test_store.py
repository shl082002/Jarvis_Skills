"""Store + tracker sync tests. Run from api/: python3 -m pytest test_store.py -q"""
from __future__ import annotations

import tempfile
import unittest
import json
import sqlite3
from hashlib import sha256
from pathlib import Path

from compat import normalize_pcr_link, tracker_is_legacy_read_only
from dispatch import deploy_run, explain_run, stop_run, write_principal_reply
from morning_open import read_morning
from mode import read_mode
from store import create_task, derive_occasion, list_tasks, now_iso, update_task, upsert_run
from tracker_sync import export_tracker, import_tracker_if_empty


class StoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.wr = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_task_survives_reconnect(self) -> None:
        created = create_task(self.wr, title="Prove face", lane="now", status="queued")
        self.assertTrue(created["id"].startswith("T-"))
        again = list_tasks(self.wr)
        self.assertEqual(len(again), 1)
        self.assertEqual(again[0]["title"], "Prove face")

    def test_waiting_and_not_now(self) -> None:
        t = create_task(self.wr, title="Need ruling")
        update_task(self.wr, t["id"], status="waiting_for_user", lane="awaiting")
        tasks = list_tasks(self.wr)
        self.assertEqual(derive_occasion(tasks, []), "crisis")
        parked = update_task(self.wr, t["id"], status="parked", lane="parked")
        self.assertEqual(parked["lane"], "parked")
        self.assertEqual(derive_occasion(list_tasks(self.wr), []), "away")
        create_task(self.wr, title="Idle now", lane="now", status="queued")
        self.assertEqual(derive_occasion(list_tasks(self.wr), []), "away")

    def test_run_makes_deep(self) -> None:
        t = create_task(self.wr, title="Build", lane="now", status="running")
        upsert_run(self.wr, run_id="friday", agent_id="friday", task_id=t["id"], status="running")
        self.assertEqual(derive_occasion(list_tasks(self.wr), [{"status": "running"}]), "deep")

    def test_import_export_tracker(self) -> None:
        (self.wr / "TRACKER.md").write_text(
            "# TRACKER — next free ID: T-3\n\n"
            "## NOW — being worked\n"
            "- **T-2** · Seeded item · owner: assistant · next: demo\n\n"
            "## AWAITING — blocked\n*(none)*\n\n"
            "## NEXT — open, queued\n*(none)*\n\n"
            "## PARKED — deferred\n*(none)*\n\n"
            "## DONE — recent\n*(none)*\n",
            encoding="utf-8",
        )
        n = import_tracker_if_empty(self.wr)
        self.assertEqual(n, 1)
        self.assertEqual(import_tracker_if_empty(self.wr), 0)
        export_tracker(self.wr)
        text = (self.wr / "TRACKER.md").read_text(encoding="utf-8")
        self.assertIn("**T-2**", text)
        self.assertIn("Seeded item", text)

    def test_codex_mode_freezes_legacy_tracker_and_links_pcr(self) -> None:
        tracker = "# legacy tracker\n" + "historical evidence\n" * 644
        tracker_path = self.wr / "TRACKER.md"
        tracker_path.write_text(tracker, encoding="utf-8")
        before = sha256(tracker_path.read_bytes()).hexdigest()
        (self.wr / "control-plane.json").write_text(
            json.dumps(
                {
                    "version": 1,
                    "mode": "codex-pcr",
                    "durable_authority": "PCR_DOCS",
                    "tracker": {"mode": "legacy-read-only"},
                    "pcr_root": "PCR_DOCS",
                }
            ),
            encoding="utf-8",
        )
        initiative = self.wr / "PCR_DOCS" / "2026-08-17_pcr_docs" / "current"
        initiative.mkdir(parents=True)
        (initiative / "PLANNING.md").write_text("# Current\n", encoding="utf-8")

        self.assertTrue(tracker_is_legacy_read_only(self.wr))
        self.assertEqual(import_tracker_if_empty(self.wr), 0)
        link = normalize_pcr_link(self.wr, "2026-08-17_pcr_docs/current")
        task = create_task(self.wr, title="Current", pcr_path=link)
        self.assertEqual(task["pcr_path"], "2026-08-17_pcr_docs/current")
        self.assertFalse(export_tracker(self.wr))
        self.assertEqual(sha256(tracker_path.read_bytes()).hexdigest(), before)

        update_task(self.wr, task["id"], next_action="continue")
        self.assertFalse(export_tracker(self.wr))
        self.assertEqual(sha256(tracker_path.read_bytes()).hexdigest(), before)
        with self.assertRaises(ValueError):
            normalize_pcr_link(self.wr, "../../outside")
        with self.assertRaises(ValueError):
            normalize_pcr_link(self.wr, "2026-08-17_pcr_docs/current/missing")

    def test_invalid_present_policy_fails_tracker_closed(self) -> None:
        (self.wr / "control-plane.json").write_text("not json", encoding="utf-8")
        tracker_path = self.wr / "TRACKER.md"
        tracker_path.write_text("legacy\n", encoding="utf-8")
        self.assertTrue(tracker_is_legacy_read_only(self.wr))
        create_task(self.wr, title="Safe")
        self.assertFalse(export_tracker(self.wr))
        self.assertEqual(tracker_path.read_text(encoding="utf-8"), "legacy\n")

    def test_existing_control_db_gains_pcr_column(self) -> None:
        db = self.wr / "control.db"
        conn = sqlite3.connect(db)
        conn.execute(
            """CREATE TABLE tasks (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, lane TEXT NOT NULL,
                status TEXT NOT NULL, owner TEXT NOT NULL DEFAULT 'assistant',
                next_action TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )"""
        )
        conn.commit()
        conn.close()
        created = create_task(self.wr, title="Migrated")
        self.assertIn("pcr_path", created)
        self.assertEqual(created["pcr_path"], "")

    def test_deploy_stop_explain(self) -> None:
        (self.wr / "MODE.md").write_text("mode: build\n", encoding="utf-8")
        t = create_task(self.wr, title="Wire verbs", lane="now")
        out = deploy_run(self.wr, task_id=t["id"], agent_id="dum-e")
        self.assertEqual(out["run"]["status"], "queued")
        self.assertEqual(out["dispatch"]["action"], "deploy")
        explained = explain_run(self.wr, out["run"]["id"])
        self.assertEqual(explained["run"]["agent_id"], "dum-e")
        self.assertEqual(explained["task"]["id"], t["id"])
        self.assertTrue(explained["events"])
        self.assertFalse(explained["report"]["available"])
        stopped = stop_run(self.wr, out["run"]["id"])
        self.assertEqual(stopped["run"]["status"], "stopped")
        self.assertEqual(stopped["dispatch"]["action"], "stop")

    def test_explain_does_not_attach_role_beat_to_unique_run(self) -> None:
        run = upsert_run(
            self.wr,
            run_id="codex-friday-unique",
            agent_id="friday",
            role="builder",
            mission="Unique observed collaboration",
            status="running",
        )
        live = self.wr / "live"
        live.mkdir()
        (live / "friday.json").write_text(json.dumps({
            "id": "friday",
            "role": "builder",
            "mission": "Different role-level cycle",
            "phase": "build",
            "status": "running",
            "started_at": now_iso(),
            "last_beat": now_iso(),
        }), encoding="utf-8")
        self.assertIsNone(explain_run(self.wr, run["id"])["live"])

    def test_discuss_blocks_friday(self) -> None:
        (self.wr / "MODE.md").write_text("mode: discuss\n", encoding="utf-8")
        t = create_task(self.wr, title="No mutate")
        with self.assertRaises(ValueError):
            deploy_run(self.wr, task_id=t["id"], agent_id="friday")
        deploy_run(self.wr, task_id=t["id"], agent_id="dum-e")

    def test_principal_reply_inbox(self) -> None:
        t = create_task(self.wr, title="Gym question")
        inbox = write_principal_reply(self.wr, task_id=t["id"], text="use port 3847")
        self.assertEqual(inbox["action"], "reply")
        self.assertFalse(inbox["parked"])
        on_disk = (self.wr / "dispatch.json").read_text(encoding="utf-8")
        self.assertIn("use port 3847", on_disk)
        self.assertIn("\"action\": \"reply\"", on_disk)

    def test_morning_defaults_off(self) -> None:
        state = read_morning(self.wr)
        self.assertFalse(state["on"])
        self.assertEqual(state["hour"], 6)

    def test_mode_defaults_to_discuss(self) -> None:
        self.assertEqual(read_mode(self.wr), "discuss")
        (self.wr / "MODE.md").write_text("invalid\n", encoding="utf-8")
        self.assertEqual(read_mode(self.wr), "discuss")


if __name__ == "__main__":
    unittest.main()
