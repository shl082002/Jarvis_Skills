"""Janitor tick (tier a) — reap leases, export tracker, optional brain reindex.

CONSTITUTIONAL: never claims, promotes, or executes work orders.
Only reap_expired_leases (running→queued) and record hygiene.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from brain import reindex
from store import connect, now_iso
from tracker_sync import export_tracker, tracker_is_stale
from work_orders import list_work_orders, reap_expired_leases


def tick(
    workroom: Path,
    *,
    kit_root: Path | None = None,
    project_root: Path | None = None,
    reindex_brain: bool = False,
    export_tracker_md: bool = False,
) -> dict[str, Any]:
    before_running = {
        w["id"] for w in list_work_orders(workroom, status="running", limit=500)
    }
    report: dict[str, Any] = {
        "at": now_iso(),
        "reaped": [],
        "stale_tracker": False,
        "brain_docs": 0,
        "promoted": [],  # must stay empty — tier (a) invariant
        "claimed": [],
        "tracker_exported": False,
    }
    report["reaped"] = reap_expired_leases(workroom)
    report["stale_tracker"] = tracker_is_stale(workroom)
    # Default Off: every-30s export was wiping hand-edited TRACKER (lab incident 2026-08-29).
    # Opt in with export_tracker_md=True / CLI --export-tracker when store is write authority.
    if export_tracker_md:
        export_tracker(workroom)
        report["tracker_exported"] = True
    if reindex_brain:
        report["brain_docs"] = reindex(workroom, kit_root=kit_root, project_root=project_root)

    after = list_work_orders(workroom, limit=500)
    newly_running = [
        w["id"]
        for w in after
        if w.get("status") == "running" and w["id"] not in before_running
    ]
    if newly_running:
        raise RuntimeError(
            f"janitor tier (a) violated: newly running work orders {newly_running}"
        )

    conn = connect(workroom)
    try:
        conn.execute(
            "INSERT OR REPLACE INTO meta(key, value) VALUES ('last_janitor_at', ?)",
            (report["at"],),
        )
        conn.commit()
    finally:
        conn.close()
    return report
