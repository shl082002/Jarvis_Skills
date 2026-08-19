"""Single-owner background provider ingestion lifecycle."""
from __future__ import annotations

import asyncio
from contextlib import suppress
from typing import Any, Callable


class MissionIngestor:
    def __init__(self, sync: Callable[[], dict[str, int]], *, interval: float = 0.25) -> None:
        self.sync = sync
        self.interval = interval
        self._task: asyncio.Task[None] | None = None
        self._lock = asyncio.Lock()

    @property
    def running(self) -> bool:
        return bool(self._task and not self._task.done())

    async def start(self) -> None:
        if not self.running:
            self._task = asyncio.create_task(self._run(), name="mission-control-provider-ingestor")

    async def _run(self) -> None:
        while True:
            async with self._lock:
                try:
                    await asyncio.to_thread(self.sync)
                except Exception:
                    # Durable truth remains unchanged; next bounded poll retries.
                    pass
            await asyncio.sleep(self.interval)

    async def stop(self) -> None:
        task, self._task = self._task, None
        if not task:
            return
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
