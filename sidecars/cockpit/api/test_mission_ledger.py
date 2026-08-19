"""Durable mission ledger migration, invariant, and recovery tests."""
from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from mission_ledger import (
    backup_control_db,
    bind_provider,
    create_approval,
    create_interaction,
    create_mission,
    create_project,
    enqueue_outbox,
    queue_delivery,
    queue_mission_action,
    record_provider_event,
    record_report,
    reconstruct_missions,
    transition_delivery,
    transition_mission,
    update_outbox,
)
from store import connect, create_task


class MissionLedgerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.wr = Path(self.tmp.name)
        self.conn = connect(self.wr)
        create_project(
            self.conn,
            project_id="ai-con",
            name="AI_Con",
            working_root=str(self.wr),
            repository_root=str(self.wr / ".jarvis/local-kit"),
        )
        self.conn.commit()

    def tearDown(self) -> None:
        self.conn.close()
        self.tmp.cleanup()

    def mission(self, mission_id: str = "M-1") -> dict:
        row = create_mission(
            self.conn,
            mission_id=mission_id,
            project_id="ai-con",
            title="Protocol mission",
            objective="Prove durable truth",
        )
        self.conn.commit()
        return row

    def binding(self, mission_id: str = "M-1", state: str = "connected") -> dict:
        row = bind_provider(
            self.conn,
            binding_id=f"B-{mission_id}",
            mission_id=mission_id,
            provider="codex",
            protocol_version="0.148.0-alpha.9",
            provider_thread_id=f"thread-{mission_id}",
            current_turn_id=f"turn-{mission_id}",
            connection_state=state,
            connection_epoch="epoch-1",
        )
        self.conn.commit()
        return row

    def test_fresh_database_has_versioned_mission_schema_and_wal(self) -> None:
        tables = {
            row[0] for row in self.conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        self.assertTrue({
            "projects", "missions", "provider_bindings", "mission_events",
            "interaction_requests", "approval_requests", "interaction_deliveries",
            "mission_reports", "mission_outbox",
        }.issubset(tables))
        migration = self.conn.execute(
            "SELECT version FROM schema_migrations WHERE component='mission-ledger'"
        ).fetchone()
        self.assertEqual(migration[0], 2)
        self.assertEqual(self.conn.execute("PRAGMA journal_mode").fetchone()[0], "wal")

    def test_representative_existing_database_migrates_without_data_loss(self) -> None:
        other = Path(self.tmp.name) / "legacy"
        other.mkdir()
        db = other / "control.db"
        legacy = sqlite3.connect(db)
        legacy.executescript(
            """CREATE TABLE tasks(id TEXT PRIMARY KEY,title TEXT NOT NULL,lane TEXT NOT NULL,
            status TEXT NOT NULL,owner TEXT NOT NULL DEFAULT 'assistant',next_action TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
            INSERT INTO tasks VALUES('T-7','Keep me','now','queued','assistant','','old','old');"""
        )
        legacy.commit()
        legacy.close()
        migrated = connect(other)
        try:
            self.assertEqual(migrated.execute("SELECT title FROM tasks WHERE id='T-7'").fetchone()[0], "Keep me")
            self.assertEqual(migrated.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0], 1)
            self.assertTrue((other / "control.db.pre-mission-v2.bak").is_file())
            backup = sqlite3.connect(other / "control.db.pre-mission-v2.bak")
            try:
                self.assertEqual(backup.execute("SELECT title FROM tasks WHERE id='T-7'").fetchone()[0], "Keep me")
                self.assertFalse(backup.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='missions'"
                ).fetchone())
            finally:
                backup.close()
            migrated.commit()
            # Idempotent second migration.
            from mission_ledger import ensure_mission_schema
            ensure_mission_schema(migrated)
            self.assertEqual(migrated.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0], 1)
        finally:
            migrated.close()

    def test_migration_uses_unique_backup_when_default_already_exists(self) -> None:
        other = Path(self.tmp.name) / "backup-collision"
        other.mkdir()
        db = sqlite3.connect(other / "control.db")
        db.execute("CREATE TABLE tasks(id TEXT PRIMARY KEY, title TEXT)")
        db.execute("INSERT INTO tasks VALUES('T-existing','preserved')")
        db.commit(); db.close()
        sentinel = other / "control.db.pre-mission-v2.bak"
        sentinel.write_text("do not overwrite", encoding="utf-8")
        migrated = connect(other)
        try:
            self.assertEqual(migrated.execute("SELECT title FROM tasks WHERE id='T-existing'").fetchone()[0], "preserved")
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "do not overwrite")
            unique = other / "control.db.pre-mission-v2.bak.1"
            self.assertTrue(unique.is_file())
            backup = sqlite3.connect(unique)
            try:
                self.assertEqual(backup.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            finally:
                backup.close()
            self.assertEqual(migrated.execute("SELECT COUNT(*) FROM schema_migrations WHERE component='mission-ledger' AND version=2").fetchone()[0], 1)
        finally:
            migrated.close()

    def test_consistent_backup_is_non_overwriting_and_restorable(self) -> None:
        self.mission()
        backup = self.wr / "backups" / "control.pre-mission-v1.db"
        backup_control_db(self.wr, backup)
        copy = sqlite3.connect(backup)
        try:
            self.assertEqual(copy.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(copy.execute("SELECT objective FROM missions WHERE id='M-1'").fetchone()[0], "Prove durable truth")
        finally:
            copy.close()
        with self.assertRaisesRegex(ValueError, "already exists"):
            backup_control_db(self.wr, backup)

    def test_legal_transitions_are_revisioned_and_terminal_monotonic(self) -> None:
        self.mission()
        current = transition_mission(
            self.conn, mission_id="M-1", to_state="start_queued",
            expected_revision=0, reason="principal start",
        )
        current = transition_mission(
            self.conn, mission_id="M-1", to_state="starting",
            expected_revision=current["state_revision"], reason="outbox leased",
        )
        current = transition_mission(
            self.conn, mission_id="M-1", to_state="running",
            expected_revision=current["state_revision"], reason="provider acknowledged", observed=True,
        )
        current = transition_mission(
            self.conn, mission_id="M-1", to_state="completing",
            expected_revision=current["state_revision"], reason="provider completing", observed=True,
        )
        current = transition_mission(
            self.conn, mission_id="M-1", to_state="completed",
            expected_revision=current["state_revision"], reason="turn completed", observed=True,
        )
        self.assertIsNotNone(current["terminal_at"])
        with self.assertRaisesRegex(ValueError, "resurrected"):
            transition_mission(
                self.conn, mission_id="M-1", to_state="running",
                expected_revision=current["state_revision"], reason="late heartbeat",
            )
        self.assertEqual(
            self.conn.execute("SELECT state FROM missions WHERE id='M-1'").fetchone()[0],
            "completed",
        )

    def test_duplicate_and_out_of_order_provider_events_do_not_regress_state(self) -> None:
        self.mission()
        binding = self.binding()
        first, inserted = record_provider_event(
            self.conn, mission_id="M-1", binding_id=binding["id"], source="codex-app-server",
            event_type="turn.completed", provider_event_id="provider-9", dedupe_key="hash-9",
            provider_created_at="2026-08-19T10:00:00+00:00", payload={"status": "completed"},
        )
        duplicate, inserted_again = record_provider_event(
            self.conn, mission_id="M-1", binding_id=binding["id"], source="codex-app-server",
            event_type="turn.completed", provider_event_id="provider-9", dedupe_key="different-hash",
            provider_created_at="2026-08-19T09:00:00+00:00", payload={"status": "completed"},
        )
        self.conn.commit()
        self.assertTrue(inserted)
        self.assertFalse(inserted_again)
        self.assertEqual(first["id"], duplicate["id"])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM mission_events").fetchone()[0], 1)
        self.assertEqual(self.conn.execute("SELECT state FROM missions WHERE id='M-1'").fetchone()[0], "draft")

    def test_outbox_and_delivery_are_at_least_once_with_observed_ack(self) -> None:
        self.mission()
        binding = self.binding()
        question, _ = create_interaction(
            self.conn, interaction_id="Q-1", mission_id="M-1", binding_id=binding["id"],
            provider_request_id="rpc-7", turn_id="turn-M-1", item_id="item-7",
            question={"prompt": "Proceed?"},
        )
        delivery, created = queue_delivery(
            self.conn, delivery_id="D-1", mission_id="M-1", interaction_kind="question",
            interaction_id=question["id"], idempotency_key="answer-click-1", payload_digest="sha256:x",
        )
        same, created_again = queue_delivery(
            self.conn, delivery_id="D-2", mission_id="M-1", interaction_kind="question",
            interaction_id=question["id"], idempotency_key="answer-click-1", payload_digest="sha256:x",
        )
        self.assertTrue(created)
        self.assertFalse(created_again)
        self.assertEqual(delivery["id"], same["id"])
        with self.assertRaisesRegex(ValueError, "illegal delivery"):
            transition_delivery(
                self.conn, delivery_id="D-1", from_state="queued", to_state="acknowledged",
                provider_receipt="fabricated",
            )
        delivery = transition_delivery(self.conn, delivery_id="D-1", from_state="queued", to_state="attempting")
        delivery = transition_delivery(self.conn, delivery_id="D-1", from_state="attempting", to_state="written")
        self.assertIsNone(delivery["acknowledged_at"])
        delivery = transition_delivery(
            self.conn, delivery_id="D-1", from_state="written", to_state="acknowledged",
            provider_receipt="serverRequest/resolved:rpc-7",
        )
        self.assertIsNotNone(delivery["acknowledged_at"])
        self.assertEqual(delivery["attempt_count"], 1)

        outbox, created = enqueue_outbox(
            self.conn, mission_id="M-1", operation="question.answer",
            idempotency_key="answer-click-1", payload={"question_id": "Q-1"},
        )
        same, duplicate = enqueue_outbox(
            self.conn, mission_id="M-1", operation="question.answer",
            idempotency_key="answer-click-1", payload={"question_id": "Q-1"},
        )
        self.assertTrue(created)
        self.assertFalse(duplicate)
        self.assertEqual(outbox["id"], same["id"])
        leased = update_outbox(self.conn, outbox_id=outbox["id"], from_state="pending", to_state="leased")
        self.assertEqual(leased["attempt_count"], 1)

    def test_state_event_and_outbox_intent_commit_atomically(self) -> None:
        self.mission()
        mission, outbox = queue_mission_action(
            self.conn, mission_id="M-1", to_state="start_queued", expected_revision=0,
            reason="principal start", operation="mission.start", idempotency_key="start-1",
            payload={"mission_id": "M-1"},
        )
        self.assertEqual(mission["state"], "start_queued")
        self.assertEqual(outbox["state"], "pending")
        self.assertEqual(self.conn.execute(
            "SELECT COUNT(*) FROM mission_events WHERE mission_id='M-1'"
        ).fetchone()[0], 1)
        same_mission, same_outbox = queue_mission_action(
            self.conn, mission_id="M-1", to_state="start_queued", expected_revision=0,
            reason="duplicate click", operation="mission.start", idempotency_key="start-1",
            payload={"mission_id": "M-1"},
        )
        self.assertEqual(same_mission["state_revision"], 1)
        self.assertEqual(same_outbox["id"], outbox["id"])
        with self.assertRaisesRegex(ValueError, "revision conflict"):
            queue_mission_action(
                self.conn, mission_id="M-1", to_state="cancelled", expected_revision=0,
                reason="stale request", operation="mission.cancel", idempotency_key="cancel-1",
                payload={},
            )
        self.assertEqual(self.conn.execute(
            "SELECT COUNT(*) FROM mission_outbox WHERE mission_id='M-1'"
        ).fetchone()[0], 1)

    def test_questions_and_approvals_are_disjoint_with_provenance(self) -> None:
        self.mission()
        binding = self.binding()
        question, _ = create_interaction(
            self.conn, interaction_id="Q-1", mission_id="M-1", binding_id=binding["id"],
            provider_request_id="rpc-q", turn_id="turn-M-1", item_id="item-q",
            question={"prompt": "Which project?"},
        )
        approval, _ = create_approval(
            self.conn, approval_id="A-1", mission_id="M-1", binding_id=binding["id"],
            provider_request_id="rpc-a", turn_id="turn-M-1", item_id="item-a",
            approval_kind="command", action={"command": "echo safe"},
            consequence="runs one harmless command", requested_scope={"turn": "turn-M-1"},
            available_decisions=["accept", "decline", "cancel"],
        )
        self.assertEqual(question["state"], "pending")
        self.assertEqual(approval["approval_kind"], "command")
        self.assertNotEqual(question["id"], approval["id"])

    def test_report_receipt_and_provenance_gate_reported_state(self) -> None:
        self.mission()
        current = transition_mission(self.conn, mission_id="M-1", to_state="cancelled", expected_revision=0, reason="cancel")
        with self.assertRaisesRegex(ValueError, "structured report"):
            transition_mission(
                self.conn, mission_id="M-1", to_state="reported",
                expected_revision=current["state_revision"], reason="missing report",
            )
        report = record_report(
            self.conn, report_id="R-1", mission_id="M-1", report_kind="synthesized",
            content={"result": "cancelled safely"},
            provenance={"source": "mission-ledger", "event_cursor": 1}, receipt_id="receipt-1",
        )
        self.conn.commit()
        reported = transition_mission(
            self.conn, mission_id="M-1", to_state="reported",
            expected_revision=current["state_revision"], reason="receipt persisted",
        )
        self.assertEqual(report["schema_version"], 1)
        self.assertEqual(reported["state"], "reported")

    def test_restart_reconstruction_marks_uncertain_and_orphan_without_mutation(self) -> None:
        self.mission("M-bound")
        current = transition_mission(self.conn, mission_id="M-bound", to_state="start_queued", expected_revision=0, reason="start")
        transition_mission(self.conn, mission_id="M-bound", to_state="starting", expected_revision=current["state_revision"], reason="sent")
        self.binding("M-bound", state="disconnected")

        self.mission("M-orphan")
        current = transition_mission(self.conn, mission_id="M-orphan", to_state="start_queued", expected_revision=0, reason="start")
        transition_mission(self.conn, mission_id="M-orphan", to_state="starting", expected_revision=current["state_revision"], reason="sent")
        self.conn.close()
        self.conn = connect(self.wr)
        projected = {item["id"]: item for item in reconstruct_missions(self.conn)}
        self.assertEqual(projected["M-bound"]["projected_state"], "provider_disconnected")
        self.assertEqual(projected["M-bound"]["truth_reason"], "provider_disconnected")
        self.assertEqual(projected["M-orphan"]["projected_state"], "recovery_required")
        self.assertEqual(self.conn.execute("SELECT state FROM missions WHERE id='M-bound'").fetchone()[0], "starting")

    def test_concurrent_expected_revision_allows_one_winner_without_overwrite(self) -> None:
        self.mission()
        self.conn.close()

        def attempt(target: str) -> str:
            conn = connect(self.wr)
            try:
                transition_mission(
                    conn, mission_id="M-1", to_state=target,
                    expected_revision=0, reason=f"concurrent {target}",
                )
                return "won"
            except ValueError:
                return "conflict"
            finally:
                conn.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(attempt, ["start_queued", "cancelled"]))
        self.assertEqual(sorted(results), ["conflict", "won"])
        self.conn = connect(self.wr)
        row = self.conn.execute("SELECT state,state_revision FROM missions WHERE id='M-1'").fetchone()
        self.assertIn(row["state"], {"start_queued", "cancelled"})
        self.assertEqual(row["state_revision"], 1)
        self.assertEqual(self.conn.execute(
            "SELECT COUNT(*) FROM mission_events WHERE mission_id='M-1' AND event_type='mission.transition'"
        ).fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
