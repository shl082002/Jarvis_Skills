from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from mission_ledger import bind_provider, get_mission, transition_mission, update_provider_cursor
from mission_service import MissionFeatures, MissionService
from providers.fake import FakeCodexProvider


class EventFakeProvider(FakeCodexProvider):
    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.feed: list[dict] = []
        self.after_calls: list[int] = []

    def interactions(self, *, after: int = 0) -> dict:
        self.after_calls.append(after)
        return {"cursor": self.feed[-1]["cursor"] if self.feed else 0, "oldest_cursor": self.feed[0]["cursor"] if self.feed else 1,
                "connection_epoch": "epoch-1", "items": [item for item in self.feed if item["cursor"] > after]}

    def health(self) -> dict:
        return {"state": "ready", "provider": "codex", "connection_epoch": "epoch-1"}


class MissionRecoveryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.workroom = Path(self.tmp.name) / ".jarvis"
        self.workroom.mkdir()
        self.provider = EventFakeProvider()
        self.service = MissionService(
            self.workroom, provider=self.provider,
            features=MissionFeatures(app_server_enabled=True, app_server_commands=False),
        )
        mission = self.service.create_draft(title="Recovery", objective="Preserve truth", worker_id="friday", idempotency_key="draft")
        self.mission_id = mission["id"]
        conn = self.service._conn()
        conn.execute("UPDATE missions SET state='running' WHERE id=?", (self.mission_id,))
        bind_provider(
            conn, binding_id="binding-1", mission_id=self.mission_id, provider="codex",
            protocol_version="0.148.0-alpha.9", provider_thread_id="thread-materialized",
            current_turn_id="turn-original", capabilities={"materialized": True}, connection_state="connected",
            connection_epoch="epoch-1",
        )
        conn.commit(); conn.close()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def event(self, cursor: int, method: str, params: dict) -> dict:
        return {"cursor": cursor, "observation": {
            "schema_version": 1, "source": "codex-app-server", "connection_epoch": "epoch-1",
            "kind": "notification", "method": method, "thread_id": "thread-materialized",
            "turn_id": "turn-original", "item_id": params.get("itemId"),
            "dedupe_key": f"event-{cursor}", "payload": {"method": method, "params": params},
        }}

    def test_interrupt_requires_observed_completion_and_timeout_is_uncertain(self) -> None:
        interrupted = self.service.interrupt(self.mission_id, idempotency_key="interrupt-1")
        self.assertEqual(interrupted["state"], "interrupted")

        conn = self.service._conn()
        conn.execute("UPDATE missions SET state='running',state_revision=state_revision+1 WHERE id=?", (self.mission_id,))
        conn.commit(); conn.close()
        self.service.provider = EventFakeProvider(confirm_interrupt=False)
        uncertain = self.service.interrupt(self.mission_id, idempotency_key="interrupt-timeout")
        self.assertEqual(uncertain["state"], "uncertain")
        self.assertNotEqual(uncertain["state"], "interrupted")

    def test_continuation_keeps_mission_and_materialized_thread_identity(self) -> None:
        self.service.interrupt(self.mission_id, idempotency_key="interrupt")
        continued = self.service.continue_mission(
            self.mission_id, objective="Continue with the same context", idempotency_key="continue-1",
        )
        self.assertEqual(continued["id"], self.mission_id)
        self.assertEqual(continued["state"], "running")
        conn = self.service._conn()
        binding = conn.execute("SELECT * FROM provider_bindings WHERE mission_id=?", (self.mission_id,)).fetchone()
        conn.close()
        self.assertEqual(binding["provider_thread_id"], "thread-materialized")
        self.assertEqual(binding["previous_turn_id"], "turn-original")
        self.assertNotEqual(binding["current_turn_id"], "turn-original")

    def test_async_events_are_ordered_deduped_cursor_safe_and_complete_terminally(self) -> None:
        self.provider.feed = [
            self.event(1, "item/agentMessage/delta", {"delta": "Working"}),
            self.event(2, "thread/tokenUsage/updated", {"tokenUsage": {"total": 42}}),
            self.event(3, "turn/completed", {"turn": {"id": "turn-original", "status": "completed"}}),
        ]
        first = self.service.sync_provider_interactions()
        second = self.service.sync_provider_interactions()
        self.assertEqual(first, {"observed": 3, "persisted": 3})
        self.assertEqual(second, {"observed": 0, "persisted": 0})
        self.assertEqual(self.provider.after_calls, [0, 3])
        events = [event for event in self.service.events(self.mission_id) if event["source"] == "codex-app-server"]
        self.assertEqual([event["event_type"] for event in events], [
            "item/agentMessage/delta", "thread/tokenUsage/updated", "turn/completed",
        ])
        self.assertEqual(self.service.mission(self.mission_id)["state"], "completed")

    def test_complete_observed_envelope_creates_one_worker_and_jarvis_receipt(self) -> None:
        envelope = '{"summary":"Built","outcome":"Tests pass","evidence":["unit tests"],"remaining":"Live QA"}'
        self.provider.feed = [
            self.event(1, "item/agentMessage/delta", {"itemId": "msg-1", "delta": envelope[:38]}),
            self.event(2, "item/agentMessage/delta", {"itemId": "msg-1", "delta": envelope[38:]}),
            self.event(3, "turn/completed", {"turn": {"id": "turn-original", "status": "completed"}}),
        ]
        self.service.sync_provider_interactions()
        self.service.sync_provider_interactions()
        reports = self.service.reports(self.mission_id)
        self.assertEqual([item["kind"] for item in reports["items"]], ["worker", "synthesized"])
        self.assertEqual(self.service.mission(self.mission_id)["state"], "reported")
        self.assertEqual(reports["items"][0]["provenance"]["mode"], "observed-provider")

    def test_restart_recovery_marks_active_uncertain_but_never_resurrects_terminal(self) -> None:
        recovery = self.service.recover()
        self.assertEqual(recovery["active"], 1)
        conn = self.service._conn()
        active = get_mission(conn, self.mission_id)
        self.assertEqual(active["state"], "running")
        self.assertEqual(active["reconciliation_state"], "needed")
        active = transition_mission(conn, mission_id=self.mission_id, to_state="completing",
                                    expected_revision=active["state_revision"], reason="test completion")
        terminal = transition_mission(conn, mission_id=self.mission_id, to_state="completed",
                                      expected_revision=active["state_revision"], reason="test terminal")
        conn.close()
        restarted = MissionService(self.workroom, provider=self.provider, features=self.service.features)
        restarted.recover()
        self.assertEqual(restarted.mission(self.mission_id)["state"], "completed")
        with self.assertRaisesRegex(ValueError, "resurrected"):
            conn = restarted._conn()
            try:
                transition_mission(conn, mission_id=self.mission_id, to_state="running",
                                   expected_revision=terminal["state_revision"], reason="late event")
            finally:
                conn.close()

    def test_true_overflow_does_not_advance_cursor_or_poison_terminal_binding(self) -> None:
        terminal = self.service.create_draft(title="Terminal", objective="Already done", worker_id="dum-e",
                                             idempotency_key="terminal")
        conn = self.service._conn()
        conn.execute("UPDATE missions SET state='completed',terminal_at=updated_at WHERE id=?", (terminal["id"],))
        bind_provider(conn, binding_id="binding-terminal", mission_id=terminal["id"], provider="codex",
                      protocol_version="0.148.0-alpha.9", provider_thread_id="thread-terminal",
                      current_turn_id="turn-terminal", connection_state="connected", recovery_state="clean",
                      connection_epoch="epoch-1")
        update_provider_cursor(conn, provider="codex", connection_epoch="epoch-1", cursor=50,
                               oldest_cursor=1)
        conn.commit(); conn.close()
        self.provider.feed = [self.event(101, "warning", {"message": "retained evidence"})]
        self.service.sync_provider_interactions()
        conn = self.service._conn()
        cursor = conn.execute("SELECT cursor,gap_detected FROM provider_event_cursors WHERE provider='codex'").fetchone()
        active_binding = conn.execute("SELECT recovery_state,connection_state FROM provider_bindings WHERE mission_id=?",
                                      (self.mission_id,)).fetchone()
        terminal_binding = conn.execute("SELECT recovery_state FROM provider_bindings WHERE mission_id=?",
                                        (terminal["id"],)).fetchone()
        conn.close()
        self.assertEqual(tuple(cursor), (50, 1))
        self.assertEqual(tuple(active_binding), ("needed", "connected"))
        self.assertEqual(terminal_binding[0], "clean")
        self.assertEqual(self.service.mission(terminal["id"])["state"], "completed")

    def test_structured_reports_require_provenance_receipt_and_synthesis(self) -> None:
        self.assertEqual(self.service.reports(self.mission_id)["status"], "missing")
        with self.assertRaisesRegex(ValueError, "structured report"):
            self.service.publish_report(self.mission_id, report_kind="worker", content={"summary": "partial"},
                                        provenance={"agent": "friday"}, receipt_id="receipt-bad")
        worker = self.service.publish_report(
            self.mission_id, report_kind="worker",
            content={"summary": "Built", "outcome": "pass", "evidence": ["72 tests"], "remaining": "none"},
            provenance={"agent": "friday", "source": "fake-provider"}, receipt_id="receipt-worker",
        )
        self.assertEqual(worker["kind"], "worker")
        conn = self.service._conn()
        current = get_mission(conn, self.mission_id)
        current = transition_mission(conn, mission_id=self.mission_id, to_state="completing",
                                     expected_revision=current["state_revision"], reason="report test")
        transition_mission(conn, mission_id=self.mission_id, to_state="completed",
                           expected_revision=current["state_revision"], reason="report test")
        conn.close()
        synthesized = self.service.publish_report(
            self.mission_id, report_kind="synthesized",
            content={"summary": "Jarvis synthesis", "outcome": "complete", "evidence": ["receipt-worker"], "remaining": "none"},
            provenance={"synthesizer": "jarvis", "worker_receipts": ["receipt-worker"]},
            receipt_id="receipt-synthesis",
        )
        self.assertEqual(synthesized["receipt_id"], "receipt-synthesis")
        self.assertEqual(synthesized["provenance"]["mode"], "manual-compatibility")
        self.assertEqual(self.service.mission(self.mission_id)["state"], "completed")


if __name__ == "__main__":
    unittest.main()
