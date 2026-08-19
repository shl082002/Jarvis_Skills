from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app as cockpit_app
from fastapi import HTTPException
from mission_ledger import bind_provider
from mission_service import MissionFeatures, MissionService, ProviderUnavailable
from providers.codex.daemon import ensure_token_file
from providers.fake import FakeCodexProvider


class TurnStartedReplayProvider(FakeCodexProvider):
    def __init__(self, *, thread_id: str, turn_id: str) -> None:
        super().__init__()
        self.thread_id = thread_id
        self.turn_id = turn_id

    def health(self) -> dict:
        return {"state": "ready", "provider": "codex", "connection_epoch": "E-new"}

    def interactions(self, *, after: int = 0) -> dict:
        raw = {"method": "turn/started", "params": {
            "threadId": self.thread_id, "turn": {"id": self.turn_id, "status": "inProgress"},
        }}
        item = {"cursor": 1, "observation": {
            "schema_version": 1, "source": "codex-app-server", "connection_epoch": "E-new",
            "kind": "notification", "method": "turn/started", "thread_id": self.thread_id,
            "turn_id": self.turn_id, "item_id": None, "dedupe_key": "historical-turn-started",
            "payload": raw,
        }}
        return {"cursor": 1, "oldest_cursor": 1, "connection_epoch": "E-new",
                "items": [item] if after < 1 else []}


class RecoveryResolutionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(); self.workroom = Path(self.tmp.name) / ".jarvis"
        self.workroom.mkdir()
        self.service = MissionService(self.workroom, provider=FakeCodexProvider(),
                                      features=MissionFeatures(True, False, True))

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def mission(self, *, state: str = "running", recovery: str = "needed",
                connection: str = "disconnected") -> dict:
        draft = self.service.create_draft(title="Lost evidence", objective="Acknowledge honestly",
                                          worker_id="friday", idempotency_key=f"draft-{state}-{recovery}-{connection}")
        conn = self.service._conn()
        conn.execute("UPDATE missions SET state=?,reconciliation_state=? WHERE id=?",
                     (state, "needed" if recovery == "needed" else "clean", draft["id"]))
        bind_provider(conn, binding_id=f"binding-{draft['id']}", mission_id=draft["id"], provider="codex",
                      protocol_version="0.148.0-alpha.9", provider_thread_id=f"thread-{draft['id']}",
                      current_turn_id=f"turn-{draft['id']}", connection_state=connection,
                      recovery_state=recovery, connection_epoch="E-live")
        conn.execute("UPDATE provider_bindings SET reconciliation_reason='provider_event_gap' WHERE mission_id=?",
                     (draft["id"],))
        conn.commit(); conn.close()
        return draft

    def test_exact_resolution_is_audited_idempotent_reportless_and_restart_stable(self) -> None:
        draft = self.mission()
        args = {"decision": "cancel_lost_evidence", "reason": "retained feed no longer contains terminal evidence",
                "grantor": "principal", "idempotency_key": "resolve-1"}
        first = self.service.resolve_recovery(draft["id"], **args)
        duplicate = self.service.resolve_recovery(draft["id"], **args)
        self.assertTrue(first["created"]); self.assertFalse(duplicate["created"])
        self.assertEqual(first["mission"]["state"], "cancelled")
        self.assertEqual(first["mission"]["reconciliation_state"], "acknowledged")
        self.assertEqual(self.service.reports(draft["id"])["items"], [])
        audit = next(event for event in self.service.events(draft["id"])
                     if event["event_type"] == "recovery.resolved")
        self.assertEqual(audit["source"], "operator-recovery")
        self.assertEqual(audit["payload"]["grantor"], "principal")
        self.assertEqual(audit["payload"]["thread_id"], f"thread-{draft['id']}")
        self.assertFalse(audit["payload"]["observed"])
        restarted = MissionService(self.workroom, provider=FakeCodexProvider(), features=self.service.features)
        self.assertEqual(restarted.mission(draft["id"])["state"], "cancelled")
        self.assertTrue(restarted.health()["default_path"]["safe"])
        with self.assertRaisesRegex(ValueError, "different recovery decision"):
            self.service.resolve_recovery(draft["id"], **{**args, "reason": "different"})

    def test_forbidden_states_and_healthy_running_are_rejected(self) -> None:
        draft = self.service.create_draft(title="Draft", objective="No", worker_id="friday", idempotency_key="draft-only")
        with self.assertRaisesRegex(ValueError, "not eligible"):
            self.service.resolve_recovery(draft["id"], decision="cancel_lost_evidence", reason="no", grantor="principal", idempotency_key="x")
        healthy = self.mission(state="running", recovery="clean", connection="connected")
        with self.assertRaisesRegex(ValueError, "not recovery-required"):
            self.service.resolve_recovery(healthy["id"], decision="cancel_lost_evidence", reason="no", grantor="principal", idempotency_key="y")
        for state in ("completed", "reported", "failed", "cancelled"):
            terminal = self.mission(state=state)
            with self.assertRaisesRegex(ValueError, "not eligible"):
                self.service.resolve_recovery(terminal["id"], decision="cancel_lost_evidence", reason="no",
                                              grantor="principal", idempotency_key=f"z-{state}")

    def test_route_requires_owner_only_local_bearer_token(self) -> None:
        draft = self.mission()
        token_file = self.workroom / "run/recovery.token"; token = ensure_token_file(token_file)
        body = cockpit_app.MissionRecoveryResolutionIn(
            decision="cancel_lost_evidence", reason="operator acknowledged missing evidence",
            grantor="principal", idempotency_key="route-1",
        )
        with patch.object(cockpit_app, "WORKROOM", self.workroom), patch.dict(
            os.environ, {"JARVIS_CODEX_SUPERVISOR_TOKEN_FILE": str(token_file)}, clear=False,
        ):
            with self.assertRaises(HTTPException) as denied:
                cockpit_app.mission_resolve_recovery(draft["id"], body, authorization="Bearer wrong")
            self.assertEqual(denied.exception.status_code, 401)
            result = cockpit_app.mission_resolve_recovery(draft["id"], body, authorization=f"Bearer {token}")
        self.assertEqual(result["mission"]["state"], "cancelled")

    def test_mission_level_recovery_debt_is_projected_and_resolution_neutralizes_delivery(self) -> None:
        draft = self.mission(state="running", recovery="clean", connection="connected")
        approval = self.service.observe_request(draft["id"], {
            "id": 0, "method": "item/commandExecution/requestApproval",
            "params": {"threadId": f"thread-{draft['id']}", "turnId": f"turn-{draft['id']}",
                       "itemId": "exec-zero", "command": "python3 verify.py"},
        })
        self.service.provider = FakeCodexProvider(fail=RuntimeError("provider restarted"))
        with self.assertRaises(ProviderUnavailable):
            self.service.decide_approval(
                approval["id"], decision="approve", grantor="principal", idempotency_key="delivery-zero",
            )
        self.service.provider = TurnStartedReplayProvider(
            thread_id=f"thread-{draft['id']}", turn_id=f"turn-{draft['id']}",
        )
        conn = self.service._conn()
        conn.execute("UPDATE missions SET reconciliation_state='needed' WHERE id=?", (draft["id"],))
        conn.execute("""UPDATE provider_bindings SET connection_state='connected',recovery_state='needed',
                     reconciliation_reason='provider_epoch_changed',reconciled_epoch='E-new'
                     WHERE mission_id=?""", (draft["id"],))
        conn.commit(); conn.close()

        # A replayed/new-epoch turn start is historical evidence, not proof that
        # the uncertain approval response was delivered.
        self.service.sync_provider_interactions()
        self.service.refresh_recovery_truth()

        projected = self.service.mission(draft["id"])
        self.assertEqual(projected["effective_state"], "recovery_required")
        self.assertEqual(projected["recovery_state"], "needed")
        self.assertEqual(projected["truth_reason"], "interaction_delivery_uncertain")
        self.assertTrue(cockpit_app._recovery_action(projected)["available"])
        self.assertFalse(self.service.health()["default_path"]["safe"])

        result = self.service.resolve_recovery(
            draft["id"], decision="cancel_lost_evidence",
            reason="provider restart lost acknowledgement evidence", grantor="principal",
            idempotency_key="resolve-inconsistent-row",
        )
        self.assertEqual(result["mission"]["state"], "cancelled")
        self.assertEqual(result["mission"]["reconciliation_state"], "acknowledged")
        self.assertEqual(self.service.reports(draft["id"])["items"], [])
        conn = self.service._conn()
        request_state = conn.execute(
            "SELECT state FROM approval_requests WHERE mission_id=?", (draft["id"],)
        ).fetchone()[0]
        delivery_state = conn.execute(
            "SELECT state FROM interaction_deliveries WHERE mission_id=?", (draft["id"],)
        ).fetchone()[0]
        outbox = conn.execute(
            "SELECT state,last_error FROM mission_outbox WHERE mission_id=? AND operation='approval.respond'",
            (draft["id"],),
        ).fetchone()
        conn.close()
        self.assertEqual(request_state, "expired")
        self.assertEqual(delivery_state, "failed")
        self.assertEqual(outbox[0], "failed")
        self.assertIn("cancelled lost evidence", outbox[1])
        self.assertEqual(self.service.health()["queue_depth"], 0)
        self.assertEqual(self.service.health()["reconciliation_count"], 0)
        self.service.provider = FakeCodexProvider()
        self.assertTrue(self.service.health()["default_path"]["safe"])


if __name__ == "__main__":
    unittest.main()
