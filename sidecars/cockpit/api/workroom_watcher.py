"""One workroom watcher shared by every browser connection."""
from __future__ import annotations

import asyncio
from contextlib import suppress
from pathlib import Path
from typing import Any, AsyncIterator, Awaitable, Callable

class SharedWorkroomWatcher:
    def __init__(self, root: Path, *, watch_filter: Callable[[Any, str], bool],
                 snapshot: Callable[[], dict], publish: Callable[[dict], Awaitable[None]],
                 changes: Callable[[], AsyncIterator[Any]] | None = None) -> None:
        self.root = root
        self.watch_filter = watch_filter
        self.snapshot = snapshot
        self.publish = publish
        self._changes = changes
        self._task: asyncio.Task[None] | None = None

    @property
    def running(self) -> bool:
        return bool(self._task and not self._task.done())

    async def start(self) -> None:
        if self.running:
            return
        self._task = asyncio.create_task(self._run(), name="mission-control-workroom-watcher")

    async def _run(self) -> None:
        if self._changes:
            stream = self._changes()
        else:
            from watchfiles import awatch
            stream = awatch(self.root, recursive=True, watch_filter=self.watch_filter)
        async for _ in stream:
            # compose() performs filesystem/SQLite and optional loopback health I/O.
            # Never execute that synchronous work on the ASGI event loop.
            await self.publish(await asyncio.to_thread(self.snapshot))

    async def stop(self) -> None:
        task, self._task = self._task, None
        if not task:
            return
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
