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
from mission_service import MissionFeatures, MissionService
from providers.codex.daemon import ensure_token_file
from providers.fake import FakeCodexProvider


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


if __name__ == "__main__":
    unittest.main()
