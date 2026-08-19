"""Shared watcher lifecycle tests."""
from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path

from workroom_watcher import SharedWorkroomWatcher


class SharedWorkroomWatcherTests(unittest.IsolatedAsyncioTestCase):
    async def test_one_task_is_shared_and_shutdown_cancels_cleanly(self) -> None:
        wake = asyncio.Event()
        finalized = asyncio.Event()
        published = []

        async def changes():
            try:
                await wake.wait()
                yield {"changed"}
                await asyncio.Event().wait()
            finally:
                finalized.set()

        async def publish(payload: dict) -> None:
            published.append(payload)

        with tempfile.TemporaryDirectory() as tmp:
            watcher = SharedWorkroomWatcher(
                Path(tmp), watch_filter=lambda *_: True,
                snapshot=lambda: {"snapshot": 1}, publish=publish, changes=changes,
            )
            await watcher.start()
            task = watcher._task
            await watcher.start()
            self.assertIs(watcher._task, task)
            wake.set()
            for _ in range(20):
                if published:
                    break
                await asyncio.sleep(0)
            self.assertEqual(published, [{"snapshot": 1}])
            await watcher.stop()
            self.assertFalse(watcher.running)
            self.assertTrue(finalized.is_set())


if __name__ == "__main__":
    unittest.main()
