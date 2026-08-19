from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app as cockpit_app
from mission_ledger import bind_provider
from mission_service import MissionFeatures, MissionService
from providers.fake import FakeCodexProvider


class InteractionRouteTests(unittest.TestCase):
    def test_question_and_approval_routes_are_separate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workroom = Path(tmp) / ".jarvis"
            workroom.mkdir()
            service = MissionService(
                workroom, provider=FakeCodexProvider(),
                features=MissionFeatures(app_server_enabled=True, app_server_commands=False),
            )
            mission = service.create_draft(title="Routes", objective="Separate authority", worker_id="friday", idempotency_key="draft")
            conn = service._conn()
            conn.execute("UPDATE missions SET state='running' WHERE id=?", (mission["id"],))
            bind_provider(
                conn, binding_id="binding-routes", mission_id=mission["id"], provider="codex",
                protocol_version="0.148.0-alpha.9", provider_thread_id="thread-routes",
                current_turn_id="turn-routes", capabilities={}, connection_state="connected",
            )
            conn.commit(); conn.close()
            question = service.observe_request(mission["id"], {
                "id": "rpc-question", "method": "item/tool/requestUserInput",
                "params": {"threadId": "thread-routes", "turnId": "turn-routes", "itemId": "item-q",
                           "questions": [{"id": "answer", "question": "Continue?"}]},
            })
            approval = service.observe_request(mission["id"], {
                "id": "rpc-approval", "method": "item/commandExecution/requestApproval",
                "params": {"threadId": "thread-routes", "turnId": "turn-routes", "itemId": "item-a",
                           "command": "echo safe"},
            })
            with patch.object(cockpit_app, "_missions", return_value=service):
                answered = cockpit_app.question_continue(question["id"], cockpit_app.QuestionAnswerIn(
                    answers={"answer": ["yes"]}, idempotency_key="question-click",
                ))
                decided = cockpit_app.approval_decision(approval["id"], cockpit_app.ApprovalDecisionIn(
                    decision="reject", grantor="Mr. Stark", idempotency_key="approval-click",
                ))
                self.assertEqual(answered["request"]["kind"], "question")
                self.assertEqual(decided["request"]["kind"], "approval")
                self.assertEqual(decided["request"]["decision"], "reject")


if __name__ == "__main__":
    unittest.main()
