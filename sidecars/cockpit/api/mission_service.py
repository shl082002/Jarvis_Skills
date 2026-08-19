"""Application service joining mission policy, ledger, and provider boundary."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from mission_ledger import (
    bind_provider,
    create_approval,
    create_interaction,
    create_mission,
    create_project,
    get_mission,
    get_request,
    enqueue_outbox,
    list_pending_requests,
    list_mission_events,
    list_missions,
    list_projects,
    queue_mission_action,
    queue_delivery,
    record_provider_event,
    transition_mission,
    transition_delivery,
    transition_request,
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

    def respond_interaction(self, **_: Any) -> Any:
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

    def observe_request(self, mission_id: str, observation: Mapping[str, Any]) -> dict[str, Any]:
        """Persist a provider server request before projecting Needs You."""
        method = str(observation.get("method") or "")
        kind = "question" if method == "item/tool/requestUserInput" else "approval" if method in {
            "item/commandExecution/requestApproval", "item/fileChange/requestApproval",
            "item/permissions/requestApproval",
        } else ""
        if not kind:
            raise ValueError("observation is not a supported interaction request")
        raw_request_id = observation.get("id")
        request_id = raw_request_id if isinstance(raw_request_id, str) else ""
        params = observation.get("params")
        if not request_id or not isinstance(params, Mapping):
            raise ValueError("provider request id and params are required")
        conn = self._conn()
        try:
            mission = get_mission(conn, mission_id)
            if not mission:
                raise ValueError("unknown mission")
            binding = conn.execute("SELECT * FROM provider_bindings WHERE mission_id=?", (mission_id,)).fetchone()
            if not binding:
                raise ValueError("mission has no provider binding")
            turn_id, item_id = str(params.get("turnId") or ""), str(params.get("itemId") or "")
            if not turn_id or not item_id:
                raise ValueError("provider turn and item correlation are required")
            correlation = f"{binding['id']}:{request_id}"
            stable_id = f"{'Q' if kind == 'question' else 'A'}-{hashlib.sha256(correlation.encode()).hexdigest()[:20]}"
            if kind == "question":
                request, _ = create_interaction(
                    conn, interaction_id=stable_id, mission_id=mission_id, binding_id=binding["id"],
                    provider_request_id=request_id, turn_id=turn_id, item_id=item_id,
                    question={"questions": params.get("questions") or [], "blocking": bool(params.get("isBlocking", True))},
                    expires_at=observation.get("expires_at"),
                )
            else:
                action = self._approval_action(method, params)
                request, _ = create_approval(
                    conn, approval_id=stable_id, mission_id=mission_id, binding_id=binding["id"],
                    provider_request_id=request_id, turn_id=turn_id, item_id=item_id,
                    approval_kind=method, action=action,
                    consequence=self._approval_consequence(method, action),
                    requested_scope={"mode": "one-shot", "mission_id": mission_id, "item_id": item_id},
                    available_decisions=["approve", "reject"], expires_at=observation.get("expires_at"),
                )
            # The durable request exists before the mission projection changes.
            conn.commit()
            if mission["state"] == "running":
                transition_mission(
                    conn, mission_id=mission_id, to_state="needs_input",
                    expected_revision=mission["state_revision"], reason=f"provider {kind} persisted", observed=True,
                )
            return self._request_projection(request, kind)
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def interactions(self, mission_id: str | None = None) -> list[dict[str, Any]]:
        conn = self._conn()
        try:
            items = list_pending_requests(conn)
            if mission_id:
                items = [item for item in items if item["mission_id"] == mission_id]
            return [self._request_projection(item, item["kind"]) for item in items]
        finally:
            conn.close()

    def sync_provider_interactions(self) -> dict[str, int]:
        """Pull the bounded private feed; durable uniqueness makes replay safe."""
        pull = getattr(self.provider, "interactions", None)
        if not self.features.app_server_enabled or not callable(pull):
            return {"observed": 0, "persisted": 0}
        feed = pull(after=0)
        items = feed.get("items") if isinstance(feed, Mapping) else None
        if not isinstance(items, list):
            raise ProviderUnavailable("supervisor interaction feed is invalid")
        observed = persisted = 0
        for item in items:
            normalized = item.get("observation") if isinstance(item, Mapping) else None
            if not isinstance(normalized, Mapping):
                continue
            observed += 1
            raw = normalized.get("payload")
            if not isinstance(raw, Mapping):
                continue
            method = normalized.get("method")
            params = raw.get("params") if isinstance(raw.get("params"), Mapping) else {}
            conn = self._conn()
            try:
                if method == "serverRequest/resolved":
                    provider_request_id = str(params.get("requestId") or "")
                    binding = conn.execute(
                        "SELECT mission_id FROM provider_bindings WHERE provider_thread_id=?",
                        (params.get("threadId"),),
                    ).fetchone()
                    if binding and provider_request_id:
                        conn.close()
                        self.observe_resolution(binding["mission_id"], provider_request_id)
                        persisted += 1
                        continue
                binding = conn.execute(
                    "SELECT mission_id FROM provider_bindings WHERE provider_thread_id=?",
                    (normalized.get("thread_id"),),
                ).fetchone()
            finally:
                try:
                    conn.close()
                except Exception:
                    pass
            if binding:
                self.observe_request(binding["mission_id"], raw)
                persisted += 1
        return {"observed": observed, "persisted": persisted}

    def interaction_history(self, mission_id: str) -> list[dict[str, Any]]:
        conn = self._conn()
        try:
            questions = [dict(row) | {"kind": "question"} for row in conn.execute(
                "SELECT * FROM interaction_requests WHERE mission_id=?", (mission_id,)
            )]
            approvals = [dict(row) | {"kind": "approval"} for row in conn.execute(
                "SELECT * FROM approval_requests WHERE mission_id=?", (mission_id,)
            )]
            return [self._request_projection(item, item["kind"]) for item in sorted(
                questions + approvals, key=lambda item: item["created_at"]
            )]
        finally:
            conn.close()

    def answer_question(self, request_id: str, *, answers: Mapping[str, list[str]],
                        idempotency_key: str) -> dict[str, Any]:
        if not answers or any(not isinstance(values, list) or not values for values in answers.values()):
            raise ValueError("at least one answer is required")
        provider_response = {"answers": {key: {"answers": values} for key, values in answers.items()}}
        return self._respond("question", request_id, provider_response, idempotency_key, "principal")

    def decide_approval(self, request_id: str, *, decision: str, grantor: str,
                        idempotency_key: str) -> dict[str, Any]:
        if decision not in {"approve", "reject"}:
            raise ValueError("decision must be approve or reject")
        provider_decision = "accept" if decision == "approve" else "decline"
        return self._respond("approval", request_id, {"decision": provider_decision}, idempotency_key, grantor)

    def observe_resolution(self, mission_id: str, provider_request_id: str) -> dict[str, Any]:
        conn = self._conn()
        try:
            for kind, table in (("question", "interaction_requests"), ("approval", "approval_requests")):
                row = conn.execute(
                    f"SELECT * FROM {table} WHERE mission_id=? AND provider_request_id=?",
                    (mission_id, provider_request_id),
                ).fetchone()
                if row:
                    current = dict(row)
                    if current["state"] in {"sent", "uncertain"}:
                        current = transition_request(
                            conn, kind=kind, request_id=current["id"], from_state=current["state"], to_state="resolved"
                        )
                    delivery = conn.execute(
                        """SELECT * FROM interaction_deliveries WHERE interaction_kind=? AND interaction_id=?
                           ORDER BY created_at DESC LIMIT 1""", (kind, current["id"]),
                    ).fetchone()
                    if delivery and delivery["state"] in {"written", "delivery_unknown"}:
                        current_delivery = dict(delivery)
                        if current_delivery["state"] == "delivery_unknown":
                            current_delivery = transition_delivery(
                                conn, delivery_id=current_delivery["id"], from_state="delivery_unknown", to_state="attempting"
                            )
                            current_delivery = transition_delivery(
                                conn, delivery_id=current_delivery["id"], from_state="attempting", to_state="written"
                            )
                        transition_delivery(
                            conn, delivery_id=current_delivery["id"], from_state="written", to_state="acknowledged",
                            provider_receipt=f"serverRequest/resolved:{provider_request_id}",
                        )
                    outbox = conn.execute(
                        """SELECT * FROM mission_outbox WHERE mission_id=? AND operation=?
                           AND json_extract(payload,'$.provider_request_id')=? ORDER BY created_at DESC LIMIT 1""",
                        (mission_id, f"{kind}.respond", provider_request_id),
                    ).fetchone()
                    if outbox and outbox["state"] == "leased":
                        update_outbox(conn, outbox_id=outbox["id"], from_state="leased", to_state="acknowledged")
                    conn.commit()
                    return self._request_projection(current, kind)
            raise ValueError("unknown provider request")
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _respond(self, kind: str, request_id: str, response: Mapping[str, Any],
                 idempotency_key: str, grantor: str) -> dict[str, Any]:
        if not idempotency_key.strip():
            raise ValueError("idempotency key is required")
        conn = self._conn()
        try:
            request = get_request(conn, kind=kind, request_id=request_id)
            if not request:
                other = get_request(conn, kind="approval" if kind == "question" else "question", request_id=request_id)
                raise ValueError("request type mismatch" if other else "unknown interaction request")
            if kind == "question":
                expected = {str(item.get("id")) for item in json.loads(request["question"]).get("questions", [])
                            if isinstance(item, Mapping) and item.get("id")}
                supplied = set(response.get("answers", {}))
                if not expected or supplied != expected:
                    raise ValueError("answers must exactly match the provider question ids")
            if request.get("expires_at") and datetime.fromisoformat(request["expires_at"]).astimezone(timezone.utc) <= datetime.now(timezone.utc):
                if request["state"] not in {"resolved", "expired"}:
                    request = transition_request(conn, kind=kind, request_id=request_id, from_state=request["state"], to_state="expired")
                    conn.commit()
                raise ValueError("interaction request has expired")
            digest = hashlib.sha256(json.dumps(response, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            delivery, created = queue_delivery(
                conn, delivery_id=f"D-{uuid.uuid4()}", mission_id=request["mission_id"], interaction_kind=kind,
                interaction_id=request_id, idempotency_key=idempotency_key, payload_digest=f"sha256:{digest}",
            )
            if delivery["payload_digest"] != f"sha256:{digest}":
                raise ValueError("idempotency key already used with different response")
            if not created:
                conn.rollback()
                return {"request": self._request_projection(request, kind), "delivery": dict(delivery), "duplicate": True}
            outbox, _ = enqueue_outbox(
                conn, mission_id=request["mission_id"], operation=f"{kind}.respond",
                idempotency_key=idempotency_key,
                payload={"request_id": request_id, "provider_request_id": request["provider_request_id"], "response": response},
            )
            request = transition_request(
                conn, kind=kind, request_id=request_id, from_state="pending", to_state="queued",
                value=response if kind == "question" else ("approve" if response["decision"] == "accept" else "reject"),
                grantor=grantor if kind == "approval" else None,
            )
            conn.commit()
            delivery = transition_delivery(conn, delivery_id=delivery["id"], from_state="queued", to_state="attempting")
            outbox = update_outbox(conn, outbox_id=outbox["id"], from_state="pending", to_state="leased")
            conn.commit()
            try:
                receipt = self.provider.respond_interaction(
                    provider_request_id=request["provider_request_id"], interaction_kind=kind,
                    response=response, idempotency_key=idempotency_key,
                )
            except Exception as exc:
                transition_delivery(conn, delivery_id=delivery["id"], from_state="attempting", to_state="delivery_unknown", error=str(exc)[:500])
                transition_request(conn, kind=kind, request_id=request_id, from_state="queued", to_state="uncertain")
                update_outbox(conn, outbox_id=outbox["id"], from_state="leased", to_state="retryable", error=str(exc)[:500])
                conn.commit()
                raise ProviderUnavailable(str(exc)) from exc
            delivery = transition_delivery(
                conn, delivery_id=delivery["id"], from_state="attempting", to_state="written",
                provider_receipt=receipt.receipt,
            )
            request = transition_request(conn, kind=kind, request_id=request_id, from_state="queued", to_state="sent")
            if receipt.observed_ack:
                delivery = transition_delivery(
                    conn, delivery_id=delivery["id"], from_state="written", to_state="acknowledged",
                    provider_receipt=receipt.receipt,
                )
                request = transition_request(conn, kind=kind, request_id=request_id, from_state="sent", to_state="resolved")
                update_outbox(conn, outbox_id=outbox["id"], from_state="leased", to_state="acknowledged")
            conn.commit()
            return {"request": self._request_projection(request, kind), "delivery": dict(delivery), "duplicate": False}
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @staticmethod
    def _approval_action(method: str, params: Mapping[str, Any]) -> dict[str, Any]:
        if method == "item/commandExecution/requestApproval":
            return {"type": "command", "target": str(params.get("command") or "")}
        if method == "item/fileChange/requestApproval":
            return {"type": "file-change", "target": str(params.get("path") or params.get("itemId") or "files")}
        return {"type": "permissions", "target": params.get("permissions") or "additional access"}

    @staticmethod
    def _approval_consequence(method: str, action: Mapping[str, Any]) -> str:
        labels = {"item/commandExecution/requestApproval": "Run this command once",
                  "item/fileChange/requestApproval": "Apply this file change once",
                  "item/permissions/requestApproval": "Grant this additional access once"}
        return f"{labels[method]}: {action.get('target', '')}"[:500]

    @staticmethod
    def _request_projection(request: Mapping[str, Any], kind: str) -> dict[str, Any]:
        projected = {key: request.get(key) for key in (
            "id", "mission_id", "provider_request_id", "turn_id", "item_id", "state",
            "expires_at", "created_at", "updated_at", "resolved_at",
        )}
        projected["kind"] = kind
        if kind == "question":
            projected["question"] = json.loads(request.get("question") or "{}")
            projected["answer"] = json.loads(request["answer"]) if request.get("answer") else None
        else:
            projected.update({
                "approval_kind": request.get("approval_kind"), "action": json.loads(request.get("action") or "{}"),
                "consequence": request.get("consequence"), "scope": json.loads(request.get("requested_scope") or "{}"),
                "available_decisions": json.loads(request.get("available_decisions") or "[]"),
                "decision": request.get("decision"), "grantor": request.get("grantor"),
                "consumed_at": request.get("consumed_at"),
            })
        return projected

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
