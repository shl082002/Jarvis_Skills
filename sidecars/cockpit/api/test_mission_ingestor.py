from __future__ import annotations

import asyncio
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from mission_ingestor import MissionIngestor
from mission_service import MissionFeatures, MissionService
from providers.fake import FakeCodexProvider


class HighVolumeProvider(FakeCodexProvider):
    def __init__(self) -> None:
        super().__init__(); self.feed: list[dict] = []; self.after_calls: list[int] = []

    def interactions(self, *, after: int = 0) -> dict:
        self.after_calls.append(after)
        return {"cursor": self.feed[-1]["cursor"] if self.feed else 0,
                "oldest_cursor": self.feed[0]["cursor"] if self.feed else 1,
                "connection_epoch": "fake-epoch-1",
                "items": [item for item in self.feed if item["cursor"] > after]}

    def add(self, method: str, thread: str, turn: str, params: dict) -> None:
        raw = {"method": method, "params": params}; cursor = len(self.feed) + 1
        normalized = {"schema_version": 1, "source": "codex-app-server",
                      "connection_epoch": "fake-epoch-1", "kind": "notification", "method": method,
                      "thread_id": thread, "turn_id": turn, "item_id": params.get("itemId"),
                      "dedupe_key": hashlib.sha256(f"{cursor}:".encode() + json.dumps(raw, sort_keys=True).encode()).hexdigest(),
                      "payload": raw}
        self.feed.append({"cursor": cursor, "observation": normalized})

    def add_request(self, request_id: str | int, method: str, thread: str, turn: str, params: dict) -> None:
        raw = {"id": request_id, "method": method, "params": params}; cursor = len(self.feed) + 1
        normalized = {"schema_version": 1, "source": "codex-app-server",
                      "connection_epoch": "fake-epoch-1", "kind": "server_request", "method": method,
                      "thread_id": thread, "turn_id": turn, "item_id": params.get("itemId"),
                      "dedupe_key": hashlib.sha256(f"{cursor}:".encode() + json.dumps(raw, sort_keys=True).encode()).hexdigest(),
                      "payload": raw}
        self.feed.append({"cursor": cursor, "observation": normalized})


class MissionIngestorTests(unittest.IsolatedAsyncioTestCase):
    async def test_one_task_serializes_background_ingestion_and_stops_cleanly(self) -> None:
        active = calls = peak = 0

        def sync() -> dict[str, int]:
            nonlocal active, calls, peak
            active += 1; peak = max(peak, active); calls += 1; active -= 1
            return {"observed": 0, "persisted": 0}

        ingestor = MissionIngestor(sync, interval=0.001)
        await ingestor.start(); first = ingestor._task
        await ingestor.start()
        self.assertIs(ingestor._task, first)
        await asyncio.sleep(0.02)
        await ingestor.stop()
        self.assertGreater(calls, 0)
        self.assertEqual(peak, 1)
        self.assertFalse(ingestor.running)

    async def test_background_failure_is_observable_until_a_successful_retry(self) -> None:
        calls = 0

        def sync() -> dict[str, int]:
            nonlocal calls
            calls += 1
            if calls == 1:
                raise RuntimeError("fixture feed failed")
            return {"observed": 0, "persisted": 0}

        ingestor = MissionIngestor(sync, interval=0.05)
        await ingestor.start()
        await asyncio.sleep(0.01)
        failed = ingestor.status()
        self.assertTrue(failed["degraded"])
        self.assertIn("fixture feed failed", failed["last_error"])
        self.assertIsNotNone(failed["last_error_at"])
        await asyncio.sleep(0.06)
        self.assertFalse(ingestor.status()["degraded"])
        await ingestor.stop()

    async def test_background_ingests_three_interleaved_missions_over_legacy_window(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workroom = Path(tmp) / ".jarvis"; workroom.mkdir()
            provider = HighVolumeProvider()
            service = MissionService(workroom, provider=provider, features=MissionFeatures(True, False, True))
            missions = []
            for worker in ("dum-e", "friday", "jocasta"):
                draft = service.create_draft(title=f"{worker} volume", objective="Prove isolation",
                                             worker_id=worker, idempotency_key=f"draft-{worker}")
                missions.append(service.start(draft["id"], idempotency_key=f"start-{worker}"))
            for index in range(90):
                for mission in missions:
                    provider.add("item/agentMessage/delta", mission["provider_thread_id"], mission["current_turn_id"],
                                 {"itemId": f"noise-{index}", "delta": "working "})
            for mission in missions:
                envelope = json.dumps({"summary": f"{mission['worker_id']} complete", "outcome": "verified",
                                       "evidence": ["high-volume fixture"], "remaining": "none"}, separators=(",", ":"))
                provider.add("item/agentMessage/delta", mission["provider_thread_id"], mission["current_turn_id"],
                             {"itemId": "report", "delta": "\n" + envelope})
                provider.add("turn/completed", mission["provider_thread_id"], mission["current_turn_id"],
                             {"turn": {"id": mission["current_turn_id"], "status": "completed"}})
            self.assertGreater(len(provider.feed), 256)
            ingestor = MissionIngestor(service.ingest_once, interval=0.001)
            await ingestor.start()
            for _ in range(1000):
                if all(service.mission(item["id"])["state"] == "reported" for item in missions):
                    break
                await asyncio.sleep(0.005)
            await ingestor.stop()
            self.assertTrue(all(service.mission(item["id"])["state"] == "reported" for item in missions))
            self.assertTrue(all(len(service.reports(item["id"])["items"]) == 2 for item in missions))
            cursor = provider.feed[-1]["cursor"]
            restarted = MissionService(workroom, provider=provider, features=service.features)
            restarted.sync_provider_interactions()
            self.assertEqual(provider.after_calls[-1], cursor)
            self.assertTrue(all(restarted.mission(item["id"])["worker_id"] == item["worker_id"] for item in missions))

    async def test_numeric_approval_and_quarantined_event_do_not_starve_later_terminals(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workroom = Path(tmp) / ".jarvis"; workroom.mkdir()
            provider = HighVolumeProvider()
            service = MissionService(workroom, provider=provider, features=MissionFeatures(True, False, True))
            missions = {}
            for worker in ("friday", "dum-e", "jocasta"):
                draft = service.create_draft(title=f"{worker} ordered", objective="Prove ordered replay",
                                             worker_id=worker, idempotency_key=f"draft-{worker}")
                missions[worker] = service.start(draft["id"], idempotency_key=f"start-{worker}")
            friday = missions["friday"]
            provider.add_request(0, "item/commandExecution/requestApproval",
                                 friday["provider_thread_id"], friday["current_turn_id"],
                                 {"threadId": friday["provider_thread_id"], "turnId": friday["current_turn_id"],
                                  "itemId": "exec-zero", "command": "python3 verify.py"})
            # A cursor-bearing malformed event is quarantined before the cursor advances.
            provider.feed.append({"cursor": 2, "observation": {
                "connection_epoch": "fake-epoch-1", "method": "poison/test",
                "thread_id": "unbound-thread", "payload": "not-an-object",
            }})
            for cursor, worker in ((3, "dum-e"), (4, "jocasta")):
                mission = missions[worker]
                raw = {"method": "turn/completed", "params": {
                    "turn": {"id": mission["current_turn_id"], "status": "completed"}}}
                provider.feed.append({"cursor": cursor, "observation": {
                    "schema_version": 1, "source": "codex-app-server", "connection_epoch": "fake-epoch-1",
                    "kind": "notification", "method": "turn/completed",
                    "thread_id": mission["provider_thread_id"], "turn_id": mission["current_turn_id"],
                    "item_id": None, "dedupe_key": f"terminal-{worker}", "payload": raw,
                }})

            self.assertEqual(service.sync_provider_interactions(), {"observed": 4, "persisted": 3})
            self.assertEqual(service.mission(friday["id"])["state"], "needs_input")
            self.assertEqual(service.interactions(friday["id"])[0]["provider_request_id"], 0)
            for worker in ("dum-e", "jocasta"):
                self.assertEqual(service.mission(missions[worker]["id"])["state"], "completed")
                self.assertEqual(service.reports(missions[worker]["id"])["items"], [])
            conn = service._conn()
            self.assertEqual(conn.execute(
                "SELECT cursor FROM provider_event_cursors WHERE provider='codex'"
            ).fetchone()[0], 4)
            failure = conn.execute(
                "SELECT cursor,error,resolved_at FROM provider_ingestion_failures"
            ).fetchone()
            conn.close()
            self.assertEqual(failure[0], 2)
            self.assertIn("payload must be an object", failure[1])
            self.assertIsNone(failure[2])
            self.assertEqual(service.health()["ingestion_failure_count"], 1)
            self.assertFalse(service.health()["default_path"]["safe"])
            restarted = MissionService(workroom, provider=provider, features=service.features)
            self.assertEqual(restarted.sync_provider_interactions(), {"observed": 0, "persisted": 0})
            self.assertEqual(provider.after_calls[-1], 4)


if __name__ == "__main__":
    unittest.main()
