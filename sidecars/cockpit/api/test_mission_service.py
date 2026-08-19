"""Mission service vertical path and provider truth tests."""
from __future__ import annotations

import json
import os
import queue
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from mission_service import MissionFeatures, MissionService, ProviderUnavailable
from providers.codex.supervisor import CodexStdioSupervisor, _installed_schema_digest
from providers.codex.protocol import ProtocolCompatibility
from providers.fake import FakeCodexProvider
from store import connect


class MissionServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.wr = Path(self.tmp.name) / ".jarvis"
        self.wr.mkdir()
        self.provider = FakeCodexProvider()
        self.service = MissionService(
            self.wr, provider=self.provider,
            features=MissionFeatures(True, False, True),
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def draft(self) -> dict:
        return self.service.create_draft(
            title="Inspect control path", objective="Observe one bounded Codex mission",
            worker_id="friday",
            idempotency_key="draft-1",
        )

    def test_draft_and_start_are_idempotent_and_binding_precedes_running(self) -> None:
        first = self.draft()
        same = self.draft()
        self.assertEqual(first["id"], same["id"])
        started = self.service.start(first["id"], idempotency_key="start-1")
        repeated = self.service.start(first["id"], idempotency_key="start-1")
        self.assertEqual(started["id"], repeated["id"])
        self.assertEqual(started["state"], "running")
        self.assertEqual(started["provider_thread_id"], f"thread-{first['id']}")
        self.assertEqual(len(self.provider.starts), 1)
        self.assertEqual(started["worker_id"], "friday")
        contract = self.provider.start_contracts["start-1"]
        self.assertIn("You are FRIDAY", contract["persona_prompt"])
        self.assertIn("TERMINAL REPORT CONTRACT", contract["objective"])
        self.assertEqual(len(contract["persona_digest"]), 64)
        conn = connect(self.wr)
        try:
            binding = conn.execute("SELECT * FROM provider_bindings WHERE mission_id=?", (first["id"],)).fetchone()
            self.assertIsNotNone(binding)
            self.assertEqual(conn.execute(
                "SELECT state FROM mission_outbox WHERE mission_id=?", (first["id"],)
            ).fetchone()[0], "acknowledged")
            transitions = [json.loads(row[0]) for row in conn.execute(
                "SELECT payload FROM mission_events WHERE mission_id=? AND event_type='mission.transition' ORDER BY id",
                (first["id"],),
            )]
            self.assertEqual([item["to"] for item in transitions], ["start_queued", "starting", "running"])
            self.assertTrue(transitions[-1]["observed"])
        finally:
            conn.close()

    def test_commands_default_off_without_mutating_draft(self) -> None:
        service = MissionService(self.wr, provider=self.provider, features=MissionFeatures())
        draft = service.create_draft(title="Safe draft", objective="No provider", worker_id="friday", idempotency_key="d")
        with self.assertRaisesRegex(ProviderUnavailable, "disabled"):
            service.start(draft["id"], idempotency_key="s")
        self.assertEqual(service.mission(draft["id"])["state"], "draft")
        self.assertEqual(len(self.provider.starts), 0)

    def test_draft_rejects_unregistered_worker(self) -> None:
        with self.assertRaisesRegex(ValueError, "registered fleet worker"):
            self.service.create_draft(title="No", objective="No", worker_id="../../agent", idempotency_key="bad")

    def test_disconnect_or_provider_failure_is_uncertain_not_running(self) -> None:
        failed = MissionService(
            self.wr, provider=FakeCodexProvider(fail=ConnectionError("stdio disconnected")),
            features=MissionFeatures(True, False, True),
        )
        draft = failed.create_draft(title="Disconnect", objective="Stay honest", worker_id="friday", idempotency_key="d-fail")
        with self.assertRaisesRegex(ProviderUnavailable, "disconnected"):
            failed.start(draft["id"], idempotency_key="s-fail")
        mission = failed.mission(draft["id"])
        self.assertEqual(mission["state"], "uncertain")
        self.assertEqual(mission["reconciliation_state"], "needed")
        conn = connect(self.wr)
        try:
            self.assertEqual(conn.execute(
                "SELECT state FROM mission_outbox WHERE mission_id=?", (draft["id"],)
            ).fetchone()[0], "retryable")
        finally:
            conn.close()

    def test_observed_events_are_redacted_and_source_labelled(self) -> None:
        draft = self.draft()
        self.service.start(draft["id"], idempotency_key="start-redact")
        events = self.service.events(draft["id"])
        provider_events = [event for event in events if event["source"] == "codex-app-server"]
        self.assertEqual(len(provider_events), 2)
        self.assertTrue(all(event["payload"]["source"] == "codex-app-server" for event in provider_events))

    def test_health_exposes_disabled_truth_and_queue_metrics(self) -> None:
        health = MissionService(self.wr, features=MissionFeatures()).health()
        self.assertFalse(health["enabled"])
        self.assertEqual(health["provider"]["state"], "disabled")
        self.assertEqual(health["queue_depth"], 0)
        self.assertIn("orphan_count", health)


class _FakeProcess:
    def __init__(self, lines: list[str]) -> None:
        self.stdout = iter(lines)


class SupervisorBoundaryTests(unittest.TestCase):
    def test_installed_schema_matches_pinned_evidence(self) -> None:
        self.assertEqual(
            _installed_schema_digest(), ProtocolCompatibility.pinned_manifest()["aggregate_sha256"]
        )

    def test_uvicorn_or_any_unmarked_process_cannot_own_child(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "dedicated process"):
                CodexStdioSupervisor(lambda _: None)

    def test_reader_correlates_response_and_retains_unknown_redacted_event(self) -> None:
        captured = []
        with patch.dict(os.environ, {"JARVIS_CODEX_SUPERVISOR_PROCESS": "1"}):
            supervisor = CodexStdioSupervisor(captured.append)
        response_queue: queue.Queue = queue.Queue(maxsize=1)
        supervisor._pending[7] = response_queue
        supervisor._epoch = "epoch-test"
        supervisor._state = "ready"
        supervisor._process = _FakeProcess([
            '{"id":7,"result":{"ok":true}}\n',
            '{"method":"future/event","params":{"apiKey":"secret","value":3}}\n',
            'not-json\n',
        ])
        supervisor._read_loop()
        self.assertTrue(response_queue.get_nowait()["result"]["ok"])
        self.assertEqual(captured[0]["payload"]["params"]["apiKey"], "[REDACTED]")
        metrics = supervisor.metrics()
        self.assertEqual(metrics.unknown_events, 1)
        self.assertEqual(metrics.malformed_frames, 1)
        self.assertEqual(metrics.state, "disconnected")

    def test_supervisor_start_requires_acknowledged_thread_and_turn_ids(self) -> None:
        with patch.dict(os.environ, {"JARVIS_CODEX_SUPERVISOR_PROCESS": "1"}):
            supervisor = CodexStdioSupervisor(lambda _: None)
        manifest = ProtocolCompatibility.pinned_manifest()
        supervisor._state = "ready"
        supervisor._epoch = "epoch-real-boundary"
        supervisor._user_agent = "Codex Desktop/0.148.0-alpha.9"
        supervisor._schema_digest = manifest["aggregate_sha256"]
        supervisor.request = Mock(side_effect=[
            {"thread": {"id": "thread-ack"}}, {"turn": {"id": "turn-ack"}},
        ])
        receipt = supervisor.start_mission(
            mission_id="M-test", cwd="/tmp/project", objective="Inspect only",
            idempotency_key="start-1",
        )
        self.assertEqual((receipt.thread_id, receipt.turn_id), ("thread-ack", "turn-ack"))
        self.assertEqual(supervisor.request.call_args_list[1].args[0], "turn/start")


if __name__ == "__main__":
    unittest.main()
