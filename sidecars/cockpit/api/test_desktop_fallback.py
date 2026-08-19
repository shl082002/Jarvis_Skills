from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app as cockpit_app
from desktop_fallback import prepare_desktop_fallback


class DesktopFallbackTests(unittest.TestCase):
    def test_route_prepares_registered_project_without_opening_desktop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workroom = Path(tmp) / ".jarvis"
            workroom.mkdir()
            with patch.object(cockpit_app, "WORKROOM", workroom):
                mission = cockpit_app.mission_draft(cockpit_app.MissionDraftIn(
                    title="Desktop route", objective="Carry exact evidence",
                    worker_id="friday",
                    idempotency_key="desktop-route-1",
                ))["mission"]
                result = cockpit_app.mission_desktop_fallback(
                    mission["id"], cockpit_app.DesktopFallbackIn(open_desktop=False),
                )["handoff"]
            self.assertEqual(result["project"]["working_root"], str(Path(tmp).resolve()))
            self.assertEqual(result["identity"]["mission_id"], mission["id"])
            self.assertFalse(result["desktop"]["requested"])

    def test_prepares_exact_identity_status_report_and_honest_new_task_prompt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            opened: list[Path] = []
            result = prepare_desktop_fallback(
                mission={"id": "M-7", "project_id": "ai-con", "title": "Recover safely",
                         "objective": "Continue with evidence", "state": "interrupted",
                         "provider_thread_id": "thread-7", "current_turn_id": "turn-3"},
                project={"id": "ai-con", "name": "AI_Con", "working_root": str(root),
                         "repository_root": str(root / ".jarvis/local-kit")},
                reports={"status": "available", "synthesized": {"receipt_id": "receipt-7"}},
                continuation="Run the next safe check.", open_folder=True, opener=opened.append,
            )
            self.assertEqual(opened, [root])
            self.assertEqual(result["identity"]["mission_id"], "M-7")
            self.assertEqual(result["status"], "interrupted")
            self.assertEqual(result["report"]["receipt_id"], "receipt-7")
            self.assertEqual(result["same_thread_attachment"], "unproven")
            self.assertFalse(result["seamless_takeover"])
            self.assertIn("NEW Codex Desktop task", result["continuation_prompt"])
            self.assertIn(f"Project/worktree: {root}", result["continuation_prompt"])

    def test_open_failure_keeps_recoverable_prepared_handoff(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            def fail(_: Path) -> None:
                raise OSError("Codex app unavailable")
            result = prepare_desktop_fallback(
                mission={"id": "M-8", "project_id": "ai-con", "title": "Fallback",
                         "objective": "Continue", "state": "unknown",
                         "provider_thread_id": None, "current_turn_id": None},
                project={"id": "ai-con", "name": "AI_Con", "working_root": tmp,
                         "repository_root": f"{tmp}/.jarvis/local-kit"},
                reports={"status": "missing", "synthesized": None},
                open_folder=True, opener=fail,
            )
            self.assertFalse(result["desktop"]["opened"])
            self.assertIn("Codex app unavailable", result["desktop"]["error"])
            self.assertIn("no structured report receipt observed", result["continuation_prompt"])


if __name__ == "__main__":
    unittest.main()
