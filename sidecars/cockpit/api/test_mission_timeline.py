from __future__ import annotations

import unittest

from app import _mission_run
from mission_timeline import TRACE_LIMIT, project_timeline


def event(identifier: int, method: str, *, item: str = "", params: dict | None = None) -> dict:
    payload = {"schema_version": 1, "source": "codex-app-server", "kind": "notification",
               "method": method, "item_id": item or None, "payload": {"method": method, "params": params or {}}}
    return {"id": identifier, "source": "codex-app-server", "event_type": method,
            "observed_at": f"2026-08-19T00:00:{identifier:02d}Z", "payload": payload}


class MissionTimelineTests(unittest.TestCase):
    def test_run_uses_compact_title_and_keeps_objective_only_as_expanded_detail(self) -> None:
        run = _mission_run({"id": "M-1", "title": "Repair console", "objective": "A very long exact objective",
                            "state": "running", "created_at": "2026-08-19T00:00:00Z", "updated_at": "2026-08-19T00:00:00Z",
                            "last_observed_at": None, "terminal_at": None, "source": "mission-ledger"})
        self.assertEqual(run["mission"], "Repair console")
        self.assertEqual(run["objective"], "A very long exact objective")

    def test_message_tokens_become_one_complete_item_without_fragment_rows(self) -> None:
        raw = [event(1, "item/agentMessage/delta", item="message-1", params={"delta": "Hel"}),
               event(2, "item/agentMessage/delta", item="message-1", params={"delta": "lo"})]
        result = project_timeline(raw, run_id="mission:M-1")
        self.assertEqual(len(result["timeline"]), 1)
        self.assertEqual(result["timeline"][0]["type"], "message")
        self.assertEqual(result["timeline"][0]["payload"]["message"], "Hello")
        self.assertEqual(result["provider_trace"]["items"], raw)

    def test_commands_keep_command_and_exit_truth_while_stdout_stays_in_trace(self) -> None:
        raw = [
            event(1, "item/started", item="cmd-1", params={"item": {"type": "commandExecution", "command": "npm test"}}),
            event(2, "item/commandExecution/outputDelta", item="cmd-1", params={"delta": "12 passed"}),
            event(3, "item/completed", item="cmd-1", params={"item": {"type": "commandExecution", "command": "npm test", "exitCode": 0}}),
            event(4, "item/started", item="cmd-2", params={"item": {"type": "commandExecution", "command": "git status"}}),
        ]
        timeline = project_timeline(raw, run_id="mission:M-1")["timeline"]
        commands = [item for item in timeline if item["type"] == "command"]
        self.assertEqual(len(commands), 2)
        self.assertEqual(commands[0]["payload"]["message"], "npm test · exit 0")
        self.assertNotIn("12 passed", commands[0]["payload"]["message"])
        self.assertIn("git status", commands[1]["payload"]["message"])

    def test_output_only_command_is_a_compact_milestone(self) -> None:
        raw = [event(1, "item/commandExecution/outputDelta", item="cmd-1", params={"delta": "very noisy output"})]
        result = project_timeline(raw, run_id="mission:M-1")
        self.assertEqual(result["timeline"][0]["payload"]["message"], "Command executed")
        self.assertEqual(result["provider_trace"]["items"], raw)

    def test_order_dedupe_errors_questions_files_completion_and_reports_remain_prominent(self) -> None:
        raw = [
            event(1, "turn/started", params={"turn": {"status": "inProgress"}}),
            event(2, "turn/started", params={"turn": {"status": "inProgress"}}),
            event(3, "error", params={"message": "Tests failed"}),
            event(4, "item/fileChange/patchUpdated", item="file-1", params={"path": "app.py"}),
            event(5, "turn/completed", params={"turn": {"status": "completed"}}),
        ]
        interactions = [{"id": "Q-1", "kind": "question", "state": "pending", "updated_at": "2026-08-19T00:00:06Z"}]
        reports = [{"id": "R-1", "kind": "worker", "created_at": "2026-08-19T00:00:07Z",
                    "content": {"summary": "Build report"}}]
        timeline = project_timeline(raw, run_id="mission:M-1", interactions=interactions, reports=reports)["timeline"]
        self.assertEqual(sum(item["payload"]["message"].startswith("Work started") for item in timeline), 1)
        types = {item["type"] for item in timeline}
        self.assertTrue({"error", "file", "question", "report", "milestone"}.issubset(types))
        self.assertEqual([item["created_at"] for item in timeline], sorted(item["created_at"] for item in timeline))

    def test_trace_is_bounded_without_losing_durable_total(self) -> None:
        raw = [event(index, "warning", params={"message": f"warning {index}"}) for index in range(1, TRACE_LIMIT + 21)]
        trace = project_timeline(raw, run_id="mission:M-1")["provider_trace"]
        self.assertEqual(len(trace["items"]), TRACE_LIMIT)
        self.assertEqual(trace["total"], TRACE_LIMIT + 20)
        self.assertEqual(trace["truncated"], 20)
        self.assertEqual(trace["items"][0]["id"], 21)


if __name__ == "__main__":
    unittest.main()
