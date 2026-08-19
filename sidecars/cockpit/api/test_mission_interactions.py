from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from mission_ledger import bind_provider
from mission_service import MissionFeatures, MissionService, ProviderUnavailable
from providers.base import ProviderInteractionReceipt
from providers.fake import FakeCodexProvider


class DeferredAckProvider(FakeCodexProvider):
    def __init__(self) -> None:
        super().__init__()
        self.feed: list[dict] = []

    def respond_interaction(self, *, provider_request_id: str, interaction_kind: str,
                            response: dict, idempotency_key: str) -> ProviderInteractionReceipt:
        return ProviderInteractionReceipt(
            provider_request_id=provider_request_id, connection_epoch="fake-epoch-1",
            written=True, observed_ack=False, receipt=f"stdio-written:{provider_request_id}",
        )

    def interactions(self, *, after: int = 0) -> dict:
        return {"cursor": len(self.feed), "items": self.feed[after:]}


class MissionInteractionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.workroom = Path(self.tmp.name) / ".jarvis"
        self.workroom.mkdir()
        self.provider = FakeCodexProvider()
        self.service = MissionService(
            self.workroom, provider=self.provider,
            features=MissionFeatures(app_server_enabled=True, app_server_commands=False),
        )
        mission = self.service.create_draft(title="Interaction", objective="Ask exactly", worker_id="friday", idempotency_key="draft-1")
        self.mission_id = mission["id"]
        conn = self.service._conn()
        conn.execute("UPDATE missions SET state='running' WHERE id=?", (self.mission_id,))
        bind_provider(
            conn, binding_id=f"codex-{self.mission_id}", mission_id=self.mission_id,
            provider="codex", protocol_version="0.148.0-alpha.9",
            provider_thread_id="thread-1", current_turn_id="turn-1",
            capabilities={"source": "test"}, connection_state="connected",
        )
        conn.commit()
        conn.close()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def question(self, *, request_id: str = "rpc-q", expires_at: str | None = None) -> dict:
        return self.service.observe_request(self.mission_id, {
            "id": request_id, "method": "item/tool/requestUserInput", "expires_at": expires_at,
            "params": {"threadId": "thread-1", "turnId": "turn-1", "itemId": f"item-{request_id}",
                       "isBlocking": True, "questions": [{"id": "project", "question": "Which project?"}]},
        })

    def approval(self, *, request_id: str = "rpc-a", expires_at: str | None = None) -> dict:
        return self.service.observe_request(self.mission_id, {
            "id": request_id, "method": "item/commandExecution/requestApproval", "expires_at": expires_at,
            "params": {"threadId": "thread-1", "turnId": "turn-1", "itemId": f"item-{request_id}",
                       "command": "echo safe"},
        })

    def test_request_is_persisted_before_needs_input_projection_and_exactly_correlated(self) -> None:
        question = self.question()
        conn = self.service._conn()
        mission = conn.execute("SELECT state FROM missions WHERE id=?", (self.mission_id,)).fetchone()
        durable = conn.execute("SELECT provider_request_id,turn_id,item_id FROM interaction_requests").fetchone()
        conn.close()
        self.assertEqual(mission[0], "needs_input")
        self.assertEqual(tuple(durable), ("rpc-q", "turn-1", "item-rpc-q"))
        duplicate = self.question()
        self.assertEqual(duplicate["id"], question["id"])

    def test_question_continue_is_idempotent_and_approval_route_is_disjoint(self) -> None:
        question = self.question()
        result = self.service.answer_question(
            question["id"], answers={"project": ["AI_Con"]}, idempotency_key="click-1",
        )
        again = self.service.answer_question(
            question["id"], answers={"project": ["AI_Con"]}, idempotency_key="click-1",
        )
        self.assertEqual(result["request"]["state"], "resolved")
        self.assertTrue(again["duplicate"])
        self.assertEqual(len(self.provider.responses), 1)
        with self.assertRaisesRegex(ValueError, "type mismatch"):
            self.service.decide_approval(
                question["id"], decision="approve", grantor="Mr. Stark", idempotency_key="wrong-type",
            )

    def test_approval_records_consequence_scope_grantor_and_one_shot_consumption(self) -> None:
        approval = self.approval()
        self.assertEqual(approval["action"], {"type": "command", "target": "echo safe"})
        self.assertEqual(approval["scope"]["mode"], "one-shot")
        result = self.service.decide_approval(
            approval["id"], decision="approve", grantor="Mr. Stark", idempotency_key="approval-click-1",
        )
        self.assertEqual(result["request"]["decision"], "approve")
        self.assertEqual(result["request"]["grantor"], "Mr. Stark")
        self.assertIsNotNone(result["request"]["consumed_at"])
        with self.assertRaisesRegex(ValueError, "type mismatch"):
            self.service.answer_question(
                approval["id"], answers={"x": ["y"]}, idempotency_key="wrong-type",
            )

    def test_expired_request_cannot_be_consumed(self) -> None:
        expired = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
        question = self.question(request_id="rpc-expired", expires_at=expired)
        with self.assertRaisesRegex(ValueError, "expired"):
            self.service.answer_question(question["id"], answers={"project": ["x"]}, idempotency_key="late")
        conn = self.service._conn()
        state = conn.execute("SELECT state FROM interaction_requests WHERE id=?", (question["id"],)).fetchone()[0]
        conn.close()
        self.assertEqual(state, "expired")

    def test_disconnect_marks_uncertain_without_false_running_or_ack(self) -> None:
        question = self.question()
        self.service.provider = FakeCodexProvider(fail=RuntimeError("disconnected"))
        with self.assertRaises(ProviderUnavailable):
            self.service.answer_question(question["id"], answers={"project": ["x"]}, idempotency_key="retry-1")
        conn = self.service._conn()
        request = conn.execute("SELECT state FROM interaction_requests WHERE id=?", (question["id"],)).fetchone()[0]
        delivery = conn.execute("SELECT state FROM interaction_deliveries").fetchone()[0]
        mission = conn.execute("SELECT state FROM missions WHERE id=?", (self.mission_id,)).fetchone()[0]
        conn.close()
        self.assertEqual((request, delivery, mission), ("uncertain", "delivery_unknown", "needs_input"))

    def test_written_response_waits_for_observed_resolution_after_reconnect(self) -> None:
        provider = DeferredAckProvider()
        self.service.provider = provider
        question = self.question(request_id="rpc-deferred")
        sent = self.service.answer_question(
            question["id"], answers={"project": ["AI_Con"]}, idempotency_key="deferred-click",
        )
        self.assertEqual(sent["request"]["state"], "sent")
        provider.feed.append({"cursor": 1, "observation": {
            "method": "serverRequest/resolved", "thread_id": "thread-1",
            "payload": {"method": "serverRequest/resolved", "params": {
                "requestId": "rpc-deferred", "threadId": "thread-1",
            }},
        }})
        self.assertEqual(self.service.sync_provider_interactions(), {"observed": 1, "persisted": 1})
        history = self.service.interaction_history(self.mission_id)
        self.assertEqual(history[0]["state"], "resolved")


if __name__ == "__main__":
    unittest.main()
