"""Work-order lifecycle in control.db (Session 3 / Phase 2)."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from store import connect, emit, now_iso

WORK_ORDER_KINDS = ("exam", "client", "internal", "incident")
WORK_ORDER_STATUSES = (
    "intake",
    "briefed",
    "queued",
    "running",
    "reported",
    "evidenced",
    "verdicted",
    "delivered",
    "closed",
    "cancelled",
    "failed",
    "blocked_on_founder",
)

TRANSITIONS: dict[str, frozenset[str]] = {
    "intake": frozenset({"briefed", "queued", "cancelled"}),
    "briefed": frozenset({"queued", "cancelled", "blocked_on_founder"}),
    "queued": frozenset({"running", "cancelled", "blocked_on_founder"}),
    "running": frozenset({"reported", "failed", "cancelled", "blocked_on_founder"}),
    "reported": frozenset({"evidenced", "failed", "cancelled"}),
    "evidenced": frozenset({"verdicted", "failed", "cancelled"}),
    "verdicted": frozenset({"delivered", "closed", "failed"}),
    "delivered": frozenset({"closed"}),
    "closed": frozenset(),
    "cancelled": frozenset(),
    "failed": frozenset(),
    "blocked_on_founder": frozenset({"queued", "cancelled"}),
}


def _row(row) -> dict[str, Any]:
    item = dict(row)
    try:
        item["payload"] = json.loads(item.get("payload") or "{}")
    except json.JSONDecodeError:
        item["payload"] = {}
    return item


def create_work_order(
    workroom: Path,
    *,
    kind: str,
    status: str = "intake",
    work_order_id: str | None = None,
    employee: str = "",
    exam_id: str = "",
    rubric_path: str = "",
    sandbox_path: str = "",
    verdict_path: str = "",
    attempt_id: str = "",
    payload: dict | None = None,
    dedup_key: str | None = None,
) -> dict[str, Any]:
    kind = kind.strip().lower()
    status = status.strip().lower()
    if kind not in WORK_ORDER_KINDS:
        raise ValueError(f"kind must be one of {WORK_ORDER_KINDS}")
    if status not in WORK_ORDER_STATUSES:
        raise ValueError(f"status must be one of {WORK_ORDER_STATUSES}")
    wo_id = (work_order_id or str(uuid.uuid4())).strip()
    if not wo_id:
        raise ValueError("work_order_id required")
    ts = now_iso()
    blob = json.dumps(payload or {})
    conn = connect(workroom)
    try:
        conn.execute(
            """INSERT INTO work_orders(
                 id, kind, status, employee, exam_id, rubric_path, sandbox_path,
                 verdict_path, attempt_id, payload, dedup_key, lease_holder,
                 lease_expires_at, created_at, updated_at
               ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                wo_id,
                kind,
                status,
                employee[:80],
                exam_id[:80],
                rubric_path[:400],
                sandbox_path[:400],
                verdict_path[:400],
                attempt_id[:120],
                blob,
                dedup_key,
                None,
                None,
                ts,
                ts,
            ),
        )
        emit(conn, "WORK_ORDER_CREATE", {"id": wo_id, "kind": kind, "status": status})
        conn.commit()
        row = conn.execute("SELECT * FROM work_orders WHERE id = ?", (wo_id,)).fetchone()
        return _row(row)
    finally:
        conn.close()


def get_work_order(workroom: Path, work_order_id: str) -> dict[str, Any] | None:
    conn = connect(workroom)
    try:
        row = conn.execute("SELECT * FROM work_orders WHERE id = ?", (work_order_id,)).fetchone()
        return _row(row) if row else None
    finally:
        conn.close()


def list_work_orders(workroom: Path, *, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
    conn = connect(workroom)
    try:
        if status:
            rows = conn.execute(
                "SELECT * FROM work_orders WHERE status = ? ORDER BY updated_at DESC LIMIT ?",
                (status, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM work_orders ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [_row(r) for r in rows]
    finally:
        conn.close()


def transition_work_order(
    workroom: Path,
    work_order_id: str,
    *,
    status: str,
    **fields: str,
) -> dict[str, Any]:
    status = status.strip().lower()
    if status not in WORK_ORDER_STATUSES:
        raise ValueError(f"status must be one of {WORK_ORDER_STATUSES}")
    allowed_fields = {
        "employee",
        "exam_id",
        "rubric_path",
        "sandbox_path",
        "verdict_path",
        "attempt_id",
    }
    patch = {k: v for k, v in fields.items() if k in allowed_fields and v is not None}
    conn = connect(workroom)
    try:
        row = conn.execute("SELECT * FROM work_orders WHERE id = ?", (work_order_id,)).fetchone()
        if not row:
            raise ValueError("unknown work order")
        current = row["status"]
        if status != current and status not in TRANSITIONS.get(current, frozenset()):
            raise ValueError(f"illegal transition {current} → {status}")
        ts = now_iso()
        sets = ["status = ?", "updated_at = ?"]
        vals: list[Any] = [status, ts]
        for k, v in patch.items():
            sets.append(f"{k} = ?")
            vals.append(str(v)[:400])
        vals.append(work_order_id)
        conn.execute(f"UPDATE work_orders SET {', '.join(sets)} WHERE id = ?", vals)
        emit(conn, "WORK_ORDER_TRANSITION", {"id": work_order_id, "from": current, "to": status})
        conn.commit()
        row = conn.execute("SELECT * FROM work_orders WHERE id = ?", (work_order_id,)).fetchone()
        return _row(row)
    finally:
        conn.close()


def claim_work_order(
    workroom: Path,
    *,
    holder: str,
    kind: str | None = None,
    lease_seconds: int = 1800,
) -> dict[str, Any] | None:
    """Atomic claim: first queued row without active lease wins."""
    holder = holder.strip()[:80]
    if not holder:
        raise ValueError("holder required")
    expires = (datetime.now(timezone.utc) + timedelta(seconds=lease_seconds)).isoformat()
    ts = now_iso()
    conn = connect(workroom)
    try:
        conn.execute("BEGIN IMMEDIATE")
        if kind:
            row = conn.execute(
                """SELECT id FROM work_orders
                   WHERE status = 'queued' AND kind = ?
                     AND (lease_expires_at IS NULL OR lease_expires_at < ?)
                   ORDER BY created_at ASC LIMIT 1""",
                (kind, ts),
            ).fetchone()
        else:
            row = conn.execute(
                """SELECT id FROM work_orders
                   WHERE status = 'queued'
                     AND (lease_expires_at IS NULL OR lease_expires_at < ?)
                   ORDER BY created_at ASC LIMIT 1""",
                (ts,),
            ).fetchone()
        if not row:
            conn.execute("ROLLBACK")
            return None
        wo_id = row["id"]
        conn.execute(
            """UPDATE work_orders
               SET status = 'running', lease_holder = ?, lease_expires_at = ?, updated_at = ?
               WHERE id = ? AND status = 'queued'
                 AND (lease_expires_at IS NULL OR lease_expires_at < ?)""",
            (holder, expires, ts, wo_id, ts),
        )
        if conn.total_changes != 1:
            conn.execute("ROLLBACK")
            return None
        emit(conn, "WORK_ORDER_CLAIM", {"id": wo_id, "holder": holder, "lease_expires_at": expires})
        conn.commit()
        row = conn.execute("SELECT * FROM work_orders WHERE id = ?", (wo_id,)).fetchone()
        return _row(row) if row else None
    finally:
        conn.close()


def renew_lease(workroom: Path, work_order_id: str, *, holder: str, lease_seconds: int = 1800) -> dict[str, Any]:
    holder = holder.strip()[:80]
    expires = (datetime.now(timezone.utc) + timedelta(seconds=lease_seconds)).isoformat()
    ts = now_iso()
    conn = connect(workroom)
    try:
        row = conn.execute("SELECT * FROM work_orders WHERE id = ?", (work_order_id,)).fetchone()
        if not row:
            raise ValueError("unknown work order")
        if row["lease_holder"] != holder:
            raise ValueError("lease held by another holder")
        conn.execute(
            "UPDATE work_orders SET lease_expires_at = ?, updated_at = ? WHERE id = ?",
            (expires, ts, work_order_id),
        )
        emit(conn, "WORK_ORDER_HEARTBEAT", {"id": work_order_id, "holder": holder})
        conn.commit()
        row = conn.execute("SELECT * FROM work_orders WHERE id = ?", (work_order_id,)).fetchone()
        return _row(row)
    finally:
        conn.close()


def reap_expired_leases(workroom: Path) -> list[str]:
    """Return work_order ids reaped back to queued."""
    ts = now_iso()
    conn = connect(workroom)
    try:
        rows = conn.execute(
            """SELECT id FROM work_orders
               WHERE status = 'running' AND lease_expires_at IS NOT NULL AND lease_expires_at < ?""",
            (ts,),
        ).fetchall()
        reaped: list[str] = []
        for row in rows:
            wo_id = row["id"]
            conn.execute(
                """UPDATE work_orders
                   SET status = 'queued', lease_holder = NULL, lease_expires_at = NULL, updated_at = ?
                   WHERE id = ?""",
                (ts, wo_id),
            )
            emit(conn, "WORK_ORDER_REAP", {"id": wo_id})
            reaped.append(wo_id)
        conn.commit()
        return reaped
    finally:
        conn.close()


def patch_work_order(workroom: Path, work_order_id: str, **fields: str) -> dict[str, Any]:
    allowed_fields = {
        "employee",
        "exam_id",
        "rubric_path",
        "sandbox_path",
        "verdict_path",
        "attempt_id",
        "status",
    }
    patch = {k: v for k, v in fields.items() if k in allowed_fields and v is not None}
    if not patch:
        row = get_work_order(workroom, work_order_id)
        if not row:
            raise ValueError("unknown work order")
        return row
    status = patch.pop("status", None)
    conn = connect(workroom)
    try:
        row = conn.execute("SELECT * FROM work_orders WHERE id = ?", (work_order_id,)).fetchone()
        if not row:
            raise ValueError("unknown work order")
        current = row["status"]
        if status and status != current:
            if status not in TRANSITIONS.get(current, frozenset()):
                raise ValueError(f"illegal transition {current} → {status}")
        ts = now_iso()
        sets = ["updated_at = ?"]
        vals: list[Any] = [ts]
        if status:
            sets.append("status = ?")
            vals.append(status)
        for k, v in patch.items():
            sets.append(f"{k} = ?")
            vals.append(str(v)[:400])
        vals.append(work_order_id)
        conn.execute(f"UPDATE work_orders SET {', '.join(sets)} WHERE id = ?", vals)
        emit(conn, "WORK_ORDER_PATCH", {"id": work_order_id, "fields": list(patch.keys())})
        conn.commit()
        row = conn.execute("SELECT * FROM work_orders WHERE id = ?", (work_order_id,)).fetchone()
        return _row(row)
    finally:
        conn.close()


def upsert_from_json(workroom: Path, wo: dict[str, Any]) -> dict[str, Any]:
    """Mirror a JSON work-order file into control.db."""
    wo_id = str(wo.get("work_order_id") or wo.get("id") or "").strip()
    if not wo_id:
        raise ValueError("work_order_id required")
    existing = get_work_order(workroom, wo_id)
    if existing:
        return patch_work_order(
            workroom,
            wo_id,
            status=str(wo.get("status") or existing["status"]),
            employee=str(wo.get("employee") or existing.get("employee") or ""),
            exam_id=str(wo.get("exam_id") or existing.get("exam_id") or ""),
            rubric_path=str(wo.get("rubric_path") or existing.get("rubric_path") or ""),
            sandbox_path=str(wo.get("sandbox_path") or existing.get("sandbox_path") or ""),
            verdict_path=str(wo.get("verdict_path") or existing.get("verdict_path") or ""),
            attempt_id=str(wo.get("attempt_id") or existing.get("attempt_id") or ""),
        )
    return create_work_order(
        workroom,
        work_order_id=wo_id,
        kind=str(wo.get("kind") or "internal"),
        status=str(wo.get("status") or "intake"),
        employee=str(wo.get("employee") or ""),
        exam_id=str(wo.get("exam_id") or ""),
        rubric_path=str(wo.get("rubric_path") or ""),
        sandbox_path=str(wo.get("sandbox_path") or ""),
        verdict_path=str(wo.get("verdict_path") or ""),
        attempt_id=str(wo.get("attempt_id") or ""),
        payload={k: v for k, v in wo.items() if k not in {
            "work_order_id", "id", "kind", "status", "employee", "exam_id",
            "rubric_path", "sandbox_path", "verdict_path", "attempt_id",
        }},
        dedup_key=str(wo.get("dedup_key") or "") or None,
    )
