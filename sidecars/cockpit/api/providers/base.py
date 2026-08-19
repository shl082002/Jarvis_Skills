"""Provider boundary used by the mission service."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Protocol, Union


JsonRpcId = Union[str, int]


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


@dataclass(frozen=True)
class ProviderInteractionReceipt:
    provider_request_id: JsonRpcId
    connection_epoch: str
    written: bool
    observed_ack: bool = False
    receipt: str = ""


@dataclass(frozen=True)
class ProviderInterruptReceipt:
    thread_id: str
    turn_id: str
    connection_epoch: str
    written: bool
    observed_interrupted: bool = False


@dataclass(frozen=True)
class ProviderContinuationReceipt:
    thread_id: str
    previous_turn_id: str
    turn_id: str
    connection_epoch: str
    materialized: bool


class MissionProvider(Protocol):
    def health(self) -> Mapping[str, Any]: ...
    def start_mission(self, *, mission_id: str, cwd: str, objective: str,
                      idempotency_key: str, persona_prompt: str = "",
                      persona_digest: str = "") -> ProviderStartReceipt: ...
    def respond_interaction(self, *, provider_request_id: JsonRpcId, interaction_kind: str,
                            response: Mapping[str, Any], idempotency_key: str) -> ProviderInteractionReceipt: ...
    def interrupt_mission(self, *, thread_id: str, turn_id: str,
                          idempotency_key: str) -> ProviderInterruptReceipt: ...
    def continue_mission(self, *, thread_id: str, previous_turn_id: str, objective: str,
                         idempotency_key: str) -> ProviderContinuationReceipt: ...


class ProviderUnavailable(RuntimeError):
    pass
