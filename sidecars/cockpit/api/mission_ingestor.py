"""Single-owner background provider ingestion lifecycle."""
from __future__ import annotations

import asyncio
from contextlib import suppress
from datetime import datetime, timezone
from typing import Any, Callable


class MissionIngestor:
    def __init__(self, sync: Callable[[], dict[str, int]], *, interval: float = 0.25) -> None:
        self.sync = sync
        self.interval = interval
        self._task: asyncio.Task[None] | None = None
        self._lock = asyncio.Lock()
        self.last_error: str | None = None
        self.last_error_at: str | None = None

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
                    self.last_error = None
                    self.last_error_at = None
                except Exception as exc:
                    # Cursor truth remains unchanged; expose the retrying failure.
                    self.last_error = f"{type(exc).__name__}: {exc}"[:500]
                    self.last_error_at = datetime.now(timezone.utc).isoformat()
            await asyncio.sleep(self.interval)

    async def stop(self) -> None:
        task, self._task = self._task, None
        if not task:
            return
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

    def status(self) -> dict[str, Any]:
        return {"running": self.running, "degraded": self.last_error is not None,
                "last_error": self.last_error, "last_error_at": self.last_error_at}
