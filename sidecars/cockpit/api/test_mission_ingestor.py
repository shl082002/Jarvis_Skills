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


if __name__ == "__main__":
    unittest.main()
