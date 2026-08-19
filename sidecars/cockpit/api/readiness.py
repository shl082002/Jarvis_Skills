"""Operational classification for bounded Uvicorn reload gaps versus wedges."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Readiness:
    state: str
    ready: bool
    reason: str
    age_seconds: float | None


def classify_readiness(*, now: float, last_health_at: float | None,
                       reload_started_at: float | None, reloader_alive: bool,
                       listener_present: bool, reload_grace_seconds: float = 5.0) -> Readiness:
    """Classify evidence without promising zero downtime during --reload."""
    if reload_started_at is not None and last_health_at is not None and last_health_at >= reload_started_at:
        return Readiness("ready", True, "replacement worker answered health", max(0, now - last_health_at))
    if reload_started_at is not None:
        age = max(0, now - reload_started_at)
        if reloader_alive and age <= reload_grace_seconds:
            return Readiness("reloading", False, "worker replacement is inside the bounded reload grace", age)
        if listener_present:
            return Readiness("wedged", False, "listener exists but replacement health missed the reload bound", age)
        return Readiness("failed", False, "reloader died or no listener recovered before the reload bound", age)
    if last_health_at is not None:
        return Readiness("ready", True, "worker answered health", max(0, now - last_health_at))
    if listener_present:
        return Readiness("wedged", False, "listener exists without an observed healthy worker", None)
    return Readiness("failed", False, "no listener or healthy worker observed", None)


class ReloadCycle:
    """Deterministic acceptance seam for a real Uvicorn reload observation."""

    def __init__(self, *, reloader_pid: int, worker_pid: int, started_at: float) -> None:
        self.reloader_pid = reloader_pid
        self.original_worker_pid = worker_pid
        self.started_at = started_at
        self.websocket_close_code: int | None = None
        self.reloader_confirmed = False
        self.replacement_worker_pid: int | None = None
        self.replacement_health_at: float | None = None
        self.websocket_reconnected_at: float | None = None

    def observe_websocket_close(self, code: int) -> None:
        if code != 1012:
            raise ValueError("reload WebSocket must close with restart code 1012")
        self.websocket_close_code = code

    def observe_reloader(self, pid: int) -> None:
        if pid != self.reloader_pid:
            raise ValueError("parent reloader process changed")
        self.reloader_confirmed = True

    def observe_replacement_health(self, *, worker_pid: int, observed_at: float) -> None:
        if self.websocket_close_code != 1012:
            raise ValueError("replacement health arrived before restart close evidence")
        if worker_pid == self.original_worker_pid:
            raise ValueError("replacement health must come from a different worker")
        self.replacement_worker_pid = worker_pid
        self.replacement_health_at = observed_at

    def observe_websocket_reconnect(self, *, worker_pid: int, observed_at: float) -> None:
        if self.replacement_worker_pid is None:
            raise ValueError("WebSocket reconnect arrived before replacement health")
        if worker_pid != self.replacement_worker_pid:
            raise ValueError("WebSocket reconnect must reach the replacement worker")
        self.websocket_reconnected_at = observed_at

    def accepted(self, *, deadline_seconds: float = 5.0) -> bool:
        return bool(
            self.reloader_confirmed
            and self.websocket_close_code == 1012
            and self.replacement_worker_pid is not None
            and self.replacement_health_at is not None
            and self.websocket_reconnected_at is not None
            and self.replacement_health_at - self.started_at <= deadline_seconds
            and self.websocket_reconnected_at - self.started_at <= deadline_seconds
        )

    def readiness(self, *, now: float, reloader_alive: bool, listener_present: bool,
                  grace_seconds: float = 5.0) -> Readiness:
        return classify_readiness(
            now=now, last_health_at=self.replacement_health_at,
            reload_started_at=self.started_at, reloader_alive=reloader_alive,
            listener_present=listener_present, reload_grace_seconds=grace_seconds,
        )
