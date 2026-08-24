"""Codex collaboration lifecycle adapter and run transition tests."""
from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from codex_collab import record_codex_event
from store import append_run_log, create_task, db_path, list_run_events, list_runs, upsert_run


class CodexCollabTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.wr = Path(self.tmp.name)
        self.task = create_task(self.wr, title="Repair cockpit", status="running")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def record(self, run_id: str, *, status: str = "running", agent_id: str = "friday") -> dict:
        roles = {"friday": "builder", "dum-e": "scout"}
        phases = {"friday": "build", "dum-e": "scout"}
        return record_codex_event(
            self.wr,
            run_id=run_id,
            agent_id=agent_id,
            role=roles[agent_id],
            mission="Observed collaboration lifecycle",
            phase=phases[agent_id],
            status=status,
            task_id=self.task["id"],
        )

    def test_distinct_concurrent_runs_keep_stable_fleet_label(self) -> None:
        first = self.record("collab:7ca0")
        second = self.record("collab:8db1")
        self.assertNotEqual(first["id"], second["id"])
        self.assertEqual({run["agent_id"] for run in list_runs(self.wr)}, {"friday"})
        self.assertEqual(len(list_runs(self.wr)), 2)

    def test_dedicated_run_is_terminal_monotonic(self) -> None:
        self.record("collab:terminal")
        terminal = self.record("collab:terminal", status="done")
        self.assertIsNotNone(terminal["ended_at"])
        same = self.record("collab:terminal", status="done")
        self.assertEqual(same["ended_at"], terminal["ended_at"])
        with self.assertRaisesRegex(ValueError, "terminal run"):
            self.record("collab:terminal", status="running")
        with self.assertRaisesRegex(ValueError, "terminal run"):
            self.record("collab:terminal", status="failed")

    def test_manual_stable_id_starts_a_clean_cycle(self) -> None:
        upsert_run(
            self.wr,
            run_id="friday",
            agent_id="friday",
            task_id=self.task["id"],
            status="done",
        )
        with sqlite3.connect(db_path(self.wr)) as conn:
            conn.execute(
                "UPDATE agent_runs SET started_at=?, last_beat_at=?, ended_at=? WHERE id=?",
                (
                    "2000-01-01T00:00:00+00:00",
                    "2000-01-02T00:00:00+00:00",
                    "2000-01-02T00:00:00+00:00",
                    "friday",
                ),
            )
        restarted = upsert_run(
            self.wr,
            run_id="friday",
            agent_id="friday",
            mission="manual fallback cycle",
            status="running",
        )
        self.assertIsNone(restarted["ended_at"])
        self.assertIsNone(restarted["task_id"])
        self.assertNotEqual(restarted["started_at"], "2000-01-01T00:00:00+00:00")
        self.assertEqual(restarted["started_at"], restarted["last_beat_at"])

    def test_stale_active_run_preserves_lifecycle_and_reports_telemetry_age(self) -> None:
        self.record("collab:stale")
        terminal = self.record("collab:done", status="done")
        with sqlite3.connect(db_path(self.wr)) as conn:
            conn.execute(
                "UPDATE agent_runs SET last_beat_at=? WHERE id IN (?, ?)",
                ("2000-01-01T00:00:00+00:00", "collab:stale", terminal["id"]),
            )
        runs = {run["id"]: run for run in list_runs(self.wr)}
        self.assertEqual(runs["collab:stale"]["status"], "running")
        self.assertEqual(runs["collab:stale"]["telemetry_freshness"], "stale")
        self.assertGreater(runs["collab:stale"]["telemetry_age_seconds"], 300)
        self.assertEqual(runs["collab:done"]["status"], "done")

    def test_missing_or_malformed_observation_preserves_active_lifecycle(self) -> None:
        self.record("collab:missing")
        self.record("collab:malformed")
        with sqlite3.connect(db_path(self.wr)) as conn:
            conn.execute("UPDATE agent_runs SET last_beat_at='' WHERE id=?", ("collab:missing",))
            conn.execute("UPDATE agent_runs SET last_beat_at='not-a-timestamp' WHERE id=?", ("collab:malformed",))
        runs = {run["id"]: run for run in list_runs(self.wr)}
        for run_id in ("collab:missing", "collab:malformed"):
            self.assertEqual(runs[run_id]["status"], "running")
            self.assertEqual(runs[run_id]["telemetry_freshness"], "unavailable")
            self.assertIsNone(runs[run_id]["telemetry_age_seconds"])

    def test_waiting_for_user_is_explicit_active_truth_and_terminal_states_remain_monotonic(self) -> None:
        waiting = self.record("collab:waiting", status="waiting_for_user")
        self.assertEqual(waiting["status"], "waiting_for_user")
        self.assertIsNone(waiting["ended_at"])
        for status in ("done", "failed", "stopped"):
            run_id = f"collab:{status}"
            terminal = self.record(run_id, status=status)
            self.assertEqual(terminal["status"], status)
            self.assertIsNotNone(terminal["ended_at"])
            with self.assertRaisesRegex(ValueError, "terminal run"):
                self.record(run_id, status="running")

    def test_invalid_fields_and_task_association_are_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "agent id"):
            record_codex_event(
                self.wr,
                run_id="collab:bad-agent",
                agent_id="random-worker",
                role="builder",
                mission="no",
                phase="build",
                status="running",
            )
        with self.assertRaisesRegex(ValueError, "role for friday"):
            record_codex_event(
                self.wr,
                run_id="collab:bad-role",
                agent_id="friday",
                role="scout",
                mission="no",
                phase="build",
                status="running",
            )
        with self.assertRaisesRegex(ValueError, "unknown task"):
            record_codex_event(
                self.wr,
                run_id="collab:bad-task",
                agent_id="friday",
                role="builder",
                mission="no",
                phase="build",
                status="running",
                task_id="T-999",
            )
        with self.assertRaisesRegex(ValueError, "run id"):
            self.record("contains spaces")

    def test_agent_can_publish_progress_and_report_without_transcript_inference(self) -> None:
        report = self.wr / "reports" / "friday.md"
        report.parent.mkdir()
        report.write_text("published", encoding="utf-8")
        run = record_codex_event(
            self.wr,
            run_id="collab:published",
            agent_id="friday",
            role="builder",
            mission="Build fleet console",
            phase="build",
            status="running",
            task_id=self.task["id"],
            progress_log="Structured console wired",
            report_path="reports/friday.md",
        )
        self.assertEqual(run["report_path"], "reports/friday.md")
        logs = [event for event in list_run_events(self.wr, run["id"]) if event["type"] == "RUN_LOG"]
        self.assertEqual(logs[0]["payload"], {"message": "Structured console wired", "level": "progress"})

    def test_run_logs_are_validated_and_run_scoped(self) -> None:
        run = self.record("collab:logs")
        append_run_log(self.wr, run["id"], "First checkpoint", "info")
        append_run_log(self.wr, run["id"], "Second checkpoint", "warning")
        self.assertEqual([event["payload"]["message"] for event in list_run_events(self.wr, run["id"]) if event["type"] == "RUN_LOG"], ["First checkpoint", "Second checkpoint"])
        with self.assertRaisesRegex(ValueError, "message required"):
            append_run_log(self.wr, run["id"], "  ")
        with self.assertRaisesRegex(ValueError, "log level"):
            append_run_log(self.wr, run["id"], "Nope", "debug")
        with self.assertRaisesRegex(ValueError, "unknown run"):
            append_run_log(self.wr, "missing", "Nope")


if __name__ == "__main__":
    unittest.main()
