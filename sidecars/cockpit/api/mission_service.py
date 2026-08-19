"""Application service joining mission policy, ledger, and provider boundary."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from mission_ledger import (
    bind_provider,
    create_mission,
    create_project,
    get_mission,
    list_mission_events,
    list_missions,
    list_projects,
    queue_mission_action,
    record_provider_event,
    transition_mission,
    update_outbox,
)
from providers.base import MissionProvider, ProviderUnavailable
from providers.codex.protocol import ProtocolCompatibility, normalize_observation
from providers.codex.transport import CodexSupervisorClient, SUPERVISOR_URL
from store import connect


def _flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class MissionFeatures:
    app_server_enabled: bool = False
    app_server_shadow: bool = False
    app_server_commands: bool = False

    @classmethod
    def environment(cls) -> "MissionFeatures":
        return cls(_flag("APP_SERVER_ENABLED"), _flag("APP_SERVER_SHADOW"), _flag("APP_SERVER_COMMANDS"))


class DisabledProvider:
    def __init__(self, reason: str = "dedicated App Server provider is not configured") -> None:
        self.reason = reason

    def health(self) -> Mapping[str, Any]:
        return {"state": "disabled", "reason": self.reason}

    def start_mission(self, **_: Any) -> Any:
        raise ProviderUnavailable(self.reason)


class MissionService:
    PROJECT_ID = "ai-con"

    def __init__(self, workroom: Path, *, provider: MissionProvider | None = None,
                 features: MissionFeatures | None = None) -> None:
        self.workroom = workroom
        self.provider = provider or DisabledProvider()
        self.features = features or MissionFeatures.environment()

    def _conn(self) -> sqlite3.Connection:
        return connect(self.workroom)

    def ensure_project(self, conn: sqlite3.Connection) -> dict[str, Any]:
        workspace = self.workroom.parent
        project = create_project(
            conn, project_id=self.PROJECT_ID, name="AI_Con", working_root=str(workspace),
            repository_root=str(workspace / ".jarvis/local-kit"),
            instruction_root=str(workspace), pcr_root=str(workspace / "PCR_DOCS"),
            authority_policy={"scope": "registered-project", "remote": False},
        )
        conn.commit()
        return project

    def projects(self) -> list[dict[str, Any]]:
        conn = self._conn()
        try:
            self.ensure_project(conn)
            return list_projects(conn)
        finally:
            conn.close()

    def create_draft(self, *, title: str, objective: str, idempotency_key: str) -> dict[str, Any]:
        if not idempotency_key.strip():
            raise ValueError("idempotency key is required")
        digest = hashlib.sha256(f"{self.PROJECT_ID}\0{idempotency_key}".encode()).hexdigest()[:24]
        mission_id = f"M-{digest}"
        conn = self._conn()
        try:
            self.ensure_project(conn)
            mission = create_mission(
                conn, mission_id=mission_id, project_id=self.PROJECT_ID,
                title=title, objective=objective,
                authority={"created_by": "principal", "idempotency_key": idempotency_key},
            )
            conn.commit()
            return self._project(mission)
        finally:
            conn.close()

    def start(self, mission_id: str, *, idempotency_key: str) -> dict[str, Any]:
        if not self.features.app_server_enabled or not self.features.app_server_commands:
            raise ProviderUnavailable("App Server commands are disabled; legacy dispatch remains available")
        conn = self._conn()
        try:
            mission = get_mission(conn, mission_id)
            if not mission:
                raise ValueError("unknown mission")
            if mission["state"] == "running":
                existing = conn.execute(
                    """SELECT 1 FROM mission_outbox WHERE mission_id=? AND operation='mission.start'
                       AND idempotency_key=?""", (mission_id, idempotency_key)
                ).fetchone()
                if existing:
                    return self._project(mission)
            mission, outbox = queue_mission_action(
                conn, mission_id=mission_id, to_state="start_queued",
                expected_revision=mission["state_revision"], reason="start accepted",
                operation="mission.start", idempotency_key=idempotency_key,
                payload={"mission_id": mission_id},
            )
            if mission["state"] == "running":
                return self._project(mission)
            outbox = update_outbox(conn, outbox_id=outbox["id"], from_state="pending", to_state="leased")
            conn.commit()
            mission = transition_mission(
                conn, mission_id=mission_id, to_state="starting",
                expected_revision=mission["state_revision"], reason="provider request leased",
            )
            project = conn.execute("SELECT * FROM projects WHERE id=?", (mission["project_id"],)).fetchone()
            try:
                receipt = self.provider.start_mission(
                    mission_id=mission_id, cwd=project["working_root"],
                    objective=mission["objective"], idempotency_key=idempotency_key,
                )
                compatible, reason = ProtocolCompatibility(
                    receipt.protocol_version, receipt.schema_digest, receipt.initialized_user_agent
                ).command_gate()
                if not compatible:
                    raise ProviderUnavailable(reason)
            except Exception as exc:
                update_outbox(
                    conn, outbox_id=outbox["id"], from_state="leased", to_state="retryable",
                    error=str(exc)[:500],
                )
                conn.commit()
                current = get_mission(conn, mission_id)
                mission = transition_mission(
                    conn, mission_id=mission_id, to_state="uncertain",
                    expected_revision=current["state_revision"],
                    reason="provider start delivery is not acknowledged",
                )
                raise ProviderUnavailable(str(exc)) from exc

            binding = bind_provider(
                conn, binding_id=f"codex-{mission_id}", mission_id=mission_id,
                provider=receipt.provider, protocol_version=receipt.protocol_version,
                provider_thread_id=receipt.thread_id, current_turn_id=receipt.turn_id,
                capabilities={"source": "pinned-schema"}, connection_state="connected",
                recovery_state="clean", connection_epoch=receipt.connection_epoch,
            )
            for raw in receipt.observations:
                observation = normalize_observation(
                    json.dumps(raw, separators=(",", ":")), connection_epoch=receipt.connection_epoch
                )
                record_provider_event(
                    conn, mission_id=mission_id, binding_id=binding["id"],
                    source=observation["source"], event_type=observation["method"] or observation["kind"],
                    dedupe_key=observation["dedupe_key"], payload=observation,
                )
            update_outbox(
                conn, outbox_id=outbox["id"], from_state="leased", to_state="acknowledged"
            )
            conn.commit()  # binding acknowledgement is durable before Running.
            current = get_mission(conn, mission_id)
            mission = transition_mission(
                conn, mission_id=mission_id, to_state="running",
                expected_revision=current["state_revision"], reason="provider binding acknowledged",
                observed=True,
            )
            return self._project(get_mission(conn, mission_id) or mission)
        finally:
            conn.close()

    def mission(self, mission_id: str) -> dict[str, Any] | None:
        conn = self._conn()
        try:
            mission = get_mission(conn, mission_id)
            return self._project(mission) if mission else None
        finally:
            conn.close()

    def missions(self) -> list[dict[str, Any]]:
        conn = self._conn()
        try:
            return [self._project(item) for item in list_missions(conn)]
        finally:
            conn.close()

    def events(self, mission_id: str, *, after: int = 0) -> list[dict[str, Any]]:
        conn = self._conn()
        try:
            if not get_mission(conn, mission_id):
                raise ValueError("unknown mission")
            return list_mission_events(conn, mission_id, after=after)
        finally:
            conn.close()

    def health(self) -> dict[str, Any]:
        conn = self._conn()
        try:
            counts = {
                "queue_depth": conn.execute(
                    "SELECT COUNT(*) FROM mission_outbox WHERE state IN ('pending','retryable')"
                ).fetchone()[0],
                "inflight": conn.execute(
                    "SELECT COUNT(*) FROM mission_outbox WHERE state='leased'"
                ).fetchone()[0],
                "orphan_count": sum(1 for item in list_missions(conn) if item["state"] == "orphaned"),
                "reconciliation_count": conn.execute(
                    "SELECT COUNT(*) FROM missions WHERE reconciliation_state='needed'"
                ).fetchone()[0],
            }
        finally:
            conn.close()
        return {
            "enabled": self.features.app_server_enabled,
            "shadow": self.features.app_server_shadow,
            "commands": self.features.app_server_commands,
            "provider": dict(self.provider.health()),
            "retries": 0,
            **counts,
        }

    @staticmethod
    def _project(mission: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "id": mission["id"], "schema_version": mission["schema_version"],
            "project_id": mission["project_id"], "title": mission["title"],
            "objective": mission["objective"], "state": mission["state"],
            "state_revision": mission["state_revision"],
            "reconciliation_state": mission["reconciliation_state"],
            "provider": mission.get("provider"), "provider_thread_id": mission.get("provider_thread_id"),
            "current_turn_id": mission.get("current_turn_id"),
            "connection_state": mission.get("connection_state"),
            "last_observed_at": mission.get("last_observed_at"),
            "created_at": mission["created_at"], "updated_at": mission["updated_at"],
            "terminal_at": mission.get("terminal_at"), "source": "codex-app-server" if mission.get("provider") else "mission-ledger",
        }


def configured_mission_service(workroom: Path, *, features: MissionFeatures | None = None) -> MissionService:
    selected = features or MissionFeatures.environment()
    if not selected.app_server_enabled:
        return MissionService(workroom, features=selected)
    token_file = Path(os.environ.get(
        "JARVIS_CODEX_SUPERVISOR_TOKEN_FILE", workroom / "run/codex-supervisor.token"
    )).expanduser()
    base_url = os.environ.get("JARVIS_CODEX_SUPERVISOR_URL", SUPERVISOR_URL)
    try:
        provider: MissionProvider = CodexSupervisorClient(token_file=token_file, base_url=base_url)
    except ValueError as exc:
        provider = DisabledProvider(f"invalid supervisor configuration: {exc}")
    return MissionService(workroom, provider=provider, features=selected)
