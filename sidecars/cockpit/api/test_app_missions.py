"""Mission HTTP contract tests with commands disabled."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app as cockpit_app


class MissionRouteTests(unittest.TestCase):
    def test_idempotent_draft_projection_and_disabled_start(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workroom = Path(tmp) / ".jarvis"
            workroom.mkdir()
            with patch.object(cockpit_app, "WORKROOM", workroom), patch.dict(
                "os.environ",
                {"APP_SERVER_ENABLED": "0", "APP_SERVER_SHADOW": "0", "APP_SERVER_COMMANDS": "0"},
            ):
                body = cockpit_app.MissionDraftIn(
                    title="Mission draft", objective="Prove the HTTP boundary",
                    worker_id="friday",
                    idempotency_key="draft-http-1",
                )
                first = cockpit_app.mission_draft(body)
                second = cockpit_app.mission_draft(body)
                self.assertEqual(first["mission"]["id"], second["mission"]["id"])
                mission_id = first["mission"]["id"]
                state = cockpit_app.compose()
                self.assertEqual([item["id"] for item in state["missions"]], [mission_id])
                self.assertFalse(any(run["id"] == f"mission:{mission_id}" for run in state["runs"]))
                with self.assertRaisesRegex(Exception, "disabled"):
                    cockpit_app.mission_start(
                        mission_id, cockpit_app.MissionStartIn(idempotency_key="start-http-1")
                    )
                detail = cockpit_app.mission_detail(mission_id)["mission"]
                self.assertEqual(detail["state"], "draft")


if __name__ == "__main__":
    unittest.main()
