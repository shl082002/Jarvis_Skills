from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from mission_service import MissionFeatures, MissionService
from providers.fake import FakeCodexProvider
from test_codex_supervisor_transport import FakeOwnedProvider, RunningServer


def observation(method: str, epoch: str, thread: str, turn: str, params: dict) -> dict:
    raw = {"method": method, "params": params}
    return {"schema_version": 1, "source": "codex-app-server", "connection_epoch": epoch,
            "kind": "notification", "method": method, "thread_id": thread, "turn_id": turn,
            "item_id": params.get("itemId"),
            "dedupe_key": hashlib.sha256(json.dumps(raw, sort_keys=True).encode()).hexdigest(),
            "payload": raw}


class DefaultMissionCultureE2E(unittest.TestCase):
    def test_authenticated_friday_disconnect_reconcile_and_report_is_restart_safe(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); workroom = root / ".jarvis"; workroom.mkdir()
            first_provider = FakeOwnedProvider(epoch="E1")
            first = RunningServer(root, first_provider)
            try:
                service = MissionService(workroom, provider=first.client,
                                         features=MissionFeatures(True, False, True))
                draft = service.create_draft(title="FRIDAY proof", objective="Build meaningful proof",
                                             worker_id="friday", idempotency_key="draft")
                started = service.start(draft["id"], idempotency_key="start")
                self.assertEqual(started["worker_id"], "friday")
                self.assertEqual(started["effective_state"], "running")
                self.assertIn("You are FRIDAY", first_provider.last_start["persona_prompt"])
                thread, turn = started["provider_thread_id"], started["current_turn_id"]
            finally:
                first.close()

            disconnected = MissionService(workroom, provider=FakeCodexProvider(fail=ConnectionError("closed")),
                                          features=MissionFeatures(True, False, True))
            disconnected.refresh_recovery_truth()
            self.assertEqual(disconnected.mission(draft["id"])["effective_state"], "provider_disconnected")

            second_provider = FakeOwnedProvider(epoch="E2")
            second = RunningServer(root / "second", second_provider)
            try:
                service = MissionService(workroom, provider=second.client,
                                         features=MissionFeatures(True, False, True))
                service.refresh_recovery_truth()
                self.assertEqual(service.mission(draft["id"])["effective_state"], "recovery_required")
                second.server.interactions.observe(observation(
                    "turn/started", "E2", thread, turn,
                    {"threadId": thread, "turn": {"id": turn, "status": "inProgress"}},
                ))
                service.sync_provider_interactions()
                self.assertEqual(service.mission(draft["id"])["effective_state"], "running")
                envelope = '{"summary":"Built","outcome":"Verified","evidence":["fake e2e"],"remaining":"Live QA"}'
                delta = observation("item/agentMessage/delta", "E2", thread, turn,
                                    {"itemId": "report", "delta": envelope})
                complete = observation("turn/completed", "E2", thread, turn,
                                       {"turn": {"id": turn, "status": "completed"}})
                second.server.interactions.observe(delta)
                second.server.interactions.observe(complete)
                second.server.interactions.observe(complete)
                service.sync_provider_interactions()
                self.assertEqual(service.mission(draft["id"])["state"], "reported")
                self.assertEqual(len(service.reports(draft["id"])["items"]), 2)
                restarted = MissionService(workroom, provider=second.client,
                                           features=MissionFeatures(True, False, True))
                self.assertEqual(restarted.mission(draft["id"])["state"], "reported")
                self.assertEqual(len(restarted.reports(draft["id"])["items"]), 2)
            finally:
                second.close()


if __name__ == "__main__":
    unittest.main()
