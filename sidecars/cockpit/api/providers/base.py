"""Provider boundary used by the mission service."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Protocol


@dataclass(frozen=True)
class ProviderStartReceipt:
    provider: str
    protocol_version: str
    thread_id: str
    turn_id: str
    connection_epoch: str
    initialized_user_agent: str
    schema_digest: str
    observations: tuple[Mapping[str, Any], ...] = field(default_factory=tuple)


class MissionProvider(Protocol):
    def health(self) -> Mapping[str, Any]: ...
    def start_mission(self, *, mission_id: str, cwd: str, objective: str,
                      idempotency_key: str) -> ProviderStartReceipt: ...


class ProviderUnavailable(RuntimeError):
    pass
