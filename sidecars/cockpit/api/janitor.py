"""Janitor tick (tier a) — reap leases, export tracker, optional brain reindex."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from brain import reindex
from store import connect, now_iso
from tracker_sync import export_tracker, tracker_is_stale
from work_orders import reap_expired_leases


def tick(
    workroom: Path,
    *,
    kit_root: Path | None = None,
    project_root: Path | None = None,
    reindex_brain: bool = False,
) -> dict[str, Any]:
    report: dict[str, Any] = {"at": now_iso(), "reaped": [], "stale_tracker": False, "brain_docs": 0}
    report["reaped"] = reap_expired_leases(workroom)
    report["stale_tracker"] = tracker_is_stale(workroom)
    export_tracker(workroom)
    if reindex_brain:
        report["brain_docs"] = reindex(workroom, kit_root=kit_root, project_root=project_root)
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
