"""Deterministic provider for contract tests; never selected by production config."""
from __future__ import annotations

from typing import Any, Mapping

from providers.base import (
    JsonRpcId,
    ProviderContinuationReceipt, ProviderInteractionReceipt, ProviderInterruptReceipt,
    ProviderStartReceipt,
)
from providers.codex.protocol import PINNED_CODEX_CLI_VERSION, ProtocolCompatibility


class FakeCodexProvider:
    def __init__(self, *, fail: Exception | None = None, confirm_interrupt: bool = True) -> None:
        self.fail = fail
        self.starts: dict[str, ProviderStartReceipt] = {}
        self.responses: dict[str, ProviderInteractionReceipt] = {}
        self.confirm_interrupt = confirm_interrupt
        self.interrupts: dict[str, ProviderInterruptReceipt] = {}
        self.continuations: dict[str, ProviderContinuationReceipt] = {}
        self.start_contracts: dict[str, dict[str, str]] = {}

    def health(self) -> Mapping[str, Any]:
        return {"state": "ready" if not self.fail else "unavailable", "provider": "codex", "fake": True,
                "connection_epoch": "fake-epoch-1"}

    def start_mission(self, *, mission_id: str, cwd: str, objective: str,
                      idempotency_key: str, persona_prompt: str = "",
                      persona_digest: str = "") -> ProviderStartReceipt:
        if self.fail:
            raise self.fail
        if idempotency_key in self.starts:
            return self.starts[idempotency_key]
        manifest = ProtocolCompatibility.pinned_manifest()
        self.start_contracts[idempotency_key] = {"objective": objective,
                                                 "persona_prompt": persona_prompt,
                                                 "persona_digest": persona_digest}
        receipt = ProviderStartReceipt(
            provider="codex",
            protocol_version=PINNED_CODEX_CLI_VERSION,
            thread_id=f"thread-{mission_id}",
            turn_id=f"turn-{mission_id}",
            connection_epoch="fake-epoch-1",
            initialized_user_agent=f"Codex Desktop/{PINNED_CODEX_CLI_VERSION}",
            schema_digest=manifest["aggregate_sha256"],
            observations=(
                {"method": "thread/started", "params": {"threadId": f"thread-{mission_id}"}},
                {"method": "turn/started", "params": {"threadId": f"thread-{mission_id}", "turn": {"id": f"turn-{mission_id}", "status": "inProgress"}}},
            ),
        )
        self.starts[idempotency_key] = receipt
        return receipt

    def respond_interaction(self, *, provider_request_id: JsonRpcId, interaction_kind: str,
                            response: Mapping[str, Any], idempotency_key: str) -> ProviderInteractionReceipt:
        if self.fail:
            raise self.fail
        if interaction_kind not in {"question", "approval"}:
            raise ValueError("interaction kind must be question or approval")
        if idempotency_key not in self.responses:
            self.responses[idempotency_key] = ProviderInteractionReceipt(
                provider_request_id=provider_request_id, connection_epoch="fake-epoch-1",
                written=True, observed_ack=True,
                receipt=f"serverRequest/resolved:{provider_request_id}",
            )
        return self.responses[idempotency_key]

    def interrupt_mission(self, *, thread_id: str, turn_id: str,
                          idempotency_key: str) -> ProviderInterruptReceipt:
        if self.fail:
            raise self.fail
        return self.interrupts.setdefault(idempotency_key, ProviderInterruptReceipt(
            thread_id=thread_id, turn_id=turn_id, connection_epoch="fake-epoch-1",
            written=True, observed_interrupted=self.confirm_interrupt,
        ))

    def continue_mission(self, *, thread_id: str, previous_turn_id: str, objective: str,
                         idempotency_key: str) -> ProviderContinuationReceipt:
        if self.fail:
            raise self.fail
        return self.continuations.setdefault(idempotency_key, ProviderContinuationReceipt(
            thread_id=thread_id, previous_turn_id=previous_turn_id,
            turn_id=f"turn-cont-{len(self.continuations) + 1}", connection_epoch="fake-epoch-1",
            materialized=True,
        ))
