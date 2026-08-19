"""Deterministic provider for contract tests; never selected by production config."""
from __future__ import annotations

from typing import Any, Mapping

from providers.base import ProviderStartReceipt
from providers.codex.protocol import PINNED_CODEX_CLI_VERSION, ProtocolCompatibility


class FakeCodexProvider:
    def __init__(self, *, fail: Exception | None = None) -> None:
        self.fail = fail
        self.starts: dict[str, ProviderStartReceipt] = {}

    def health(self) -> Mapping[str, Any]:
        return {"state": "ready" if not self.fail else "unavailable", "provider": "codex", "fake": True}

    def start_mission(self, *, mission_id: str, cwd: str, objective: str,
                      idempotency_key: str) -> ProviderStartReceipt:
        if self.fail:
            raise self.fail
        if idempotency_key in self.starts:
            return self.starts[idempotency_key]
        manifest = ProtocolCompatibility.pinned_manifest()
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
