"""Dispatch queue in control.db — kills dispatch.json last-writer-wins."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from store import connect, emit, now_iso


def enqueue_dispatch(workroom: Path, action: str, payload: dict[str, Any]) -> dict[str, Any]:
    action = (action or "unknown").strip()[:80]
    ts = now_iso()
    blob = json.dumps(payload)
    conn = connect(workroom)
    try:
        cur = conn.execute(
            "INSERT INTO dispatches(action, payload, created_at) VALUES (?,?,?)",
            (action, blob, ts),
        )
        dispatch_id = int(cur.lastrowid)
        emit(conn, "DISPATCH_ENQUEUE", {"id": dispatch_id, "action": action})
        conn.commit()
        row = conn.execute("SELECT * FROM dispatches WHERE id = ?", (dispatch_id,)).fetchone()
        item = dict(row)
        item["payload"] = payload
        return item
    finally:
        conn.close()


def list_dispatches(workroom: Path, *, limit: int = 20, unconsumed_only: bool = False) -> list[dict[str, Any]]:
    conn = connect(workroom)
    try:
        if unconsumed_only:
            rows = conn.execute(
                """SELECT * FROM dispatches WHERE consumed_at IS NULL
                   ORDER BY id DESC LIMIT ?""",
                (limit,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM dispatches ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        out: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            try:
                item["payload"] = json.loads(item["payload"])
            except json.JSONDecodeError:
                item["payload"] = {}
            out.append(item)
        return out
    finally:
        conn.close()


def read_latest_dispatch(workroom: Path, *, unconsumed_only: bool = True) -> dict[str, Any] | None:
    items = list_dispatches(workroom, limit=1, unconsumed_only=unconsumed_only)
    return items[0] if items else None


def consume_dispatch(workroom: Path, dispatch_id: int) -> dict[str, Any] | None:
    ts = now_iso()
    conn = connect(workroom)
    try:
        conn.execute(
            "UPDATE dispatches SET consumed_at = ? WHERE id = ? AND consumed_at IS NULL",
            (ts, dispatch_id),
        )
        if conn.total_changes != 1:
            conn.commit()
            return None
        emit(conn, "DISPATCH_CONSUME", {"id": dispatch_id})
        conn.commit()
        row = conn.execute("SELECT * FROM dispatches WHERE id = ?", (dispatch_id,)).fetchone()
        if not row:
            return None
        item = dict(row)
        try:
            item["payload"] = json.loads(item["payload"])
        except json.JSONDecodeError:
            item["payload"] = {}
        return item
    finally:
        conn.close()


def project_dispatch_inbox(workroom: Path) -> Path | None:
    """Write dispatch.json from latest unconsumed queue row (hook compat)."""
    latest = read_latest_dispatch(workroom, unconsumed_only=True)
    path = workroom / "dispatch.json"
    if not latest:
        if path.is_file():
            path.unlink()
        return None
    payload = latest.get("payload")
    if not isinstance(payload, dict):
        payload = {}
    payload = dict(payload)
    payload["_dispatch_id"] = latest["id"]
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path
