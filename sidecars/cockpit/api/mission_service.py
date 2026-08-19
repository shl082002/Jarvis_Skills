"""Application service joining mission policy, ledger, and provider boundary."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping, Union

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
    list_reports,
    list_mission_events,
    list_missions,
    reconstruct_missions,
    list_projects,
    queue_mission_action,
    queue_delivery,
    provider_cursor,
    record_report,
    record_provider_event,
    resolve_recovery_debt,
    transition_mission,
    transition_delivery,
    transition_request,
    update_provider_cursor,
    update_outbox,
)
from providers.base import MissionProvider, ProviderUnavailable
from providers.codex.protocol import ProtocolCompatibility, normalize_observation
from providers.codex.transport import CodexSupervisorClient, SUPERVISOR_URL
from store import connect
from worker_registry import load_worker, mission_prompt, ROUTING_CONTRACT_VERSION, REPORT_CONTRACT_VERSION


JsonRpcId = Union[str, int]
_TYPED_REQUEST_ID_PREFIX = "jsonrpc-id-v1:"


def _encode_provider_request_id(value: JsonRpcId) -> str:
    """Store JSON-RPC ids without collapsing integer 0 and string "0"."""
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ValueError("provider request id must be a string or integer")
    kind = "integer" if isinstance(value, int) else "string"
    return _TYPED_REQUEST_ID_PREFIX + json.dumps(
        {"type": kind, "value": value}, separators=(",", ":"), sort_keys=True
    )


def _decode_provider_request_id(value: str) -> JsonRpcId:
    """Decode typed ids while retaining compatibility with pre-fix string rows."""
    if not value.startswith(_TYPED_REQUEST_ID_PREFIX):
        return value
    try:
        decoded = json.loads(value[len(_TYPED_REQUEST_ID_PREFIX):])
    except (TypeError, json.JSONDecodeError):
        return value
    if isinstance(decoded, Mapping) and decoded.get("type") in {"string", "integer"}:
        raw = decoded.get("value")
        if decoded["type"] == "string" and isinstance(raw, str):
            return raw
        if decoded["type"] == "integer" and isinstance(raw, int) and not isinstance(raw, bool):
            return raw
    return value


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

    def interrupt_mission(self, **_: Any) -> Any:
        raise ProviderUnavailable(self.reason)

    def continue_mission(self, **_: Any) -> Any:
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

    @staticmethod
    def _has_unresolved_interaction_debt(conn: sqlite3.Connection, mission_id: str) -> bool:
        request_debt = conn.execute(
            """SELECT 1 FROM (
                 SELECT mission_id,state FROM interaction_requests
                 UNION ALL SELECT mission_id,state FROM approval_requests
               ) WHERE mission_id=? AND state='uncertain' LIMIT 1""",
            (mission_id,),
        ).fetchone()
        delivery_debt = conn.execute(
            """SELECT 1 FROM interaction_deliveries WHERE mission_id=?
               AND state IN ('retryable','delivery_unknown') LIMIT 1""",
            (mission_id,),
        ).fetchone()
        outbox_debt = conn.execute(
            """SELECT 1 FROM mission_outbox WHERE mission_id=?
               AND operation IN ('question.respond','approval.respond')
               AND state IN ('pending','leased','retryable') LIMIT 1""",
            (mission_id,),
        ).fetchone()
        return bool(request_debt or delivery_debt or outbox_debt)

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

    def project_for_mission(self, mission_id: str) -> dict[str, Any] | None:
        conn = self._conn()
        try:
            mission = get_mission(conn, mission_id)
            if not mission:
                return None
            row = conn.execute("SELECT * FROM projects WHERE id=?", (mission["project_id"],)).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def create_draft(self, *, title: str, objective: str, worker_id: str,
                     idempotency_key: str) -> dict[str, Any]:
        if not idempotency_key.strip():
            raise ValueError("idempotency key is required")
        digest = hashlib.sha256(f"{self.PROJECT_ID}\0{idempotency_key}".encode()).hexdigest()[:24]
        mission_id = f"M-{digest}"
        conn = self._conn()
        try:
            self.ensure_project(conn)
            registry_root = self.workroom.parent
            if not (registry_root / ".codex/agents").is_dir():
                registry_root = Path(__file__).resolve().parents[5]
            worker = load_worker(registry_root, worker_id)
            mission = create_mission(
                conn, mission_id=mission_id, project_id=self.PROJECT_ID,
                title=title, objective=objective,
                authority={"created_by": "principal", "idempotency_key": idempotency_key},
                worker_id=worker["id"], routing_contract_version=ROUTING_CONTRACT_VERSION,
                report_contract_version=REPORT_CONTRACT_VERSION,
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
            registry_root = self.workroom.parent
            if not (registry_root / ".codex/agents").is_dir():
                registry_root = Path(__file__).resolve().parents[5]
            worker = load_worker(registry_root, mission["worker_id"])
            prompt = mission_prompt(worker, mission["objective"])
            try:
                receipt = self.provider.start_mission(
                    mission_id=mission_id, cwd=project["working_root"],
                    objective=prompt, idempotency_key=idempotency_key,
                    persona_prompt=worker["persona_prompt"], persona_digest=worker["persona_digest"],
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
            ts = datetime.now(timezone.utc).isoformat()
            conn.execute("""UPDATE provider_bindings SET last_contact_at=?,reconciled_at=?,
                         reconciled_epoch=?,reconciliation_reason=NULL WHERE id=?""",
                         (ts, ts, receipt.connection_epoch, binding["id"]))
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
            mission = next((item for item in reconstruct_missions(conn) if item["id"] == mission_id), None)
            return self._project(mission) if mission else None
        finally:
            conn.close()

    def resolve_recovery(self, mission_id: str, *, decision: str, reason: str,
                         grantor: str, idempotency_key: str) -> dict[str, Any]:
        conn = self._conn()
        try:
            mission, created = resolve_recovery_debt(
                conn, mission_id=mission_id, decision=decision, reason=reason,
                grantor=grantor, idempotency_key=idempotency_key,
            )
            projected = self.mission(mission_id)
            assert projected is not None
            return {"mission": projected, "created": created,
                    "resolution": "lost evidence acknowledged; mission cancelled without completion or report"}
        finally:
            conn.close()

    def missions(self) -> list[dict[str, Any]]:
        conn = self._conn()
        try:
            return [self._project(item) for item in reversed(reconstruct_missions(conn))]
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
        request_id = _encode_provider_request_id(raw_request_id)
        params = observation.get("params")
        if not isinstance(params, Mapping):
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
        """Pull ordered async observations and durably advance a per-epoch cursor."""
        pull = getattr(self.provider, "interactions", None)
        if not self.features.app_server_enabled or not callable(pull):
            return {"observed": 0, "persisted": 0}
        health = dict(self.provider.health())
        current_epoch = str(health.get("connection_epoch") or "")
        conn = self._conn()
        cursor_state = provider_cursor(conn, "codex")
        conn.close()
        after = int(cursor_state["cursor"]) if cursor_state and current_epoch and cursor_state["connection_epoch"] == current_epoch else 0
        feed = pull(after=after)
        items = feed.get("items") if isinstance(feed, Mapping) else None
        if not isinstance(items, list):
            raise ProviderUnavailable("supervisor interaction feed is invalid")
        observed = persisted = 0
        conn = self._conn()
        oldest = max(0, int(feed.get("oldest_cursor") or 0))
        feed_epoch = str(feed.get("connection_epoch") or current_epoch)
        gap = bool(cursor_state and feed_epoch and cursor_state["connection_epoch"] == feed_epoch
                   and cursor_state["cursor"] > 0 and cursor_state["cursor"] < oldest - 1)
        if gap:
            ts = datetime.now(timezone.utc).isoformat()
            conn.execute("""UPDATE provider_bindings SET connection_state='connected',recovery_state='needed',
                         reconciliation_reason='provider_event_gap',updated_at=? WHERE connection_epoch=? AND mission_id IN
                         (SELECT id FROM missions WHERE state NOT IN ('draft','completed','failed','cancelled','reported'))""",
                         (ts, feed_epoch))
            conn.execute("""UPDATE missions SET reconciliation_state='needed' WHERE id IN
                         (SELECT mission_id FROM provider_bindings WHERE connection_epoch=? AND recovery_state='needed')""",
                         (feed_epoch,))
            update_provider_cursor(conn, provider="codex", connection_epoch=feed_epoch,
                                   cursor=int(cursor_state["cursor"]), oldest_cursor=oldest, gap_detected=True)
            conn.commit()
        conn.close()
        for item in items:
            cursor = 0
            epoch = feed_epoch or "unknown"
            method = ""
            mission_id: str | None = None
            try:
                if not isinstance(item, Mapping):
                    raise ValueError("feed item must be an object")
                raw_cursor = item.get("cursor")
                if isinstance(raw_cursor, bool) or not isinstance(raw_cursor, int) or raw_cursor <= 0:
                    raise ValueError("feed item cursor must be a positive integer")
                cursor = raw_cursor
                normalized = item.get("observation")
                if not isinstance(normalized, Mapping):
                    raise ValueError("feed observation must be an object")
                epoch = str(normalized.get("connection_epoch") or feed_epoch or "unknown")
                if (not gap and cursor_state and cursor_state["connection_epoch"] == epoch
                        and cursor <= cursor_state["cursor"]):
                    continue
                observed += 1
                raw = normalized.get("payload")
                if not isinstance(raw, Mapping):
                    raise ValueError("feed observation payload must be an object")
                method = str(normalized.get("method") or "")
                params = raw.get("params") if isinstance(raw.get("params"), Mapping) else {}
                lookup = self._conn()
                try:
                    binding = lookup.execute(
                        "SELECT id,mission_id,connection_epoch FROM provider_bindings WHERE provider_thread_id=?",
                        (normalized.get("thread_id") or params.get("threadId"),),
                    ).fetchone()
                finally:
                    lookup.close()
                mission_id = binding["mission_id"] if binding else None
                if method == "serverRequest/resolved" and binding:
                    raw_resolved_id = params.get("requestId")
                    _encode_provider_request_id(raw_resolved_id)  # validate before lookup
                    self.observe_resolution(binding["mission_id"], raw_resolved_id)
                    persisted += 1
                elif binding:
                    if method == "turn/started" and epoch != "unknown":
                        reconcile_conn = self._conn()
                        ts = datetime.now(timezone.utc).isoformat()
                        if self._has_unresolved_interaction_debt(reconcile_conn, binding["mission_id"]):
                            reconcile_conn.execute("""UPDATE provider_bindings SET connection_state='connected',
                                 recovery_state='needed',connection_epoch=?,last_contact_at=?,
                                 reconciliation_reason='interaction_delivery_uncertain',updated_at=? WHERE id=?""",
                                 (epoch, ts, ts, binding["id"]))
                            reconcile_conn.execute(
                                "UPDATE missions SET reconciliation_state='needed' WHERE id=?",
                                (binding["mission_id"],),
                            )
                        else:
                            reconcile_conn.execute("""UPDATE provider_bindings SET connection_state='connected',
                                 recovery_state='clean',connection_epoch=?,reconciled_epoch=?,reconciled_at=?,
                                 last_contact_at=?,reconciliation_reason=NULL,updated_at=? WHERE id=?""",
                                 (epoch, epoch, ts, ts, ts, binding["id"]))
                            reconcile_conn.execute("UPDATE missions SET reconciliation_state='clean' WHERE id=?",
                                                   (binding["mission_id"],))
                        reconcile_conn.commit(); reconcile_conn.close()
                    if method in {
                        "item/tool/requestUserInput", "item/commandExecution/requestApproval",
                        "item/fileChange/requestApproval", "item/permissions/requestApproval",
                    }:
                        self.observe_request(binding["mission_id"], raw)
                    else:
                        self._observe_async_event(binding["mission_id"], binding["id"], normalized)
                    persisted += 1
            except Exception as exc:
                # A cursor can advance only after the failed item is durably quarantined.
                # Items without a usable cursor remain retryable and stop this batch.
                if cursor <= 0:
                    self._record_ingestion_failure(
                        epoch=epoch, cursor=after, method=method, mission_id=mission_id,
                        item=item, error=exc,
                    )
                    raise
                self._record_ingestion_failure(
                    epoch=epoch, cursor=cursor, method=method, mission_id=mission_id,
                    item=item, error=exc,
                )
            if not gap:
                cursor_conn = self._conn()
                update_provider_cursor(cursor_conn, provider="codex", connection_epoch=epoch, cursor=cursor,
                                       oldest_cursor=oldest)
                cursor_conn.commit(); cursor_conn.close()
                cursor_state = {"connection_epoch": epoch, "cursor": cursor}
        return {"observed": observed, "persisted": persisted}

    def _record_ingestion_failure(self, *, epoch: str, cursor: int, method: str,
                                  mission_id: str | None, item: Any, error: Exception) -> None:
        sanitized = f"{type(error).__name__}: {error}"[:500]
        digest = hashlib.sha256(json.dumps(item, sort_keys=True, default=str).encode()).hexdigest()
        conn = self._conn()
        try:
            conn.execute(
                """INSERT INTO provider_ingestion_failures(provider,connection_epoch,cursor,method,
                   mission_id,error,payload_digest,created_at) VALUES ('codex',?,?,?,?,?,?,?)
                   ON CONFLICT(provider,connection_epoch,cursor) DO UPDATE SET
                   method=excluded.method,mission_id=COALESCE(excluded.mission_id,mission_id),
                   error=excluded.error,payload_digest=excluded.payload_digest""",
                (epoch, cursor, method, mission_id, sanitized, digest, datetime.now(timezone.utc).isoformat()),
            )
            if mission_id:
                ts = datetime.now(timezone.utc).isoformat()
                conn.execute("""UPDATE provider_bindings SET recovery_state='needed',
                             reconciliation_reason='provider_ingestion_failure',updated_at=? WHERE mission_id=?""",
                             (ts, mission_id))
                conn.execute("UPDATE missions SET reconciliation_state='needed' WHERE id=?", (mission_id,))
            conn.commit()
        finally:
            conn.close()

    def ingest_once(self) -> dict[str, int]:
        result = self.sync_provider_interactions()
        self.refresh_recovery_truth()
        return result

    def refresh_recovery_truth(self) -> None:
        if not self.features.app_server_enabled:
            return
        health = dict(self.provider.health())
        state = str(health.get("state") or "unavailable")
        epoch = str(health.get("connection_epoch") or "")
        conn = self._conn()
        try:
            ts = datetime.now(timezone.utc).isoformat()
            expired = (datetime.now(timezone.utc) - timedelta(minutes=2)).isoformat()
            conn.execute("""UPDATE mission_outbox SET state='retryable',lease_owner=NULL,leased_at=NULL,
                         last_error='expired lease reclaimed',updated_at=?
                         WHERE state='leased' AND leased_at IS NOT NULL AND leased_at<?""", (ts, expired))
            active = "mission_id IN (SELECT id FROM missions WHERE state NOT IN ('draft','completed','failed','cancelled','reported'))"
            if state != "ready":
                conn.execute(f"""UPDATE provider_bindings SET connection_state='disconnected',recovery_state='needed',
                             reconciliation_reason='provider_disconnected',updated_at=? WHERE {active}""", (ts,))
                conn.execute("UPDATE missions SET reconciliation_state='needed' WHERE id IN (SELECT mission_id FROM provider_bindings WHERE connection_state='disconnected')")
            elif epoch:
                conn.execute(f"""UPDATE provider_bindings SET connection_state='connected',recovery_state='needed',
                             reconciliation_reason='provider_epoch_changed',updated_at=?
                             WHERE {active} AND COALESCE(reconciled_epoch,'')<>?""", (ts, epoch))
                conn.execute("UPDATE missions SET reconciliation_state='needed' WHERE id IN (SELECT mission_id FROM provider_bindings WHERE recovery_state='needed')")
            debt_rows = conn.execute("""SELECT DISTINCT mission_id FROM mission_outbox
                WHERE operation IN ('question.respond','approval.respond')
                AND state IN ('pending','leased','retryable')
                UNION SELECT DISTINCT mission_id FROM interaction_deliveries
                WHERE state IN ('retryable','delivery_unknown')
                UNION SELECT DISTINCT mission_id FROM interaction_requests WHERE state='uncertain'
                UNION SELECT DISTINCT mission_id FROM approval_requests WHERE state='uncertain'""").fetchall()
            for debt in debt_rows:
                conn.execute("""UPDATE provider_bindings SET recovery_state='needed',
                             reconciliation_reason='interaction_delivery_uncertain',updated_at=?
                             WHERE mission_id=?""", (ts, debt["mission_id"]))
                conn.execute("UPDATE missions SET reconciliation_state='needed' WHERE id=?",
                             (debt["mission_id"],))
            conn.commit()
        finally:
            conn.close()

    def _observe_async_event(self, mission_id: str, binding_id: str,
                             observation: Mapping[str, Any]) -> None:
        method = str(observation.get("method") or observation.get("kind") or "unknown")
        conn = self._conn()
        try:
            record_provider_event(
                conn, mission_id=mission_id, binding_id=binding_id,
                source=str(observation.get("source") or "codex-app-server"), event_type=method,
                dedupe_key=str(observation.get("dedupe_key") or hashlib.sha256(
                    json.dumps(observation, sort_keys=True, default=str).encode()
                ).hexdigest()), payload=observation,
            )
            mission = get_mission(conn, mission_id)
            raw = observation.get("payload") if isinstance(observation.get("payload"), Mapping) else {}
            params = raw.get("params") if isinstance(raw.get("params"), Mapping) else {}
            turn = params.get("turn") if isinstance(params.get("turn"), Mapping) else {}
            if mission and mission["state"] not in {"completed", "failed", "cancelled", "reported"}:
                if method == "turn/started" and mission["state"] == "continuing":
                    conn.commit()
                    transition_mission(conn, mission_id=mission_id, to_state="running",
                                       expected_revision=mission["state_revision"], reason="continuation turn observed", observed=True)
                    return
                if method == "turn/completed" and turn.get("status") == "interrupted" and mission["state"] == "interrupting":
                    conn.commit()
                    transition_mission(conn, mission_id=mission_id, to_state="interrupted",
                                       expected_revision=mission["state_revision"], reason="turn interruption observed", observed=True)
                    return
                if method == "turn/completed" and turn.get("status") == "completed" and mission["state"] == "running":
                    conn.commit()
                    current = transition_mission(conn, mission_id=mission_id, to_state="completing",
                                                 expected_revision=mission["state_revision"], reason="turn completion observed", observed=True)
                    transition_mission(conn, mission_id=mission_id, to_state="completed",
                                       expected_revision=current["state_revision"], reason="provider completion confirmed", observed=True)
                    self._publish_observed_report(mission_id)
                    return
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _publish_observed_report(self, mission_id: str) -> None:
        """Materialize reports only from a complete terminal provider envelope."""
        conn = self._conn()
        try:
            mission = get_mission(conn, mission_id)
            if not mission or mission["state"] not in {"completed", "failed", "cancelled", "reported"}:
                return
            if mission.get("report_contract_version") != REPORT_CONTRACT_VERSION:
                return
            existing = list_reports(conn, mission_id)
            if any(row["report_kind"] == "synthesized" for row in existing):
                return
            events = list_mission_events(conn, mission_id, limit=500)
            parts: list[str] = []
            evidence_ids: list[int] = []
            for event in events:
                if event["event_type"] != "item/agentMessage/delta":
                    continue
                normalized = event["payload"]
                raw = normalized.get("payload") if isinstance(normalized, Mapping) else None
                params = raw.get("params") if isinstance(raw, Mapping) else None
                delta = params.get("delta") if isinstance(params, Mapping) else None
                if isinstance(delta, str):
                    parts.append(delta); evidence_ids.append(int(event["id"]))
            envelope = None
            for line in reversed("".join(parts).splitlines()):
                try:
                    candidate = json.loads(line.strip())
                except (json.JSONDecodeError, TypeError):
                    continue
                if isinstance(candidate, dict) and set(candidate) == {"summary", "outcome", "evidence", "remaining"}:
                    envelope = candidate; break
            if not envelope or not all(isinstance(envelope[key], str) for key in ("summary", "outcome", "remaining")):
                return
            if not isinstance(envelope["evidence"], list) or not all(isinstance(item, str) for item in envelope["evidence"]):
                return
            terminal = next((event for event in reversed(events) if event["event_type"] == "turn/completed"), None)
            if not terminal:
                return
            evidence_ids.append(int(terminal["id"]))
            digest_input = json.dumps({"mission": mission_id, "worker": mission.get("worker_id"),
                                       "content": envelope, "events": evidence_ids}, sort_keys=True).encode()
            digest = hashlib.sha256(digest_input).hexdigest()
            worker = record_report(conn, report_id=f"auto-worker-{digest[:24]}", mission_id=mission_id,
                                   report_kind="worker", content=envelope,
                                   provenance={"mode": "observed-provider", "worker_id": mission.get("worker_id"),
                                               "event_ids": evidence_ids, "digest": digest},
                                   receipt_id=f"worker:{digest}")
            synthesis_content = {"summary": envelope["summary"], "outcome": envelope["outcome"],
                                 "evidence": [worker["receipt_id"]], "remaining": envelope["remaining"]}
            synthesis_digest = hashlib.sha256(json.dumps(synthesis_content, sort_keys=True).encode()).hexdigest()
            record_report(conn, report_id=f"auto-synthesis-{synthesis_digest[:24]}", mission_id=mission_id,
                          report_kind="synthesized", content=synthesis_content,
                          provenance={"mode": "jarvis-deterministic", "worker_receipt": worker["receipt_id"]},
                          receipt_id=f"jarvis:{synthesis_digest}")
            conn.commit()
            current = get_mission(conn, mission_id)
            if current and current["state"] in {"completed", "failed", "cancelled"}:
                transition_mission(conn, mission_id=mission_id, to_state="reported",
                                   expected_revision=current["state_revision"], reason="automatic report receipts observed")
        finally:
            conn.close()

    def interrupt(self, mission_id: str, *, idempotency_key: str) -> dict[str, Any]:
        if not self.features.app_server_enabled:
            raise ProviderUnavailable("App Server controls are disabled")
        conn = self._conn()
        try:
            mission = get_mission(conn, mission_id)
            if not mission or mission["state"] not in {"running", "needs_input"}:
                raise ValueError("mission is not interruptible")
            binding = conn.execute("SELECT * FROM provider_bindings WHERE mission_id=?", (mission_id,)).fetchone()
            if not binding or not binding["provider_thread_id"] or not binding["current_turn_id"]:
                raise ValueError("mission has no materialized provider turn")
            mission, outbox = queue_mission_action(
                conn, mission_id=mission_id, to_state="interrupt_queued",
                expected_revision=mission["state_revision"], reason="interrupt requested",
                operation="mission.interrupt", idempotency_key=idempotency_key,
                payload={"thread_id": binding["provider_thread_id"], "turn_id": binding["current_turn_id"]},
            )
            outbox = update_outbox(conn, outbox_id=outbox["id"], from_state="pending", to_state="leased")
            conn.commit()
            mission = transition_mission(conn, mission_id=mission_id, to_state="interrupting",
                                         expected_revision=mission["state_revision"], reason="interrupt delivered")
            try:
                receipt = self.provider.interrupt_mission(
                    thread_id=binding["provider_thread_id"], turn_id=binding["current_turn_id"],
                    idempotency_key=idempotency_key,
                )
            except Exception as exc:
                update_outbox(conn, outbox_id=outbox["id"], from_state="leased", to_state="retryable", error=str(exc)[:500])
                conn.commit()
                current = get_mission(conn, mission_id)
                uncertain = transition_mission(conn, mission_id=mission_id, to_state="uncertain",
                                               expected_revision=current["state_revision"], reason="interrupt outcome unknown")
                raise ProviderUnavailable(str(exc)) from exc
            if receipt.observed_interrupted:
                update_outbox(conn, outbox_id=outbox["id"], from_state="leased", to_state="acknowledged")
                conn.commit()
                mission = transition_mission(conn, mission_id=mission_id, to_state="interrupted",
                                             expected_revision=mission["state_revision"], reason="turn interruption observed", observed=True)
            else:
                update_outbox(conn, outbox_id=outbox["id"], from_state="leased", to_state="retryable",
                              error="interrupt written but observed turn interruption timed out")
                conn.commit()
                mission = transition_mission(conn, mission_id=mission_id, to_state="uncertain",
                                             expected_revision=mission["state_revision"], reason="interrupt confirmation timed out")
            return self._project(mission)
        finally:
            conn.close()

    def continue_mission(self, mission_id: str, *, objective: str, idempotency_key: str) -> dict[str, Any]:
        if not self.features.app_server_enabled:
            raise ProviderUnavailable("App Server controls are disabled")
        conn = self._conn()
        try:
            mission = get_mission(conn, mission_id)
            if not mission or mission["state"] != "interrupted":
                raise ValueError("only an observed interrupted mission can continue")
            binding = conn.execute("SELECT * FROM provider_bindings WHERE mission_id=?", (mission_id,)).fetchone()
            if not binding or not binding["provider_thread_id"] or not binding["current_turn_id"]:
                raise ValueError("materialized thread continuity is unavailable")
            mission, outbox = queue_mission_action(
                conn, mission_id=mission_id, to_state="continue_queued",
                expected_revision=mission["state_revision"], reason="continuation requested",
                operation="mission.continue", idempotency_key=idempotency_key,
                payload={"thread_id": binding["provider_thread_id"], "previous_turn_id": binding["current_turn_id"], "objective": objective},
            )
            outbox = update_outbox(conn, outbox_id=outbox["id"], from_state="pending", to_state="leased")
            conn.commit()
            mission = transition_mission(conn, mission_id=mission_id, to_state="continuing",
                                         expected_revision=mission["state_revision"], reason="continuation leased")
            try:
                receipt = self.provider.continue_mission(
                    thread_id=binding["provider_thread_id"], previous_turn_id=binding["current_turn_id"],
                    objective=objective, idempotency_key=idempotency_key,
                )
                if not receipt.materialized or receipt.thread_id != binding["provider_thread_id"]:
                    raise ProviderUnavailable("provider did not materialize the bound thread")
            except Exception as exc:
                update_outbox(conn, outbox_id=outbox["id"], from_state="leased", to_state="retryable", error=str(exc)[:500])
                conn.commit()
                current = get_mission(conn, mission_id)
                transition_mission(conn, mission_id=mission_id, to_state="uncertain",
                                   expected_revision=current["state_revision"], reason="continuation outcome unknown")
                raise ProviderUnavailable(str(exc)) from exc
            conn.execute(
                """UPDATE provider_bindings SET previous_turn_id=current_turn_id,current_turn_id=?,
                   connection_epoch=?,connection_state='connected',recovery_state='clean',updated_at=? WHERE id=?""",
                (receipt.turn_id, receipt.connection_epoch, datetime.now(timezone.utc).isoformat(), binding["id"]),
            )
            update_outbox(conn, outbox_id=outbox["id"], from_state="leased", to_state="acknowledged")
            conn.commit()
            current = get_mission(conn, mission_id)
            mission = transition_mission(conn, mission_id=mission_id, to_state="running",
                                         expected_revision=current["state_revision"], reason="continuation turn acknowledged", observed=True)
            return self._project(get_mission(conn, mission_id) or mission)
        finally:
            conn.close()

    def recover(self) -> dict[str, int]:
        """Fail closed after API/adapter restart; pending server requests are not replayed."""
        conn = self._conn()
        try:
            active = conn.execute(
                "SELECT id FROM missions WHERE state NOT IN ('draft','completed','failed','cancelled','reported')"
            ).fetchall()
            conn.execute("UPDATE mission_outbox SET state='retryable',lease_owner=NULL,leased_at=NULL,updated_at=? WHERE state='leased'",
                         (datetime.now(timezone.utc).isoformat(),))
            for row in active:
                conn.execute("UPDATE missions SET reconciliation_state='needed' WHERE id=?", (row["id"],))
                conn.execute("UPDATE provider_bindings SET connection_state='disconnected',recovery_state='needed' WHERE mission_id=?", (row["id"],))
            conn.commit()
            return {"active": len(active), "pending_interactions": len(list_pending_requests(conn))}
        finally:
            conn.close()

    def publish_report(self, mission_id: str, *, report_kind: str, content: Mapping[str, Any],
                       provenance: Mapping[str, Any], receipt_id: str) -> dict[str, Any]:
        """Compatibility ingestion only; automatic Reported is provider-evidence bound."""
        if report_kind not in {"worker", "synthesized"}:
            raise ValueError("report kind must be worker or synthesized")
        required = {"summary", "outcome", "evidence", "remaining"}
        if set(content) != required or not isinstance(content.get("evidence"), list):
            raise ValueError("structured report requires summary, outcome, evidence, and remaining")
        conn = self._conn()
        try:
            if not get_mission(conn, mission_id):
                raise ValueError("unknown mission")
            report = record_report(
                conn, report_id=f"report-{uuid.uuid4()}", mission_id=mission_id,
                report_kind=report_kind, content=content,
                provenance={"mode": "manual-compatibility", "submitted": dict(provenance)},
                receipt_id=receipt_id,
            )
            conn.commit()
            return self._report_projection(report)
        finally:
            conn.close()

    def reports(self, mission_id: str) -> dict[str, Any]:
        conn = self._conn()
        try:
            reports = [self._report_projection(item) for item in list_reports(conn, mission_id)]
            return {"items": reports, "status": "available" if reports else "missing",
                    "synthesized": next((item for item in reports if item["kind"] == "synthesized"), None)}
        finally:
            conn.close()

    @staticmethod
    def _report_projection(report: Mapping[str, Any]) -> dict[str, Any]:
        return {"id": report["id"], "mission_id": report["mission_id"], "kind": report["report_kind"],
                "content": json.loads(report["content"]), "provenance": json.loads(report["provenance"]),
                "receipt_id": report["receipt_id"], "created_at": report["created_at"]}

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

    def observe_resolution(self, mission_id: str, provider_request_id: JsonRpcId) -> dict[str, Any]:
        encoded_request_id = _encode_provider_request_id(provider_request_id)
        conn = self._conn()
        try:
            for kind, table in (("question", "interaction_requests"), ("approval", "approval_requests")):
                row = conn.execute(
                    f"""SELECT * FROM {table} WHERE mission_id=?
                       AND provider_request_id IN (?,?) ORDER BY provider_request_id=? DESC LIMIT 1""",
                    (mission_id, encoded_request_id,
                     provider_request_id if isinstance(provider_request_id, str) else encoded_request_id,
                     encoded_request_id),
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
                            provider_receipt=f"serverRequest/resolved:{json.dumps(provider_request_id)}",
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
                payload={"request_id": request_id,
                         "provider_request_id": _decode_provider_request_id(request["provider_request_id"]),
                         "response": response},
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
                    provider_request_id=_decode_provider_request_id(request["provider_request_id"]), interaction_kind=kind,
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
        projected["provider_request_id"] = _decode_provider_request_id(request["provider_request_id"])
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
                "ingestion_failure_count": conn.execute(
                    "SELECT COUNT(*) FROM provider_ingestion_failures WHERE resolved_at IS NULL"
                ).fetchone()[0],
            }
        finally:
            conn.close()
        provider = dict(self.provider.health())
        recovery_clear = (counts["orphan_count"] == 0 and counts["reconciliation_count"] == 0
                          and counts["ingestion_failure_count"] == 0)
        provider_ready = provider.get("state") == "ready" and (
            provider.get("age_seconds") is None or float(provider.get("age_seconds") or 0) <= 2.0
        )
        safe = bool(self.features.app_server_enabled and self.features.app_server_commands
                    and provider_ready and recovery_clear)
        if not self.features.app_server_commands:
            reason = "Mission commands are safely off; direct discussion and legacy dispatch remain available."
        elif not provider_ready:
            reason = "The Codex provider is not freshly ready."
        elif counts["ingestion_failure_count"]:
            reason = "Provider ingestion is degraded; quarantined evidence requires review."
        elif not recovery_clear:
            reason = "Mission recovery must be reconciled before new delegated work."
        else:
            reason = "Named-worker routing, recovery truth, and structured reports are ready."
        return {
            "enabled": self.features.app_server_enabled,
            "shadow": self.features.app_server_shadow,
            "commands": self.features.app_server_commands,
            "provider": provider,
            "default_path": {"safe": safe, "reason": reason,
                             "routing_contract_version": ROUTING_CONTRACT_VERSION,
                             "report_contract_version": REPORT_CONTRACT_VERSION},
            "retries": 0,
            **counts,
        }

    @staticmethod
    def _project(mission: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "id": mission["id"], "schema_version": mission["schema_version"],
            "project_id": mission["project_id"], "title": mission["title"],
            "objective": mission["objective"], "state": mission["state"],
            "worker_id": mission.get("worker_id"),
            "routing_contract_version": mission.get("routing_contract_version", 0),
            "report_contract_version": mission.get("report_contract_version", 0),
            "effective_state": mission.get("effective_state", mission["state"]),
            "truth_reason": mission.get("truth_reason"),
            "state_revision": mission["state_revision"],
            "reconciliation_state": mission["reconciliation_state"],
            "provider": mission.get("provider"), "provider_thread_id": mission.get("provider_thread_id"),
            "current_turn_id": mission.get("current_turn_id"),
            "connection_state": mission.get("connection_state"),
            "recovery_state": mission.get("recovery_state"),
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
