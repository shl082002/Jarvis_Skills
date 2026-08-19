"""Durable, transactional mission truth for the Jarvis control plane.

This module owns storage and pure transition rules only. It performs no provider,
HTTP, service, or UI work and never treats a heartbeat as mission progress.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

MISSION_SCHEMA_VERSION = 2
MISSION_ACTIVE = frozenset({
    "start_queued", "starting", "running", "needs_input", "interrupt_queued",
    "interrupting", "interrupted", "continue_queued", "continuing", "completing",
    "uncertain", "orphaned",
})
MISSION_TERMINAL = frozenset({"completed", "failed", "cancelled", "reported"})
MISSION_STATES = frozenset({"draft", *MISSION_ACTIVE, *MISSION_TERMINAL})
LEGAL_TRANSITIONS = {
    "draft": {"start_queued", "cancelled"},
    "start_queued": {"starting", "failed", "uncertain", "cancelled"},
    "starting": {"running", "failed", "uncertain", "orphaned"},
    "running": {"needs_input", "interrupt_queued", "completing", "failed", "uncertain", "orphaned", "cancelled"},
    "needs_input": {"running", "interrupt_queued", "failed", "uncertain", "orphaned", "cancelled"},
    "interrupt_queued": {"interrupting", "running", "uncertain", "orphaned"},
    "interrupting": {"interrupted", "running", "failed", "uncertain", "orphaned"},
    "interrupted": {"continue_queued", "cancelled"},
    "continue_queued": {"continuing", "uncertain", "cancelled"},
    "continuing": {"running", "needs_input", "failed", "uncertain", "orphaned"},
    "completing": {"completed", "failed", "uncertain", "orphaned"},
    "uncertain": {"running", "needs_input", "interrupted", "completed", "failed", "orphaned", "cancelled"},
    "orphaned": {"uncertain", "running", "interrupted", "completed", "failed", "cancelled"},
    "completed": {"reported"},
    "failed": {"reported"},
    "cancelled": {"reported"},
    "reported": set(),
}
INTERACTION_STATES = frozenset({"pending", "queued", "sent", "resolved", "expired", "uncertain"})
APPROVAL_STATES = frozenset({"pending", "queued", "sent", "resolved", "expired", "uncertain"})
REQUEST_TRANSITIONS = {
    "pending": {"queued", "expired"}, "queued": {"sent", "uncertain", "expired"},
    "sent": {"resolved", "uncertain"}, "uncertain": {"sent", "resolved", "expired"},
    "resolved": set(), "expired": set(),
}
DELIVERY_STATES = frozenset({"queued", "attempting", "written", "acknowledged", "retryable", "delivery_unknown", "failed"})
OUTBOX_STATES = frozenset({"pending", "leased", "acknowledged", "retryable", "failed"})
DELIVERY_TRANSITIONS = {
    "queued": {"attempting", "failed"},
    "attempting": {"written", "retryable", "delivery_unknown", "failed"},
    "written": {"acknowledged", "delivery_unknown"},
    "retryable": {"attempting", "failed"},
    "delivery_unknown": {"attempting", "acknowledged", "failed"},
    "acknowledged": set(),
    "failed": set(),
}
OUTBOX_TRANSITIONS = {
    "pending": {"leased", "failed"},
    "leased": {"acknowledged", "retryable", "failed"},
    "retryable": {"leased", "failed"},
    "acknowledged": set(),
    "failed": set(),
}


SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_migrations (
  component TEXT NOT NULL,
  version INTEGER NOT NULL,
  applied_at TEXT NOT NULL,
  PRIMARY KEY(component, version)
);
CREATE TABLE IF NOT EXISTS projects (
  id TEXT PRIMARY KEY,
  schema_version INTEGER NOT NULL DEFAULT 1,
  name TEXT NOT NULL,
  working_root TEXT NOT NULL,
  repository_root TEXT NOT NULL DEFAULT '',
  instruction_root TEXT NOT NULL DEFAULT '',
  pcr_root TEXT NOT NULL DEFAULT '',
  authority_policy TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS missions (
  id TEXT PRIMARY KEY,
  schema_version INTEGER NOT NULL DEFAULT 1,
  project_id TEXT NOT NULL REFERENCES projects(id),
  task_id TEXT REFERENCES tasks(id),
  title TEXT NOT NULL,
  objective TEXT NOT NULL,
  state TEXT NOT NULL,
  state_revision INTEGER NOT NULL DEFAULT 0,
  authority TEXT NOT NULL DEFAULT '{}',
  reconciliation_state TEXT NOT NULL DEFAULT 'clean',
  last_observed_at TEXT,
  terminal_at TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS provider_bindings (
  id TEXT PRIMARY KEY,
  schema_version INTEGER NOT NULL DEFAULT 1,
  mission_id TEXT NOT NULL REFERENCES missions(id),
  provider TEXT NOT NULL,
  provider_thread_id TEXT,
  current_turn_id TEXT,
  previous_turn_id TEXT,
  protocol_version TEXT NOT NULL,
  capabilities TEXT NOT NULL DEFAULT '{}',
  connection_state TEXT NOT NULL DEFAULT 'unbound',
  recovery_state TEXT NOT NULL DEFAULT 'clean',
  connection_epoch TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  UNIQUE(mission_id, provider),
  UNIQUE(provider, provider_thread_id)
);
CREATE TABLE IF NOT EXISTS mission_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  schema_version INTEGER NOT NULL DEFAULT 1,
  mission_id TEXT NOT NULL REFERENCES missions(id),
  binding_id TEXT REFERENCES provider_bindings(id),
  source TEXT NOT NULL,
  event_type TEXT NOT NULL,
  provider_event_id TEXT,
  dedupe_key TEXT NOT NULL,
  provider_created_at TEXT,
  observed_at TEXT NOT NULL,
  payload TEXT NOT NULL DEFAULT '{}',
  UNIQUE(mission_id, source, dedupe_key),
  UNIQUE(binding_id, provider_event_id)
);
CREATE TABLE IF NOT EXISTS interaction_requests (
  id TEXT PRIMARY KEY,
  schema_version INTEGER NOT NULL DEFAULT 1,
  mission_id TEXT NOT NULL REFERENCES missions(id),
  binding_id TEXT NOT NULL REFERENCES provider_bindings(id),
  provider_request_id TEXT NOT NULL,
  turn_id TEXT NOT NULL,
  item_id TEXT NOT NULL,
  state TEXT NOT NULL,
  question TEXT NOT NULL DEFAULT '{}',
  answer TEXT,
  expires_at TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  resolved_at TEXT,
  UNIQUE(binding_id, provider_request_id),
  UNIQUE(mission_id, item_id)
);
CREATE TABLE IF NOT EXISTS approval_requests (
  id TEXT PRIMARY KEY,
  schema_version INTEGER NOT NULL DEFAULT 1,
  mission_id TEXT NOT NULL REFERENCES missions(id),
  binding_id TEXT NOT NULL REFERENCES provider_bindings(id),
  provider_request_id TEXT NOT NULL,
  turn_id TEXT NOT NULL,
  item_id TEXT NOT NULL,
  approval_kind TEXT NOT NULL,
  state TEXT NOT NULL,
  action TEXT NOT NULL DEFAULT '{}',
  consequence TEXT NOT NULL DEFAULT '',
  requested_scope TEXT NOT NULL DEFAULT '{}',
  available_decisions TEXT NOT NULL DEFAULT '[]',
  decision TEXT,
  grantor TEXT,
  expires_at TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  consumed_at TEXT,
  resolved_at TEXT,
  UNIQUE(binding_id, provider_request_id),
  UNIQUE(mission_id, item_id)
);
CREATE TABLE IF NOT EXISTS interaction_deliveries (
  id TEXT PRIMARY KEY,
  schema_version INTEGER NOT NULL DEFAULT 1,
  mission_id TEXT NOT NULL REFERENCES missions(id),
  interaction_kind TEXT NOT NULL,
  interaction_id TEXT NOT NULL,
  idempotency_key TEXT NOT NULL,
  state TEXT NOT NULL,
  attempt_count INTEGER NOT NULL DEFAULT 0,
  payload_digest TEXT NOT NULL,
  last_attempt_at TEXT,
  written_at TEXT,
  acknowledged_at TEXT,
  provider_receipt TEXT,
  last_error TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  UNIQUE(interaction_kind, interaction_id, idempotency_key)
);
CREATE TABLE IF NOT EXISTS mission_reports (
  id TEXT PRIMARY KEY,
  schema_version INTEGER NOT NULL DEFAULT 1,
  mission_id TEXT NOT NULL REFERENCES missions(id),
  report_kind TEXT NOT NULL,
  content TEXT NOT NULL,
  provenance TEXT NOT NULL,
  receipt_id TEXT NOT NULL,
  created_at TEXT NOT NULL,
  UNIQUE(mission_id, report_kind),
  UNIQUE(receipt_id)
);
CREATE TABLE IF NOT EXISTS mission_outbox (
  id TEXT PRIMARY KEY,
  schema_version INTEGER NOT NULL DEFAULT 1,
  mission_id TEXT NOT NULL REFERENCES missions(id),
  operation TEXT NOT NULL,
  idempotency_key TEXT NOT NULL,
  payload TEXT NOT NULL DEFAULT '{}',
  state TEXT NOT NULL,
  attempt_count INTEGER NOT NULL DEFAULT 0,
  available_at TEXT NOT NULL,
  lease_owner TEXT,
  leased_at TEXT,
  acknowledged_at TEXT,
  last_error TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  UNIQUE(mission_id, operation, idempotency_key)
);
CREATE TABLE IF NOT EXISTS provider_event_cursors (
  provider TEXT PRIMARY KEY,
  connection_epoch TEXT NOT NULL,
  cursor INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS provider_ingestion_failures (
  provider TEXT NOT NULL,
  connection_epoch TEXT NOT NULL,
  cursor INTEGER NOT NULL,
  method TEXT NOT NULL DEFAULT '',
  mission_id TEXT,
  error TEXT NOT NULL,
  payload_digest TEXT NOT NULL,
  created_at TEXT NOT NULL,
  resolved_at TEXT,
  PRIMARY KEY(provider, connection_epoch, cursor)
);
CREATE INDEX IF NOT EXISTS mission_events_cursor ON mission_events(mission_id, id);
CREATE INDEX IF NOT EXISTS mission_outbox_ready ON mission_outbox(state, available_at);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row else None


def ensure_mission_schema(conn: sqlite3.Connection) -> None:
    """Apply the forward-only V1 migration idempotently without touching legacy rows."""
    conn.executescript(SCHEMA)
    additions = {
        "missions": {
            "worker_id": "TEXT",
            "routing_contract_version": "INTEGER NOT NULL DEFAULT 0",
            "report_contract_version": "INTEGER NOT NULL DEFAULT 0",
            "truth_reason": "TEXT",
        },
        "provider_bindings": {
            "last_contact_at": "TEXT",
            "lease_expires_at": "TEXT",
            "reconciled_at": "TEXT",
            "reconciled_epoch": "TEXT",
            "reconciliation_reason": "TEXT",
        },
        "provider_event_cursors": {
            "oldest_cursor": "INTEGER NOT NULL DEFAULT 0",
            "gap_detected": "INTEGER NOT NULL DEFAULT 0",
        },
    }
    for table, columns in additions.items():
        present = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
        for name, declaration in columns.items():
            if name not in present:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {declaration}")
    conn.execute(
        "INSERT OR IGNORE INTO schema_migrations(component, version, applied_at) VALUES (?,?,?)",
        ("mission-ledger", MISSION_SCHEMA_VERSION, now_iso()),
    )


def database_needs_mission_migration(path: Path) -> bool:
    """Inspect an existing database without mutating it."""
    if not path.is_file() or path.stat().st_size == 0:
        return False
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        table = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_migrations'"
        ).fetchone()
        if not table:
            return True
        return conn.execute(
            "SELECT 1 FROM schema_migrations WHERE component=? AND version=?",
            ("mission-ledger", MISSION_SCHEMA_VERSION),
        ).fetchone() is None
    finally:
        conn.close()


def backup_control_db(workroom: Path, destination: Path) -> Path:
    """Create a consistent pre-migration backup; refuse to overwrite evidence."""
    source = workroom / "control.db"
    if not source.is_file():
        raise ValueError("control.db does not exist")
    if destination.exists():
        raise ValueError("backup destination already exists")
    destination.parent.mkdir(parents=True, exist_ok=True)
    source_conn = sqlite3.connect(str(source))
    target_conn = sqlite3.connect(str(destination))
    try:
        source_conn.backup(target_conn)
        if target_conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("backup integrity check failed")
    finally:
        target_conn.close()
        source_conn.close()
    return destination


def create_project(conn: sqlite3.Connection, *, project_id: str, name: str, working_root: str,
                   repository_root: str = "", instruction_root: str = "", pcr_root: str = "",
                   authority_policy: Mapping[str, Any] | None = None) -> dict[str, Any]:
    ts = now_iso()
    conn.execute(
        """INSERT INTO projects(id,name,working_root,repository_root,instruction_root,pcr_root,
           authority_policy,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?)
           ON CONFLICT(id) DO UPDATE SET name=excluded.name, working_root=excluded.working_root,
           repository_root=excluded.repository_root, instruction_root=excluded.instruction_root,
           pcr_root=excluded.pcr_root, authority_policy=excluded.authority_policy, updated_at=excluded.updated_at""",
        (project_id, name, working_root, repository_root, instruction_root, pcr_root,
         _json(authority_policy or {}), ts, ts),
    )
    return dict(conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone())


def create_mission(conn: sqlite3.Connection, *, mission_id: str, project_id: str, title: str,
                   objective: str, task_id: str | None = None,
                   authority: Mapping[str, Any] | None = None, worker_id: str | None = None,
                   routing_contract_version: int = 0, report_contract_version: int = 0) -> dict[str, Any]:
    if not title.strip() or not objective.strip():
        raise ValueError("mission title and objective are required")
    ts = now_iso()
    conn.execute(
        """INSERT INTO missions(id,project_id,task_id,title,objective,state,authority,created_at,updated_at,
           worker_id,routing_contract_version,report_contract_version)
           VALUES (?,?,?,?,?,'draft',?,?,?,?,?,?) ON CONFLICT(id) DO NOTHING""",
        (mission_id, project_id, task_id, title.strip(), objective.strip(), _json(authority or {}), ts, ts,
         worker_id, routing_contract_version, report_contract_version),
    )
    row = conn.execute("SELECT * FROM missions WHERE id=?", (mission_id,)).fetchone()
    if not row:
        raise RuntimeError("mission insert failed")
    if (row["project_id"], row["title"], row["objective"]) != (
        project_id, title.strip(), objective.strip()
    ):
        raise ValueError("mission id already exists with different intent")
    return dict(row)


def _apply_transition(conn: sqlite3.Connection, *, mission_id: str, to_state: str,
                      expected_revision: int, reason: str, observed: bool) -> dict[str, Any]:
    if to_state not in MISSION_STATES:
        raise ValueError("unknown mission state")
    row = conn.execute("SELECT * FROM missions WHERE id=?", (mission_id,)).fetchone()
    if not row:
        raise ValueError("unknown mission")
    if row["state"] in MISSION_TERMINAL and to_state != row["state"] and to_state != "reported":
        raise ValueError("terminal mission cannot be resurrected")
    if row["state_revision"] != expected_revision:
        raise ValueError("mission revision conflict")
    if row["state"] == to_state:
        return dict(row)
    if to_state not in LEGAL_TRANSITIONS[row["state"]]:
        raise ValueError(f"illegal mission transition {row['state']} -> {to_state}")
    if to_state == "reported" and not conn.execute(
        "SELECT 1 FROM mission_reports WHERE mission_id=? AND report_kind='synthesized'", (mission_id,)
    ).fetchone():
        raise ValueError("reported requires a structured report receipt")
    ts = now_iso()
    terminal_at = ts if to_state in MISSION_TERMINAL else row["terminal_at"]
    reconciliation = "needed" if to_state in {"uncertain", "orphaned"} else row["reconciliation_state"]
    updated = conn.execute(
        """UPDATE missions SET state=?, state_revision=state_revision+1,
           reconciliation_state=?, last_observed_at=CASE WHEN ? THEN ? ELSE last_observed_at END,
           terminal_at=?, updated_at=? WHERE id=? AND state_revision=?""",
        (to_state, reconciliation, int(observed), ts, terminal_at, ts, mission_id, expected_revision),
    )
    if updated.rowcount != 1:
        raise ValueError("mission revision conflict")
    dedupe = f"transition:{expected_revision}:{to_state}"
    conn.execute(
        """INSERT INTO mission_events(mission_id,source,event_type,dedupe_key,observed_at,payload)
           VALUES (?,'mission-ledger','mission.transition',?,?,?)""",
        (mission_id, dedupe, ts, _json({"from": row["state"], "to": to_state, "reason": reason, "observed": observed})),
    )
    return dict(conn.execute("SELECT * FROM missions WHERE id=?", (mission_id,)).fetchone())


def transition_mission(conn: sqlite3.Connection, *, mission_id: str, to_state: str,
                       expected_revision: int, reason: str, observed: bool = False) -> dict[str, Any]:
    conn.execute("BEGIN IMMEDIATE")
    try:
        result = _apply_transition(
            conn, mission_id=mission_id, to_state=to_state,
            expected_revision=expected_revision, reason=reason, observed=observed,
        )
        conn.commit()
        return result
    except Exception:
        conn.rollback()
        raise


def resolve_recovery_debt(conn: sqlite3.Connection, *, mission_id: str, decision: str,
                          reason: str, grantor: str, idempotency_key: str) -> tuple[dict[str, Any], bool]:
    if decision != "cancel_lost_evidence":
        raise ValueError("decision must be cancel_lost_evidence")
    if not reason.strip() or not grantor.strip() or not idempotency_key.strip():
        raise ValueError("reason, grantor, and idempotency key are required")
    dedupe = f"recovery-resolution:{idempotency_key.strip()}"
    conn.execute("BEGIN IMMEDIATE")
    try:
        existing = conn.execute(
            "SELECT payload FROM mission_events WHERE mission_id=? AND source='operator-recovery' AND dedupe_key=?",
            (mission_id, dedupe),
        ).fetchone()
        requested = {"decision": decision, "reason": reason.strip(), "grantor": grantor.strip()}
        if existing:
            stored = json.loads(existing["payload"])
            if any(stored.get(key) != value for key, value in requested.items()):
                raise ValueError("idempotency key already used with different recovery decision")
            mission = conn.execute("SELECT * FROM missions WHERE id=?", (mission_id,)).fetchone()
            conn.commit()
            return dict(mission), False
        row = conn.execute(
            """SELECT m.*,b.id AS binding_id,b.provider,b.provider_thread_id,b.current_turn_id,
               b.connection_epoch,b.connection_state,b.recovery_state,b.reconciliation_reason
               FROM missions m LEFT JOIN provider_bindings b ON b.mission_id=m.id WHERE m.id=?""",
            (mission_id,),
        ).fetchone()
        if not row:
            raise ValueError("unknown mission")
        mission = dict(row)
        if mission["state"] == "draft" or mission["state"] in MISSION_TERMINAL:
            raise ValueError("mission is not eligible for recovery resolution")
        recovery_required = (mission.get("reconciliation_state") == "needed"
                             or mission.get("recovery_state") == "needed"
                             or mission.get("connection_state") not in {"ready", "connected"})
        if not recovery_required:
            raise ValueError("mission is not recovery-required")
        audit = {**requested, "previous_state": mission["state"], "provider": mission["provider"],
                 "thread_id": mission.get("provider_thread_id"), "turn_id": mission.get("current_turn_id"),
                 "connection_epoch": mission.get("connection_epoch"),
                 "truth_reason": mission.get("reconciliation_reason"), "observed": False}
        ts = now_iso()
        conn.execute("""INSERT INTO mission_events(mission_id,binding_id,source,event_type,dedupe_key,observed_at,payload)
                      VALUES (?,?,'operator-recovery','recovery.resolved',?,?,?)""",
                     (mission_id, mission.get("binding_id"), dedupe, ts, _json(audit)))
        result = _apply_transition(conn, mission_id=mission_id, to_state="cancelled",
                                   expected_revision=mission["state_revision"],
                                   reason=f"operator recovery: {reason.strip()}", observed=False)
        conn.execute("UPDATE missions SET reconciliation_state='acknowledged',truth_reason='lost_evidence_cancelled' WHERE id=?",
                     (mission_id,))
        conn.execute("""UPDATE provider_bindings SET recovery_state='acknowledged',
                     reconciliation_reason='lost_evidence_cancelled',updated_at=? WHERE mission_id=?""", (ts, mission_id))
        for table in ("interaction_requests", "approval_requests"):
            conn.execute(
                f"""UPDATE {table} SET state='expired',resolved_at=COALESCE(resolved_at,?),updated_at=?
                    WHERE mission_id=? AND state IN ('pending','queued','sent','uncertain')""",
                (ts, ts, mission_id),
            )
        conn.execute(
            """UPDATE interaction_deliveries SET state='failed',
               last_error='operator recovery cancelled lost evidence',updated_at=?
               WHERE mission_id=? AND state IN
               ('queued','attempting','written','retryable','delivery_unknown')""",
            (ts, mission_id),
        )
        conn.execute(
            """UPDATE mission_outbox SET state='failed',lease_owner=NULL,leased_at=NULL,
               last_error='operator recovery cancelled lost evidence',updated_at=?
               WHERE mission_id=? AND state IN ('pending','leased','retryable')""",
            (ts, mission_id),
        )
        conn.commit()
        return dict(conn.execute("SELECT * FROM missions WHERE id=?", (mission_id,)).fetchone()), True
    except Exception:
        conn.rollback()
        raise


def queue_mission_action(conn: sqlite3.Connection, *, mission_id: str, to_state: str,
                         expected_revision: int, reason: str, operation: str,
                         idempotency_key: str, payload: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Atomically record state, evidence event, and side-effect intent."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        existing = conn.execute(
            """SELECT * FROM mission_outbox WHERE mission_id=? AND operation=?
               AND idempotency_key=?""",
            (mission_id, operation, idempotency_key),
        ).fetchone()
        if existing:
            if existing["payload"] != _json(payload):
                raise ValueError("idempotency key already exists with different payload")
            mission = conn.execute("SELECT * FROM missions WHERE id=?", (mission_id,)).fetchone()
            conn.commit()
            return dict(mission), dict(existing)
        mission = _apply_transition(
            conn, mission_id=mission_id, to_state=to_state,
            expected_revision=expected_revision, reason=reason, observed=False,
        )
        outbox, _ = enqueue_outbox(
            conn, mission_id=mission_id, operation=operation,
            idempotency_key=idempotency_key, payload=payload,
        )
        conn.commit()
        return mission, outbox
    except Exception:
        conn.rollback()
        raise


def bind_provider(conn: sqlite3.Connection, *, binding_id: str, mission_id: str, provider: str,
                  protocol_version: str, provider_thread_id: str | None = None,
                  current_turn_id: str | None = None, previous_turn_id: str | None = None,
                  capabilities: Mapping[str, Any] | None = None,
                  connection_state: str = "unbound", recovery_state: str = "clean",
                  connection_epoch: str | None = None) -> dict[str, Any]:
    ts = now_iso()
    conn.execute(
        """INSERT INTO provider_bindings(id,mission_id,provider,provider_thread_id,current_turn_id,
           previous_turn_id,protocol_version,capabilities,connection_state,recovery_state,connection_epoch,
           created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(mission_id,provider) DO UPDATE SET
           provider_thread_id=COALESCE(excluded.provider_thread_id,provider_bindings.provider_thread_id),
           previous_turn_id=COALESCE(excluded.previous_turn_id,provider_bindings.previous_turn_id),
           current_turn_id=COALESCE(excluded.current_turn_id,provider_bindings.current_turn_id),
           protocol_version=excluded.protocol_version,capabilities=excluded.capabilities,
           connection_state=excluded.connection_state,recovery_state=excluded.recovery_state,
           connection_epoch=excluded.connection_epoch,updated_at=excluded.updated_at""",
        (binding_id, mission_id, provider, provider_thread_id, current_turn_id, previous_turn_id,
         protocol_version, _json(capabilities or {}), connection_state, recovery_state,
         connection_epoch, ts, ts),
    )
    return dict(conn.execute(
        "SELECT * FROM provider_bindings WHERE mission_id=? AND provider=?", (mission_id, provider)
    ).fetchone())


def record_provider_event(conn: sqlite3.Connection, *, mission_id: str, binding_id: str | None,
                          source: str, event_type: str, dedupe_key: str,
                          payload: Mapping[str, Any], provider_event_id: str | None = None,
                          provider_created_at: str | None = None) -> tuple[dict[str, Any], bool]:
    ts = now_iso()
    before = conn.total_changes
    conn.execute(
        """INSERT OR IGNORE INTO mission_events(mission_id,binding_id,source,event_type,
           provider_event_id,dedupe_key,provider_created_at,observed_at,payload)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        (mission_id, binding_id, source, event_type, provider_event_id, dedupe_key,
         provider_created_at, ts, _json(payload)),
    )
    inserted = conn.total_changes > before
    row = conn.execute(
        "SELECT * FROM mission_events WHERE mission_id=? AND source=? AND dedupe_key=?",
        (mission_id, source, dedupe_key),
    ).fetchone()
    if not row and binding_id and provider_event_id:
        row = conn.execute(
            "SELECT * FROM mission_events WHERE binding_id=? AND provider_event_id=?",
            (binding_id, provider_event_id),
        ).fetchone()
    return dict(row), inserted


def enqueue_outbox(conn: sqlite3.Connection, *, mission_id: str, operation: str,
                   idempotency_key: str, payload: Mapping[str, Any]) -> tuple[dict[str, Any], bool]:
    ts = now_iso()
    outbox_id = f"outbox-{uuid.uuid4()}"
    before = conn.total_changes
    conn.execute(
        """INSERT OR IGNORE INTO mission_outbox(id,mission_id,operation,idempotency_key,payload,state,
           available_at,created_at,updated_at) VALUES (?,?,?,?,?,'pending',?,?,?)""",
        (outbox_id, mission_id, operation, idempotency_key, _json(payload), ts, ts, ts),
    )
    inserted = conn.total_changes > before
    row = conn.execute(
        "SELECT * FROM mission_outbox WHERE mission_id=? AND operation=? AND idempotency_key=?",
        (mission_id, operation, idempotency_key),
    ).fetchone()
    return dict(row), inserted


def update_outbox(conn: sqlite3.Connection, *, outbox_id: str, from_state: str, to_state: str,
                  error: str | None = None) -> dict[str, Any]:
    if from_state not in OUTBOX_STATES or to_state not in OUTBOX_STATES:
        raise ValueError("unknown outbox state")
    if to_state not in OUTBOX_TRANSITIONS[from_state]:
        raise ValueError("illegal outbox transition")
    ts = now_iso()
    count_attempt = int(to_state == "leased")
    updated = conn.execute(
        """UPDATE mission_outbox SET state=?,attempt_count=attempt_count+?,
           leased_at=CASE WHEN ?='leased' THEN ? ELSE leased_at END,
           acknowledged_at=CASE WHEN ?='acknowledged' THEN ? ELSE acknowledged_at END,
           last_error=?,updated_at=? WHERE id=? AND state=?""",
        (to_state, count_attempt, to_state, ts, to_state, ts, error, ts, outbox_id, from_state),
    )
    if updated.rowcount != 1:
        raise ValueError("outbox state conflict")
    return dict(conn.execute("SELECT * FROM mission_outbox WHERE id=?", (outbox_id,)).fetchone())


def create_interaction(conn: sqlite3.Connection, *, interaction_id: str, mission_id: str,
                       binding_id: str, provider_request_id: str, turn_id: str, item_id: str,
                       question: Mapping[str, Any], expires_at: str | None = None) -> tuple[dict[str, Any], bool]:
    ts = now_iso()
    before = conn.total_changes
    conn.execute(
        """INSERT OR IGNORE INTO interaction_requests(id,mission_id,binding_id,provider_request_id,
           turn_id,item_id,state,question,expires_at,created_at,updated_at)
           VALUES (?,?,?,?,?,?,'pending',?,?,?,?)""",
        (interaction_id, mission_id, binding_id, provider_request_id, turn_id, item_id,
         _json(question), expires_at, ts, ts),
    )
    inserted = conn.total_changes > before
    row = conn.execute("SELECT * FROM interaction_requests WHERE binding_id=? AND provider_request_id=?",
                       (binding_id, provider_request_id)).fetchone()
    return dict(row), inserted


def create_approval(conn: sqlite3.Connection, *, approval_id: str, mission_id: str, binding_id: str,
                    provider_request_id: str, turn_id: str, item_id: str, approval_kind: str,
                    action: Mapping[str, Any], consequence: str,
                    requested_scope: Mapping[str, Any], available_decisions: list[str],
                    expires_at: str | None = None) -> tuple[dict[str, Any], bool]:
    ts = now_iso()
    before = conn.total_changes
    conn.execute(
        """INSERT OR IGNORE INTO approval_requests(id,mission_id,binding_id,provider_request_id,
           turn_id,item_id,approval_kind,state,action,consequence,requested_scope,available_decisions,
           expires_at,created_at,updated_at) VALUES (?,?,?,?,?,?,?,'pending',?,?,?,?,?,?,?)""",
        (approval_id, mission_id, binding_id, provider_request_id, turn_id, item_id, approval_kind,
         _json(action), consequence, _json(requested_scope), _json(available_decisions), expires_at, ts, ts),
    )
    inserted = conn.total_changes > before
    row = conn.execute("SELECT * FROM approval_requests WHERE binding_id=? AND provider_request_id=?",
                       (binding_id, provider_request_id)).fetchone()
    return dict(row), inserted


def get_request(conn: sqlite3.Connection, *, kind: str, request_id: str) -> dict[str, Any] | None:
    table = {"question": "interaction_requests", "approval": "approval_requests"}.get(kind)
    if not table:
        raise ValueError("interaction kind must be question or approval")
    row = conn.execute(f"SELECT * FROM {table} WHERE id=?", (request_id,)).fetchone()
    return dict(row) if row else None


def list_pending_requests(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    questions = [dict(row) | {"kind": "question"} for row in conn.execute(
        "SELECT * FROM interaction_requests WHERE state NOT IN ('resolved','expired') ORDER BY created_at"
    )]
    approvals = [dict(row) | {"kind": "approval"} for row in conn.execute(
        "SELECT * FROM approval_requests WHERE state NOT IN ('resolved','expired') ORDER BY created_at"
    )]
    return sorted(questions + approvals, key=lambda item: item["created_at"])


def transition_request(conn: sqlite3.Connection, *, kind: str, request_id: str,
                       from_state: str, to_state: str, value: Any = None,
                       grantor: str | None = None) -> dict[str, Any]:
    table = {"question": "interaction_requests", "approval": "approval_requests"}.get(kind)
    if not table:
        raise ValueError("interaction kind must be question or approval")
    if from_state not in REQUEST_TRANSITIONS or to_state not in REQUEST_TRANSITIONS[from_state]:
        raise ValueError("illegal request transition")
    ts = now_iso()
    if kind == "question":
        updated = conn.execute(
            f"""UPDATE {table} SET state=?,answer=COALESCE(?,answer),updated_at=?,
                resolved_at=CASE WHEN ?='resolved' THEN ? ELSE resolved_at END WHERE id=? AND state=?""",
            (to_state, _json(value) if value is not None else None, ts, to_state, ts, request_id, from_state),
        )
    else:
        updated = conn.execute(
            f"""UPDATE {table} SET state=?,decision=COALESCE(?,decision),grantor=COALESCE(?,grantor),
                updated_at=?,consumed_at=CASE WHEN ?='queued' THEN ? ELSE consumed_at END,
                resolved_at=CASE WHEN ?='resolved' THEN ? ELSE resolved_at END WHERE id=? AND state=?""",
            (to_state, str(value) if value is not None else None, grantor, ts,
             to_state, ts, to_state, ts, request_id, from_state),
        )
    if updated.rowcount != 1:
        raise ValueError("request state conflict")
    return dict(conn.execute(f"SELECT * FROM {table} WHERE id=?", (request_id,)).fetchone())


def queue_delivery(conn: sqlite3.Connection, *, delivery_id: str, mission_id: str,
                   interaction_kind: str, interaction_id: str, idempotency_key: str,
                   payload_digest: str) -> tuple[dict[str, Any], bool]:
    if interaction_kind not in {"question", "approval"}:
        raise ValueError("delivery interaction kind must be question or approval")
    ts = now_iso()
    before = conn.total_changes
    conn.execute(
        """INSERT OR IGNORE INTO interaction_deliveries(id,mission_id,interaction_kind,interaction_id,
           idempotency_key,state,payload_digest,created_at,updated_at)
           VALUES (?,?,?,?,?,'queued',?,?,?)""",
        (delivery_id, mission_id, interaction_kind, interaction_id, idempotency_key, payload_digest, ts, ts),
    )
    inserted = conn.total_changes > before
    row = conn.execute(
        """SELECT * FROM interaction_deliveries WHERE interaction_kind=? AND interaction_id=?
           AND idempotency_key=?""", (interaction_kind, interaction_id, idempotency_key)
    ).fetchone()
    return dict(row), inserted


def transition_delivery(conn: sqlite3.Connection, *, delivery_id: str, from_state: str,
                        to_state: str, provider_receipt: str | None = None,
                        error: str | None = None) -> dict[str, Any]:
    if from_state not in DELIVERY_STATES or to_state not in DELIVERY_STATES:
        raise ValueError("unknown delivery state")
    if to_state not in DELIVERY_TRANSITIONS[from_state]:
        raise ValueError("illegal delivery transition")
    ts = now_iso()
    updated = conn.execute(
        """UPDATE interaction_deliveries SET state=?,attempt_count=attempt_count+?,
           last_attempt_at=CASE WHEN ?='attempting' THEN ? ELSE last_attempt_at END,
           written_at=CASE WHEN ?='written' THEN ? ELSE written_at END,
           acknowledged_at=CASE WHEN ?='acknowledged' THEN ? ELSE acknowledged_at END,
           provider_receipt=COALESCE(?,provider_receipt),last_error=?,updated_at=?
           WHERE id=? AND state=?""",
        (to_state, int(to_state == "attempting"), to_state, ts, to_state, ts, to_state, ts,
         provider_receipt, error, ts, delivery_id, from_state),
    )
    if updated.rowcount != 1:
        raise ValueError("delivery state conflict")
    return dict(conn.execute("SELECT * FROM interaction_deliveries WHERE id=?", (delivery_id,)).fetchone())


def record_report(conn: sqlite3.Connection, *, report_id: str, mission_id: str, report_kind: str,
                  content: Mapping[str, Any], provenance: Mapping[str, Any], receipt_id: str) -> dict[str, Any]:
    if not receipt_id.strip() or not provenance:
        raise ValueError("report receipt and provenance are required")
    conn.execute(
        """INSERT INTO mission_reports(id,mission_id,report_kind,content,provenance,receipt_id,created_at)
           VALUES (?,?,?,?,?,?,?)""",
        (report_id, mission_id, report_kind, _json(content), _json(provenance), receipt_id, now_iso()),
    )
    return dict(conn.execute("SELECT * FROM mission_reports WHERE id=?", (report_id,)).fetchone())


def list_reports(conn: sqlite3.Connection, mission_id: str) -> list[dict[str, Any]]:
    return [dict(row) for row in conn.execute(
        "SELECT * FROM mission_reports WHERE mission_id=? ORDER BY created_at", (mission_id,)
    )]


def provider_cursor(conn: sqlite3.Connection, provider: str) -> dict[str, Any] | None:
    return _row(conn.execute("SELECT * FROM provider_event_cursors WHERE provider=?", (provider,)).fetchone())


def update_provider_cursor(conn: sqlite3.Connection, *, provider: str, connection_epoch: str,
                           cursor: int, oldest_cursor: int = 0, gap_detected: bool = False) -> dict[str, Any]:
    conn.execute(
        """INSERT INTO provider_event_cursors(provider,connection_epoch,cursor,updated_at,oldest_cursor,gap_detected) VALUES (?,?,?,?,?,?)
           ON CONFLICT(provider) DO UPDATE SET connection_epoch=excluded.connection_epoch,
           cursor=CASE WHEN provider_event_cursors.connection_epoch=excluded.connection_epoch
                       THEN MAX(provider_event_cursors.cursor,excluded.cursor) ELSE excluded.cursor END,
           oldest_cursor=excluded.oldest_cursor,gap_detected=excluded.gap_detected,updated_at=excluded.updated_at""",
        (provider, connection_epoch, max(0, cursor), now_iso(), max(0, oldest_cursor), int(gap_detected)),
    )
    return dict(conn.execute("SELECT * FROM provider_event_cursors WHERE provider=?", (provider,)).fetchone())


def reconstruct_missions(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Project restart truth without changing durable state or using heartbeats."""
    rows = conn.execute(
        """SELECT m.*, b.id AS binding_id, b.provider_thread_id, b.current_turn_id,
           b.connection_state, b.recovery_state,b.connection_epoch,b.last_contact_at,
           b.lease_expires_at,b.reconciled_at,b.reconciled_epoch,b.reconciliation_reason
           FROM missions m
           LEFT JOIN provider_bindings b ON b.mission_id=m.id ORDER BY m.created_at"""
    ).fetchall()
    result = []
    for raw in rows:
        item = dict(raw)
        if item["state"] in MISSION_ACTIVE:
            if not item.get("binding_id") and item["state"] not in {"draft", "start_queued"}:
                item["effective_state"] = "recovery_required"
                item["truth_reason"] = "provider_binding_missing"
            elif item.get("connection_state") not in {"ready", "connected"}:
                item["effective_state"] = "provider_disconnected"
                item["truth_reason"] = item.get("reconciliation_reason") or "provider_disconnected"
            elif item.get("reconciliation_state") == "needed" or item.get("recovery_state") != "clean" or (
                item.get("reconciled_epoch") and item.get("reconciled_epoch") != item.get("connection_epoch")
            ):
                item["effective_state"] = "recovery_required"
                item["truth_reason"] = (item.get("reconciliation_reason") or item.get("truth_reason")
                                        or "provider_reconciliation_required")
            else:
                item["effective_state"] = item["state"]
                item["truth_reason"] = None
        else:
            item["effective_state"] = item["state"]
            item["truth_reason"] = item.get("truth_reason")
        item["projected_state"] = item["effective_state"]
        result.append(item)
    return result


def list_projects(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    return [dict(row) for row in conn.execute("SELECT * FROM projects ORDER BY name,id")]


def get_mission(conn: sqlite3.Connection, mission_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        """SELECT m.*,b.id AS binding_id,b.provider,b.provider_thread_id,b.current_turn_id,
           b.previous_turn_id,b.protocol_version,b.connection_state,b.recovery_state,b.connection_epoch,
           b.last_contact_at,b.lease_expires_at,b.reconciled_at,b.reconciled_epoch,b.reconciliation_reason
           FROM missions m LEFT JOIN provider_bindings b ON b.mission_id=m.id WHERE m.id=?""",
        (mission_id,),
    ).fetchone()
    return dict(row) if row else None


def list_missions(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    return [dict(row) for row in conn.execute(
        """SELECT m.*,b.id AS binding_id,b.provider,b.provider_thread_id,b.current_turn_id,
           b.previous_turn_id,b.protocol_version,b.connection_state,b.recovery_state,b.connection_epoch,
           b.last_contact_at,b.lease_expires_at,b.reconciled_at,b.reconciled_epoch,b.reconciliation_reason
           FROM missions m LEFT JOIN provider_bindings b ON b.mission_id=m.id
           ORDER BY m.updated_at DESC"""
    )]


def list_mission_events(conn: sqlite3.Connection, mission_id: str, *, after: int = 0,
                        limit: int = 200) -> list[dict[str, Any]]:
    limit = max(1, min(int(limit), 500))
    rows = conn.execute(
        """SELECT * FROM mission_events WHERE mission_id=? AND id>? ORDER BY id LIMIT ?""",
        (mission_id, max(0, int(after)), limit),
    ).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        try:
            item["payload"] = json.loads(item["payload"])
        except json.JSONDecodeError:
            item["payload"] = {"unavailable": "stored payload is malformed"}
        result.append(item)
    return result
